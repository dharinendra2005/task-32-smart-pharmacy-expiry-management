"""Automated tests for multi-store inventory management, persistence, and CSV import."""

from __future__ import annotations

import io
from pathlib import Path

from database.database import init_db
from modules.inventory import (
    add_inventory_batch,
    delete_inventory_batch,
    get_all_stores,
    get_all_suppliers,
    get_inventory_dataframe,
    update_inventory_batch,
)
from utils.csv_import import import_inventory_csv


def test_five_stores_seed_and_persist(tmp_path: Path) -> None:
    db_file = tmp_path / "test_inv.db"
    init_db(db_path=db_file, with_sample_data=True)

    stores = get_all_stores(db_path=db_file)
    assert len(stores) == 5
    store_codes = {s["store_code"] for s in stores}
    assert store_codes == {"STR-01", "STR-02", "STR-03", "STR-04", "STR-05"}

    # Re-open via init_db(with_sample_data=True) to confirm persistence and idempotency
    init_db(db_path=db_file, with_sample_data=True)
    stores_after = get_all_stores(db_path=db_file)
    assert len(stores_after) == 5


def test_add_update_delete_inventory_batch(tmp_path: Path) -> None:
    db_file = tmp_path / "test_crud.db"
    init_db(db_path=db_file, with_sample_data=True)
    stores = get_all_stores(db_path=db_file)
    suppliers = get_all_suppliers(db_path=db_file)

    new_id = add_inventory_batch(
        store_id=stores[0]["id"],
        medicine_name="TestMed Cefixime 200",
        category="Antibiotics",
        supplier_id=suppliers[0]["id"],
        batch_number="CEF-999Z",
        quantity=60,
        purchase_price=85.0,
        selling_price=125.0,
        expiry_date="2027-08-15",
        reorder_level=20,
        db_path=db_file,
    )
    assert new_id > 0

    df = get_inventory_dataframe(search_query="CEF-999Z", db_path=db_file)
    assert len(df) == 1
    assert int(df.iloc[0]["quantity"]) == 60

    update_inventory_batch(
        inventory_id=new_id,
        quantity=45,
        reorder_level=15,
        purchase_price=88.0,
        selling_price=130.0,
        expiry_date="2027-09-01",
        notes="Updated during test",
        db_path=db_file,
    )
    df_upd = get_inventory_dataframe(search_query="CEF-999Z", db_path=db_file)
    assert int(df_upd.iloc[0]["quantity"]) == 45
    assert float(df_upd.iloc[0]["purchase_price"]) == 88.0

    delete_inventory_batch(new_id, db_path=db_file)
    df_del = get_inventory_dataframe(search_query="CEF-999Z", db_path=db_file)
    assert df_del.empty


def test_valid_billing_csv_import(tmp_path: Path) -> None:
    db_file = tmp_path / "test_csv_ok.db"
    init_db(db_path=db_file, with_sample_data=True)

    sample_csv = Path(__file__).resolve().parent.parent / "data" / "sample_inventory.csv"
    res = import_inventory_csv(sample_csv, db_path=db_file)
    assert res["imported_count"] == 5
    assert res["failed_count"] == 0
    assert res["errors"] == []

    df = get_inventory_dataframe(search_query="CRC-2612A", db_path=db_file)
    assert len(df) == 1
    assert int(df.iloc[0]["quantity"]) == 120


def test_invalid_billing_csv_handling(tmp_path: Path) -> None:
    db_file = tmp_path / "test_csv_err.db"
    init_db(db_path=db_file, with_sample_data=True)

    # Missing required columns
    bad_cols_csv = io.StringIO("store_code,medicine_name\nSTR-01,Dolo 650\n")
    res_missing = import_inventory_csv(bad_cols_csv, db_path=db_file)
    assert res_missing["imported_count"] == 0
    assert len(res_missing["errors"]) == 1
    assert "Missing required CSV columns" in res_missing["errors"][0]["error"]

    # Row-level invalid data mixed with one valid row
    mixed_csv = io.StringIO(
        "store_code,medicine_name,category,batch_number,quantity,reorder_level,purchase_price,selling_price,expiry_date,supplier_name\n"
        "STR-99,BadStoreMed,Antibiotics,B-01,10,5,50,70,2027-05-01,Apex\n"
        "STR-01,NegQtyMed,Antibiotics,B-02,-5,5,50,70,2027-05-01,Apex\n"
        "STR-01,BadDateMed,Antibiotics,B-03,15,5,50,70,not-a-date,Apex\n"
        "STR-01,ValidCsvMed,Analgesics,B-VALID,30,10,40,60,2027-07-01,Apex Pharma Distributors (Sample)\n"
    )
    res_mixed = import_inventory_csv(mixed_csv, db_path=db_file)
    assert res_mixed["imported_count"] == 1
    assert res_mixed["failed_count"] == 3
    assert len(res_mixed["errors"]) == 3
