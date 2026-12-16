"""Automated tests for FEFO stock transfer recommendations, approvals, and guardrails."""

from __future__ import annotations

from pathlib import Path

import pytest

from database.database import init_db
from modules.inventory import get_all_stores, get_inventory_dataframe
from modules.stock_transfer import (
    create_transfer_request,
    get_transfer_history,
    get_transfer_recommendations,
    review_transfer_request,
)


def test_fefo_recommendations_exclude_expired_and_sort_earliest_first(tmp_path: Path) -> None:
    db_file = tmp_path / "test_fefo.db"
    init_db(db_path=db_file, with_sample_data=True)

    rec_df = get_transfer_recommendations(max_days=60, db_path=db_file)
    assert not rec_df.empty
    assert (rec_df["days_to_expiry"] >= 0).all()
    # Confirm non-decreasing FEFO order across source batches
    days_list = rec_df["days_to_expiry"].tolist()
    assert days_list == sorted(days_list)


def test_prevent_expired_over_quantity_same_store_and_duplicate_transfers(tmp_path: Path) -> None:
    db_file = tmp_path / "test_trf_guard.db"
    init_db(db_path=db_file, with_sample_data=True)

    inv_df = get_inventory_dataframe(db_path=db_file)
    stores = get_all_stores(db_path=db_file)

    # 1. Expired batch must be blocked
    expired_row = inv_df[inv_df["expiry_priority"] == "Expired"].iloc[0]
    other_store_id = next(s["id"] for s in stores if int(s["id"]) != int(expired_row["store_id"]))
    with pytest.raises(ValueError, match="Expired medicines must never be transferred"):
        create_transfer_request(
            source_inventory_id=int(expired_row["id"]),
            destination_store_id=other_store_id,
            requested_quantity=5,
            send_alert=False,
            db_path=db_file,
        )

    # 2. Valid non-expired batch: same store blocked
    valid_row = inv_df[(inv_df["days_to_expiry"] > 10) & (inv_df["quantity"] > 50)].iloc[0]
    with pytest.raises(ValueError, match="must be different"):
        create_transfer_request(
            source_inventory_id=int(valid_row["id"]),
            destination_store_id=int(valid_row["store_id"]),
            requested_quantity=10,
            send_alert=False,
            db_path=db_file,
        )

    # 3. Quantity > available blocked
    dest_id = next(s["id"] for s in stores if int(s["id"]) != int(valid_row["store_id"]))
    with pytest.raises(ValueError, match="exceeds available source stock"):
        create_transfer_request(
            source_inventory_id=int(valid_row["id"]),
            destination_store_id=dest_id,
            requested_quantity=int(valid_row["quantity"]) + 100,
            send_alert=False,
            db_path=db_file,
        )

    # 4. Duplicate pending transfer blocked
    # Pick a batch + destination without existing pending request
    fresh_row = inv_df[inv_df["batch_number"] == "AUG-2601A"].iloc[0]
    str3_id = next(s["id"] for s in stores if s["store_code"] == "STR-03")
    req = create_transfer_request(
        source_inventory_id=int(fresh_row["id"]),
        destination_store_id=str3_id,
        requested_quantity=20,
        send_alert=False,
        db_path=db_file,
    )
    assert req["status"] == "Pending"

    with pytest.raises(ValueError, match="Duplicate transfer prevented"):
        create_transfer_request(
            source_inventory_id=int(fresh_row["id"]),
            destination_store_id=str3_id,
            requested_quantity=10,
            send_alert=False,
            db_path=db_file,
        )


def test_approve_transfer_updates_source_and_destination_stock(tmp_path: Path) -> None:
    db_file = tmp_path / "test_trf_approve.db"
    init_db(db_path=db_file, with_sample_data=True)

    inv_before = get_inventory_dataframe(db_path=db_file)
    src_row = inv_before[inv_before["batch_number"] == "AUG-2601A"].iloc[0]
    stores = get_all_stores(db_path=db_file)
    dest_id = next(s["id"] for s in stores if s["store_code"] == "STR-03")

    src_qty_before = int(src_row["quantity"])
    move_qty = 25

    req = create_transfer_request(
        source_inventory_id=int(src_row["id"]),
        destination_store_id=dest_id,
        requested_quantity=move_qty,
        reason="Test FEFO approval",
        send_alert=False,
        db_path=db_file,
    )
    result = review_transfer_request(
        request_id=req["id"],
        decision="Approved",
        reviewed_by="QA Evaluator",
        db_path=db_file,
    )
    assert result["decision"] == "Approved"
    assert result["quantity"] == move_qty

    inv_after = get_inventory_dataframe(db_path=db_file)
    src_after = inv_after[inv_after["id"] == src_row["id"]].iloc[0]
    assert int(src_after["quantity"]) == src_qty_before - move_qty

    dest_batch = inv_after[
        (inv_after["store_id"] == dest_id)
        & (inv_after["medicine_id"] == int(src_row["medicine_id"]))
        & (inv_after["batch_number"] == src_row["batch_number"])
    ]
    assert len(dest_batch) == 1
    assert int(dest_batch.iloc[0]["quantity"]) == move_qty

    # Confirm cannot re-process an already approved transfer
    with pytest.raises(ValueError, match="already 'Approved'"):
        review_transfer_request(request_id=req["id"], decision="Rejected", db_path=db_file)

    history = get_transfer_history(db_path=db_file)
    assert any(h["transfer_request_id"] == req["id"] and h["action"] == "Approved" for h in history)
