"""Inter-store FEFO stock transfer recommendations, requests, approvals, and audit history."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any, Optional, Union

import pandas as pd
import streamlit as st

from database.database import fetch_all, get_connection
from modules.inventory import get_all_stores, get_inventory_dataframe
from modules.whatsapp_alerts import send_whatsapp_alert
from utils.calculations import (
    classify_expiry_priority,
    compute_fefo_transfer_recommendations,
    days_until_expiry,
    format_inr,
)
from utils.validation import validate_transfer_request


def get_transfer_recommendations(
    max_days: int = 60,
    reference_date: Optional[date] = None,
    db_path: Optional[Union[str, Path]] = None,
) -> pd.DataFrame:
    """Compute FEFO inter-store transfer recommendations across all 5 stores."""
    inv_df = get_inventory_dataframe(db_path=db_path)
    stores_df = pd.DataFrame(get_all_stores(db_path=db_path))
    return compute_fefo_transfer_recommendations(
        inv_df,
        stores_df=stores_df,
        max_days_threshold=max_days,
        reference_date=reference_date,
    )


def create_transfer_request(
    source_inventory_id: int,
    destination_store_id: int,
    requested_quantity: int,
    reason: str = "",
    requested_by: str = "Chain Operations Manager",
    send_alert: bool = True,
    reference_date: Optional[date] = None,
    db_path: Optional[Union[str, Path]] = None,
) -> dict[str, Any]:
    """Validate and create a Pending inter-store transfer request."""
    with get_connection(db_path) as conn:
        src = conn.execute(
            """
            SELECT i.*, s.store_name AS source_store_name, m.medicine_name
            FROM inventory i
            JOIN stores s ON i.store_id = s.id
            JOIN medicines m ON i.medicine_id = m.id
            WHERE i.id = ?
            """,
            (source_inventory_id,),
        ).fetchone()
        if not src:
            raise ValueError(f"Source inventory batch #{source_inventory_id} does not exist.")

        dest = conn.execute(
            "SELECT id, store_name FROM stores WHERE id = ?",
            (destination_store_id,),
        ).fetchone()
        if not dest:
            raise ValueError(f"Destination store #{destination_store_id} does not exist.")

        # Check duplicate pending transfer for exact same batch and destination
        dup = conn.execute(
            """
            SELECT request_code FROM transfer_requests
            WHERE source_inventory_id = ? AND destination_store_id = ? AND status = 'Pending'
            """,
            (source_inventory_id, destination_store_id),
        ).fetchone()
        if dup:
            raise ValueError(
                f"Duplicate transfer prevented: Pending request {dup['request_code']} already exists for this batch and destination store."
            )

        # Ensure cumulative pending reservations for this batch do not exceed available stock
        pending_sum_row = conn.execute(
            """
            SELECT COALESCE(SUM(requested_quantity), 0) AS pending_qty
            FROM transfer_requests
            WHERE source_inventory_id = ? AND status = 'Pending'
            """,
            (source_inventory_id,),
        ).fetchone()
        pending_reserved = int(pending_sum_row["pending_qty"])
        effective_available = int(src["quantity"]) - pending_reserved

        is_valid, msg = validate_transfer_request(
            source_store_id=int(src["store_id"]),
            destination_store_id=int(destination_store_id),
            requested_quantity=requested_quantity,
            available_quantity=effective_available,
            expiry_date_value=src["expiry_date"],
            reference_date=reference_date,
        )
        if not is_valid:
            if pending_reserved > 0 and requested_quantity <= int(src["quantity"]):
                msg = (
                    f"{msg} ({pending_reserved} units are already reserved in other Pending requests; "
                    f"unreserved available: {effective_available})."
                )
            raise ValueError(msg)

        days_left = days_until_expiry(src["expiry_date"], reference_date=reference_date)
        priority = classify_expiry_priority(days_left)
        if priority == "Safe":
            priority = "Normal"

        total_reqs = conn.execute("SELECT COUNT(*) AS cnt FROM transfer_requests").fetchone()["cnt"]
        req_code = f"TRF-{datetime.now().year}-{int(total_reqs) + 1:03d}"
        # Guarantee uniqueness if requests were deleted
        while conn.execute("SELECT 1 FROM transfer_requests WHERE request_code = ?", (req_code,)).fetchone():
            total_reqs += 1
            req_code = f"TRF-{datetime.now().year}-{int(total_reqs) + 1:03d}"

        cur = conn.execute(
            """
            INSERT INTO transfer_requests (
                request_code, medicine_id, batch_number, source_store_id, destination_store_id,
                source_inventory_id, requested_quantity, available_at_request, expiry_date,
                priority_level, reason, status, requested_by
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?)
            """,
            (
                req_code,
                src["medicine_id"],
                src["batch_number"],
                src["store_id"],
                destination_store_id,
                source_inventory_id,
                int(requested_quantity),
                int(src["quantity"]),
                src["expiry_date"],
                priority,
                reason.strip() or f"FEFO stock balancing from {src['source_store_name']} to {dest['store_name']}",
                requested_by.strip() or "Chain Manager",
            ),
        )
        req_id = int(cur.lastrowid)

        conn.execute(
            """
            INSERT INTO transfer_history (
                transfer_request_id, medicine_id, batch_number, source_store_id, destination_store_id,
                quantity_transferred, unit_purchase_price, value_saved, expiry_date,
                action, performed_by, notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Requested', ?, ?)
            """,
            (
                req_id,
                src["medicine_id"],
                src["batch_number"],
                src["store_id"],
                destination_store_id,
                int(requested_quantity),
                float(src["purchase_price"]),
                round(int(requested_quantity) * float(src["purchase_price"]), 2),
                src["expiry_date"],
                requested_by.strip() or "Chain Manager",
                reason.strip() or "Transfer request submitted for approval.",
            ),
        )
        conn.commit()

    if send_alert:
        send_whatsapp_alert(
            alert_type="Transfer_Request",
            severity="Info" if priority not in {"Critical", "High"} else "Warning",
            message_body=(
                f"TRANSFER REQUEST {req_code}: Move {requested_quantity} units of {src['medicine_name']} "
                f"(Batch {src['batch_number']}, Exp {src['expiry_date']}) from {src['source_store_name']} "
                f"to {dest['store_name']}."
            ),
            store_id=int(src["store_id"]),
            reference_table="transfer_requests",
            reference_id=req_id,
            db_path=db_path,
        )

    return {"id": req_id, "request_code": req_code, "status": "Pending"}


def review_transfer_request(
    request_id: int,
    decision: str,
    reviewed_by: str = "Pharmacy Owner",
    review_notes: str = "",
    reference_date: Optional[date] = None,
    db_path: Optional[Union[str, Path]] = None,
) -> dict[str, Any]:
    """Approve or reject a Pending transfer request, atomically updating store inventories on approval."""
    if decision not in {"Approved", "Rejected"}:
        raise ValueError("Decision must be 'Approved' or 'Rejected'.")

    with get_connection(db_path) as conn:
        req = conn.execute(
            """
            SELECT tr.*, m.medicine_name, s1.store_name AS source_store_name, s2.store_name AS dest_store_name
            FROM transfer_requests tr
            JOIN medicines m ON tr.medicine_id = m.id
            JOIN stores s1 ON tr.source_store_id = s1.id
            JOIN stores s2 ON tr.destination_store_id = s2.id
            WHERE tr.id = ?
            """,
            (request_id,),
        ).fetchone()
        if not req:
            raise ValueError(f"Transfer request #{request_id} not found.")
        if req["status"] != "Pending":
            raise ValueError(
                f"Transfer request {req['request_code']} is already '{req['status']}' and cannot be processed again."
            )

        src = conn.execute(
            "SELECT * FROM inventory WHERE id = ?",
            (req["source_inventory_id"],),
        ).fetchone()
        if not src:
            raise ValueError("Source inventory batch no longer exists.")

        qty = int(req["requested_quantity"])
        unit_cost = float(src["purchase_price"])

        if decision == "Approved":
            is_valid, msg = validate_transfer_request(
                source_store_id=int(req["source_store_id"]),
                destination_store_id=int(req["destination_store_id"]),
                requested_quantity=qty,
                available_quantity=int(src["quantity"]),
                expiry_date_value=src["expiry_date"],
                reference_date=reference_date,
            )
            if not is_valid:
                raise ValueError(f"Approval blocked: {msg}")

            # 1. Deduct from source store batch
            new_source_qty = int(src["quantity"]) - qty
            conn.execute(
                """
                UPDATE inventory
                SET quantity = ?, updated_at = datetime('now', 'localtime'),
                    notes = ?
                WHERE id = ?
                """,
                (
                    new_source_qty,
                    f"Transferred {qty} units to {req['dest_store_name']} ({req['request_code']})",
                    src["id"],
                ),
            )

            # 2. Credit destination store (merge into matching store+medicine+batch if present, else insert)
            dest_batch = conn.execute(
                """
                SELECT id, quantity FROM inventory
                WHERE store_id = ? AND medicine_id = ? AND batch_number = ?
                """,
                (req["destination_store_id"], req["medicine_id"], req["batch_number"]),
            ).fetchone()

            if dest_batch:
                conn.execute(
                    """
                    UPDATE inventory
                    SET quantity = ?, updated_at = datetime('now', 'localtime'),
                        notes = ?
                    WHERE id = ?
                    """,
                    (
                        int(dest_batch["quantity"]) + qty,
                        f"Received {qty} units via transfer {req['request_code']}",
                        dest_batch["id"],
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO inventory (
                        store_id, medicine_id, supplier_id, batch_number, quantity,
                        reorder_level, purchase_price, selling_price, expiry_date,
                        received_date, notes
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, date('now'), ?)
                    """,
                    (
                        req["destination_store_id"],
                        req["medicine_id"],
                        src["supplier_id"],
                        src["batch_number"],
                        qty,
                        src["reorder_level"],
                        src["purchase_price"],
                        src["selling_price"],
                        src["expiry_date"],
                        f"Transferred from {req['source_store_name']} ({req['request_code']})",
                    ),
                )

        # Update request status
        conn.execute(
            """
            UPDATE transfer_requests
            SET status = ?, reviewed_by = ?, review_notes = ?, reviewed_at = datetime('now', 'localtime')
            WHERE id = ?
            """,
            (decision, reviewed_by.strip() or "Pharmacy Owner", review_notes.strip(), request_id),
        )

        # Append immutable audit log entry
        conn.execute(
            """
            INSERT INTO transfer_history (
                transfer_request_id, medicine_id, batch_number, source_store_id, destination_store_id,
                quantity_transferred, unit_purchase_price, value_saved, expiry_date,
                action, performed_by, notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                request_id,
                req["medicine_id"],
                req["batch_number"],
                req["source_store_id"],
                req["destination_store_id"],
                qty if decision == "Approved" else 0,
                unit_cost,
                round(qty * unit_cost, 2) if decision == "Approved" else 0.0,
                req["expiry_date"],
                decision,
                reviewed_by.strip() or "Pharmacy Owner",
                review_notes.strip() or f"Request {decision.lower()}.",
            ),
        )
        conn.commit()

    return {
        "request_id": request_id,
        "request_code": req["request_code"],
        "decision": decision,
        "quantity": qty,
        "value_saved": round(qty * unit_cost, 2) if decision == "Approved" else 0.0,
    }


def get_transfer_requests(
    status_filter: str = "All",
    db_path: Optional[Union[str, Path]] = None,
) -> list[dict[str, Any]]:
    """Fetch transfer requests with store and medicine details."""
    query = """
        SELECT
            tr.*,
            m.medicine_name,
            s1.store_code AS source_code,
            s1.store_name AS source_store_name,
            s2.store_code AS dest_code,
            s2.store_name AS dest_store_name,
            COALESCE(i.quantity, 0) AS current_source_qty
        FROM transfer_requests tr
        JOIN medicines m ON tr.medicine_id = m.id
        JOIN stores s1 ON tr.source_store_id = s1.id
        JOIN stores s2 ON tr.destination_store_id = s2.id
        LEFT JOIN inventory i ON tr.source_inventory_id = i.id
        WHERE 1 = 1
    """
    params: list[Any] = []
    if status_filter != "All":
        query += " AND tr.status = ?"
        params.append(status_filter)
    query += " ORDER BY CASE WHEN tr.status = 'Pending' THEN 0 ELSE 1 END, tr.created_at DESC, tr.id DESC"
    return fetch_all(query, params, db_path=db_path)


def get_transfer_history(db_path: Optional[Union[str, Path]] = None) -> list[dict[str, Any]]:
    """Fetch full inter-store transfer audit history."""
    return fetch_all(
        """
        SELECT
            th.*,
            tr.request_code,
            m.medicine_name,
            s1.store_name AS source_store_name,
            s2.store_name AS dest_store_name
        FROM transfer_history th
        JOIN transfer_requests tr ON th.transfer_request_id = tr.id
        JOIN medicines m ON th.medicine_id = m.id
        JOIN stores s1 ON th.source_store_id = s1.id
        JOIN stores s2 ON th.destination_store_id = s2.id
        ORDER BY th.transferred_at DESC, th.id DESC
        """,
        db_path=db_path,
    )


def render_stock_transfer() -> None:
    """Render Inter-Store Stock Transfer Workflow page."""
    st.header("Inter-Store Stock Transfer Workflow (FEFO Logic)")
    st.caption(
        "Matches near-expiry excess batches with stores experiencing shortages using First Expiry, First Out (FEFO) prioritization."
    )

    st.info(
        "**FEFO Transfer Guardrails:** (1) Earliest-expiring valid stock is prioritized first; "
        "(2) Already-expired batches are strictly blocked; (3) Transfer quantities cannot exceed available source stock; "
        "(4) Duplicate pending requests for the same batch and destination are blocked."
    )

    tab_rec, tab_create, tab_approve, tab_hist = st.tabs(
        [
            "FEFO Recommendations",
            "Create Manual Request",
            "Approve / Reject Queue",
            "Transfer History",
        ]
    )

    with tab_rec:
        st.subheader("Smart FEFO Transfer Recommendations")
        horizon = st.slider(
            "Include near-expiry excess expiring within (days)",
            min_value=15,
            max_value=90,
            value=60,
            step=5,
        )
        rec_df = get_transfer_recommendations(max_days=horizon)
        if rec_df.empty:
            st.success("No unaddressed near-expiry excess vs shortage matches found within this window.")
        else:
            total_rescue = float(rec_df["estimated_loss_prevented"].sum())
            c1, c2, c3 = st.columns(3)
            c1.metric("Transfer Opportunities", len(rec_df))
            c2.metric("Recommended Units to Move", int(rec_df["recommended_qty"].sum()))
            c3.metric("Potential Loss Prevented", format_inr(total_rescue))

            disp = rec_df[
                [
                    "expiry_priority",
                    "days_to_expiry",
                    "medicine_name",
                    "batch_number",
                    "source_store_name",
                    "source_available_qty",
                    "destination_store_name",
                    "destination_current_qty",
                    "recommended_qty",
                    "estimated_loss_prevented",
                ]
            ].copy()
            disp.columns = [
                "Priority",
                "Days Left",
                "Medicine",
                "Batch",
                "From Store",
                "Src Avail",
                "To Store",
                "Dest Current",
                "Rec Qty",
                "Loss Prevented (₹)",
            ]
            st.dataframe(disp, use_container_width=True, hide_index=True)

            st.markdown("#### Quick-Create Transfer Request from Recommendation")
            rec_options = {
                f"{row['medicine_name']} ({row['batch_number']}, {row['days_to_expiry']}d) | "
                f"{row['source_store_name']} -> {row['destination_store_name']} | Qty: {row['recommended_qty']}": idx
                for idx, row in rec_df.iterrows()
            }
            chosen_rec_label = st.selectbox("Select Recommendation", list(rec_options.keys()))
            chosen_row = rec_df.loc[rec_options[chosen_rec_label]]
            if st.button("Create Transfer Request from Recommendation", type="primary"):
                try:
                    res = create_transfer_request(
                        source_inventory_id=int(chosen_row["source_inventory_id"]),
                        destination_store_id=int(chosen_row["destination_store_id"]),
                        requested_quantity=int(chosen_row["recommended_qty"]),
                        reason=(
                            f"FEFO recommendation: {chosen_row['days_to_expiry']} days to expiry; "
                            f"destination has only {chosen_row['destination_current_qty']} units."
                        ),
                    )
                    st.success(f"Created Transfer Request **{res['request_code']}** (Status: Pending).")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    with tab_create:
        st.subheader("Create Custom Inter-Store Transfer Request")
        inv_df = get_inventory_dataframe()
        stores = get_all_stores()
        non_expired = inv_df[(inv_df["quantity"] > 0) & (inv_df["days_to_expiry"] >= 0)].copy()

        if non_expired.empty:
            st.warning("No non-expired stock batches available for transfer.")
        else:
            non_expired = non_expired.sort_values(by="days_to_expiry", ascending=True)
            batch_map = {
                f"{r['store_code']} - {r['store_name']} | {r['medicine_name']} ({r['batch_number']}) | "
                f"Avail: {r['quantity']} | Exp: {r['expiry_date']} ({r['days_to_expiry']}d)": r
                for _, r in non_expired.iterrows()
            }
            selected_batch_key = st.selectbox("Source Store & Batch (Sorted FEFO)", list(batch_map.keys()))
            src_row = batch_map[selected_batch_key]

            dest_choices = {
                f"{s['store_code']} - {s['store_name']}": s["id"]
                for s in stores
                if int(s["id"]) != int(src_row["store_id"])
            }
            with st.form("manual_transfer_form"):
                c1, c2 = st.columns(2)
                dest_label = c1.selectbox("Destination Store", list(dest_choices.keys()))
                qty_req = c2.number_input(
                    "Quantity to Transfer",
                    min_value=1,
                    max_value=max(1, int(src_row["quantity"])),
                    value=min(10, int(src_row["quantity"])),
                    step=1,
                )
                req_by = st.text_input("Requested By", value="Store / Chain Manager")
                reason = st.text_input(
                    "Transfer Reason",
                    value="Rebalancing near-expiry inventory to store with active demand",
                )
                submit_req = st.form_submit_button("Submit Transfer Request", type="primary")
                if submit_req:
                    try:
                        res = create_transfer_request(
                            source_inventory_id=int(src_row["id"]),
                            destination_store_id=int(dest_choices[dest_label]),
                            requested_quantity=int(qty_req),
                            reason=reason,
                            requested_by=req_by,
                        )
                        st.success(f"Transfer Request **{res['request_code']}** submitted for approval.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Transfer validation failed: {exc}")

    with tab_approve:
        st.subheader("Transfer Request Approval Queue")
        status_choice = st.selectbox("Filter Requests", ["Pending", "All", "Approved", "Rejected"])
        reqs = get_transfer_requests(status_filter=status_choice)
        if not reqs:
            st.info(f"No transfer requests found with status '{status_choice}'.")
        else:
            req_df = pd.DataFrame(reqs)[
                [
                    "id",
                    "request_code",
                    "status",
                    "priority_level",
                    "medicine_name",
                    "batch_number",
                    "source_store_name",
                    "dest_store_name",
                    "requested_quantity",
                    "current_source_qty",
                    "expiry_date",
                    "requested_by",
                    "reason",
                ]
            ]
            req_df.columns = [
                "ID",
                "Code",
                "Status",
                "Priority",
                "Medicine",
                "Batch",
                "From Store",
                "To Store",
                "Req Qty",
                "Src Current Qty",
                "Expiry",
                "Requested By",
                "Reason",
            ]
            st.dataframe(req_df, use_container_width=True, hide_index=True)

            pending_only = [r for r in reqs if r["status"] == "Pending"]
            if pending_only:
                st.markdown("#### Review Pending Request")
                pending_map = {
                    f"{r['request_code']} | {r['medicine_name']} ({r['requested_quantity']} units: "
                    f"{r['source_store_name']} -> {r['dest_store_name']})": r["id"]
                    for r in pending_only
                }
                sel_pending = st.selectbox("Select Pending Request", list(pending_map.keys()))
                reviewer = st.text_input("Reviewed By", value="Vikramaditya Rao (Owner)")
                review_notes = st.text_input("Review Notes", value="Verified FEFO priority and destination demand.")

                b1, b2 = st.columns(2)
                if b1.button("Approve & Execute Stock Transfer", type="primary"):
                    try:
                        out = review_transfer_request(
                            request_id=int(pending_map[sel_pending]),
                            decision="Approved",
                            reviewed_by=reviewer,
                            review_notes=review_notes,
                        )
                        st.success(
                            f"Approved {out['request_code']}! Moved {out['quantity']} units "
                            f"(Value protected: {format_inr(out['value_saved'])})."
                        )
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Approval error: {exc}")

                if b2.button("Reject Request"):
                    try:
                        out = review_transfer_request(
                            request_id=int(pending_map[sel_pending]),
                            decision="Rejected",
                            reviewed_by=reviewer,
                            review_notes=review_notes,
                        )
                        st.warning(f"Rejected {out['request_code']}.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Rejection error: {exc}")

    with tab_hist:
        st.subheader("Inter-Store Transfer Audit History")
        hist = get_transfer_history()
        if not hist:
            st.info("No transfer history logged yet.")
        else:
            hdf = pd.DataFrame(hist)
            approved_hist = hdf[hdf["action"] == "Approved"]
            c1, c2 = st.columns(2)
            c1.metric("Completed Transfers", len(approved_hist))
            c2.metric(
                "Total Stock Value Rescued",
                format_inr(float(approved_hist["value_saved"].sum())) if not approved_hist.empty else "₹0",
            )
            disp_h = hdf[
                [
                    "transferred_at",
                    "request_code",
                    "action",
                    "medicine_name",
                    "batch_number",
                    "source_store_name",
                    "dest_store_name",
                    "quantity_transferred",
                    "value_saved",
                    "performed_by",
                    "notes",
                ]
            ].copy()
            disp_h.columns = [
                "Timestamp",
                "Request Code",
                "Action",
                "Medicine",
                "Batch",
                "From",
                "To",
                "Qty",
                "Value Protected (₹)",
                "Performed By",
                "Notes",
            ]
            st.dataframe(disp_h, use_container_width=True, hide_index=True)
