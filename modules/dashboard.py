"""Executive Dashboard combining KPIs, transparent client financial impact, and interactive charts."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from modules.cold_chain import get_refrigerators, get_temperature_logs
from modules.expiry_tracking import PRIORITY_COLORS, PRIORITY_ORDER, get_expiry_summary_metrics
from modules.inventory import get_all_stores, get_inventory_dataframe
from modules.stock_transfer import get_transfer_history, get_transfer_recommendations, get_transfer_requests
from utils.calculations import calculate_client_impact_metrics, format_inr
from utils.validation import SAFE_TEMP_MAX_C, SAFE_TEMP_MIN_C


def render_dashboard() -> None:
    """Render Module 1: Executive Chain Dashboard."""
    st.header("Executive Pharmacy Chain Dashboard")
    st.caption(
        "Centralized command center across 5 stores — expiry loss prevention, FEFO stock transfers, and 2°C–8°C cold-chain protection."
    )

    st.info(
        "**Demonstration Notice:** Current inventory, transfer records, and refrigerator logs use clearly labelled "
        "**synthetic sample data** and a **temperature simulator** for evaluation. Billing CSV imports and real WhatsApp credentials "
        "can be connected without code changes."
    )

    stores = get_all_stores()
    inv_df = get_inventory_dataframe()
    exp_summary = get_expiry_summary_metrics(inv_df)
    rec_df = get_transfer_recommendations(max_days=60)
    pending_reqs = get_transfer_requests(status_filter="Pending")
    transfer_hist = get_transfer_history()
    fridges = get_refrigerators()
    impact = calculate_client_impact_metrics(0.50)

    total_units = int(inv_df["quantity"].sum()) if not inv_df.empty else 0
    total_skus = int(inv_df["medicine_id"].nunique()) if not inv_df.empty else 0
    total_val = float(inv_df["stock_value_cost"].sum()) if not inv_df.empty else 0.0
    unsafe_fridges = [f for f in fridges if f["status"] != "Normal"]
    cold_status_label = (
        f"{len(fridges) - len(unsafe_fridges)}/{len(fridges)} Safe"
        if unsafe_fridges
        else f"All {len(fridges)} Safe"
    )
    rescued_val = sum(float(t["value_saved"]) for t in transfer_hist if t["action"] == "Approved")

    # Top KPI Row 1
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Pharmacy Stores", len(stores))
    k2.metric("Total Medicines Available", f"{total_units:,} units", delta=f"{total_skus} SKUs / {len(inv_df)} batches", delta_color="off")
    k3.metric("Total Inventory Value", format_inr(total_val))
    k4.metric("Near-Expiry Batches (<=90d)", exp_summary["near_expiry_count"], delta=format_inr(exp_summary["near_expiry_value"]), delta_color="off")
    k5.metric("Expired Batches", exp_summary["expired_count"], delta=format_inr(exp_summary["expired_value"]), delta_color="inverse")

    # Top KPI Row 2
    k6, k7, k8, k9 = st.columns(4)
    k6.metric(
        "Urgent Transfer Opportunities",
        len(rec_df),
        delta=f"{len(pending_reqs)} pending approval(s)",
        delta_color="off",
    )
    k7.metric(
        "Cold-Chain Status (2°C–8°C)",
        cold_status_label,
        delta=f"{len(unsafe_fridges)} alert(s)" if unsafe_fridges else "All Normal",
        delta_color="inverse" if unsafe_fridges else "normal",
    )
    k8.metric(
        "Client Monthly Expiry Loss",
        format_inr(impact["monthly_expiry_loss"]),
        delta=f"Annual: {format_inr(impact['annual_expiry_loss'])}",
        delta_color="inverse",
    )
    k9.metric(
        "Target Monthly Savings (50%)",
        format_inr(impact["projected_monthly_savings"]),
        delta=f"Rescued in DB: {format_inr(rescued_val)}",
        delta_color="normal",
    )

    # Transparent Business Impact Calculation Panel
    with st.expander("Transparent Business Impact & Financial Calculations", expanded=True):
        b1, b2, b3, b4 = st.columns(4)
        b1.metric("Monthly Expiry Loss", format_inr(impact["monthly_expiry_loss"]), help="Client baseline reported wastage")
        b2.metric("Annual Expiry Loss (12x)", format_inr(impact["annual_expiry_loss"]), help="₹1,20,000 × 12 months")
        b3.metric("Summer Fridge Failure Loss", format_inr(impact["fridge_failure_loss"]), help="Single cold-chain outage loss")
        b4.metric("50% Reduction Annual Savings", format_inr(impact["projected_annual_savings"]), help="50% of ₹14,40,000/yr")

        st.markdown(
            f"""
| Financial Metric | Formula | Calculated Amount |
| :--- | :--- | ---: |
| **Monthly Expiry Loss (Baseline)** | Reported average monthly wastage across 5 stores | **{format_inr(impact['monthly_expiry_loss'])}** |
| **Annual Expiry Loss (Baseline)** | `₹1,20,000 × 12 months` | **{format_inr(impact['annual_expiry_loss'])}** |
| **Refrigerator Failure Incident** | Single summer vaccine/insulin spoilage event | **{format_inr(impact['fridge_failure_loss'])}** |
| **Combined Baseline Annual Exposure** | `₹14,40,000 + ₹80,000` | **{format_inr(impact['combined_baseline_annual_impact'])}** |
| **Target Monthly Savings (50% Reduction)** | `₹1,20,000 × 50%` | **{format_inr(impact['projected_monthly_savings'])}** |
| **Target Annual Savings (50% Reduction)** | `₹14,40,000 × 50%` | **{format_inr(impact['projected_annual_savings'])}** |
            """
        )

    # Interactive Charts Row 1
    c_left, c_right = st.columns(2)
    with c_left:
        if not inv_df.empty:
            store_grp = (
                inv_df.groupby("store_name", as_index=False)
                .agg(
                    Total_Stock_Value=("stock_value_cost", "sum"),
                    At_Risk_Value=("at_risk_value", "sum"),
                )
            )
            melted = store_grp.melt(
                id_vars="store_name",
                value_vars=["Total_Stock_Value", "At_Risk_Value"],
                var_name="Metric",
                value_name="Amount_INR",
            )
            melted["Metric"] = melted["Metric"].replace(
                {"Total_Stock_Value": "Total Inventory Value", "At_Risk_Value": "Near-Expiry & Expired Exposure"}
            )
            fig_store = px.bar(
                melted,
                x="store_name",
                y="Amount_INR",
                color="Metric",
                barmode="group",
                color_discrete_map={
                    "Total Inventory Value": "#0F766E",
                    "Near-Expiry & Expired Exposure": "#EA580C",
                },
                title="Store-Wise Inventory Value vs Expiry Exposure (₹)",
                labels={"store_name": "Store", "Amount_INR": "Value (₹)"},
            )
            fig_store.update_layout(height=360, margin=dict(l=20, r=20, t=45, b=20))
            st.plotly_chart(fig_store, use_container_width=True)

    with c_right:
        if not inv_df.empty:
            prio_grp = (
                inv_df.groupby("expiry_priority", as_index=False)
                .agg(Batches=("id", "count"), Value_INR=("stock_value_cost", "sum"))
            )
            fig_prio = px.bar(
                prio_grp,
                x="expiry_priority",
                y="Value_INR",
                text="Batches",
                color="expiry_priority",
                color_discrete_map=PRIORITY_COLORS,
                category_orders={"expiry_priority": PRIORITY_ORDER},
                title="Inventory Value by Expiry Risk Category",
                labels={"expiry_priority": "Expiry Bucket", "Value_INR": "Cost Value (₹)"},
            )
            fig_prio.update_traces(texttemplate="%{text} batches", textposition="outside")
            fig_prio.update_layout(height=360, showlegend=False, margin=dict(l=20, r=20, t=45, b=20))
            st.plotly_chart(fig_prio, use_container_width=True)

    # Interactive Charts Row 2: Cold-chain + Priority Actions
    c_cc, c_act = st.columns([1.3, 1])
    with c_cc:
        logs = get_temperature_logs(limit=120)
        if logs:
            ldf = pd.DataFrame(logs)
            ldf["recorded_at_dt"] = pd.to_datetime(ldf["recorded_at"])
            ldf = ldf.sort_values("recorded_at_dt")
            fig_cc = px.line(
                ldf,
                x="recorded_at_dt",
                y="temperature_c",
                color="fridge_code",
                markers=True,
                title="Cold-Chain Temperature Readings (Safe Zone: 2°C–8°C)",
                labels={"recorded_at_dt": "Time", "temperature_c": "Temp (°C)", "fridge_code": "Unit"},
            )
            fig_cc.add_hrect(y0=SAFE_TEMP_MIN_C, y1=SAFE_TEMP_MAX_C, fillcolor="rgba(22,163,74,0.12)", line_width=0)
            fig_cc.add_hline(y=SAFE_TEMP_MAX_C, line_dash="dash", line_color="#DC2626")
            fig_cc.add_hline(y=SAFE_TEMP_MIN_C, line_dash="dash", line_color="#2563EB")
            fig_cc.update_layout(height=330, margin=dict(l=20, r=20, t=45, b=20))
            st.plotly_chart(fig_cc, use_container_width=True)

    with c_act:
        st.subheader("Immediate Operational Priorities")
        if unsafe_fridges:
            for fr in unsafe_fridges:
                st.error(
                    f"**Cold-Chain {fr['status']}:** {fr['fridge_code']} at {fr['store_name']} "
                    f"({fr['latest_temp_c']}°C)"
                )
        if not inv_df.empty:
            crit = inv_df[(inv_df["expiry_priority"] == "Critical") & (inv_df["quantity"] > 0)].head(3)
            for _, row in crit.iterrows():
                st.warning(
                    f"**Expiring in {row['days_to_expiry']}d:** {row['medicine_name']} "
                    f"({row['quantity']} units) at {row['store_name']}"
                )
        if not rec_df.empty:
            top_rec = rec_df.iloc[0]
            st.info(
                f"**Top FEFO Transfer:** Move {top_rec['recommended_qty']} units of {top_rec['medicine_name']} "
                f"from {top_rec['source_store_name']} to {top_rec['destination_store_name']} "
                f"(Saves {format_inr(top_rec['estimated_loss_prevented'])})"
            )
