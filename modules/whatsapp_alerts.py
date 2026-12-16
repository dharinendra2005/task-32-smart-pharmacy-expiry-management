"""Configurable WhatsApp alert system (Demo/Simulated, Meta Cloud API, Twilio)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional, Union

import requests
import streamlit as st
from dotenv import load_dotenv

from database.database import BASE_DIR, execute_query, fetch_all, get_connection
from utils.calculations import days_until_expiry

load_dotenv(BASE_DIR / ".env")

VALID_ALERT_TYPES = {
    "Near_Expiry",
    "Critical_Expiry",
    "Transfer_Request",
    "Cold_Chain_High",
    "Cold_Chain_Low",
    "Cold_Chain_Failure",
    "System_Test",
}
VALID_SEVERITIES = {"Info", "Warning", "Critical"}


def get_whatsapp_config() -> dict[str, Any]:
    """Return safe, non-secret WhatsApp integration configuration status."""
    mode = os.getenv("WHATSAPP_MODE", "demo").strip().lower()
    default_recipient = os.getenv("WHATSAPP_DEFAULT_RECIPIENT", "+919876543210").strip()

    cloud_token_present = bool(os.getenv("WHATSAPP_CLOUD_ACCESS_TOKEN", "").strip())
    cloud_phone_id_present = bool(os.getenv("WHATSAPP_CLOUD_PHONE_NUMBER_ID", "").strip())
    twilio_sid_present = bool(os.getenv("TWILIO_ACCOUNT_SID", "").strip())
    twilio_token_present = bool(os.getenv("TWILIO_AUTH_TOKEN", "").strip())
    twilio_from_present = bool(os.getenv("TWILIO_WHATSAPP_FROM", "").strip())

    if mode == "whatsapp_cloud" and cloud_token_present and cloud_phone_id_present:
        effective_mode = "WhatsApp Cloud API"
        live_ready = True
    elif mode == "twilio" and twilio_sid_present and twilio_token_present and twilio_from_present:
        effective_mode = "Twilio WhatsApp"
        live_ready = True
    else:
        effective_mode = "Demo/Simulated"
        live_ready = False

    return {
        "configured_mode": mode,
        "effective_mode": effective_mode,
        "live_ready": live_ready,
        "default_recipient": default_recipient,
        "cloud_credentials_present": cloud_token_present and cloud_phone_id_present,
        "twilio_credentials_present": twilio_sid_present and twilio_token_present and twilio_from_present,
    }


def _dispatch_whatsapp_cloud(recipient: str, message_body: str) -> tuple[str, str]:
    """Send a message via Meta WhatsApp Cloud API using env credentials."""
    token = os.getenv("WHATSAPP_CLOUD_ACCESS_TOKEN", "").strip()
    phone_id = os.getenv("WHATSAPP_CLOUD_PHONE_NUMBER_ID", "").strip()
    version = os.getenv("WHATSAPP_CLOUD_API_VERSION", "v19.0").strip()
    url = f"https://graph.facebook.com/{version}/{phone_id}/messages"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": recipient.lstrip("+"),
        "type": "text",
        "text": {"body": message_body},
    }
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=10)
        if 200 <= resp.status_code < 300:
            return "Sent", f"HTTP {resp.status_code}: Accepted by WhatsApp Cloud API"
        return "Failed", f"HTTP {resp.status_code}: {resp.text[:200]}"
    except requests.RequestException as exc:
        return "Failed", f"Network error calling WhatsApp Cloud API: {exc}"


def _dispatch_twilio(recipient: str, message_body: str) -> tuple[str, str]:
    """Send a message via Twilio WhatsApp API using env credentials."""
    sid = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    token = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    from_num = os.getenv("TWILIO_WHATSAPP_FROM", "").strip()
    to_num = recipient if recipient.startswith("whatsapp:") else f"whatsapp:{recipient}"
    url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
    data = {"From": from_num, "To": to_num, "Body": message_body}
    try:
        resp = requests.post(url, data=data, auth=(sid, token), timeout=10)
        if 200 <= resp.status_code < 300:
            return "Sent", f"HTTP {resp.status_code}: Queued via Twilio WhatsApp"
        return "Failed", f"HTTP {resp.status_code}: {resp.text[:200]}"
    except requests.RequestException as exc:
        return "Failed", f"Network error calling Twilio API: {exc}"


def send_whatsapp_alert(
    alert_type: str,
    severity: str,
    message_body: str,
    recipient_phone: Optional[str] = None,
    store_id: Optional[int] = None,
    reference_table: Optional[str] = None,
    reference_id: Optional[int] = None,
    force_demo: bool = False,
    db_path: Optional[Union[str, Path]] = None,
) -> dict[str, Any]:
    """Send or simulate a WhatsApp alert and persist audit record in SQLite."""
    if alert_type not in VALID_ALERT_TYPES:
        raise ValueError(f"Unsupported alert_type '{alert_type}'.")
    if severity not in VALID_SEVERITIES:
        raise ValueError(f"Unsupported severity '{severity}'.")
    clean_body = (message_body or "").strip()
    if not clean_body:
        raise ValueError("Alert message body cannot be empty.")

    cfg = get_whatsapp_config()
    recipient = (recipient_phone or cfg["default_recipient"]).strip()

    if force_demo or not cfg["live_ready"]:
        delivery_mode = "Demo/Simulated"
        delivery_status = "Simulated"
        provider_response = "Simulated in Demo Mode (no external WhatsApp API request sent)."
        stored_body = clean_body if clean_body.startswith("[DEMO") else f"[DEMO ALERT] {clean_body}"
    elif cfg["effective_mode"] == "WhatsApp Cloud API":
        delivery_mode = "WhatsApp Cloud API"
        delivery_status, provider_response = _dispatch_whatsapp_cloud(recipient, clean_body)
        stored_body = clean_body
    else:
        delivery_mode = "Twilio WhatsApp"
        delivery_status, provider_response = _dispatch_twilio(recipient, clean_body)
        stored_body = clean_body

    alert_id = execute_query(
        """
        INSERT INTO alerts (
            alert_type, severity, store_id, reference_table, reference_id,
            recipient_phone, message_body, delivery_mode, delivery_status,
            provider_response, is_acknowledged
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
        """,
        (
            alert_type,
            severity,
            store_id,
            reference_table,
            reference_id,
            recipient,
            stored_body,
            delivery_mode,
            delivery_status,
            provider_response,
        ),
        db_path=db_path,
    )

    return {
        "id": alert_id,
        "alert_type": alert_type,
        "severity": severity,
        "recipient_phone": recipient,
        "message_body": stored_body,
        "delivery_mode": delivery_mode,
        "delivery_status": delivery_status,
        "provider_response": provider_response,
    }


def get_alert_history(
    limit: int = 100,
    alert_type: Optional[str] = None,
    store_id: Optional[int] = None,
    db_path: Optional[Union[str, Path]] = None,
) -> list[dict[str, Any]]:
    """Fetch alert history joined with store names."""
    query = """
        SELECT a.*, s.store_name
        FROM alerts a
        LEFT JOIN stores s ON a.store_id = s.id
        WHERE 1 = 1
    """
    params: list[Any] = []
    if alert_type and alert_type != "All":
        query += " AND a.alert_type = ?"
        params.append(alert_type)
    if store_id is not None:
        query += " AND a.store_id = ?"
        params.append(store_id)
    query += " ORDER BY a.id DESC LIMIT ?"
    params.append(limit)
    return fetch_all(query, params, db_path=db_path)


def acknowledge_alert(alert_id: int, db_path: Optional[Union[str, Path]] = None) -> None:
    """Mark an alert as acknowledged."""
    execute_query(
        "UPDATE alerts SET is_acknowledged = 1 WHERE id = ?",
        (alert_id,),
        db_path=db_path,
    )


def trigger_automated_scan_alerts(
    recipient_phone: Optional[str] = None,
    db_path: Optional[Union[str, Path]] = None,
) -> list[dict[str, Any]]:
    """Scan current inventory, transfers, and refrigerators and dispatch alerts."""
    created_alerts: list[dict[str, Any]] = []

    with get_connection(db_path) as conn:
        inv_rows = conn.execute(
            """
            SELECT i.id, i.store_id, s.store_name, m.medicine_name, i.batch_number,
                   i.quantity, i.expiry_date
            FROM inventory i
            JOIN stores s ON i.store_id = s.id
            JOIN medicines m ON i.medicine_id = m.id
            WHERE i.quantity > 0
            """
        ).fetchall()

        pending_transfers = conn.execute(
            """
            SELECT tr.id, tr.request_code, tr.source_store_id, tr.requested_quantity,
                   m.medicine_name, s1.store_name AS src_name, s2.store_name AS dst_name
            FROM transfer_requests tr
            JOIN medicines m ON tr.medicine_id = m.id
            JOIN stores s1 ON tr.source_store_id = s1.id
            JOIN stores s2 ON tr.destination_store_id = s2.id
            WHERE tr.status = 'Pending'
            """
        ).fetchall()

        unsafe_fridges = conn.execute(
            """
            SELECT r.id, r.fridge_code, r.store_id, r.status, s.store_name,
                   (
                       SELECT tl.temperature_c FROM temperature_logs tl
                       WHERE tl.refrigerator_id = r.id
                       ORDER BY tl.recorded_at DESC, tl.id DESC LIMIT 1
                   ) AS latest_temp
            FROM refrigerators r
            JOIN stores s ON r.store_id = s.id
            WHERE r.status != 'Normal'
            """
        ).fetchall()

    # 1. Critical & Near-Expiry Alerts
    for row in inv_rows:
        days_left = days_until_expiry(row["expiry_date"])
        if 0 <= days_left <= 7:
            msg = (
                f"CRITICAL EXPIRY ({days_left}d left): {row['medicine_name']} "
                f"(Batch {row['batch_number']}, Qty {row['quantity']}) at {row['store_name']}."
            )
            created_alerts.append(
                send_whatsapp_alert(
                    "Critical_Expiry",
                    "Critical",
                    msg,
                    recipient_phone=recipient_phone,
                    store_id=row["store_id"],
                    reference_table="inventory",
                    reference_id=row["id"],
                    db_path=db_path,
                )
            )
        elif 8 <= days_left <= 15:
            msg = (
                f"NEAR-EXPIRY WARNING ({days_left}d left): {row['medicine_name']} "
                f"(Batch {row['batch_number']}, Qty {row['quantity']}) at {row['store_name']}."
            )
            created_alerts.append(
                send_whatsapp_alert(
                    "Near_Expiry",
                    "Warning",
                    msg,
                    recipient_phone=recipient_phone,
                    store_id=row["store_id"],
                    reference_table="inventory",
                    reference_id=row["id"],
                    db_path=db_path,
                )
            )

    # 2. Pending Transfers
    for tr in pending_transfers:
        msg = (
            f"TRANSFER APPROVAL NEEDED: {tr['request_code']} — {tr['requested_quantity']} units of "
            f"{tr['medicine_name']} from {tr['src_name']} to {tr['dst_name']}."
        )
        created_alerts.append(
            send_whatsapp_alert(
                "Transfer_Request",
                "Info",
                msg,
                recipient_phone=recipient_phone,
                store_id=tr["source_store_id"],
                reference_table="transfer_requests",
                reference_id=tr["id"],
                db_path=db_path,
            )
        )

    # 3. Cold-Chain Unsafe Fridges
    for fr in unsafe_fridges:
        temp_text = f"{fr['latest_temp']}°C" if fr["latest_temp"] is not None else "Unknown"
        if fr["status"] == "Failure Warning":
            a_type = "Cold_Chain_Failure"
            sev = "Critical"
        elif fr["status"] == "High Temp Warning":
            a_type = "Cold_Chain_High"
            sev = "Critical"
        else:
            a_type = "Cold_Chain_Low"
            sev = "Warning"
        msg = (
            f"COLD-CHAIN {fr['status'].upper()}: {fr['fridge_code']} at {fr['store_name']} "
            f"reading {temp_text} (Safe range: 2.0°C–8.0°C)."
        )
        created_alerts.append(
            send_whatsapp_alert(
                a_type,
                sev,
                msg,
                recipient_phone=recipient_phone,
                store_id=fr["store_id"],
                reference_table="refrigerators",
                reference_id=fr["id"],
                db_path=db_path,
            )
        )

    return created_alerts


def render_whatsapp_alerts() -> None:
    """Render the WhatsApp Alert System page in Streamlit."""
    st.header("WhatsApp Alert System")
    st.caption(
        "Configurable notification gateway for expiry, inter-store transfers, and 2°C–8°C cold-chain breaches."
    )

    cfg = get_whatsapp_config()

    col1, col2, col3 = st.columns(3)
    col1.metric("Active Delivery Mode", cfg["effective_mode"])
    col2.metric("Live API Credentials", "Configured" if cfg["live_ready"] else "Not Configured (Demo Mode)")
    col3.metric("Default Owner Phone", cfg["default_recipient"])

    if not cfg["live_ready"]:
        st.info(
            "**Demo / Simulated Mode Active:** No live WhatsApp Cloud API or Twilio credentials are loaded "
            "from environment variables. All triggered alerts are clearly recorded as **Simulated** in the "
            "notification history. Configure `.env` (never committed to Git) to enable live delivery."
        )
    else:
        st.success(f"Live WhatsApp Gateway Ready: **{cfg['effective_mode']}** (credentials loaded securely via environment variables).")

    tab_send, tab_scan, tab_history, tab_config = st.tabs(
        ["Send Test / Custom Alert", "Automated Chain Scan", "Notification History", "API Configuration Guide"]
    )

    with tab_send:
        st.subheader("Dispatch WhatsApp Alert")
        with st.form("send_whatsapp_form"):
            c1, c2, c3 = st.columns(3)
            alert_type = c1.selectbox(
                "Alert Category",
                ["System_Test", "Critical_Expiry", "Near_Expiry", "Transfer_Request", "Cold_Chain_High", "Cold_Chain_Low", "Cold_Chain_Failure"],
            )
            severity = c2.selectbox("Severity", ["Info", "Warning", "Critical"], index=1)
            recipient = c3.text_input("Recipient WhatsApp Number", value=cfg["default_recipient"])
            message_body = st.text_area(
                "Message Content",
                value="Test alert from Smart Pharmacy Chain Dashboard: Monitoring 5 stores & cold-chain refrigerators (2°C–8°C).",
                height=100,
            )
            force_demo = st.checkbox(
                "Force Demo/Simulated Mode for this test",
                value=not cfg["live_ready"],
                help="Ensures no external paid API call is made during evaluation.",
            )
            submitted = st.form_submit_button("Send / Simulate Alert", type="primary")
            if submitted:
                try:
                    res = send_whatsapp_alert(
                        alert_type=alert_type,
                        severity=severity,
                        message_body=message_body,
                        recipient_phone=recipient,
                        force_demo=force_demo,
                    )
                    if res["delivery_status"] == "Sent":
                        st.success(f"Alert #{res['id']} sent via {res['delivery_mode']}: {res['provider_response']}")
                    elif res["delivery_status"] == "Simulated":
                        st.info(f"Alert #{res['id']} logged as **Simulated** ({res['delivery_mode']}).")
                    else:
                        st.error(f"Alert #{res['id']} failed: {res['provider_response']}")
                except Exception as exc:
                    st.error(f"Could not process alert: {exc}")

    with tab_scan:
        st.subheader("Scan All 5 Stores & Trigger Threshold Alerts")
        st.write(
            "Scans all batches expiring within 15 days, pending transfer approvals, and refrigerators outside 2°C–8°C."
        )
        scan_phone = st.text_input("Target Recipient Phone", value=cfg["default_recipient"], key="scan_phone_input")
        if st.button("Run Automated Alert Scan Now", type="primary"):
            results = trigger_automated_scan_alerts(recipient_phone=scan_phone)
            if results:
                st.success(f"Generated {len(results)} notification(s) in {cfg['effective_mode']}.")
                for item in results[:8]:
                    st.write(f"- **[{item['severity']}] {item['delivery_status']}**: {item['message_body']}")
                if len(results) > 8:
                    st.caption(f"...and {len(results) - 8} more logged in Notification History.")
            else:
                st.success("No urgent threshold breaches detected.")

    with tab_history:
        st.subheader("Notification Audit Log")
        f1, f2 = st.columns(2)
        filter_type = f1.selectbox(
            "Filter by Alert Type",
            ["All", "Critical_Expiry", "Near_Expiry", "Transfer_Request", "Cold_Chain_High", "Cold_Chain_Low", "Cold_Chain_Failure", "System_Test"],
        )
        ack_filter = f2.selectbox("Acknowledgement Filter", ["All", "Unacknowledged Only", "Acknowledged Only"])

        rows = get_alert_history(limit=150, alert_type=filter_type)
        if ack_filter == "Unacknowledged Only":
            rows = [r for r in rows if r["is_acknowledged"] == 0]
        elif ack_filter == "Acknowledged Only":
            rows = [r for r in rows if r["is_acknowledged"] == 1]

        if not rows:
            st.info("No alert records match the selected filters.")
        else:
            import pandas as pd

            df = pd.DataFrame(rows)
            display_cols = [
                "id",
                "created_at",
                "alert_type",
                "severity",
                "store_name",
                "recipient_phone",
                "delivery_mode",
                "delivery_status",
                "is_acknowledged",
                "message_body",
            ]
            st.dataframe(df[display_cols], use_container_width=True, hide_index=True)

            unack_ids = [r["id"] for r in rows if r["is_acknowledged"] == 0]
            if unack_ids:
                ack_id = st.selectbox("Acknowledge Alert ID", unack_ids)
                if st.button("Mark Selected Alert Acknowledged"):
                    acknowledge_alert(int(ack_id))
                    st.success(f"Alert #{ack_id} acknowledged.")
                    st.rerun()

    with tab_config:
        st.subheader("Secure Environment Variable Setup")
        st.markdown(
            """
Credentials are **never hardcoded** and **never displayed** in the UI. Copy `.env.example` to `.env` and fill in either:

**Option A — Meta WhatsApp Cloud API**
```env
WHATSAPP_MODE=whatsapp_cloud
WHATSAPP_DEFAULT_RECIPIENT=+919876543210
WHATSAPP_CLOUD_ACCESS_TOKEN=<your_token>
WHATSAPP_CLOUD_PHONE_NUMBER_ID=<your_phone_number_id>
WHATSAPP_CLOUD_API_VERSION=v19.0
```

**Option B — Twilio WhatsApp API**
```env
WHATSAPP_MODE=twilio
WHATSAPP_DEFAULT_RECIPIENT=+919876543210
TWILIO_ACCOUNT_SID=<your_sid>
TWILIO_AUTH_TOKEN=<your_auth_token>
TWILIO_WHATSAPP_FROM=whatsapp:+14155238886
```

**Option C — Demo Mode (Default for Internship Evaluation)**
```env
WHATSAPP_MODE=demo
```
            """
        )
