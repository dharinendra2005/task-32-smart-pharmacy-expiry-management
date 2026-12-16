"""Centralized Near-Expiry Tracking Board across all 5 stores."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Optional, Union

import pandas as pd
import plotly.express as px
import streamlit as st

from modules.inventory import get_all_stores, get_inventory_dataframe
from utils.calculations import enrich_inventory_dataframe, format_inr

PRIORITY_ORDER = ["Expired", "Critical", "High", "Medium", "Upcoming", "Safe"]

PRIORITY_COLORS = {
    "Expired": "#7F1D1D",
    "Critical": "#DC2626",
    "High": "#EA580C",
    "Medium": "#D97706",
    "Upcoming": "#2563EB",
    "Safe": "#16A34A",
}

RECOMMENDED_ACTIONS = {
    "Expired": "QUARANTINE & WRITE OFF — Never transfer or dispense expired stock",
    "Critical": "IMMEDIATE ACTION (<=7d) — Urgent FEFO transfer or physician/clearance push",
    "High": "HIGH PRIORITY (<=30d) — Schedule inter-store transfer to high-demand store",
    "Medium": "MEDIUM PRIORITY (<=60d) — Monitor velocity & rebalance excess batches",
    "Upcoming": "UPCOMING (<=90d) — Flag in weekly purchase review; halt duplicate orders",
    "Safe": "SAFE (>90d) — Normal shelf rotation",
}


def get_expiry_board_dataframe(
    store_id: Optional[int] = None,
    medicine_query: str = "",
    priority_filter: str = "All",
    include_safe: bool = False,
    reference_date: Optional[date] = None,
    db_path: Optional[Union[str, Path]] = None,
) -> pd.DataFrame:
    """Return prioritized expiry tracking DataFrame across stores."""
    df = get_inventory_dataframe(store_id=store_id, search_query=medicine_query, db_path=db_path)
    if df.empty:
        return df

    if reference_date is not None:
        df = enrich_inventory_dataframe(df, reference_date=reference_date)

    # Active stock only (qty > 0)
    df = df[df["quantity"] > 0].copy()
    if not include_safe:
        df = df[df["expiry_priority"] != "Safe"].copy()
    if priority_filter != "All":
        df = df[df["expiry_priority"] == priority_filter].copy()

    if df.empty:
        return df

    df["recommended_action"] = df["expiry_priority"].map(RECOMMENDED_ACTIONS)
    df["transfer_eligible"] = df["days_to_expiry"] >= 0
    df = df.sort_values(by=["days_to_expiry", "stock_value_cost"], ascending=[True, False])
    return df


def get_expiry_summary_metrics(df: pd.DataFrame) -> dict[str, Any]:
    """Compute counts and financial loss exposure for each expiry bucket."""
    summary: dict[str, Any] = {
        "buckets": {},
        "near_expiry_count": 0,
        "near_expiry_value": 0.0,
        "expired_count": 0,
        "expired_value": 0.0,
    }
    for bucket in PRIORITY_ORDER:
        sub = df[df["expiry_priority"] == bucket] if not df.empty else pd.DataFrame()
        count = len(sub)
        units = int(sub["quantity"].sum()) if not sub.empty else 0
        val = round(float(sub["stock_value_cost"].sum()), 2) if not sub.empty else 0.0
        summary["buckets"][bucket] = {"batches": count, "units": units, "value": val}

    summary["expired_count"] = summary["buckets"]["Expired"]["batches"]
    summary["expired_value"] = summary["buckets"]["Expired"]["value"]
    summary["near_expiry_count"] = sum(
        summary["buckets"][b]["batches"] for b in ["Critical", "High", "Medium", "Upcoming"]
    )
    summary["near_expiry_value"] = round(
        sum(summary["buckets"][b]["value"] for b in ["Critical", "High", "Medium", "Upcoming"]),
        2,
    )
    return summary


def _style_priority_cell(val: str) -> str:
    """Return CSS style string for color-coded expiry priority cells."""
    bg = PRIORITY_COLORS.get(val, "#475569")
    return f"background-color: {bg}; color: white; font-weight: 600; border-radius: 4px;"


def render_expiry_tracking() -> None:
    """Render the Centralized Near-Expiry Tracking Board."""
    st.header("Centralized Near-Expiry Tracking Board")
    st.caption(
        "Real-time visibility across all 5 stores: Critical (<=7d), High (<=30d), Medium (<=60d), Upcoming (<=90d), and Expired quarantine."
    )

    st.warning(
        "**Safety & Compliance Rule:** Already-expired batches are isolated under **Expired** status. "
        "The system **never** recommends or permits transferring expired medicines between stores."
    )

    all_active = get_expiry_board_dataframe(include_safe=True)
    summary = get_expiry_summary_metrics(all_active)

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric(
        "Expired (Quarantine)",
        f"{summary['buckets']['Expired']['batches']} batches",
        delta=format_inr(summary["buckets"]["Expired"]["value"]),
        delta_color="inverse",
    )
    c2.metric(
        "Critical (<=7 Days)",
        f"{summary['buckets']['Critical']['batches']} batches",
        delta=format_inr(summary["buckets"]["Critical"]["value"]),
        delta_color="inverse",
    )
    c3.metric(
        "High Priority (<=30d)",
        f"{summary['buckets']['High']['batches']} batches",
        delta=format_inr(summary["buckets"]["High"]["value"]),
        delta_color="off",
    )
    c4.metric(
        "Medium (<=60 Days)",
        f"{summary['buckets']['Medium']['batches']} batches",
        delta=format_inr(summary["buckets"]["Medium"]["value"]),
        delta_color="off",
    )
    c5.metric(
        "Upcoming (<=90 Days)",
        f"{summary['buckets']['Upcoming']['batches']} batches",
        delta=format_inr(summary["buckets"]["Upcoming"]["value"]),
        delta_color="off",
    )

    # Filters
    stores = get_all_stores()
    f1, f2, f3, f4 = st.columns([1.5, 1.5, 1.5, 1])
    store_opts = {"All 5 Stores": None}
    for s in stores:
        store_opts[f"{s['store_code']} - {s['store_name']}"] = s["id"]
    selected_store = f1.selectbox("Filter by Store", list(store_opts.keys()))
    med_search = f2.text_input("Filter by Medicine / Batch", placeholder="e.g. Insulin, Augmentin")
    priority_opt = f3.selectbox(
        "Expiry Window",
        ["All", "Expired", "Critical", "High", "Medium", "Upcoming", "Safe"],
    )
    include_safe = f4.checkbox("Include Safe (>90d)", value=(priority_opt == "Safe"))

    board_df = get_expiry_board_dataframe(
        store_id=store_opts[selected_store],
        medicine_query=med_search,
        priority_filter=priority_opt,
        include_safe=include_safe,
    )

    if board_df.empty:
        st.success("No medicines match the selected expiry filters.")
        return

    # Visual chart
    chart_df = (
        board_df.groupby(["store_name", "expiry_priority"], as_index=False)["stock_value_cost"]
        .sum()
        .rename(columns={"stock_value_cost": "Exposure_INR"})
    )
    fig = px.bar(
        chart_df,
        x="store_name",
        y="Exposure_INR",
        color="expiry_priority",
        color_discrete_map=PRIORITY_COLORS,
        category_orders={"expiry_priority": PRIORITY_ORDER},
        title="Financial Exposure (₹ Cost Value) by Store & Expiry Priority",
        labels={"store_name": "Pharmacy Store", "Exposure_INR": "At-Risk Cost Value (₹)", "expiry_priority": "Priority"},
    )
    fig.update_layout(height=360, margin=dict(l=20, r=20, t=45, b=20))
    st.plotly_chart(fig, use_container_width=True)

    # Prioritized Board Table
    st.subheader("Prioritized Batch-Wise Action Board")
    disp = board_df[
        [
            "expiry_priority",
            "days_to_expiry",
            "store_code",
            "store_name",
            "medicine_name",
            "batch_number",
            "quantity",
            "expiry_date",
            "stock_value_cost",
            "transfer_eligible",
            "recommended_action",
        ]
    ].copy()
    disp.columns = [
        "Priority",
        "Days Left",
        "Store Code",
        "Store Name",
        "Medicine",
        "Batch",
        "Qty",
        "Expiry Date",
        "Loss Exposure (₹)",
        "Transfer Allowed",
        "Recommended Action",
    ]
    styled = disp.style.map(_style_priority_cell, subset=["Priority"]).format({"Loss Exposure (₹)": "₹{:,.2f}"})
    st.dataframe(styled, use_container_width=True, hide_index=True)

    # Explicit Expired Section
    expired_only = board_df[board_df["expiry_priority"] == "Expired"]
    if not expired_only.empty:
        st.error(
            f"**Expired Stock Alert:** {len(expired_only)} batch(es) totaling "
            f"{format_inr(float(expired_only['stock_value_cost'].sum()))} have already expired and are blocked from transfer."
        )
