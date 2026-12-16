"""Automated tests for expiry classification, tracking board, and transparent loss math."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from database.database import init_db
from modules.expiry_tracking import get_expiry_board_dataframe, get_expiry_summary_metrics
from utils.calculations import (
    calculate_client_impact_metrics,
    classify_expiry_priority,
    days_until_expiry,
    format_inr,
)


def test_expiry_bucket_classifications() -> None:
    ref = date(2026, 12, 16)
    assert days_until_expiry("2026-12-15", reference_date=ref) == -1
    assert classify_expiry_priority(-1) == "Expired"
    assert classify_expiry_priority(0) == "Critical"
    assert classify_expiry_priority(7) == "Critical"
    assert classify_expiry_priority(8) == "High"
    assert classify_expiry_priority(30) == "High"
    assert classify_expiry_priority(31) == "Medium"
    assert classify_expiry_priority(60) == "Medium"
    assert classify_expiry_priority(61) == "Upcoming"
    assert classify_expiry_priority(90) == "Upcoming"
    assert classify_expiry_priority(91) == "Safe"


def test_client_financial_calculations_and_inr_format() -> None:
    impact = calculate_client_impact_metrics(0.50)
    assert impact["monthly_expiry_loss"] == 120_000.0
    assert impact["annual_expiry_loss"] == 1_440_000.0
    assert impact["fridge_failure_loss"] == 80_000.0
    assert impact["projected_monthly_savings"] == 60_000.0
    assert impact["projected_annual_savings"] == 720_000.0

    assert format_inr(120_000) == "₹1,20,000"
    assert format_inr(1_440_000) == "₹14,40,000"
    assert format_inr(80_000) == "₹80,000"


def test_expiry_board_identifies_critical_and_blocks_expired(tmp_path: Path) -> None:
    db_file = tmp_path / "test_exp.db"
    init_db(db_path=db_file, with_sample_data=True)

    board = get_expiry_board_dataframe(include_safe=True, db_path=db_file)
    summary = get_expiry_summary_metrics(board)

    assert summary["expired_count"] >= 3
    assert summary["buckets"]["Critical"]["batches"] >= 3
    assert summary["near_expiry_count"] >= 10

    expired_rows = board[board["expiry_priority"] == "Expired"]
    assert not expired_rows.empty
    assert (expired_rows["transfer_eligible"] == False).all()  # noqa: E712

    critical_rows = board[board["expiry_priority"] == "Critical"]
    assert not critical_rows.empty
    assert (critical_rows["days_to_expiry"] <= 7).all()
    assert (critical_rows["days_to_expiry"] >= 0).all()
