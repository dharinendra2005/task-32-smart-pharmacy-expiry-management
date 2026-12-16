"""CSV import and validation pipelines for billing inventory and cold-chain logs."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, IO, Optional, Union

import pandas as pd

from database.database import get_connection
from utils.validation import (
    classify_temperature,
    parse_date,
    validate_non_negative_float,
    validate_non_negative_int,
)

REQUIRED_INVENTORY_COLUMNS = {
    "store_code",
    "medicine_name",
    "category",
    "batch_number",
    "quantity",
    "expiry_date",
    "purchase_price",
    "selling_price",
    "supplier_name",
}

REQUIRED_TEMPERATURE_COLUMNS = {
    "fridge_code",
    "temperature_c",
    "recorded_at",
}


def _read_csv_source(source: Union[str, Path, IO[bytes], IO[str]]) -> pd.DataFrame:
    """Read a CSV file path or file-like object safely."""
    try:
        return pd.read_csv(source)
    except Exception as exc:
        raise ValueError(f"Unable to parse CSV file: {exc}") from exc


def import_inventory_csv(
    source: Union[str, Path, IO[bytes], IO[str]],
    db_path: Optional[Union[str, Path]] = None,
) -> dict[str, Any]:
    """Validate and import billing software inventory CSV into SQLite.

    Returns a dictionary containing:
      - imported_count: number of rows inserted/updated
      - failed_count: number of invalid rows skipped
      - errors: list of row-level error dictionaries
      - total_rows: total data rows found in CSV
    """
    df = _read_csv_source(source)
    df.columns = [str(col).strip().lower() for col in df.columns]

    missing_cols = sorted(REQUIRED_INVENTORY_COLUMNS - set(df.columns))
    if missing_cols:
        return {
            "imported_count": 0,
            "failed_count": len(df),
            "total_rows": len(df),
            "errors": [
                {
                    "row": 0,
                    "error": f"Missing required CSV columns: {', '.join(missing_cols)}",
                }
            ],
        }

    if df.empty:
        return {
            "imported_count": 0,
            "failed_count": 0,
            "total_rows": 0,
            "errors": [{"row": 0, "error": "CSV file contains no data rows."}],
        }

    imported_count = 0
    errors: list[dict[str, Any]] = []

    with get_connection(db_path) as conn:
        store_map = {
            r["store_code"].strip().upper(): r["id"]
            for r in conn.execute("SELECT id, store_code FROM stores").fetchall()
        }
        med_map = {
            r["medicine_name"].strip().lower(): r["id"]
            for r in conn.execute("SELECT id, medicine_name FROM medicines").fetchall()
        }
        sup_map = {
            r["supplier_name"].strip().lower(): r["id"]
            for r in conn.execute("SELECT id, supplier_name FROM suppliers").fetchall()
        }

        for idx, row in df.iterrows():
            excel_row_num = int(idx) + 2  # Header is row 1
            try:
                store_code = str(row.get("store_code", "")).strip().upper()
                if not store_code or store_code not in store_map:
                    raise ValueError(
                        f"Unknown store_code '{store_code}'. Must match one of: {', '.join(sorted(store_map.keys()))}."
                    )

                med_name = str(row.get("medicine_name", "")).strip()
                if not med_name or med_name.lower() == "nan":
                    raise ValueError("medicine_name cannot be empty.")

                category = str(row.get("category", "")).strip()
                if not category or category.lower() == "nan":
                    raise ValueError("category cannot be empty.")

                batch_number = str(row.get("batch_number", "")).strip()
                if not batch_number or batch_number.lower() == "nan":
                    raise ValueError("batch_number cannot be empty.")

                supplier_name = str(row.get("supplier_name", "")).strip()
                if not supplier_name or supplier_name.lower() == "nan":
                    raise ValueError("supplier_name cannot be empty.")

                qty = validate_non_negative_int(row.get("quantity"), "quantity", allow_zero=True)
                reorder_raw = row.get("reorder_level", 25)
                if pd.isna(reorder_raw) or str(reorder_raw).strip() == "":
                    reorder_raw = 25
                reorder = validate_non_negative_int(reorder_raw, "reorder_level", allow_zero=True)

                p_price = validate_non_negative_float(
                    row.get("purchase_price"), "purchase_price", allow_zero=False
                )
                s_price = validate_non_negative_float(
                    row.get("selling_price"), "selling_price", allow_zero=False
                )
                exp_date = parse_date(row.get("expiry_date")).isoformat()

                # Lookup or create medicine master record
                med_key = med_name.lower()
                if med_key not in med_map:
                    med_code = f"MED-CSV-{len(med_map) + 201}"
                    requires_cold = 1 if ("vaccine" in category.lower() or "insulin" in category.lower()) else 0
                    cur = conn.execute(
                        """
                        INSERT INTO medicines (
                            medicine_code, medicine_name, generic_name, category,
                            manufacturer, requires_cold_chain, unit_type, min_stock_level
                        )
                        VALUES (?, ?, ?, ?, 'Billing CSV Import', ?, 'Unit', ?)
                        """,
                        (med_code, med_name, med_name, category, requires_cold, reorder),
                    )
                    med_map[med_key] = int(cur.lastrowid)

                # Lookup or create supplier master record
                sup_key = supplier_name.lower()
                if sup_key not in sup_map:
                    sup_code = f"SUP-CSV-{len(sup_map) + 101}"
                    cur = conn.execute(
                        """
                        INSERT INTO suppliers (supplier_code, supplier_name, contact_person, phone)
                        VALUES (?, ?, 'CSV Imported Contact', 'Not Provided')
                        """,
                        (sup_code, supplier_name),
                    )
                    sup_map[sup_key] = int(cur.lastrowid)

                store_id = store_map[store_code]
                med_id = med_map[med_key]
                sup_id = sup_map[sup_key]

                existing = conn.execute(
                    """
                    SELECT id, quantity FROM inventory
                    WHERE store_id = ? AND medicine_id = ? AND batch_number = ?
                    """,
                    (store_id, med_id, batch_number),
                ).fetchone()

                if existing:
                    new_qty = int(existing["quantity"]) + qty
                    conn.execute(
                        """
                        UPDATE inventory
                        SET quantity = ?, reorder_level = ?, purchase_price = ?,
                            selling_price = ?, expiry_date = ?, supplier_id = ?,
                            notes = 'Updated via billing CSV import', updated_at = datetime('now')
                        WHERE id = ?
                        """,
                        (new_qty, reorder, p_price, s_price, exp_date, sup_id, existing["id"]),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO inventory (
                            store_id, medicine_id, supplier_id, batch_number,
                            quantity, reorder_level, purchase_price, selling_price,
                            expiry_date, notes
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Imported from billing CSV')
                        """,
                        (store_id, med_id, sup_id, batch_number, qty, reorder, p_price, s_price, exp_date),
                    )
                imported_count += 1
            except Exception as err:
                errors.append({"row": excel_row_num, "error": str(err)})

        conn.commit()

    return {
        "imported_count": imported_count,
        "failed_count": len(errors),
        "total_rows": len(df),
        "errors": errors,
    }


def import_temperature_csv(
    source: Union[str, Path, IO[bytes], IO[str]],
    db_path: Optional[Union[str, Path]] = None,
) -> dict[str, Any]:
    """Validate and import cold-chain temperature CSV logs into SQLite."""
    df = _read_csv_source(source)
    df.columns = [str(col).strip().lower() for col in df.columns]

    missing_cols = sorted(REQUIRED_TEMPERATURE_COLUMNS - set(df.columns))
    if missing_cols:
        return {
            "imported_count": 0,
            "failed_count": len(df),
            "unsafe_count": 0,
            "total_rows": len(df),
            "errors": [
                {
                    "row": 0,
                    "error": f"Missing required CSV columns: {', '.join(missing_cols)}",
                }
            ],
            "unsafe_events": [],
        }

    if df.empty:
        return {
            "imported_count": 0,
            "failed_count": 0,
            "unsafe_count": 0,
            "total_rows": 0,
            "errors": [{"row": 0, "error": "Temperature CSV contains no data rows."}],
            "unsafe_events": [],
        }

    imported_count = 0
    errors: list[dict[str, Any]] = []
    unsafe_events: list[dict[str, Any]] = []

    with get_connection(db_path) as conn:
        fridge_map = {
            r["fridge_code"].strip().upper(): dict(r)
            for r in conn.execute(
                "SELECT id, fridge_code, store_id, min_safe_temp, max_safe_temp FROM refrigerators"
            ).fetchall()
        }

        for idx, row in df.iterrows():
            excel_row_num = int(idx) + 2
            try:
                fridge_code = str(row.get("fridge_code", "")).strip().upper()
                if not fridge_code or fridge_code not in fridge_map:
                    raise ValueError(
                        f"Unknown fridge_code '{fridge_code}'. Valid codes: {', '.join(sorted(fridge_map.keys()))}."
                    )

                try:
                    temp_c = round(float(row.get("temperature_c")), 2)
                except (TypeError, ValueError) as exc:
                    raise ValueError("temperature_c must be a numeric value.") from exc

                if temp_c < -50.0 or temp_c > 60.0:
                    raise ValueError(f"Unrealistic sensor reading {temp_c}°C (expected -50°C to 60°C).")

                rec_raw = str(row.get("recorded_at", "")).strip()
                if not rec_raw or rec_raw.lower() == "nan":
                    recorded_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                else:
                    # Validate ISO-like timestamp or date
                    try:
                        parsed_dt = pd.to_datetime(rec_raw)
                        recorded_at = parsed_dt.strftime("%Y-%m-%d %H:%M:%S")
                    except Exception as exc:
                        raise ValueError(f"Invalid recorded_at timestamp '{rec_raw}'.") from exc

                fridge = fridge_map[fridge_code]
                status = classify_temperature(
                    temp_c,
                    min_safe=float(fridge["min_safe_temp"]),
                    max_safe=float(fridge["max_safe_temp"]),
                )
                notes = str(row.get("notes", "")).strip()
                if notes.lower() == "nan" or not notes:
                    notes = "Imported from cold-chain CSV logger"

                conn.execute(
                    """
                    INSERT INTO temperature_logs (
                        refrigerator_id, store_id, temperature_c, status,
                        source_type, is_simulated, recorded_by, notes, recorded_at
                    )
                    VALUES (?, ?, ?, ?, 'CSV_Import', 0, 'CSV Sensor Import', ?, ?)
                    """,
                    (fridge["id"], fridge["store_id"], temp_c, status, notes, recorded_at),
                )
                conn.execute(
                    """
                    UPDATE refrigerators
                    SET status = ?, last_checked_at = ?
                    WHERE id = ?
                    """,
                    (status, recorded_at, fridge["id"]),
                )
                imported_count += 1
                if status != "Normal":
                    unsafe_events.append(
                        {
                            "fridge_code": fridge_code,
                            "store_id": fridge["store_id"],
                            "refrigerator_id": fridge["id"],
                            "temperature_c": temp_c,
                            "status": status,
                            "recorded_at": recorded_at,
                        }
                    )
            except Exception as err:
                errors.append({"row": excel_row_num, "error": str(err)})

        conn.commit()

    return {
        "imported_count": imported_count,
        "failed_count": len(errors),
        "unsafe_count": len(unsafe_events),
        "total_rows": len(df),
        "errors": errors,
        "unsafe_events": unsafe_events,
    }
