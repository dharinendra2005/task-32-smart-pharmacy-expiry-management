"""Cold-chain monitoring module for vaccine and insulin refrigerators (2°C–8°C)."""

from __future__ import annotations

import random
from datetime import datetime
from pathlib import Path
from typing import Any, Optional, Union

import pandas as pd
import plotly.express as px
import streamlit as st

from database.database import BASE_DIR, fetch_all, get_connection
from modules.inventory import get_inventory_dataframe
from modules.whatsapp_alerts import send_whatsapp_alert
from utils.calculations import format_inr
from utils.csv_import import import_temperature_csv
from utils.validation import SAFE_TEMP_MAX_C, SAFE_TEMP_MIN_C, classify_temperature


def get_refrigerators(
    store_id: Optional[int] = None,
    db_path: Optional[Union[str, Path]] = None,
) -> list[dict[str, Any]]:
    """Return store-wise refrigerators along with their latest logged temperature."""
    query = """
        SELECT
            r.*,
            s.store_code,
            s.store_name,
            (
                SELECT tl.temperature_c
                FROM temperature_logs tl
                WHERE tl.refrigerator_id = r.id
                ORDER BY tl.recorded_at DESC, tl.id DESC
                LIMIT 1
            ) AS latest_temp_c,
            (
                SELECT tl.source_type
                FROM temperature_logs tl
                WHERE tl.refrigerator_id = r.id
                ORDER BY tl.recorded_at DESC, tl.id DESC
                LIMIT 1
            ) AS latest_source_type
        FROM refrigerators r
        JOIN stores s ON r.store_id = s.id
        WHERE 1 = 1
    """
    params: list[Any] = []
    if store_id is not None:
        query += " AND r.store_id = ?"
        params.append(store_id)
    query += " ORDER BY s.store_code, r.fridge_code"
    return fetch_all(query, params, db_path=db_path)


def get_temperature_logs(
    refrigerator_id: Optional[int] = None,
    unsafe_only: bool = False,
    limit: int = 200,
    db_path: Optional[Union[str, Path]] = None,
) -> list[dict[str, Any]]:
    """Fetch temperature log history joined with refrigerator and store info."""
    query = """
        SELECT
            tl.*,
            r.fridge_code,
            r.unit_name,
            s.store_code,
            s.store_name
        FROM temperature_logs tl
        JOIN refrigerators r ON tl.refrigerator_id = r.id
        JOIN stores s ON tl.store_id = s.id
        WHERE 1 = 1
    """
    params: list[Any] = []
    if refrigerator_id is not None:
        query += " AND tl.refrigerator_id = ?"
        params.append(refrigerator_id)
    if unsafe_only:
        query += " AND tl.status != 'Normal'"
    query += " ORDER BY tl.recorded_at DESC, tl.id DESC LIMIT ?"
    params.append(limit)
    return fetch_all(query, params, db_path=db_path)


def record_temperature_reading(
    refrigerator_id: int,
    temperature_c: float,
    source_type: str = "Simulator",
    recorded_by: str = "Cold-Chain Simulator",
    notes: str = "",
    trigger_alert: bool = True,
    db_path: Optional[Union[str, Path]] = None,
) -> dict[str, Any]:
    """Record a refrigerator temperature reading, evaluate 2°C–8°C safety, and trigger alerts."""
    if source_type not in {"Simulator", "CSV_Import", "Manual_Entry"}:
        raise ValueError("Invalid source_type. Must be Simulator, CSV_Import, or Manual_Entry.")

    temp = round(float(temperature_c), 2)
    if temp < -50.0 or temp > 60.0:
        raise ValueError(f"Invalid reading {temp}°C (must be between -50°C and 60°C).")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    is_sim = 1 if source_type == "Simulator" else 0

    with get_connection(db_path) as conn:
        fridge = conn.execute(
            """
            SELECT r.*, s.store_name
            FROM refrigerators r
            JOIN stores s ON r.store_id = s.id
            WHERE r.id = ?
            """,
            (refrigerator_id,),
        ).fetchone()
        if not fridge:
            raise ValueError(f"Refrigerator #{refrigerator_id} not found.")

        status = classify_temperature(
            temp,
            min_safe=float(fridge["min_safe_temp"]),
            max_safe=float(fridge["max_safe_temp"]),
        )
        cur = conn.execute(
            """
            INSERT INTO temperature_logs (
                refrigerator_id, store_id, temperature_c, status,
                source_type, is_simulated, recorded_by, notes, recorded_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                refrigerator_id,
                fridge["store_id"],
                temp,
                status,
                source_type,
                is_sim,
                recorded_by.strip() or source_type,
                notes.strip() or f"Recorded via {source_type}",
                now_str,
            ),
        )
        log_id = int(cur.lastrowid)

        conn.execute(
            "UPDATE refrigerators SET status = ?, last_checked_at = ? WHERE id = ?",
            (status, now_str, refrigerator_id),
        )
        conn.commit()

    alert_record = None
    if trigger_alert and status != "Normal":
        if status == "Failure Warning":
            alert_type = "Cold_Chain_Failure"
            severity = "Critical"
        elif status == "High Temp Warning":
            alert_type = "Cold_Chain_High"
            severity = "Critical"
        else:
            alert_type = "Cold_Chain_Low"
            severity = "Warning"

        tag = "[SIMULATED SENSOR]" if is_sim else "[SENSOR/MANUAL LOG]"
        alert_record = send_whatsapp_alert(
            alert_type=alert_type,
            severity=severity,
            message_body=(
                f"{tag} {status.upper()}: {fridge['fridge_code']} at {fridge['store_name']} "
                f"measured {temp}°C (Safe range: {fridge['min_safe_temp']}°C–{fridge['max_safe_temp']}°C)."
            ),
            store_id=int(fridge["store_id"]),
            reference_table="temperature_logs",
            reference_id=log_id,
            db_path=db_path,
        )

    return {
        "log_id": log_id,
        "fridge_code": fridge["fridge_code"],
        "store_name": fridge["store_name"],
        "temperature_c": temp,
        "status": status,
        "is_simulated": bool(is_sim),
        "alert_triggered": alert_record is not None,
    }


def simulate_chain_readings(
    scenario: str = "normal",
    target_fridge_id: Optional[int] = None,
    db_path: Optional[Union[str, Path]] = None,
) -> list[dict[str, Any]]:
    """Generate clearly labelled simulated readings for refrigerators."""
    fridges = get_refrigerators(db_path=db_path)
    if target_fridge_id is not None:
        fridges = [f for f in fridges if int(f["id"]) == int(target_fridge_id)]

    results: list[dict[str, Any]] = []
    for idx, fr in enumerate(fridges):
        if scenario == "normal":
            temp = round(random.uniform(3.2, 6.8), 1)
            note = "Simulated normal operating cycle"
        elif scenario == "high_spike":
            temp = round(random.uniform(8.8, 11.4), 1) if idx == 0 or target_fridge_id else round(random.uniform(3.5, 6.5), 1)
            note = "Simulated high-temperature door/compressor spike"
        elif scenario == "low_drop":
            temp = round(random.uniform(0.5, 1.7), 1) if idx == 0 or target_fridge_id else round(random.uniform(3.5, 6.5), 1)
            note = "Simulated overcooling / freeze risk event"
        elif scenario == "failure":
            temp = round(random.uniform(12.5, 15.2), 1) if idx == 0 or target_fridge_id else round(random.uniform(3.8, 6.8), 1)
            note = "Simulated refrigerator power/compressor failure"
        else:
            temp = round(random.choice([4.3, 5.1, 9.2, 1.3, 4.7]), 1)
            note = "Simulated mixed telemetry sweep"

        results.append(
            record_temperature_reading(
                refrigerator_id=int(fr["id"]),
                temperature_c=temp,
                source_type="Simulator",
                recorded_by="Cold-Chain Simulator",
                notes=note,
                trigger_alert=True,
                db_path=db_path,
            )
        )
    return results


def render_cold_chain() -> None:
    """Render Cold-Chain Monitoring dashboard."""
    st.header("Cold-Chain Refrigerator Monitoring (2°C – 8°C)")
    st.caption(
        "Protects vaccines and insulin across all 5 pharmacy stores against summer compressor failures and freeze damage."
    )

    st.info(
        "**Hardware Transparency Notice:** No physical IoT temperature probes are connected to this environment. "
        "All live readings shown here come from the clearly labelled **Temperature Simulator**, **Manual Entry**, or **CSV Logger Import**."
    )

    fridges = get_refrigerators()
    if not fridges:
        st.warning("No refrigerators configured.")
        return

    # Store-wise refrigerator cards
    st.subheader("Store-Wise Refrigerator Status")
    cols = st.columns(len(fridges))
    for col, fr in zip(cols, fridges):
        temp_val = fr["latest_temp_c"]
        temp_disp = f"{temp_val:.1f}°C" if temp_val is not None else "N/A"
        status = fr["status"]
        source_badge = fr["latest_source_type"] or "Simulator"
        with col:
            if status == "Normal":
                st.success(f"**{fr['store_code']} ({fr['fridge_code']})**\n\n### {temp_disp}\nStatus: **{status}**\n\nSource: `{source_badge}`")
            elif status == "Low Temp Warning":
                st.warning(f"**{fr['store_code']} ({fr['fridge_code']})**\n\n### {temp_disp}\nStatus: **{status}**\n\nSource: `{source_badge}`")
            else:
                st.error(f"**{fr['store_code']} ({fr['fridge_code']})**\n\n### {temp_disp}\nStatus: **{status}**\n\nSource: `{source_badge}`")

    # Controls: Simulator, Manual Entry, CSV Import
    tab_chart, tab_sim, tab_csv, tab_unsafe, tab_stock = st.tabs(
        [
            "Temperature History & Chart",
            "Temperature Simulator & Manual Log",
            "CSV Sensor Logger Import",
            "Unsafe Temperature Events",
            "Protected Cold-Chain Stock",
        ]
    )

    with tab_chart:
        logs = get_temperature_logs(limit=250)
        if not logs:
            st.info("No temperature logs recorded yet.")
        else:
            log_df = pd.DataFrame(logs)
            log_df["recorded_at_dt"] = pd.to_datetime(log_df["recorded_at"])
            log_df = log_df.sort_values("recorded_at_dt")

            fig = px.line(
                log_df,
                x="recorded_at_dt",
                y="temperature_c",
                color="fridge_code",
                markers=True,
                title="Cold-Chain Temperature Trend Across 5 Store Refrigerators (Safe Band: 2°C–8°C)",
                labels={
                    "recorded_at_dt": "Timestamp",
                    "temperature_c": "Temperature (°C)",
                    "fridge_code": "Refrigerator",
                },
            )
            fig.add_hrect(
                y0=SAFE_TEMP_MIN_C,
                y1=SAFE_TEMP_MAX_C,
                fillcolor="rgba(22, 163, 74, 0.12)",
                line_width=0,
                annotation_text="Safe Zone (2°C–8°C)",
                annotation_position="top left",
            )
            fig.add_hline(y=SAFE_TEMP_MAX_C, line_dash="dash", line_color="#DC2626", annotation_text="Max Safe (8°C)")
            fig.add_hline(y=SAFE_TEMP_MIN_C, line_dash="dash", line_color="#2563EB", annotation_text="Min Safe (2°C)")
            fig.update_layout(height=420, margin=dict(l=20, r=20, t=50, b=20))
            st.plotly_chart(fig, use_container_width=True)

            disp_logs = log_df.sort_values("recorded_at_dt", ascending=False)[
                [
                    "recorded_at",
                    "store_code",
                    "fridge_code",
                    "temperature_c",
                    "status",
                    "source_type",
                    "is_simulated",
                    "notes",
                ]
            ].copy()
            disp_logs["is_simulated"] = disp_logs["is_simulated"].map({1: "Yes (Simulated)", 0: "No (CSV/Manual)"})
            disp_logs.columns = ["Timestamp", "Store", "Fridge", "Temp (°C)", "Status", "Source", "Simulated?", "Notes"]
            st.dataframe(disp_logs, use_container_width=True, hide_index=True)

    with tab_sim:
        c_sim, c_man = st.columns(2)
        with c_sim:
            st.subheader("Temperature Simulator (Clearly Labelled)")
            fridge_opts = {"All 5 Refrigerators": None}
            for f in fridges:
                fridge_opts[f"{f['fridge_code']} - {f['store_name']}"] = int(f["id"])
            sel_fridge_sim = st.selectbox("Target Unit", list(fridge_opts.keys()))
            scenario_map = {
                "Normal Safe Operation (3.2°C – 6.8°C)": "normal",
                "High Temp Spike (>8.0°C Warning)": "high_spike",
                "Low Temp Drop (<2.0°C Freeze Risk)": "low_drop",
                "Refrigerator Failure (>=12.0°C Critical)": "failure",
            }
            sel_scen = st.selectbox("Simulation Scenario", list(scenario_map.keys()))
            if st.button("Run Temperature Simulation", type="primary"):
                res = simulate_chain_readings(
                    scenario=scenario_map[sel_scen],
                    target_fridge_id=fridge_opts[sel_fridge_sim],
                )
                alerts_count = sum(1 for r in res if r["alert_triggered"])
                st.success(
                    f"Simulated {len(res)} reading(s). Unsafe readings triggered {alerts_count} WhatsApp alert(s) in Demo/Configured mode."
                )
                st.rerun()

        with c_man:
            st.subheader("Manual Thermometer Check Entry")
            single_opts = {f"{f['fridge_code']} - {f['store_name']}": int(f["id"]) for f in fridges}
            with st.form("manual_temp_form"):
                sel_unit = st.selectbox("Refrigerator Unit", list(single_opts.keys()))
                temp_in = st.number_input("Measured Temperature (°C)", min_value=-10.0, max_value=35.0, value=4.5, step=0.1)
                staff_in = st.text_input("Checked By", value="Store Pharmacist")
                note_in = st.text_input("Inspection Note", value="Manual digital thermometer check")
                if st.form_submit_button("Log Manual Reading", type="primary"):
                    out = record_temperature_reading(
                        refrigerator_id=single_opts[sel_unit],
                        temperature_c=float(temp_in),
                        source_type="Manual_Entry",
                        recorded_by=staff_in,
                        notes=note_in,
                        trigger_alert=True,
                    )
                    if out["status"] == "Normal":
                        st.success(f"Logged {out['temperature_c']}°C on {out['fridge_code']} — Normal.")
                    else:
                        st.error(
                            f"Logged {out['temperature_c']}°C on {out['fridge_code']} — **{out['status']}**! Alert dispatched."
                        )
                    st.rerun()

    with tab_csv:
        st.subheader("Import Temperature Data Logger CSV")
        st.write("Required columns: `fridge_code`, `temperature_c`, `recorded_at`, optional `notes`.")
        sample_temp_path = BASE_DIR / "data" / "sample_temperature.csv"
        if sample_temp_path.exists():
            st.download_button(
                "Download Sample Temperature Logger CSV",
                data=sample_temp_path.read_bytes(),
                file_name="sample_temperature.csv",
                mime="text/csv",
            )
        uploaded_temp = st.file_uploader("Upload Temperature CSV", type=["csv"], key="temp_csv_uploader")
        if uploaded_temp is not None:
            if st.button("Validate & Import Temperature CSV", type="primary"):
                res = import_temperature_csv(uploaded_temp)
                for ev in res.get("unsafe_events", []):
                    a_type = (
                        "Cold_Chain_Failure"
                        if ev["status"] == "Failure Warning"
                        else ("Cold_Chain_High" if ev["status"] == "High Temp Warning" else "Cold_Chain_Low")
                    )
                    send_whatsapp_alert(
                        alert_type=a_type,
                        severity="Critical" if ev["status"] != "Low Temp Warning" else "Warning",
                        message_body=(
                            f"[CSV LOGGER] {ev['status'].upper()}: {ev['fridge_code']} recorded "
                            f"{ev['temperature_c']}°C at {ev['recorded_at']}."
                        ),
                        store_id=ev["store_id"],
                        reference_table="refrigerators",
                        reference_id=ev["refrigerator_id"],
                    )
                c1, c2, c3 = st.columns(3)
                c1.metric("Logs Imported", res["imported_count"])
                c2.metric("Unsafe Violations", res["unsafe_count"])
                c3.metric("CSV Errors", res["failed_count"])
                if res["errors"]:
                    st.dataframe(pd.DataFrame(res["errors"]), use_container_width=True, hide_index=True)
                if res["imported_count"] > 0:
                    st.success("Temperature logs imported and refrigerator statuses updated.")

    with tab_unsafe:
        st.subheader("Unsafe Cold-Chain Event History (Outside 2°C–8°C)")
        unsafe_logs = get_temperature_logs(unsafe_only=True, limit=200)
        if not unsafe_logs:
            st.success("No unsafe temperature events recorded.")
        else:
            udf = pd.DataFrame(unsafe_logs)[
                ["recorded_at", "store_code", "store_name", "fridge_code", "temperature_c", "status", "source_type", "notes"]
            ]
            udf.columns = ["Timestamp", "Store Code", "Store Name", "Fridge", "Temp (°C)", "Violation Type", "Source", "Notes"]
            st.dataframe(udf, use_container_width=True, hide_index=True)

    with tab_stock:
        st.subheader("Cold-Chain Protected Inventory (Vaccines & Insulin)")
        inv_df = get_inventory_dataframe()
        cold_df = inv_df[inv_df["requires_cold_chain"] == 1].copy() if not inv_df.empty else pd.DataFrame()
        if cold_df.empty:
            st.info("No cold-chain medicines currently in inventory.")
        else:
            st.metric("Total Protected Cold-Chain Stock Value", format_inr(float(cold_df["stock_value_cost"].sum())))
            disp_c = cold_df[
                ["store_code", "store_name", "medicine_name", "category", "batch_number", "quantity", "expiry_date", "stock_value_cost"]
            ].copy()
            disp_c.columns = ["Store", "Store Name", "Medicine", "Category", "Batch", "Qty", "Expiry", "Cost Value (₹)"]
            st.dataframe(disp_c, use_container_width=True, hide_index=True)
