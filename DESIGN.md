# Solution & System Design Documentation

## 1. How the Software Solves Each Client Problem
| Client Problem | Implemented Software Solution |
| :--- | :--- |
| **~₹1.2L monthly expiry loss across 5 stores** | Centralized Near-Expiry Board groups every batch into Critical (≤7d), High (≤30d), Medium (≤60d), and Upcoming (≤90d) tiers with INR cost exposure. |
| **Duplicate orders & idle excess stock** | FEFO Transfer Engine automatically detects stores holding excess near-expiry units and pairs them with stores below `reorder_level`. |
| **No cross-store visibility / memory-based records** | Unified SQLite relational database stores batch-level inventory across all 5 branches with instant search and filtering. |
| **Billing software exports only CSV** | `utils/csv_import.py` parses billing CSVs, validates store codes, prices, quantities, and expiry dates, and flags row-level errors. |
| **₹80,000 cold-chain failure risk (2°C–8°C)** | `modules/cold_chain.py` evaluates every reading against `2.0°C–8.0°C`, distinguishes High/Low/Failure warnings, and logs unsafe history. |
| **Owner wants WhatsApp alerts & weekly reports** | `modules/whatsapp_alerts.py` dispatches/simulates alerts on threshold breaches; `modules/weekly_reports.py` exports CSV and PDF summaries. |

---

## 2. System Architecture Diagram

```mermaid
flowchart TB
    subgraph ClientInputs["External Inputs & Users"]
        CSV["Billing Software CSV Exports"]
        TempCSV["Cold-Chain Logger CSV / Simulator"]
        Staff["Store Managers & Chain Owner (Browser)"]
    end

    subgraph Presentation["Frontend Layer (Streamlit App - app.py)"]
        M1["Dashboard"]
        M2["Inventory & CSV Import"]
        M3["Near-Expiry Board"]
        M4["FEFO Stock Transfers"]
        M5["Cold-Chain Monitor"]
        M6["WhatsApp Alerts"]
        M7["Weekly Reports"]
    end

    subgraph BusinessLogic["Core Logic & Utilities (utils/)"]
        VAL["validation.py (Date, Qty, Transfer & Temp Rules)"]
        CALC["calculations.py (INR Format, Expiry Buckets, FEFO)"]
        IMP["csv_import.py (Billing & Sensor CSV Parsers)"]
    end

    subgraph DataLayer["Persistence & Outputs"]
        DB[("SQLite Database (11 Tables)")]
        REP["Weekly CSV & ReportLab PDF (reports/)"]
        WA["WhatsApp Cloud API / Twilio / Demo Mode"]
    end

    Staff --> Presentation
    CSV --> M2 --> IMP --> VAL --> DB
    TempCSV --> M5 --> IMP
    Presentation --> BusinessLogic --> DB
    M6 --> WA
    M7 --> REP
```

---

## 3. Application Workflow Diagram

```mermaid
flowchart LR
    Start(["Start App / Init SQLite DB"]) --> Load["Load 5 Stores & Synthetic/Live Data"]
    Load --> Nav{"Select Module"}
    Nav --> Dash["Executive Dashboard (KPIs & Charts)"]
    Nav --> Inv["Inventory CRUD & Billing CSV Import"]
    Nav --> Exp["Near-Expiry Board (<=7d, 30d, 60d, 90d, Expired)"]
    Nav --> Trf["FEFO Transfer Requests & Approvals"]
    Nav --> Cold["Cold-Chain 2°C–8°C Monitor & Simulator"]
    Nav --> Alert["WhatsApp Alert Dispatcher (Demo / Live)"]
    Nav --> Rep["Generate & Download Weekly CSV/PDF"]
```

---

## 4. Database Entity-Relationship (ER) Diagram (11 Tables)

```mermaid
erDiagram
    STORES ||--o{ INVENTORY : stocks
    SUPPLIERS ||--o{ INVENTORY : supplies
    MEDICINES ||--o{ INVENTORY : cataloged_in
    STORES ||--o{ REFRIGERATORS : operates
    REFRIGERATORS ||--o{ TEMPERATURE_LOGS : records
    STORES ||--o{ TEMPERATURE_LOGS : located_at
    STORES ||--o{ USERS : employs
    STORES ||--o{ ALERTS : triggers_for
    MEDICINES ||--o{ TRANSFER_REQUESTS : requested_for
    INVENTORY ||--o{ TRANSFER_REQUESTS : sourced_from
    STORES ||--o{ TRANSFER_REQUESTS : source_and_dest
    TRANSFER_REQUESTS ||--o{ TRANSFER_HISTORY : audited_by

    STORES {
        int id PK
        text store_code UK
        text store_name
        text location
        text manager_name
    }
    MEDICINES {
        int id PK
        text medicine_code UK
        text medicine_name
        text category
        int requires_cold_chain
    }
    SUPPLIERS {
        int id PK
        text supplier_code UK
        text supplier_name
        text phone
    }
    INVENTORY {
        int id PK
        int store_id FK
        int medicine_id FK
        int supplier_id FK
        text batch_number
        int quantity
        real purchase_price
        real selling_price
        text expiry_date
    }
    TRANSFER_REQUESTS {
        int id PK
        text request_code UK
        int source_store_id FK
        int destination_store_id FK
        int source_inventory_id FK
        int requested_quantity
        text status
    }
    TRANSFER_HISTORY {
        int id PK
        int transfer_request_id FK
        int quantity_transferred
        real value_saved
        text action
    }
    REFRIGERATORS {
        int id PK
        text fridge_code UK
        int store_id FK
        real min_safe_temp
        real max_safe_temp
        text status
    }
    TEMPERATURE_LOGS {
        int id PK
        int refrigerator_id FK
        int store_id FK
        real temperature_c
        text status
        text source_type
        int is_simulated
    }
    ALERTS {
        int id PK
        text alert_type
        text severity
        int store_id FK
        text delivery_mode
        text delivery_status
    }
    USERS {
        int id PK
        text username UK
        text role
        int store_id FK
    }
    WEEKLY_REPORTS {
        int id PK
        text report_code UK
        real total_inventory_value
        int near_expiry_count
        int cold_chain_violations
        text csv_path
        text pdf_path
    }
```

---

## 5. Module-by-Module Operational Workflows

### A. Inventory Management & CSV Import Workflow
1. User selects a store or uploads a billing software `.csv` file.
2. `import_inventory_csv()` checks required headers (`store_code`, `medicine_name`, `category`, `batch_number`, `quantity`, `expiry_date`, `purchase_price`, `selling_price`, `supplier_name`).
3. Each row is validated for positive prices, non-negative integer quantity, valid store code, and valid ISO/standard date.
4. Valid rows are upserted into `inventory` (`(store_id, medicine_id, batch_number)` uniqueness); invalid rows are skipped and surfaced in an error report without corrupting database state.

### B. Expiry Tracking Workflow
1. `days_until_expiry()` computes `expiry_date - today`.
2. Batches are classified deterministically:
   - `< 0` days → **Expired** (quarantined; transfer blocked)
   - `0–7` days → **Critical**
   - `8–30` days → **High**
   - `31–60` days → **Medium**
   - `61–90` days → **Upcoming**
   - `> 90` days → **Safe**
3. Financial loss exposure per batch is calculated as `quantity × purchase_price`.

### C. FEFO Stock Transfer Workflow
```mermaid
flowchart TD
    A["Scan Active Inventory"] --> B{"days_to_expiry >= 0 AND <= 60?"}
    B -- No --> X["Exclude (Never transfer Expired stock)"]
    B -- Yes --> C{"quantity > reorder_level?"}
    C -- Yes --> D["Sort Candidates FEFO (Earliest Expiry First)"]
    D --> E["Find Stores with total_qty < reorder_level"]
    E --> F["Recommend min(excess_qty, needed_qty)"]
    F --> G["Create Pending Request (Block Duplicates & Over-Qty)"]
    G --> H{"Owner Decision"}
    H -- Approve --> I["Atomic SQLite Tx: Deduct Source + Credit Dest + Log History"]
    H -- Reject --> J["Mark Rejected + Log History"]
```

### D. Cold-Chain Monitoring Workflow
1. Each store refrigerator enforces `min_safe_temp = 2.0°C` and `max_safe_temp = 8.0°C`.
2. Incoming readings (from the built-in **Simulator**, **Manual Entry**, or **CSV Logger Import**) are evaluated by `classify_temperature()`:
   - `2.0°C ≤ T ≤ 8.0°C` → **Normal**
   - `T ≥ 12.0°C` or `T ≤ 0.0°C` → **Failure Warning**
   - `8.0°C < T < 12.0°C` → **High Temp Warning**
   - `0.0°C < T < 2.0°C` → **Low Temp Warning**
3. Any reading outside `2.0°C–8.0°C` automatically updates the refrigerator status and dispatches a WhatsApp alert.

### E. WhatsApp Alert & Weekly Reporting Workflows
- **WhatsApp Alerts:** Reads `WHATSAPP_MODE` from environment variables (`.env`). If credentials are absent or `demo` is active, alerts are persisted to the `alerts` table with `delivery_mode='Demo/Simulated'` and `delivery_status='Simulated'`.
- **Weekly Reports:** `compile_weekly_report_data()` aggregates store stock, expiry exposure, completed/pending transfers, cold-chain violations, and prioritized actions, then writes both UTF-8 CSV and multi-table ReportLab PDF files to `reports/` and records metadata in `weekly_reports`.
