"""Automated tests for cold-chain monitoring, WhatsApp demo alerts, and weekly reports."""

from __future__ import annotations

import io
from pathlib import Path

from database.database import init_db
from modules.cold_chain import (
    get_refrigerators,
    get_temperature_logs,
    record_temperature_reading,
)
from modules.weekly_reports import generate_and_save_weekly_report, get_saved_weekly_reports
from modules.whatsapp_alerts import get_alert_history, get_whatsapp_config, send_whatsapp_alert
from utils.csv_import import import_temperature_csv
from utils.validation import classify_temperature


def test_temperature_classification_thresholds() -> None:
    assert classify_temperature(2.0) == "Normal"
    assert classify_temperature(5.5) == "Normal"
    assert classify_temperature(8.0) == "Normal"
    assert classify_temperature(8.5) == "High Temp Warning"
    assert classify_temperature(1.5) == "Low Temp Warning"
    assert classify_temperature(12.5) == "Failure Warning"
    assert classify_temperature(0.0) == "Failure Warning"


def test_unsafe_temperature_triggers_demo_whatsapp_alert(tmp_path: Path) -> None:
    db_file = tmp_path / "test_cc.db"
    init_db(db_path=db_file, with_sample_data=True)
    fridges = get_refrigerators(db_path=db_file)
    target_fridge = fridges[0]

    alerts_before = len(get_alert_history(limit=200, db_path=db_file))

    # Normal reading should not trigger an alert
    res_ok = record_temperature_reading(
        refrigerator_id=int(target_fridge["id"]),
        temperature_c=4.8,
        source_type="Simulator",
        db_path=db_file,
    )
    assert res_ok["status"] == "Normal"
    assert res_ok["alert_triggered"] is False
    assert len(get_alert_history(limit=200, db_path=db_file)) == alerts_before

    # High temp reading (>8°C) should trigger Simulated WhatsApp alert
    res_high = record_temperature_reading(
        refrigerator_id=int(target_fridge["id"]),
        temperature_c=10.2,
        source_type="Simulator",
        db_path=db_file,
    )
    assert res_high["status"] == "High Temp Warning"
    assert res_high["alert_triggered"] is True

    alerts_after = get_alert_history(limit=200, db_path=db_file)
    assert len(alerts_after) == alerts_before + 1
    assert alerts_after[0]["delivery_status"] == "Simulated"
    assert alerts_after[0]["alert_type"] == "Cold_Chain_High"


def test_temperature_csv_import_and_validation(tmp_path: Path) -> None:
    db_file = tmp_path / "test_cc_csv.db"
    init_db(db_path=db_file, with_sample_data=True)

    sample_csv = Path(__file__).resolve().parent.parent / "data" / "sample_temperature.csv"
    res = import_temperature_csv(sample_csv, db_path=db_file)
    assert res["imported_count"] == 5
    assert res["failed_count"] == 0
    assert res["unsafe_count"] == 2  # FRG-03 (8.9°C) and FRG-05 (1.6°C)

    bad_csv = io.StringIO("fridge_code,temperature_c,recorded_at\nUNKNOWN-99,4.5,2026-12-16 09:00:00\n")
    res_bad = import_temperature_csv(bad_csv, db_path=db_file)
    assert res_bad["imported_count"] == 0
    assert res_bad["failed_count"] == 1

    logs = get_temperature_logs(limit=20, db_path=db_file)
    assert len(logs) >= 5


def test_whatsapp_demo_mode_and_weekly_report_generation(tmp_path: Path) -> None:
    db_file = tmp_path / "test_rep.db"
    init_db(db_path=db_file, with_sample_data=True)

    cfg = get_whatsapp_config()
    assert cfg["effective_mode"] in {"Demo/Simulated", "WhatsApp Cloud API", "Twilio WhatsApp"}

    alert = send_whatsapp_alert(
        alert_type="System_Test",
        severity="Info",
        message_body="Verification test alert",
        force_demo=True,
        db_path=db_file,
    )
    assert alert["delivery_mode"] == "Demo/Simulated"
    assert alert["delivery_status"] == "Simulated"

    report_out = generate_and_save_weekly_report(
        generated_by="Automated Test",
        output_dir=tmp_path / "reports",
        db_path=db_file,
    )
    csv_file = Path(report_out["csv_path"])
    pdf_file = Path(report_out["pdf_path"])

    assert csv_file.exists() and csv_file.stat().st_size > 200
    assert pdf_file.exists() and pdf_file.stat().st_size > 1000

    saved = get_saved_weekly_reports(db_path=db_file)
    assert len(saved) == 1
    assert saved[0]["report_code"] == report_out["report_code"]
