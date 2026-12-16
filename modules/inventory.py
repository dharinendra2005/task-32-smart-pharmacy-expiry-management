"""Multi-store inventory management & billing CSV import module."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Union

import pandas as pd
import streamlit as st

from database.database import BASE_DIR, fetch_all, fetch_one, get_connection
from utils.calculations import enrich_inventory_dataframe, format_inr
from utils.csv_import import import_inventory_csv
from utils.validation import validate_inventory_fields


def get_all_stores(db_path: Optional[Union[str, Path]] = None) -> list[dict[str, Any]]:
    """Return all active pharmacy stores ordered by store_code."""
    return fetch_all("SELECT * FROM stores WHERE is_active = 1 ORDER BY store_code", db_path=db_path)


def get_all_suppliers(db_path: Optional[Union[str, Path]] = None) -> list[dict[str, Any]]:
    """Return all suppliers ordered by name."""
    return fetch_all("SELECT * FROM suppliers ORDER BY supplier_name", db_path=db_path)


def get_all_medicines(db_path: Optional[Union[str, Path]] = None) -> list[dict[str, Any]]:
    """Return all medicine master catalog entries."""
    return fetch_all("SELECT * FROM medicines ORDER BY medicine_name", db_path=db_path)


def get_inventory_dataframe(
    store_id: Optional[int] = None,
    search_query: str = "",
    category: Optional[str] = None,
    db_path: Optional[Union[str, Path]] = None,
) -> pd.DataFrame:
    """Load joined batch-level inventory across stores with expiry & financial metrics."""
    query = """
        SELECT
            i.id,
            i.store_id,
            s.store_code,
            s.store_name,
            s.location AS store_location,
            i.medicine_id,
            m.medicine_code,
            m.medicine_name,
            m.generic_name,
            m.category,
            m.requires_cold_chain,
            m.unit_type,
            i.supplier_id,
            sup.supplier_name,
            sup.phone AS supplier_phone,
            i.batch_number,
            i.quantity,
            i.reorder_level,
            i.purchase_price,
            i.selling_price,
            i.expiry_date,
            i.received_date,
            i.notes,
            i.updated_at
        FROM inventory i
        JOIN stores s ON i.store_id = s.id
        JOIN medicines m ON i.medicine_id = m.id
        JOIN suppliers sup ON i.supplier_id = sup.id
        WHERE 1 = 1
    """
    params: list[Any] = []
    if store_id is not None:
        query += " AND i.store_id = ?"
        params.append(store_id)
    if category and category != "All":
        query += " AND m.category = ?"
        params.append(category)
    if search_query and search_query.strip():
        like = f"%{search_query.strip()}%"
        query += " AND (m.medicine_name LIKE ? OR i.batch_number LIKE ? OR sup.supplier_name LIKE ? OR m.category LIKE ?)"
        params.extend([like, like, like, like])

    query += " ORDER BY i.expiry_date ASC, s.store_code ASC"
    rows = fetch_all(query, params, db_path=db_path)
    df = pd.DataFrame(rows)
    return enrich_inventory_dataframe(df)


def add_inventory_batch(
    store_id: int,
    medicine_name: str,
    category: str,
    supplier_id: int,
    batch_number: str,
    quantity: int,
    purchase_price: float,
    selling_price: float,
    expiry_date: str,
    reorder_level: int = 20,
    requires_cold_chain: bool = False,
    generic_name: str = "",
    unit_type: str = "Strip",
    notes: str = "",
    db_path: Optional[Union[str, Path]] = None,
) -> int:
    """Validate and add a new medicine batch (or merge quantity if exact store+med+batch exists)."""
    clean = validate_inventory_fields(
        medicine_name=medicine_name,
        batch_number=batch_number,
        quantity=quantity,
        purchase_price=purchase_price,
        selling_price=selling_price,
        expiry_date_value=expiry_date,
        reorder_level=reorder_level,
    )
    cat = (category or "").strip() or "General"

    with get_connection(db_path) as conn:
        med = conn.execute(
            "SELECT id FROM medicines WHERE LOWER(medicine_name) = LOWER(?)",
            (clean["medicine_name"],),
        ).fetchone()
        if med:
            med_id = int(med["id"])
        else:
            count_meds = conn.execute("SELECT COUNT(*) AS cnt FROM medicines").fetchone()["cnt"]
            med_code = f"MED-{101 + int(count_meds) + 10}"
            cold_flag = 1 if (requires_cold_chain or "vaccine" in cat.lower() or "insulin" in cat.lower()) else 0
            cur = conn.execute(
                """
                INSERT INTO medicines (
                    medicine_code, medicine_name, generic_name, category,
                    requires_cold_chain, unit_type, min_stock_level
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    med_code,
                    clean["medicine_name"],
                    generic_name.strip() or clean["medicine_name"],
                    cat,
                    cold_flag,
                    unit_type.strip() or "Strip",
                    clean["reorder_level"],
                ),
            )
            med_id = int(cur.lastrowid)

        existing = conn.execute(
            """
            SELECT id, quantity FROM inventory
            WHERE store_id = ? AND medicine_id = ? AND batch_number = ?
            """,
            (store_id, med_id, clean["batch_number"]),
        ).fetchone()

        if existing:
            new_qty = int(existing["quantity"]) + clean["quantity"]
            conn.execute(
                """
                UPDATE inventory
                SET quantity = ?, reorder_level = ?, purchase_price = ?, selling_price = ?,
                    expiry_date = ?, supplier_id = ?, notes = ?, updated_at = datetime('now', 'localtime')
                WHERE id = ?
                """,
                (
                    new_qty,
                    clean["reorder_level"],
                    clean["purchase_price"],
                    clean["selling_price"],
                    clean["expiry_date"],
                    supplier_id,
                    notes.strip() or "Merged additional stock into existing batch",
                    existing["id"],
                ),
            )
            conn.commit()
            return int(existing["id"])

        cur = conn.execute(
            """
            INSERT INTO inventory (
                store_id, medicine_id, supplier_id, batch_number, quantity,
                reorder_level, purchase_price, selling_price, expiry_date, notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                store_id,
                med_id,
                supplier_id,
                clean["batch_number"],
                clean["quantity"],
                clean["reorder_level"],
                clean["purchase_price"],
                clean["selling_price"],
                clean["expiry_date"],
                notes.strip() or "Added via Inventory Manager",
            ),
        )
        conn.commit()
        return int(cur.lastrowid)


def update_inventory_batch(
    inventory_id: int,
    quantity: int,
    reorder_level: int,
    purchase_price: float,
    selling_price: float,
    expiry_date: str,
    notes: str = "",
    db_path: Optional[Union[str, Path]] = None,
) -> None:
    """Update an existing inventory batch record after validation."""
    existing = fetch_one(
        """
        SELECT i.id, i.batch_number, m.medicine_name
        FROM inventory i
        JOIN medicines m ON i.medicine_id = m.id
        WHERE i.id = ?
        """,
        (inventory_id,),
        db_path=db_path,
    )
    if not existing:
        raise ValueError(f"Inventory record #{inventory_id} not found.")

    clean = validate_inventory_fields(
        medicine_name=existing["medicine_name"],
        batch_number=existing["batch_number"],
        quantity=quantity,
        purchase_price=purchase_price,
        selling_price=selling_price,
        expiry_date_value=expiry_date,
        reorder_level=reorder_level,
    )

    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE inventory
            SET quantity = ?, reorder_level = ?, purchase_price = ?,
                selling_price = ?, expiry_date = ?, notes = ?, updated_at = datetime('now', 'localtime')
            WHERE id = ?
            """,
            (
                clean["quantity"],
                clean["reorder_level"],
                clean["purchase_price"],
                clean["selling_price"],
                clean["expiry_date"],
                notes.strip(),
                inventory_id,
            ),
        )
        conn.commit()


def delete_inventory_batch(
    inventory_id: int,
    db_path: Optional[Union[str, Path]] = None,
) -> None:
    """Delete an inventory batch if not tied to transfer audit records."""
    with get_connection(db_path) as conn:
        linked = conn.execute(
            "SELECT COUNT(*) AS cnt FROM transfer_requests WHERE source_inventory_id = ?",
            (inventory_id,),
        ).fetchone()["cnt"]
        if linked > 0:
            raise ValueError(
                "Cannot delete this batch because it is linked to transfer request history. "
                "Set quantity to 0 instead to preserve audit integrity."
            )
        conn.execute("DELETE FROM inventory WHERE id = ?", (inventory_id,))
        conn.commit()


def render_inventory() -> None:
    """Render Multi-Store Inventory Management page."""
    st.header("Multi-Store Inventory Management (5 Stores)")
    st.caption(
        "Centralized batch-level stock control across all 5 pharmacy stores with billing CSV import."
    )

    stores = get_all_stores()
    suppliers = get_all_suppliers()
    medicines = get_all_medicines()
    full_df = get_inventory_dataframe()

    # Store summary strip
    with st.expander("View All 5 Pharmacy Store Directory & Stock Summary", expanded=False):
        store_rows = []
        for s in stores:
            sdf = full_df[full_df["store_id"] == s["id"]] if not full_df.empty else pd.DataFrame()
            store_rows.append(
                {
                    "Store Code": s["store_code"],
                    "Store Name": s["store_name"],
                    "Location": s["location"],
                    "Manager": s["manager_name"],
                    "Phone": s["phone"],
                    "Active Batches": len(sdf),
                    "Total Units": int(sdf["quantity"].sum()) if not sdf.empty else 0,
                    "Cost Value": format_inr(float(sdf["stock_value_cost"].sum())) if not sdf.empty else "₹0",
                }
            )
        st.dataframe(pd.DataFrame(store_rows), use_container_width=True, hide_index=True)

    if st.query_params.get("tab", "").lower() == "csv":
        tab_csv, tab_view, tab_add, tab_edit = st.tabs(
            ["Import Billing CSV", "Search & Filter Stock", "Add Medicine Batch", "Edit / Delete Batch"]
        )
    else:
        tab_view, tab_add, tab_edit, tab_csv = st.tabs(
            ["Search & Filter Stock", "Add Medicine Batch", "Edit / Delete Batch", "Import Billing CSV"]
        )

    with tab_view:
        f1, f2, f3, f4 = st.columns([2, 1.5, 1.5, 1.5])
        search_text = f1.text_input("Search Medicine / Batch / Supplier", placeholder="e.g. Augmentin, ATV-2602B")
        store_opts = {"All Stores": None}
        for s in stores:
            store_opts[f"{s['store_code']} - {s['store_name']}"] = s["id"]
        selected_store_label = f2.selectbox("Store Location", list(store_opts.keys()))

        categories = ["All"] + sorted(list({m["category"] for m in medicines}))
        selected_cat = f3.selectbox("Category", categories)

        expiry_filter = f4.selectbox(
            "Expiry Status",
            ["All", "Expired", "Critical", "High", "Medium", "Upcoming", "Safe"],
        )

        filtered_df = get_inventory_dataframe(
            store_id=store_opts[selected_store_label],
            search_query=search_text,
            category=selected_cat,
        )
        if expiry_filter != "All" and not filtered_df.empty:
            filtered_df = filtered_df[filtered_df["expiry_priority"] == expiry_filter]

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Matching Batches", len(filtered_df))
        m2.metric("Total Units", int(filtered_df["quantity"].sum()) if not filtered_df.empty else 0)
        m3.metric(
            "Cost Value",
            format_inr(float(filtered_df["stock_value_cost"].sum())) if not filtered_df.empty else "₹0",
        )
        m4.metric(
            "Cold-Chain Batches",
            int(filtered_df["requires_cold_chain"].sum()) if not filtered_df.empty else 0,
        )

        if filtered_df.empty:
            st.info("No inventory records match your current search/filter criteria.")
        else:
            disp = filtered_df[
                [
                    "id",
                    "store_code",
                    "store_name",
                    "medicine_name",
                    "category",
                    "batch_number",
                    "quantity",
                    "reorder_level",
                    "expiry_date",
                    "days_to_expiry",
                    "expiry_priority",
                    "purchase_price",
                    "selling_price",
                    "supplier_name",
                ]
            ].copy()
            disp.columns = [
                "ID",
                "Store Code",
                "Store Name",
                "Medicine",
                "Category",
                "Batch",
                "Qty",
                "Reorder Lvl",
                "Expiry Date",
                "Days Left",
                "Status",
                "Cost (₹)",
                "MRP/Sell (₹)",
                "Supplier",
            ]
            st.dataframe(disp, use_container_width=True, hide_index=True)

    with tab_add:
        st.subheader("Add New Medicine Batch")
        with st.form("add_inventory_form"):
            c1, c2, c3 = st.columns(3)
            store_choice = c1.selectbox(
                "Target Store",
                [f"{s['store_code']} - {s['store_name']}" for s in stores],
            )
            med_names = [m["medicine_name"] for m in medicines]
            med_choice = c2.selectbox("Existing Medicine (or type new below)", ["<New Medicine>"] + med_names)
            custom_med = c3.text_input("Medicine Name (if <New Medicine>)")

            c4, c5, c6 = st.columns(3)
            category_in = c4.selectbox(
                "Category",
                [
                    "Antibiotics",
                    "Antidiabetic",
                    "Cardiovascular",
                    "Analgesics",
                    "Gastroenterology",
                    "Respiratory",
                    "Insulin (Cold-Chain)",
                    "Vaccines (Cold-Chain)",
                    "Supplements",
                ],
            )
            supplier_choice = c5.selectbox(
                "Supplier",
                [f"{sup['supplier_name']} (#{sup['id']})" for sup in suppliers],
            )
            batch_in = c6.text_input("Batch Number", placeholder="e.g. BATCH-2027A")

            c7, c8, c9, c10 = st.columns(4)
            qty_in = c7.number_input("Quantity", min_value=1, value=50, step=1)
            reorder_in = c8.number_input("Reorder Level", min_value=0, value=25, step=1)
            p_price_in = c9.number_input("Purchase Price (₹)", min_value=0.5, value=100.0, step=5.0)
            s_price_in = c10.number_input("Selling Price (₹)", min_value=0.5, value=145.0, step=5.0)

            c11, c12 = st.columns(2)
            exp_in = c11.date_input("Expiry Date")
            notes_in = c12.text_input("Notes (Optional)", value="Manual stock entry")

            submitted = st.form_submit_button("Save Medicine Batch", type="primary")
            if submitted:
                try:
                    chosen_store_id = next(
                        s["id"] for s in stores if f"{s['store_code']} - {s['store_name']}" == store_choice
                    )
                    chosen_sup_id = next(
                        sup["id"] for sup in suppliers if f"{sup['supplier_name']} (#{sup['id']})" == supplier_choice
                    )
                    final_med_name = custom_med.strip() if med_choice == "<New Medicine>" else med_choice
                    new_id = add_inventory_batch(
                        store_id=chosen_store_id,
                        medicine_name=final_med_name,
                        category=category_in,
                        supplier_id=chosen_sup_id,
                        batch_number=batch_in,
                        quantity=int(qty_in),
                        purchase_price=float(p_price_in),
                        selling_price=float(s_price_in),
                        expiry_date=exp_in.isoformat(),
                        reorder_level=int(reorder_in),
                        notes=notes_in,
                    )
                    st.success(f"Saved batch successfully (Inventory ID #{new_id}).")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Validation error: {exc}")

    with tab_edit:
        st.subheader("Edit or Delete Inventory Batch")
        if full_df.empty:
            st.info("No inventory batches available.")
        else:
            batch_labels = {
                f"#{row['id']} | {row['store_code']} | {row['medicine_name']} ({row['batch_number']}) | Qty: {row['quantity']}": int(
                    row["id"]
                )
                for _, row in full_df.iterrows()
            }
            selected_label = st.selectbox("Select Batch Record", list(batch_labels.keys()))
            selected_id = batch_labels[selected_label]
            rec = full_df[full_df["id"] == selected_id].iloc[0]

            with st.form("edit_inventory_form"):
                e1, e2, e3, e4 = st.columns(4)
                e_qty = e1.number_input("Quantity", min_value=0, value=int(rec["quantity"]), step=1)
                e_reorder = e2.number_input("Reorder Level", min_value=0, value=int(rec["reorder_level"]), step=1)
                e_pp = e3.number_input("Purchase Price (₹)", min_value=0.5, value=float(rec["purchase_price"]), step=1.0)
                e_sp = e4.number_input("Selling Price (₹)", min_value=0.5, value=float(rec["selling_price"]), step=1.0)

                e5, e6 = st.columns(2)
                e_exp = e5.text_input("Expiry Date (YYYY-MM-DD)", value=str(rec["expiry_date"]))
                e_notes = e6.text_input("Notes", value=str(rec["notes"] or ""))

                col_btn1, col_btn2 = st.columns(2)
                save_btn = col_btn1.form_submit_button("Update Batch", type="primary")
                del_btn = col_btn2.form_submit_button("Delete Batch")

                if save_btn:
                    try:
                        update_inventory_batch(
                            inventory_id=selected_id,
                            quantity=int(e_qty),
                            reorder_level=int(e_reorder),
                            purchase_price=float(e_pp),
                            selling_price=float(e_sp),
                            expiry_date=e_exp,
                            notes=e_notes,
                        )
                        st.success(f"Inventory batch #{selected_id} updated.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Update failed: {exc}")

                if del_btn:
                    try:
                        delete_inventory_batch(selected_id)
                        st.success(f"Inventory batch #{selected_id} deleted.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    with tab_csv:
        st.subheader("Import Billing Software CSV Export")
        st.write(
            "Upload a CSV exported from your billing software. Required columns: "
            "`store_code`, `medicine_name`, `category`, `batch_number`, `quantity`, "
            "`expiry_date`, `purchase_price`, `selling_price`, `supplier_name`."
        )

        sample_csv_path = BASE_DIR / "data" / "sample_inventory.csv"
        if sample_csv_path.exists():
            st.download_button(
                "Download Sample Billing Inventory CSV",
                data=sample_csv_path.read_bytes(),
                file_name="sample_inventory.csv",
                mime="text/csv",
            )

        uploaded_file = st.file_uploader("Upload Billing CSV File", type=["csv"], key="inv_csv_uploader")
        if uploaded_file is not None:
            if st.button("Validate & Import CSV", type="primary"):
                result = import_inventory_csv(uploaded_file)
                c1, c2, c3 = st.columns(3)
                c1.metric("Total Rows", result["total_rows"])
                c2.metric("Imported Successfully", result["imported_count"])
                c3.metric("Validation Errors", result["failed_count"])

                if result["imported_count"] > 0:
                    st.success(f"Imported {result['imported_count']} record(s) into SQLite inventory.")
                if result["errors"]:
                    st.warning("Some rows failed validation and were skipped:")
                    st.dataframe(pd.DataFrame(result["errors"]), use_container_width=True, hide_index=True)
