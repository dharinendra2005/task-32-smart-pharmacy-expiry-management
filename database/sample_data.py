"""Synthetic sample data generator for the 5-store pharmacy chain.

NOTE: All records created here are synthetic sample data generated solely for
demonstration, testing, and internship evaluation. They do not represent real
client stores, patients, suppliers, or live IoT hardware feeds.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta


def _rel_date(days_offset: int) -> str:
    """Return an ISO date string offset from today."""
    return (date.today() + timedelta(days=days_offset)).isoformat()


def _rel_datetime(hours_offset: int) -> str:
    """Return a timestamp string offset in hours from now."""
    return (datetime.now() + timedelta(hours=hours_offset)).strftime("%Y-%m-%d %H:%M:%S")


def seed_sample_data(conn: sqlite3.Connection) -> None:
    """Populate all core tables with realistic synthetic sample data across 5 stores."""
    # 1. Five Pharmacy Stores (Synthetic Sample Data)
    stores = [
        ("STR-01", "MedCare Central Pharmacy", "MG Road, Sector 1 (Synthetic)", "Bengaluru", "Aarav Sharma", "+919876500101", 1),
        ("STR-02", "MedCare North Hub", "Indiranagar 100ft Rd (Synthetic)", "Bengaluru", "Priya Nair", "+919876500102", 1),
        ("STR-03", "MedCare South Care", "Jayanagar 4th Block (Synthetic)", "Bengaluru", "Rohan Kulkarni", "+919876500103", 1),
        ("STR-04", "MedCare East Express", "Whitefield Main Rd (Synthetic)", "Bengaluru", "Sneha Reddy", "+919876500104", 1),
        ("STR-05", "MedCare West Clinic", "Rajajinagar 2nd Stage (Synthetic)", "Bengaluru", "Vikram Joshi", "+919876500105", 1),
    ]
    conn.executemany(
        """
        INSERT INTO stores (store_code, store_name, location, city, manager_name, phone, is_active)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        stores,
    )

    # 2. Suppliers (Synthetic Sample Data)
    suppliers = [
        ("SUP-01", "Apex Pharma Distributors (Sample)", "Rajesh Mehta", "+919811100001", "orders@apex-sample.example", "Peenya Industrial Area"),
        ("SUP-02", "Lifeline Cold-Chain Logistics (Sample)", "Anita Desai", "+919811100002", "coldchain@lifeline-sample.example", "Electronic City Phase 1"),
        ("SUP-03", "MedSource Wholesale Co. (Sample)", "Suresh Iyer", "+919811100003", "supply@medsource-sample.example", "Yeshwanthpur Hub"),
        ("SUP-04", "BioCare Vaccines & Biologics (Sample)", "Dr. Kavita Rao", "+919811100004", "biocare@biocare-sample.example", "Bommasandra Pharma Park"),
        ("SUP-05", "NovaGeneric Formulations (Sample)", "Manoj Verma", "+919811100005", "sales@novageneric-sample.example", "Koramangala 6th Block"),
    ]
    conn.executemany(
        """
        INSERT INTO suppliers (supplier_code, supplier_name, contact_person, phone, email, address)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        suppliers,
    )

    # 3. Medicines Master Catalog (16 items including Cold-Chain Vaccines & Insulin)
    medicines = [
        ("MED-101", "Augmentin 625 Duo", "Amoxicillin + Clavulanic Acid", "Antibiotics", "GSK Sample Labs", 0, "Strip", 30),
        ("MED-102", "Azithral 500", "Azithromycin 500mg", "Antibiotics", "Alembic Sample", 0, "Strip", 25),
        ("MED-103", "Atorva 20mg", "Atorvastatin 20mg", "Cardiovascular", "Zydus Sample", 0, "Strip", 40),
        ("MED-104", "Telma 40", "Telmisartan 40mg", "Cardiovascular", "Glenmark Sample", 0, "Strip", 40),
        ("MED-105", "Glycomet-GP 2", "Glimepiride + Metformin", "Antidiabetic", "USV Sample", 0, "Strip", 35),
        ("MED-106", "Pan-D Capsule", "Pantoprazole + Domperidone", "Gastroenterology", "Alkem Sample", 0, "Strip", 45),
        ("MED-107", "Dolo 650", "Paracetamol 650mg", "Analgesics", "Micro Labs Sample", 0, "Strip", 60),
        ("MED-108", "Montair LC", "Montelukast + Levocetirizine", "Respiratory", "Cipla Sample", 0, "Strip", 30),
        ("MED-109", "Lantus SoloStar 100IU", "Insulin Glargine", "Insulin (Cold-Chain)", "Sanofi Sample", 1, "Pen", 15),
        ("MED-110", "NovoRapid FlexPen", "Insulin Aspart", "Insulin (Cold-Chain)", "Novo Nordisk Sample", 1, "Pen", 15),
        ("MED-111", "Vaxigrip Tetra", "Quadrivalent Influenza Vaccine", "Vaccines (Cold-Chain)", "Sanofi Pasteur Sample", 1, "Vial", 10),
        ("MED-112", "Engerix-B 20mcg", "Hepatitis B Vaccine", "Vaccines (Cold-Chain)", "GSK Sample Labs", 1, "Vial", 10),
        ("MED-113", "Rabipur Vaccine", "Purified Chick Embryo Rabies Vaccine", "Vaccines (Cold-Chain)", "Bavarian Sample", 1, "Vial", 8),
        ("MED-114", "Shelcal 500", "Calcium + Vitamin D3", "Supplements", "Torrent Sample", 0, "Strip", 35),
        ("MED-115", "Ecosprin 75", "Aspirin 75mg", "Cardiovascular", "USV Sample", 0, "Strip", 50),
        ("MED-116", "Budecort Respules", "Budesonide Nebuliser Suspension", "Respiratory", "Cipla Sample", 0, "Box", 20),
    ]
    conn.executemany(
        """
        INSERT INTO medicines (
            medicine_code, medicine_name, generic_name, category,
            manufacturer, requires_cold_chain, unit_type, min_stock_level
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        medicines,
    )

    # Map codes to IDs
    store_ids = {r["store_code"]: r["id"] for r in conn.execute("SELECT id, store_code FROM stores").fetchall()}
    supplier_ids = {r["supplier_code"]: r["id"] for r in conn.execute("SELECT id, supplier_code FROM suppliers").fetchall()}
    med_ids = {r["medicine_code"]: r["id"] for r in conn.execute("SELECT id, medicine_code FROM medicines").fetchall()}

    # 4. Inventory across all 5 stores
    # Intentionally spans Expired, Critical (<=7d), High (<=30d), Medium (<=60d), Upcoming (<=90d), Safe (>90d)
    # and creates clear excess/shortage pairs for inter-store FEFO transfer recommendations.
    inventory_rows = [
        # Store 1 (Central) - Excess near-expiry stock of several SKUs + some already expired
        ("STR-01", "MED-101", "SUP-01", "AUG-2601A", 140, 30, 145.0, 210.0, _rel_date(5), _rel_date(-180), "[Synthetic] Excess near-expiry batch"),
        ("STR-01", "MED-103", "SUP-03", "ATV-2602B", 180, 40, 120.0, 175.0, _rel_date(18), _rel_date(-160), "[Synthetic] Excess stock suitable for transfer"),
        ("STR-01", "MED-109", "SUP-02", "LAN-9901C", 45, 15, 620.0, 840.0, _rel_date(24), _rel_date(-90), "[Synthetic] Cold-chain insulin excess"),
        ("STR-01", "MED-107", "SUP-05", "DOL-1102X", 240, 60, 22.0, 34.0, _rel_date(210), _rel_date(-30), "[Synthetic] Normal fast-moving stock"),
        ("STR-01", "MED-106", "SUP-01", "PAN-5510E", 28, 45, 110.0, 165.0, _rel_date(-6), _rel_date(-365), "[Synthetic] Already expired - quarantine"),
        ("STR-01", "MED-111", "SUP-04", "VAX-3301V", 22, 10, 980.0, 1350.0, _rel_date(45), _rel_date(-60), "[Synthetic] Cold-chain vaccine stock"),
        ("STR-01", "MED-102", "SUP-01", "AZT-7812K", 95, 25, 92.0, 135.0, _rel_date(150), _rel_date(-45), "[Synthetic] Healthy stock"),

        # Store 2 (North) - Needs MED-103, has excess MED-105 & MED-108
        ("STR-02", "MED-103", "SUP-03", "ATV-2609N", 6, 40, 122.0, 175.0, _rel_date(140), _rel_date(-20), "[Synthetic] Low stock - needs transfer from STR-01"),
        ("STR-02", "MED-105", "SUP-05", "GLY-4410A", 160, 35, 135.0, 195.0, _rel_date(14), _rel_date(-140), "[Synthetic] High priority near-expiry excess"),
        ("STR-02", "MED-108", "SUP-03", "MNT-8820B", 110, 30, 155.0, 225.0, _rel_date(42), _rel_date(-110), "[Synthetic] Medium priority excess"),
        ("STR-02", "MED-110", "SUP-02", "NOV-2204P", 32, 15, 680.0, 910.0, _rel_date(6), _rel_date(-120), "[Synthetic] Critical near-expiry insulin"),
        ("STR-02", "MED-112", "SUP-04", "ENG-7701V", 24, 10, 540.0, 760.0, _rel_date(190), _rel_date(-25), "[Synthetic] Cold-chain vaccine"),
        ("STR-02", "MED-104", "SUP-03", "TEL-3105C", 85, 40, 118.0, 170.0, _rel_date(80), _rel_date(-70), "[Synthetic] Upcoming expiry batch"),
        ("STR-02", "MED-114", "SUP-05", "SHL-6601S", 12, 35, 95.0, 140.0, _rel_date(-12), _rel_date(-380), "[Synthetic] Already expired batch"),

        # Store 3 (South) - Needs MED-101 & MED-109, has excess MED-114 & MED-116
        ("STR-03", "MED-101", "SUP-01", "AUG-2603S", 5, 30, 148.0, 210.0, _rel_date(130), _rel_date(-25), "[Synthetic] Low stock - needs Augmentin"),
        ("STR-03", "MED-109", "SUP-02", "LAN-9908S", 3, 15, 625.0, 840.0, _rel_date(115), _rel_date(-30), "[Synthetic] Low insulin stock"),
        ("STR-03", "MED-114", "SUP-05", "SHL-6609S", 150, 35, 94.0, 140.0, _rel_date(22), _rel_date(-125), "[Synthetic] High priority near-expiry excess"),
        ("STR-03", "MED-116", "SUP-03", "BUD-5102B", 78, 20, 190.0, 275.0, _rel_date(54), _rel_date(-95), "[Synthetic] Medium priority excess"),
        ("STR-03", "MED-113", "SUP-04", "RAB-9011R", 18, 8, 360.0, 495.0, _rel_date(4), _rel_date(-150), "[Synthetic] Critical expiry vaccine"),
        ("STR-03", "MED-107", "SUP-05", "DOL-1109S", 190, 60, 22.0, 34.0, _rel_date(240), _rel_date(-15), "[Synthetic] Healthy analgesic stock"),
        ("STR-03", "MED-115", "SUP-05", "ECO-1203E", 210, 50, 18.0, 28.0, _rel_date(310), _rel_date(-10), "[Synthetic] Healthy stock"),

        # Store 4 (East) - Needs MED-105, MED-110, MED-114; has excess MED-104 & MED-102
        ("STR-04", "MED-105", "SUP-05", "GLY-4419E", 4, 35, 136.0, 195.0, _rel_date(160), _rel_date(-15), "[Synthetic] Low stock - needs transfer from STR-02"),
        ("STR-04", "MED-110", "SUP-02", "NOV-2209E", 2, 15, 685.0, 910.0, _rel_date(125), _rel_date(-20), "[Synthetic] Urgent insulin shortage"),
        ("STR-04", "MED-114", "SUP-05", "SHL-6614E", 8, 35, 96.0, 140.0, _rel_date(170), _rel_date(-12), "[Synthetic] Low calcium stock"),
        ("STR-04", "MED-104", "SUP-03", "TEL-3109E", 145, 40, 116.0, 170.0, _rel_date(19), _rel_date(-145), "[Synthetic] High priority excess"),
        ("STR-04", "MED-102", "SUP-01", "AZT-7820E", 130, 25, 90.0, 135.0, _rel_date(36), _rel_date(-115), "[Synthetic] Medium priority excess"),
        ("STR-04", "MED-111", "SUP-04", "VAX-3308E", 16, 10, 985.0, 1350.0, _rel_date(74), _rel_date(-45), "[Synthetic] Upcoming expiry vaccine"),
        ("STR-04", "MED-103", "SUP-03", "ATV-2614E", 15, 40, 122.0, 175.0, _rel_date(-3), _rel_date(-365), "[Synthetic] Already expired batch"),

        # Store 5 (West) - Needs MED-104, MED-108, MED-116; has excess MED-106 & MED-115
        ("STR-05", "MED-104", "SUP-03", "TEL-3115W", 7, 40, 119.0, 170.0, _rel_date(155), _rel_date(-20), "[Synthetic] Low stock - needs Telma 40"),
        ("STR-05", "MED-108", "SUP-03", "MNT-8829W", 4, 30, 156.0, 225.0, _rel_date(145), _rel_date(-18), "[Synthetic] Low stock - needs Montair LC"),
        ("STR-05", "MED-116", "SUP-03", "BUD-5109W", 5, 20, 192.0, 275.0, _rel_date(180), _rel_date(-15), "[Synthetic] Low stock - needs Budecort"),
        ("STR-05", "MED-106", "SUP-01", "PAN-5520W", 175, 45, 108.0, 165.0, _rel_date(26), _rel_date(-130), "[Synthetic] High priority excess"),
        ("STR-05", "MED-115", "SUP-05", "ECO-1215W", 220, 50, 17.5, 28.0, _rel_date(68), _rel_date(-90), "[Synthetic] Upcoming expiry excess"),
        ("STR-05", "MED-109", "SUP-02", "LAN-9915W", 20, 15, 622.0, 840.0, _rel_date(175), _rel_date(-25), "[Synthetic] Healthy cold-chain insulin"),
        ("STR-05", "MED-112", "SUP-04", "ENG-7709W", 14, 10, 545.0, 760.0, _rel_date(5), _rel_date(-145), "[Synthetic] Critical expiry Hepatitis B vaccine"),
    ]

    for s_code, m_code, sup_code, batch, qty, reorder, p_price, s_price, exp_dt, rec_dt, note in inventory_rows:
        conn.execute(
            """
            INSERT INTO inventory (
                store_id, medicine_id, supplier_id, batch_number, quantity,
                reorder_level, purchase_price, selling_price, expiry_date, received_date, notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (store_ids[s_code], med_ids[m_code], supplier_ids[sup_code], batch, qty, reorder, p_price, s_price, exp_dt, rec_dt, note),
        )

    # 5. Refrigerators (One dedicated medical fridge per store, clearly labeled simulated)
    fridges = [
        ("FRG-01", store_ids["STR-01"], "Central Vaccine & Insulin Chiller A1 [Simulated]", "Godrej SureChill Medical 150L", 2.0, 8.0, "Normal", _rel_datetime(-1)),
        ("FRG-02", store_ids["STR-02"], "North Hub Cold Unit B1 [Simulated]", "Haier Biomedical HBC-120", 2.0, 8.0, "Normal", _rel_datetime(-1)),
        ("FRG-03", store_ids["STR-03"], "South Care Biologics Fridge C1 [Simulated]", "BlueStar PharmaCool 100L", 2.0, 8.0, "High Temp Warning", _rel_datetime(0)),
        ("FRG-04", store_ids["STR-04"], "East Express Insulin Cooler D1 [Simulated]", "Vestfrost VLS 154A", 2.0, 8.0, "Normal", _rel_datetime(-1)),
        ("FRG-05", store_ids["STR-05"], "West Clinic Vaccine Unit E1 [Simulated]", "Godrej SureChill Medical 100L", 2.0, 8.0, "Low Temp Warning", _rel_datetime(0)),
    ]
    conn.executemany(
        """
        INSERT INTO refrigerators (fridge_code, store_id, unit_name, model_name, min_safe_temp, max_safe_temp, status, last_checked_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        fridges,
    )
    fridge_map = {r["fridge_code"]: (r["id"], r["store_id"]) for r in conn.execute("SELECT id, fridge_code, store_id FROM refrigerators").fetchall()}

    # 6. Temperature Logs (Mix of normal 2-8°C and unsafe spikes/drops, all marked is_simulated=1)
    temp_samples = [
        ("FRG-01", 4.2, "Normal", -24), ("FRG-01", 4.5, "Normal", -18), ("FRG-01", 4.8, "Normal", -12), ("FRG-01", 4.3, "Normal", -6), ("FRG-01", 4.6, "Normal", -1),
        ("FRG-02", 5.1, "Normal", -24), ("FRG-02", 5.4, "Normal", -18), ("FRG-02", 6.2, "Normal", -12), ("FRG-02", 5.8, "Normal", -6), ("FRG-02", 5.3, "Normal", -1),
        ("FRG-03", 5.6, "Normal", -24), ("FRG-03", 7.4, "Normal", -18), ("FRG-03", 9.1, "High Temp Warning", -12), ("FRG-03", 12.6, "Failure Warning", -6), ("FRG-03", 9.4, "High Temp Warning", 0),
        ("FRG-04", 3.9, "Normal", -24), ("FRG-04", 4.1, "Normal", -18), ("FRG-04", 4.0, "Normal", -12), ("FRG-04", 4.4, "Normal", -6), ("FRG-04", 4.2, "Normal", -1),
        ("FRG-05", 3.2, "Normal", -24), ("FRG-05", 2.6, "Normal", -18), ("FRG-05", 1.4, "Low Temp Warning", -12), ("FRG-05", 1.8, "Low Temp Warning", -6), ("FRG-05", 1.5, "Low Temp Warning", 0),
    ]
    for f_code, temp_c, status, h_off in temp_samples:
        f_id, s_id = fridge_map[f_code]
        conn.execute(
            """
            INSERT INTO temperature_logs (refrigerator_id, store_id, temperature_c, status, source_type, is_simulated, recorded_by, notes, recorded_at)
            VALUES (?, ?, ?, ?, 'Simulator', 1, 'Synthetic Seed Simulator', '[Synthetic] Simulated cold-chain telemetry reading', ?)
            """,
            (f_id, s_id, temp_c, status, _rel_datetime(h_off)),
        )

    # 7. Users (Synthetic staff profiles across the 5-store chain)
    users = [
        ("owner_admin", "Vikramaditya Rao (Owner)", "Owner", None, "+919876543210", "owner@medcare-sample.example", 1),
        ("chain_ops", "Meera Krishnan (Ops Lead)", "Chain Manager", None, "+919876543211", "ops@medcare-sample.example", 1),
        ("mgr_str01", "Aarav Sharma", "Store Manager", store_ids["STR-01"], "+919876500101", "str01@medcare-sample.example", 1),
        ("mgr_str02", "Priya Nair", "Store Manager", store_ids["STR-02"], "+919876500102", "str02@medcare-sample.example", 1),
        ("mgr_str03", "Rohan Kulkarni", "Store Manager", store_ids["STR-03"], "+919876500103", "str03@medcare-sample.example", 1),
        ("mgr_str04", "Sneha Reddy", "Store Manager", store_ids["STR-04"], "+919876500104", "str04@medcare-sample.example", 1),
        ("mgr_str05", "Vikram Joshi", "Store Manager", store_ids["STR-05"], "+919876500105", "str05@medcare-sample.example", 1),
    ]
    conn.executemany(
        """
        INSERT INTO users (username, full_name, role, store_id, phone, email, is_active)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        users,
    )

    # 8. Sample Transfer Requests & Transfer History
    inv_central_atorva = conn.execute(
        "SELECT id, quantity, purchase_price, expiry_date FROM inventory WHERE store_id = ? AND medicine_id = ?",
        (store_ids["STR-01"], med_ids["MED-103"]),
    ).fetchone()
    inv_north_gly = conn.execute(
        "SELECT id, quantity, purchase_price, expiry_date FROM inventory WHERE store_id = ? AND medicine_id = ?",
        (store_ids["STR-02"], med_ids["MED-105"]),
    ).fetchone()
    inv_south_shelcal = conn.execute(
        "SELECT id, quantity, purchase_price, expiry_date FROM inventory WHERE store_id = ? AND medicine_id = ?",
        (store_ids["STR-03"], med_ids["MED-114"]),
    ).fetchone()

    # Pending transfer request: Atorva 20mg from STR-01 to STR-02
    conn.execute(
        """
        INSERT INTO transfer_requests (
            request_code, medicine_id, batch_number, source_store_id, destination_store_id,
            source_inventory_id, requested_quantity, available_at_request, expiry_date,
            priority_level, reason, status, requested_by, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?, ?)
        """,
        (
            "TRF-2026-001",
            med_ids["MED-103"],
            "ATV-2602B",
            store_ids["STR-01"],
            store_ids["STR-02"],
            inv_central_atorva["id"],
            40,
            inv_central_atorva["quantity"],
            inv_central_atorva["expiry_date"],
            "High",
            "[Synthetic] STR-01 has 180 strips expiring in 18 days; STR-02 has only 6 strips left.",
            "Meera Krishnan (Ops Lead)",
            _rel_datetime(-5),
        ),
    )
    req1_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.execute(
        """
        INSERT INTO transfer_history (
            transfer_request_id, medicine_id, batch_number, source_store_id, destination_store_id,
            quantity_transferred, unit_purchase_price, value_saved, expiry_date, action, performed_by, notes, transferred_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Requested', ?, ?, ?)
        """,
        (
            req1_id,
            med_ids["MED-103"],
            "ATV-2602B",
            store_ids["STR-01"],
            store_ids["STR-02"],
            40,
            inv_central_atorva["purchase_price"],
            40 * inv_central_atorva["purchase_price"],
            inv_central_atorva["expiry_date"],
            "Meera Krishnan (Ops Lead)",
            "[Synthetic] Pending owner/manager approval.",
            _rel_datetime(-5),
        ),
    )

    # Approved historical transfer: Glycomet-GP 2 from STR-02 to STR-04
    conn.execute(
        """
        INSERT INTO transfer_requests (
            request_code, medicine_id, batch_number, source_store_id, destination_store_id,
            source_inventory_id, requested_quantity, available_at_request, expiry_date,
            priority_level, reason, status, requested_by, reviewed_by, review_notes, created_at, reviewed_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Approved', ?, ?, ?, ?, ?)
        """,
        (
            "TRF-2026-002",
            med_ids["MED-105"],
            "GLY-4410A",
            store_ids["STR-02"],
            store_ids["STR-04"],
            inv_north_gly["id"],
            25,
            185,
            inv_north_gly["expiry_date"],
            "High",
            "[Synthetic] FEFO transfer to prevent near-expiry loss at STR-02.",
            "Priya Nair",
            "Vikramaditya Rao (Owner)",
            "Approved for immediate inter-store dispatch.",
            _rel_datetime(-30),
            _rel_datetime(-28),
        ),
    )
    req2_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.execute(
        """
        INSERT INTO transfer_history (
            transfer_request_id, medicine_id, batch_number, source_store_id, destination_store_id,
            quantity_transferred, unit_purchase_price, value_saved, expiry_date, action, performed_by, notes, transferred_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Approved', ?, ?, ?)
        """,
        (
            req2_id,
            med_ids["MED-105"],
            "GLY-4410A",
            store_ids["STR-02"],
            store_ids["STR-04"],
            25,
            inv_north_gly["purchase_price"],
            round(25 * inv_north_gly["purchase_price"], 2),
            inv_north_gly["expiry_date"],
            "Vikramaditya Rao (Owner)",
            "[Synthetic] Stock moved cleanly before expiry.",
            _rel_datetime(-28),
        ),
    )

    # Rejected historical transfer sample
    conn.execute(
        """
        INSERT INTO transfer_requests (
            request_code, medicine_id, batch_number, source_store_id, destination_store_id,
            source_inventory_id, requested_quantity, available_at_request, expiry_date,
            priority_level, reason, status, requested_by, reviewed_by, review_notes, created_at, reviewed_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Rejected', ?, ?, ?, ?, ?)
        """,
        (
            "TRF-2026-003",
            med_ids["MED-114"],
            "SHL-6609S",
            store_ids["STR-03"],
            store_ids["STR-01"],
            inv_south_shelcal["id"],
            15,
            inv_south_shelcal["quantity"],
            inv_south_shelcal["expiry_date"],
            "High",
            "[Synthetic] Exploratory transfer request.",
            "Rohan Kulkarni",
            "Vikramaditya Rao (Owner)",
            "Rejected: STR-01 already has adequate Shelcal demand coverage; route to STR-04 instead.",
            _rel_datetime(-40),
            _rel_datetime(-38),
        ),
    )

    # 9. Sample WhatsApp Alert Logs (Explicitly Demo/Simulated)
    alerts = [
        (
            "Cold_Chain_Failure",
            "Critical",
            store_ids["STR-03"],
            "refrigerators",
            fridge_map["FRG-03"][0],
            "+919876543210",
            "[DEMO ALERT] CRITICAL: FRG-03 at MedCare South Care reached 12.6°C (Safe: 2.0°C–8.0°C). Inspect vaccine/insulin unit immediately.",
            "Demo/Simulated",
            "Simulated",
            "Simulated locally in Demo Mode (no external WhatsApp API call made).",
            0,
            _rel_datetime(-6),
        ),
        (
            "Cold_Chain_Low",
            "Warning",
            store_ids["STR-05"],
            "refrigerators",
            fridge_map["FRG-05"][0],
            "+919876543210",
            "[DEMO ALERT] LOW TEMP WARNING: FRG-05 at MedCare West Clinic dropped to 1.4°C (Risk of vaccine freezing).",
            "Demo/Simulated",
            "Simulated",
            "Simulated locally in Demo Mode (no external WhatsApp API call made).",
            0,
            _rel_datetime(-12),
        ),
        (
            "Critical_Expiry",
            "Critical",
            store_ids["STR-01"],
            "inventory",
            1,
            "+919876543210",
            "[DEMO ALERT] CRITICAL EXPIRY: Augmentin 625 Duo (Batch AUG-2601A, Qty 140) at MedCare Central Pharmacy expires in 5 days.",
            "Demo/Simulated",
            "Simulated",
            "Simulated locally in Demo Mode (no external WhatsApp API call made).",
            0,
            _rel_datetime(-4),
        ),
        (
            "Transfer_Request",
            "Info",
            store_ids["STR-01"],
            "transfer_requests",
            req1_id,
            "+919876543210",
            "[DEMO ALERT] TRANSFER PENDING: TRF-2026-001 requests 40 units of Atorva 20mg from MedCare Central to MedCare North Hub.",
            "Demo/Simulated",
            "Simulated",
            "Simulated locally in Demo Mode (no external WhatsApp API call made).",
            1,
            _rel_datetime(-5),
        ),
    ]
    conn.executemany(
        """
        INSERT INTO alerts (
            alert_type, severity, store_id, reference_table, reference_id,
            recipient_phone, message_body, delivery_mode, delivery_status,
            provider_response, is_acknowledged, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        alerts,
    )
