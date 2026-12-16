"""Weekly executive report generator with CSV and ReportLab PDF export."""

from __future__ import annotations

import csv
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Optional, Union

import pandas as pd
import streamlit as st
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from database.database import BASE_DIR, execute_query, fetch_all
from modules.cold_chain import get_temperature_logs
from modules.expiry_tracking import get_expiry_board_dataframe, get_expiry_summary_metrics
from modules.inventory import get_all_stores, get_inventory_dataframe
from modules.stock_transfer import get_transfer_history, get_transfer_requests
from utils.calculations import calculate_client_impact_metrics, format_inr


def _pdf_currency(amount: float) -> str:
    """Format currency for ReportLab standard Helvetica fonts without missing glyph issues."""
    return format_inr(amount).replace("₹", "INR ")


def compile_weekly_report_data(
    period_days: int = 7,
    reference_date: Optional[date] = None,
    db_path: Optional[Union[str, Path]] = None,
) -> dict[str, Any]:
    """Aggregate inventory, expiry, transfers, cold-chain, and financial metrics for weekly reporting."""
    ref = reference_date or date.today()
    period_start = (ref - timedelta(days=period_days)).isoformat()
    period_end = ref.isoformat()

    stores = get_all_stores(db_path=db_path)
    inv_df = get_inventory_dataframe(db_path=db_path)
    expiry_df = get_expiry_board_dataframe(include_safe=True, reference_date=ref, db_path=db_path)
    exp_summary = get_expiry_summary_metrics(expiry_df)

    # Store-wise summary
    store_summary: list[dict[str, Any]] = []
    for s in stores:
        sdf = inv_df[inv_df["store_id"] == s["id"]] if not inv_df.empty else pd.DataFrame()
        near_cnt = (
            int(sdf[sdf["expiry_priority"].isin(["Critical", "High", "Medium", "Upcoming"])].shape[0])
            if not sdf.empty
            else 0
        )
        exp_cnt = int(sdf[sdf["expiry_priority"] == "Expired"].shape[0]) if not sdf.empty else 0
        store_summary.append(
            {
                "store_code": s["store_code"],
                "store_name": s["store_name"],
                "total_batches": len(sdf),
                "total_units": int(sdf["quantity"].sum()) if not sdf.empty else 0,
                "cost_value": round(float(sdf["stock_value_cost"].sum()), 2) if not sdf.empty else 0.0,
                "near_expiry_batches": near_cnt,
                "expired_batches": exp_cnt,
            }
        )

    near_expiry_items = (
        expiry_df[expiry_df["expiry_priority"].isin(["Critical", "High", "Medium", "Upcoming"])]
        .head(25)
        .to_dict(orient="records")
        if not expiry_df.empty
        else []
    )
    expired_items = (
        expiry_df[expiry_df["expiry_priority"] == "Expired"].to_dict(orient="records")
        if not expiry_df.empty
        else []
    )

    transfer_hist = get_transfer_history(db_path=db_path)
    completed_transfers = [t for t in transfer_hist if t["action"] == "Approved"]
    pending_transfers = get_transfer_requests(status_filter="Pending", db_path=db_path)
    cold_violations = get_temperature_logs(unsafe_only=True, limit=50, db_path=db_path)

    client_impact = calculate_client_impact_metrics(0.50)
    rescued_value = round(sum(float(t["value_saved"]) for t in completed_transfers), 2)

    recommended_actions: list[str] = []
    if exp_summary["expired_count"] > 0:
        recommended_actions.append(
            f"Quarantine & write off {exp_summary['expired_count']} expired batch(es) "
            f"(Cost value: {format_inr(exp_summary['expired_value'])}); block all transfers."
        )
    if exp_summary["buckets"]["Critical"]["batches"] > 0:
        recommended_actions.append(
            f"Execute urgent FEFO clearance or inter-store transfers for "
            f"{exp_summary['buckets']['Critical']['batches']} Critical batch(es) expiring within 7 days."
        )
    if pending_transfers:
        recommended_actions.append(
            f"Review and approve/reject {len(pending_transfers)} pending inter-store transfer request(s)."
        )
    if cold_violations:
        recommended_actions.append(
            f"Inspect refrigerators with {len(cold_violations)} unsafe temperature log(s) outside 2°C–8°C."
        )
    if not recommended_actions:
        recommended_actions.append("Maintain weekly FEFO stock audits and routine 2°C–8°C cold-chain verification.")

    total_units = int(inv_df["quantity"].sum()) if not inv_df.empty else 0
    total_value = round(float(inv_df["stock_value_cost"].sum()), 2) if not inv_df.empty else 0.0

    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "period_start": period_start,
        "period_end": period_end,
        "total_stores": len(stores),
        "total_batches": len(inv_df),
        "total_inventory_units": total_units,
        "total_inventory_value": total_value,
        "near_expiry_count": exp_summary["near_expiry_count"],
        "near_expiry_value": exp_summary["near_expiry_value"],
        "expired_count": exp_summary["expired_count"],
        "expired_value": exp_summary["expired_value"],
        "transfers_completed_count": len(completed_transfers),
        "pending_transfers_count": len(pending_transfers),
        "cold_chain_violations_count": len(cold_violations),
        "value_rescued_via_transfers": rescued_value,
        "estimated_monthly_loss": client_impact["monthly_expiry_loss"],
        "estimated_annual_loss": client_impact["annual_expiry_loss"],
        "estimated_monthly_savings_50pct": client_impact["projected_monthly_savings"],
        "estimated_annual_savings_50pct": client_impact["projected_annual_savings"],
        "store_summary": store_summary,
        "near_expiry_items": near_expiry_items,
        "expired_items": expired_items,
        "completed_transfers": completed_transfers[:20],
        "pending_transfers": pending_transfers[:20],
        "cold_violations": cold_violations[:20],
        "recommended_actions": recommended_actions,
    }


def export_weekly_report_csv(report_data: dict[str, Any], output_path: Union[str, Path]) -> Path:
    """Write structured weekly executive report to a CSV file."""
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    with target.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["Smart Pharmacy Chain - Weekly Executive Report"])
        writer.writerow(["Report Period", f"{report_data['period_start']} to {report_data['period_end']}"])
        writer.writerow(["Generated At", report_data["generated_at"]])
        writer.writerow([])

        writer.writerow(["KEY SUMMARY METRICS"])
        writer.writerow(["Metric", "Value"])
        writer.writerow(["Total Pharmacy Stores", report_data["total_stores"]])
        writer.writerow(["Total Inventory Units", report_data["total_inventory_units"]])
        writer.writerow(["Total Inventory Cost Value (INR)", report_data["total_inventory_value"]])
        writer.writerow(["Near-Expiry Batches (<=90d)", report_data["near_expiry_count"]])
        writer.writerow(["Near-Expiry Exposure (INR)", report_data["near_expiry_value"]])
        writer.writerow(["Expired Batches (Quarantined)", report_data["expired_count"]])
        writer.writerow(["Expired Loss Value (INR)", report_data["expired_value"]])
        writer.writerow(["Completed Inter-Store Transfers", report_data["transfers_completed_count"]])
        writer.writerow(["Pending Transfer Requests", report_data["pending_transfers_count"]])
        writer.writerow(["Stock Value Rescued via Transfers (INR)", report_data["value_rescued_via_transfers"]])
        writer.writerow(["Cold-Chain Violations Logged", report_data["cold_chain_violations_count"]])
        writer.writerow(["Baseline Monthly Expiry Loss (INR)", report_data["estimated_monthly_loss"]])
        writer.writerow(["Target Monthly Savings at 50% Reduction (INR)", report_data["estimated_monthly_savings_50pct"]])
        writer.writerow([])

        writer.writerow(["STORE-WISE INVENTORY BREAKDOWN"])
        writer.writerow(["Store Code", "Store Name", "Batches", "Total Units", "Cost Value (INR)", "Near-Expiry", "Expired"])
        for s in report_data["store_summary"]:
            writer.writerow([
                s["store_code"],
                s["store_name"],
                s["total_batches"],
                s["total_units"],
                s["cost_value"],
                s["near_expiry_batches"],
                s["expired_batches"],
            ])
        writer.writerow([])

        writer.writerow(["NEAR-EXPIRY MEDICINES (TOP 25)"])
        writer.writerow(["Priority", "Days Left", "Store", "Medicine", "Batch", "Qty", "Expiry Date", "Cost Value (INR)"])
        for item in report_data["near_expiry_items"]:
            writer.writerow([
                item["expiry_priority"],
                item["days_to_expiry"],
                item["store_name"],
                item["medicine_name"],
                item["batch_number"],
                item["quantity"],
                item["expiry_date"],
                item["stock_value_cost"],
            ])
        writer.writerow([])

        writer.writerow(["EXPIRED MEDICINES (BLOCKED FROM TRANSFER)"])
        writer.writerow(["Store", "Medicine", "Batch", "Qty", "Expiry Date", "Cost Value (INR)"])
        for item in report_data["expired_items"]:
            writer.writerow([
                item["store_name"],
                item["medicine_name"],
                item["batch_number"],
                item["quantity"],
                item["expiry_date"],
                item["stock_value_cost"],
            ])
        writer.writerow([])

        writer.writerow(["COLD-CHAIN TEMPERATURE VIOLATIONS (OUTSIDE 2C-8C)"])
        writer.writerow(["Timestamp", "Store", "Fridge", "Temp (C)", "Status", "Source"])
        for v in report_data["cold_violations"]:
            writer.writerow([
                v["recorded_at"],
                v["store_name"],
                v["fridge_code"],
                v["temperature_c"],
                v["status"],
                v["source_type"],
            ])
        writer.writerow([])

        writer.writerow(["RECOMMENDED ACTIONS"])
        for idx, act in enumerate(report_data["recommended_actions"], start=1):
            writer.writerow([idx, act])

    return target


def export_weekly_report_pdf(report_data: dict[str, Any], output_path: Union[str, Path]) -> Path:
    """Generate a clean, multi-section executive PDF report using ReportLab."""
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        str(target),
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontSize=15,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=4,
    )
    section_style = ParagraphStyle(
        "SectionHeader",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=colors.HexColor("#1E3A8A"),
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = styles["BodyText"]
    body_style.fontSize = 8.5

    elements: list[Any] = [
        Paragraph("Smart Pharmacy Chain — Weekly Executive Operations Report", title_style),
        Paragraph(
            f"Period: {report_data['period_start']} to {report_data['period_end']} | "
            f"Generated: {report_data['generated_at']} | Stores Covered: {report_data['total_stores']}",
            body_style,
        ),
        Spacer(1, 6),
    ]

    # Executive Summary Table
    elements.append(Paragraph("1. Executive Financial & Operational Summary", section_style))
    summary_rows = [
        ["Metric", "Current Value", "Metric", "Current Value"],
        [
            "Total Inventory Units",
            str(report_data["total_inventory_units"]),
            "Total Inventory Cost",
            _pdf_currency(report_data["total_inventory_value"]),
        ],
        [
            "Near-Expiry Batches",
            str(report_data["near_expiry_count"]),
            "Near-Expiry Exposure",
            _pdf_currency(report_data["near_expiry_value"]),
        ],
        [
            "Expired Batches",
            str(report_data["expired_count"]),
            "Expired Stock Loss",
            _pdf_currency(report_data["expired_value"]),
        ],
        [
            "Transfers Completed",
            str(report_data["transfers_completed_count"]),
            "Value Rescued via Transfers",
            _pdf_currency(report_data["value_rescued_via_transfers"]),
        ],
        [
            "Pending Transfers",
            str(report_data["pending_transfers_count"]),
            "Cold-Chain Violations",
            str(report_data["cold_chain_violations_count"]),
        ],
        [
            "Client Monthly Loss Baseline",
            _pdf_currency(report_data["estimated_monthly_loss"]),
            "50% Target Monthly Savings",
            _pdf_currency(report_data["estimated_monthly_savings_50pct"]),
        ],
    ]
    sum_table = Table(summary_rows, colWidths=[45 * mm, 42 * mm, 48 * mm, 45 * mm])
    sum_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(sum_table)

    # Store-Wise Breakdown
    elements.append(Paragraph("2. Store-Wise Inventory Summary (5 Stores)", section_style))
    store_rows = [["Code", "Store Name", "Batches", "Units", "Cost Value", "Near-Exp", "Expired"]]
    for s in report_data["store_summary"]:
        store_rows.append(
            [
                s["store_code"],
                s["store_name"][:28],
                str(s["total_batches"]),
                str(s["total_units"]),
                _pdf_currency(s["cost_value"]),
                str(s["near_expiry_batches"]),
                str(s["expired_batches"]),
            ]
        )
    st_table = Table(store_rows, colWidths=[18 * mm, 56 * mm, 18 * mm, 18 * mm, 32 * mm, 20 * mm, 18 * mm])
    st_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F766E")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(st_table)

    # Near-Expiry Top Items
    elements.append(Paragraph("3. Priority Near-Expiry & Expired Medicines", section_style))
    exp_rows = [["Priority", "Days", "Store", "Medicine", "Batch", "Qty", "Cost Exposure"]]
    combined = report_data["expired_items"][:6] + report_data["near_expiry_items"][:10]
    for item in combined:
        exp_rows.append(
            [
                item["expiry_priority"],
                str(item["days_to_expiry"]),
                item["store_code"],
                str(item["medicine_name"])[:24],
                str(item["batch_number"]),
                str(item["quantity"]),
                _pdf_currency(float(item["stock_value_cost"])),
            ]
        )
    if len(exp_rows) == 1:
        exp_rows.append(["None", "-", "-", "No near-expiry or expired stock", "-", "0", "INR 0"])
    exp_table = Table(exp_rows, colWidths=[22 * mm, 14 * mm, 18 * mm, 48 * mm, 26 * mm, 14 * mm, 38 * mm])
    exp_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#B45309")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 3.5),
            ]
        )
    )
    elements.append(exp_table)

    # Cold-Chain Violations
    elements.append(Paragraph("4. Cold-Chain Temperature Violations (Outside 2C-8C)", section_style))
    cc_rows = [["Timestamp", "Store", "Fridge", "Temp", "Violation Status", "Source"]]
    for v in report_data["cold_violations"][:8]:
        cc_rows.append(
            [
                str(v["recorded_at"])[:16],
                v["store_code"],
                v["fridge_code"],
                f"{v['temperature_c']} C",
                v["status"],
                v["source_type"],
            ]
        )
    if len(cc_rows) == 1:
        cc_rows.append(["-", "-", "-", "-", "No cold-chain violations recorded", "-"])
    cc_table = Table(cc_rows, colWidths=[34 * mm, 18 * mm, 20 * mm, 18 * mm, 52 * mm, 38 * mm])
    cc_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#991B1B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 3.5),
            ]
        )
    )
    elements.append(cc_table)

    # Recommended Actions
    elements.append(Paragraph("5. Recommended Actions for Pharmacy Chain Owner", section_style))
    for idx, action in enumerate(report_data["recommended_actions"], start=1):
        safe_text = action.replace("₹", "INR ")
        elements.append(Paragraph(f"{idx}. {safe_text}", body_style))

    elements.append(Spacer(1, 6))
    elements.append(
        Paragraph(
            "Note: Synthetic sample data and simulated sensor logs are included for demonstration unless connected to live store exports.",
            body_style,
        )
    )

    doc.build(elements)
    return target


def generate_and_save_weekly_report(
    generated_by: str = "Pharmacy Owner",
    output_dir: Optional[Union[str, Path]] = None,
    db_path: Optional[Union[str, Path]] = None,
) -> dict[str, Any]:
    """Compile weekly report, export CSV & PDF, and log metadata in weekly_reports table."""
    report_data = compile_weekly_report_data(db_path=db_path)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_code = f"WKR-{stamp}"

    target_dir = Path(output_dir) if output_dir else (BASE_DIR / "reports")
    csv_path = export_weekly_report_csv(report_data, target_dir / f"weekly_report_{stamp}.csv")
    pdf_path = export_weekly_report_pdf(report_data, target_dir / f"weekly_report_{stamp}.pdf")

    report_id = execute_query(
        """
        INSERT INTO weekly_reports (
            report_code, report_period_start, report_period_end,
            total_stores, total_inventory_units, total_inventory_value,
            near_expiry_count, expired_count, transfers_completed, pending_transfers,
            cold_chain_violations, estimated_monthly_loss, estimated_savings,
            csv_path, pdf_path, summary_json, generated_by
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            report_code,
            report_data["period_start"],
            report_data["period_end"],
            report_data["total_stores"],
            report_data["total_inventory_units"],
            report_data["total_inventory_value"],
            report_data["near_expiry_count"],
            report_data["expired_count"],
            report_data["transfers_completed_count"],
            report_data["pending_transfers_count"],
            report_data["cold_chain_violations_count"],
            report_data["estimated_monthly_loss"],
            report_data["estimated_monthly_savings_50pct"],
            str(csv_path),
            str(pdf_path),
            json.dumps(
                {
                    "near_expiry_value": report_data["near_expiry_value"],
                    "expired_value": report_data["expired_value"],
                    "rescued_value": report_data["value_rescued_via_transfers"],
                    "recommended_actions": report_data["recommended_actions"],
                }
            ),
            generated_by,
        ),
        db_path=db_path,
    )

    return {
        "id": report_id,
        "report_code": report_code,
        "csv_path": str(csv_path),
        "pdf_path": str(pdf_path),
        "report_data": report_data,
    }


def get_saved_weekly_reports(db_path: Optional[Union[str, Path]] = None) -> list[dict[str, Any]]:
    """Return archive of generated weekly reports."""
    return fetch_all(
        "SELECT * FROM weekly_reports ORDER BY generated_at DESC, id DESC",
        db_path=db_path,
    )


def render_weekly_reports() -> None:
    """Render Weekly Executive Reports page with CSV and PDF download."""
    st.header("Weekly Executive Reports (CSV & PDF)")
    st.caption(
        "Automated weekly summary covering all 5 stores, near-expiry/expired exposure, transfers, cold-chain breaches, and recommended actions."
    )

    report_data = compile_weekly_report_data()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Stores", report_data["total_stores"])
    c2.metric("Inventory Value", format_inr(report_data["total_inventory_value"]))
    c3.metric("Near-Expiry Exposure", format_inr(report_data["near_expiry_value"]), delta=f"{report_data['near_expiry_count']} batches", delta_color="off")
    c4.metric("Cold-Chain Violations", report_data["cold_chain_violations_count"])

    c5, c6, c7, c8 = st.columns(4)
    c5.metric("Expired Stock Loss", format_inr(report_data["expired_value"]), delta=f"{report_data['expired_count']} batches", delta_color="inverse")
    c6.metric("Completed Transfers", report_data["transfers_completed_count"], delta=f"Rescued {format_inr(report_data['value_rescued_via_transfers'])}")
    c7.metric("Pending Transfers", report_data["pending_transfers_count"])
    c8.metric("50% Monthly Savings Target", format_inr(report_data["estimated_monthly_savings_50pct"]))

    gen_col1, gen_col2 = st.columns([2, 1])
    owner_name = gen_col1.text_input("Prepared By", value="Vikramaditya Rao (Owner)")
    if gen_col2.button("Generate & Save Weekly Report (CSV + PDF)", type="primary", use_container_width=True):
        saved = generate_and_save_weekly_report(generated_by=owner_name)
        st.session_state["latest_generated_report"] = saved
        st.success(f"Generated Report **{saved['report_code']}** and saved CSV & PDF to `reports/`.")

    # Instant Download Buttons for latest generated or live-exported report
    latest = st.session_state.get("latest_generated_report")
    if latest and Path(latest["csv_path"]).exists() and Path(latest["pdf_path"]).exists():
        d1, d2 = st.columns(2)
        d1.download_button(
            "Download Latest Report (CSV)",
            data=Path(latest["csv_path"]).read_bytes(),
            file_name=Path(latest["csv_path"]).name,
            mime="text/csv",
            use_container_width=True,
        )
        d2.download_button(
            "Download Latest Report (PDF)",
            data=Path(latest["pdf_path"]).read_bytes(),
            file_name=Path(latest["pdf_path"]).name,
            mime="application/pdf",
            use_container_width=True,
        )

    st.subheader("Store-Wise Inventory Summary")
    st.dataframe(pd.DataFrame(report_data["store_summary"]), use_container_width=True, hide_index=True)

    col_a, col_b = st.columns(2)
    with col_a:
        st.subheader("Recommended Actions")
        for idx, act in enumerate(report_data["recommended_actions"], start=1):
            st.write(f"{idx}. {act}")
    with col_b:
        st.subheader("Previously Saved Reports")
        saved_list = get_saved_weekly_reports()
        if not saved_list:
            st.info("Click 'Generate & Save Weekly Report' above to archive your first CSV & PDF report.")
        else:
            sdf = pd.DataFrame(saved_list)[
                ["report_code", "report_period_start", "report_period_end", "near_expiry_count", "expired_count", "cold_chain_violations", "generated_at"]
            ]
            sdf.columns = ["Code", "Start", "End", "Near-Exp", "Expired", "Cold Violations", "Generated At"]
            st.dataframe(sdf, use_container_width=True, hide_index=True)
