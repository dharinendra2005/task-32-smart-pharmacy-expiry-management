"""Transparent financial, expiry, and FEFO transfer calculations."""

from __future__ import annotations

from datetime import date
from typing import Any, Optional

import pandas as pd

from utils.validation import parse_date

# Client-reported baseline business figures (from client problem brief)
CLIENT_MONTHLY_EXPIRY_LOSS_INR = 120_000.0
CLIENT_ANNUAL_EXPIRY_LOSS_INR = CLIENT_MONTHLY_EXPIRY_LOSS_INR * 12  # 1,440,000.0
CLIENT_FRIDGE_FAILURE_LOSS_INR = 80_000.0
TARGET_EXPIRY_REDUCTION_RATE = 0.50


def format_inr(amount: float, decimals: int = 0) -> str:
    """Format a numeric amount in Indian Rupee grouping (e.g., ₹1,20,000)."""
    sign = "-" if amount < 0 else ""
    value = abs(float(amount))
    if decimals > 0:
        formatted = f"{value:.{decimals}f}"
        int_part, dec_part = formatted.split(".")
        dec_suffix = f".{dec_part}"
    else:
        int_part = str(round(value))
        dec_suffix = ""

    if len(int_part) <= 3:
        grouped = int_part
    else:
        last_three = int_part[-3:]
        remaining = int_part[:-3]
        groups = []
        while len(remaining) > 2:
            groups.append(remaining[-2:])
            remaining = remaining[:-2]
        if remaining:
            groups.append(remaining)
        grouped = ",".join(reversed(groups)) + "," + last_three

    return f"{sign}₹{grouped}{dec_suffix}"


def calculate_client_impact_metrics(
    reduction_rate: float = TARGET_EXPIRY_REDUCTION_RATE,
) -> dict[str, float]:
    """Calculate transparent client baseline loss and projected savings figures."""
    rate = max(0.0, min(1.0, float(reduction_rate)))
    monthly_loss = CLIENT_MONTHLY_EXPIRY_LOSS_INR
    annual_loss = monthly_loss * 12.0
    fridge_loss = CLIENT_FRIDGE_FAILURE_LOSS_INR
    monthly_savings = round(monthly_loss * rate, 2)
    annual_savings = round(annual_loss * rate, 2)
    remaining_monthly_loss = round(monthly_loss - monthly_savings, 2)
    remaining_annual_loss = round(annual_loss - annual_savings, 2)
    combined_baseline_year = annual_loss + fridge_loss
    combined_savings_with_cold_chain_protection = annual_savings + fridge_loss

    return {
        "monthly_expiry_loss": monthly_loss,
        "annual_expiry_loss": annual_loss,
        "fridge_failure_loss": fridge_loss,
        "reduction_rate_pct": round(rate * 100.0, 1),
        "projected_monthly_savings": monthly_savings,
        "projected_annual_savings": annual_savings,
        "remaining_monthly_loss": remaining_monthly_loss,
        "remaining_annual_loss": remaining_annual_loss,
        "combined_baseline_annual_impact": combined_baseline_year,
        "potential_total_annual_protection": combined_savings_with_cold_chain_protection,
    }


def days_until_expiry(expiry_date_value: Any, reference_date: Optional[date] = None) -> int:
    """Return signed number of days until expiry (negative means already expired)."""
    ref = reference_date or date.today()
    exp = parse_date(expiry_date_value)
    return (exp - ref).days


def classify_expiry_priority(days_left: int) -> str:
    """Classify days remaining into expiry urgency buckets."""
    if days_left < 0:
        return "Expired"
    if days_left <= 7:
        return "Critical"
    if days_left <= 30:
        return "High"
    if days_left <= 60:
        return "Medium"
    if days_left <= 90:
        return "Upcoming"
    return "Safe"


def enrich_inventory_dataframe(
    df: pd.DataFrame,
    reference_date: Optional[date] = None,
) -> pd.DataFrame:
    """Add days_to_expiry, priority bucket, and financial exposure columns."""
    if df.empty:
        enriched = df.copy()
        for col in [
            "days_to_expiry",
            "expiry_priority",
            "stock_value_cost",
            "stock_value_retail",
            "at_risk_value",
        ]:
            enriched[col] = pd.Series(dtype="object")
        return enriched

    ref = reference_date or date.today()
    enriched = df.copy()
    enriched["days_to_expiry"] = enriched["expiry_date"].apply(
        lambda x: days_until_expiry(x, reference_date=ref)
    )
    enriched["expiry_priority"] = enriched["days_to_expiry"].apply(classify_expiry_priority)
    enriched["stock_value_cost"] = (
        enriched["quantity"].astype(float) * enriched["purchase_price"].astype(float)
    ).round(2)
    enriched["stock_value_retail"] = (
        enriched["quantity"].astype(float) * enriched["selling_price"].astype(float)
    ).round(2)
    enriched["at_risk_value"] = enriched.apply(
        lambda row: row["stock_value_cost"]
        if row["expiry_priority"] in {"Expired", "Critical", "High", "Medium", "Upcoming"}
        else 0.0,
        axis=1,
    )
    return enriched


def compute_fefo_transfer_recommendations(
    inventory_df: pd.DataFrame,
    stores_df: Optional[pd.DataFrame] = None,
    max_days_threshold: int = 60,
    reference_date: Optional[date] = None,
) -> pd.DataFrame:
    """Recommend inter-store FEFO transfers from near-expiry excess to low-stock stores.

    - Strictly excludes already expired batches (days_to_expiry < 0).
    - Orders candidate source batches by earliest expiry date first (FEFO).
    - Matches each excess batch with stores needing that medicine.
    """
    columns = [
        "source_inventory_id",
        "medicine_id",
        "medicine_name",
        "batch_number",
        "expiry_date",
        "days_to_expiry",
        "expiry_priority",
        "source_store_id",
        "source_store_name",
        "source_available_qty",
        "source_excess_qty",
        "destination_store_id",
        "destination_store_name",
        "destination_current_qty",
        "destination_needed_qty",
        "recommended_qty",
        "unit_purchase_price",
        "estimated_loss_prevented",
    ]
    if inventory_df.empty:
        return pd.DataFrame(columns=columns)

    enriched = enrich_inventory_dataframe(inventory_df, reference_date=reference_date)
    # Only active, non-expired batches within threshold and with excess above reorder buffer
    valid_sources = enriched[
        (enriched["days_to_expiry"] >= 0)
        & (enriched["days_to_expiry"] <= max_days_threshold)
        & (enriched["quantity"] > enriched["reorder_level"])
    ].copy()

    if valid_sources.empty:
        return pd.DataFrame(columns=columns)

    # FEFO: Earliest expiry first, then largest excess
    valid_sources["excess_qty"] = valid_sources["quantity"] - valid_sources["reorder_level"]
    valid_sources = valid_sources.sort_values(
        by=["days_to_expiry", "excess_qty"], ascending=[True, False]
    )

    # Aggregate total quantity per (store_id, medicine_id) to find true store shortages
    store_med_totals = (
        enriched[enriched["days_to_expiry"] >= 0]
        .groupby(["store_id", "medicine_id"], as_index=False)
        .agg(
            total_qty=("quantity", "sum"),
            reorder_level=("reorder_level", "max"),
            store_name=("store_name", "first"),
        )
    )

    if stores_df is not None and not stores_df.empty:
        all_stores = stores_df[["id", "store_name"]].rename(columns={"id": "store_id"})
    else:
        all_stores = enriched[["store_id", "store_name"]].drop_duplicates()

    recommendations: list[dict[str, Any]] = []

    for _, src in valid_sources.iterrows():
        med_id = int(src["medicine_id"])
        src_store_id = int(src["store_id"])
        remaining_excess = int(src["excess_qty"])
        if remaining_excess <= 0:
            continue

        med_default_reorder = int(src["reorder_level"])

        # Evaluate every other store for shortage in this medicine
        dest_candidates = []
        for _, st in all_stores.iterrows():
            dest_store_id = int(st["store_id"])
            if dest_store_id == src_store_id:
                continue

            match = store_med_totals[
                (store_med_totals["store_id"] == dest_store_id)
                & (store_med_totals["medicine_id"] == med_id)
            ]
            if match.empty:
                current_qty = 0
                target_level = med_default_reorder
            else:
                current_qty = int(match.iloc[0]["total_qty"])
                target_level = int(match.iloc[0]["reorder_level"])

            needed = max(target_level - current_qty, 0)
            if needed > 0:
                dest_candidates.append(
                    {
                        "destination_store_id": dest_store_id,
                        "destination_store_name": st["store_name"],
                        "destination_current_qty": current_qty,
                        "destination_needed_qty": needed,
                    }
                )

        # Prioritize destination stores with the highest shortage
        dest_candidates.sort(key=lambda d: d["destination_needed_qty"], reverse=True)

        for dest in dest_candidates:
            if remaining_excess <= 0:
                break
            rec_qty = min(remaining_excess, dest["destination_needed_qty"])
            if rec_qty <= 0:
                continue

            unit_cost = float(src["purchase_price"])
            recommendations.append(
                {
                    "source_inventory_id": int(src["id"]),
                    "medicine_id": med_id,
                    "medicine_name": src["medicine_name"],
                    "batch_number": src["batch_number"],
                    "expiry_date": src["expiry_date"],
                    "days_to_expiry": int(src["days_to_expiry"]),
                    "expiry_priority": src["expiry_priority"],
                    "source_store_id": src_store_id,
                    "source_store_name": src["store_name"],
                    "source_available_qty": int(src["quantity"]),
                    "source_excess_qty": int(src["excess_qty"]),
                    "destination_store_id": dest["destination_store_id"],
                    "destination_store_name": dest["destination_store_name"],
                    "destination_current_qty": dest["destination_current_qty"],
                    "destination_needed_qty": dest["destination_needed_qty"],
                    "recommended_qty": rec_qty,
                    "unit_purchase_price": unit_cost,
                    "estimated_loss_prevented": round(rec_qty * unit_cost, 2),
                }
            )
            remaining_excess -= rec_qty

    if not recommendations:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame(recommendations, columns=columns)
