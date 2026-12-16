# Smart Pharmacy Inventory Management, Near-Expiry Tracking & Cold-Chain Monitoring System

A centralized, web-based pharmacy operations dashboard built for a **5-store retail pharmacy chain** to reduce medicine expiry wastage, automate **FEFO (First Expiry, First Out)** inter-store stock transfers, monitor vaccine/insulin cold-chain storage (**2°C–8°C**), dispatch configurable **WhatsApp alerts**, and generate weekly **CSV & PDF executive reports**.

---

## 1. Problem Statement & Business Impact
The client operates 5 pharmacy stores using standalone billing software that only exports CSV files and lacks cross-store visibility:
- **Monthly Expiry Loss:** ~**₹1,20,000 / month** across the 5 stores.
- **Annual Expiry Loss:** `₹1,20,000 × 12` = **₹14,40,000 / year**.
- **Cold-Chain Failure Loss:** **₹80,000** lost in a single summer refrigerator outage affecting vaccines and insulin.
- **50% Expiry Reduction Target:** `₹1,20,000 × 50%` = **₹60,000 / month** (**₹7,20,000 / year**) potential savings.

For full client analysis, one-page proposal, architecture diagrams, and demo narration, see:
- [Client Problem Document (problem.md)](problem.md)
- [One-Page Client Proposal (proposal.md)](proposal.md)
- [System Architecture & ER Design (DESIGN.md)](DESIGN.md)
- [2-Minute Demo Script (DEMO_SCRIPT.md)](DEMO_SCRIPT.md)

---

## 2. Implemented Features
1. **Executive Dashboard (`modules/dashboard.py`)**: 5-store KPIs, total inventory value, near-expiry & expired exposure, urgent FEFO transfer count, cold-chain safety summary, transparent financial calculations, and interactive Plotly charts.
2. **Multi-Store Inventory & CSV Import (`modules/inventory.py`, `utils/csv_import.py`)**: Full batch-level CRUD across all 5 stores, search & multi-filter, and billing software CSV validation with row-level error reporting.
3. **Near-Expiry Tracking Board (`modules/expiry_tracking.py`)**: Color-coded urgency tiers—**Critical (≤7 days)**, **High (≤30 days)**, **Medium (≤60 days)**, **Upcoming (≤90 days)**, and **Expired** quarantine (expired stock is strictly blocked from transfers).
4. **Inter-Store Stock Transfers (`modules/stock_transfer.py`)**: FEFO recommendation engine matching near-expiry excess with branch shortages, request creation, owner approval/rejection, atomic stock updates, transfer history audit log, and duplicate/over-quantity/expired guards.
5. **Cold-Chain Monitoring (`modules/cold_chain.py`)**: Enforces **2°C–8°C** safe range across 5 refrigerators with **High Temp Warning (>8°C)**, **Low Temp Warning (<2°C)**, and **Failure Warning (≥12°C or ≤0°C)**, interactive Plotly trend chart, clearly labelled **Temperature Simulator**, manual entry, and CSV logger import.
6. **WhatsApp Alert System (`modules/whatsapp_alerts.py`)**: Supports **Demo/Simulated Mode** (default for evaluation), **Meta WhatsApp Cloud API**, and **Twilio WhatsApp API** via environment variables, plus an auditable notification history log.
7. **Weekly Executive Reports (`modules/weekly_reports.py`)**: Compiles store-wise stock, near-expiry/expired exposure, transfers, cold-chain violations, and recommended actions into downloadable **CSV** and **ReportLab PDF** files.

---

## 3. Technologies Used
- **Frontend:** Streamlit (`>=1.38.0`)
- **Backend:** Python (`3.14` verified; compatible with `3.10+`)
- **Database:** SQLite (`11` normalized tables with foreign keys and constraints)
- **Data Processing & CSV:** Pandas
- **Charts & Visualization:** Plotly
- **PDF Generation:** ReportLab
- **WhatsApp Integration:** Configurable HTTP integration (`requests` + `python-dotenv`)
- **Testing:** Pytest

---

## 4. Folder Structure
```text
Task 32/
├── app.py                      # Main Streamlit application & sidebar navigation
├── requirements.txt            # Python dependencies
├── README.md                   # Setup, user guide & documentation
├── problem.md                  # Client problem statement & financial calculations
├── proposal.md                 # One-page client proposal
├── DESIGN.md                   # Architecture, workflow & database ER diagrams
├── DEMO_SCRIPT.md              # 2-minute video demonstration script
├── .env.example                # Safe environment variable template (no secrets)
├── .gitignore                  # Excludes venv, .env, *.db, generated reports
├── database/
│   ├── database.py             # SQLite connection, initialization & query helpers
│   ├── schema.sql              # 11-table relational schema
│   └── sample_data.py          # Clearly labelled synthetic sample data seeder
├── modules/
│   ├── dashboard.py            # Module 1: Executive Dashboard
│   ├── inventory.py            # Module 2: Multi-Store Inventory & CSV UI
│   ├── expiry_tracking.py      # Module 3: Near-Expiry Tracking Board
│   ├── stock_transfer.py       # Module 4: FEFO Inter-Store Transfers
│   ├── cold_chain.py           # Module 5: Cold-Chain Monitoring (2°C–8°C)
│   ├── whatsapp_alerts.py      # Module 6: WhatsApp Alert Gateway & Logs
│   └── weekly_reports.py       # Module 7: Weekly CSV & PDF Report Generator
├── utils/
│   ├── calculations.py         # INR formatting, expiry buckets & FEFO engine
│   ├── csv_import.py           # Validated billing & sensor CSV importers
│   └── validation.py           # Input, transfer & temperature threshold rules
├── data/
│   ├── sample_inventory.csv    # Sample billing software CSV export
│   └── sample_temperature.csv  # Sample cold-chain logger CSV export
├── tests/
│   ├── test_inventory.py       # Inventory CRUD, 5 stores & CSV tests
│   ├── test_expiry.py          # Expiry tier & financial calculation tests
│   ├── test_transfers.py       # FEFO & transfer safety guardrail tests
│   └── test_cold_chain.py      # Cold-chain, WhatsApp demo & PDF report tests
├── reports/
│   └── .gitkeep                # Saved CSV & PDF weekly reports output folder
└── screenshots/
    └── .gitkeep                # 8 captured UI screenshots
```

---

## 5. Installation & Setup (Windows PowerShell)

Open **Windows PowerShell** inside the `Task 32` folder:

```powershell
# 1. Create a Python virtual environment
python -m venv venv

# 2. Activate the virtual environment
venv\Scripts\activate

# 3. Install required packages
pip install -r requirements.txt

# 4. (Optional) Configure environment variables for live WhatsApp API
copy .env.example .env

# 5. Initialize SQLite database with synthetic sample data (also runs automatically on app startup)
python -c "from database.database import init_db; print(init_db())"

# 6. Run the Streamlit web application
streamlit run app.py
```

The dashboard opens in your browser at `http://localhost:8501`.

---

## 6. How to Use Key Workflows

### Importing Billing CSV Files
1. Open **2. Multi-Store Inventory & CSV** → **Import Billing CSV**.
2. Download `data/sample_inventory.csv` as a reference template.
3. Upload your billing CSV (`store_code`, `medicine_name`, `category`, `batch_number`, `quantity`, `expiry_date`, `purchase_price`, `selling_price`, `supplier_name`).
4. Click **Validate & Import CSV**. Valid rows are saved to SQLite; invalid rows are skipped and shown in an error table.

### Configuring WhatsApp Alerts
- **Demo Mode (Default):** Works out-of-the-box with zero API keys. Alerts are saved in SQLite with status `Simulated` and mode `Demo/Simulated`.
- **Live Mode:** Copy `.env.example` to `.env` and set `WHATSAPP_MODE=whatsapp_cloud` (with Meta Cloud API token & phone ID) or `WHATSAPP_MODE=twilio` (with Twilio SID, auth token & WhatsApp sender). Never commit `.env` to Git.

### Generating Weekly Reports
1. Open **7. Weekly Executive Reports**.
2. Click **Generate & Save Weekly Report (CSV + PDF)**.
3. Download either the `.csv` or `.pdf` file directly from the dashboard (files are also saved under `reports/`).

---

## 7. Running Automated Tests
Run the full `pytest` suite from inside `Task 32`:

```powershell
venv\Scripts\python.exe -m pytest -v
```

**Verified Test Results:**
- **14 / 14 tests passed** across:
  - `tests/test_inventory.py` (4 tests: 5-store seeding & persistence, batch CRUD, valid CSV import, invalid CSV error handling)
  - `tests/test_expiry.py` (3 tests: expiry buckets, transparent client financial formulas & INR formatting, critical identification & expired transfer block)
  - `tests/test_transfers.py` (3 tests: FEFO sorting, blocking expired/same-store/over-qty/duplicate transfers, atomic approval stock updates)
  - `tests/test_cold_chain.py` (4 tests: 2°C–8°C threshold classification, unsafe temperature triggering simulated WhatsApp alerts, CSV temperature import, Demo mode & weekly CSV/PDF generation)

---

## 8. Synthetic Sample Data Notice
All initial stores (`STR-01` to `STR-05`), suppliers, medicine batches, transfer requests, refrigerator readings, and simulated WhatsApp logs generated by `database/sample_data.py` and `data/*.csv` are **synthetic sample data** created exclusively for testing and evaluation. Expiry dates are computed dynamically relative to the current date so all urgency tiers (Expired, Critical, High, Medium, Upcoming, Safe) remain populated regardless of when the evaluator runs the project.

---

## 9. Application Screenshots
All screenshots are saved in [screenshots/](screenshots/):

| Module | Screenshot |
| :--- | :--- |
| **1. Main Executive Dashboard** | [01_main_dashboard.png](screenshots/01_main_dashboard.png) |
| **2. Five-Store Inventory Management** | [02_five_store_inventory.png](screenshots/02_five_store_inventory.png) |
| **3. Near-Expiry Tracking Board** | [03_near_expiry_board.png](screenshots/03_near_expiry_board.png) |
| **4. Inter-Store Transfer Workflow** | [04_transfer_workflow.png](screenshots/04_transfer_workflow.png) |
| **5. Cold-Chain Monitoring (2°C–8°C)** | [05_cold_chain_monitoring.png](screenshots/05_cold_chain_monitoring.png) |
| **6. WhatsApp Alert Demonstration** | [06_whatsapp_alerts.png](screenshots/06_whatsapp_alerts.png) |
| **7. Weekly Executive Reports** | [07_weekly_reports.png](screenshots/07_weekly_reports.png) |
| **8. Billing CSV Import** | [08_csv_import.png](screenshots/08_csv_import.png) |

---

## 10. Known Limitations & Future Improvements
- **No Physical IoT Hardware Connected:** Cold-chain monitoring currently relies on the built-in temperature simulator, manual thermometer entries, and CSV data-logger imports. Connecting real Wi-Fi/BLE probes (e.g., MQTT/HTTP webhook ingestion) is recommended for 24/7 unattended monitoring.
- **WhatsApp Demo Mode by Default:** Live WhatsApp delivery requires valid Meta Cloud API or Twilio credentials in `.env`.
- **Single-User Local Auth:** Currently designed as an internal owner/manager console; role-based authentication (`users` table is already modeled in SQLite) can be enforced in a future multi-branch cloud deployment.
- **Automated Cron Scheduling:** Weekly reports are generated on demand from the dashboard; adding a scheduled task (Windows Task Scheduler / cron) can automate Monday-morning report delivery.
