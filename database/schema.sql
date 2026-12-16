-- Smart Pharmacy Inventory Management, Near-Expiry Tracking & Cold-Chain Monitoring System
-- SQLite Database Schema (11 Core Tables)

PRAGMA foreign_keys = ON;

-- 1. Stores
CREATE TABLE IF NOT EXISTS stores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    store_code TEXT NOT NULL UNIQUE,
    store_name TEXT NOT NULL,
    location TEXT NOT NULL,
    city TEXT NOT NULL,
    manager_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 2. Suppliers
CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_code TEXT NOT NULL UNIQUE,
    supplier_name TEXT NOT NULL,
    contact_person TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT,
    address TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 3. Medicines
CREATE TABLE IF NOT EXISTS medicines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    medicine_code TEXT NOT NULL UNIQUE,
    medicine_name TEXT NOT NULL,
    generic_name TEXT,
    category TEXT NOT NULL,
    manufacturer TEXT,
    requires_cold_chain INTEGER NOT NULL DEFAULT 0 CHECK (requires_cold_chain IN (0, 1)),
    unit_type TEXT NOT NULL DEFAULT 'Strip',
    min_stock_level INTEGER NOT NULL DEFAULT 20 CHECK (min_stock_level >= 0),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 4. Inventory (Batch-level stock per store)
CREATE TABLE IF NOT EXISTS inventory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    store_id INTEGER NOT NULL,
    medicine_id INTEGER NOT NULL,
    supplier_id INTEGER NOT NULL,
    batch_number TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity >= 0),
    reorder_level INTEGER NOT NULL DEFAULT 20 CHECK (reorder_level >= 0),
    purchase_price REAL NOT NULL CHECK (purchase_price >= 0),
    selling_price REAL NOT NULL CHECK (selling_price >= 0),
    expiry_date TEXT NOT NULL,
    received_date TEXT NOT NULL DEFAULT (date('now', 'localtime')),
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (store_id) REFERENCES stores(id) ON DELETE RESTRICT,
    FOREIGN KEY (medicine_id) REFERENCES medicines(id) ON DELETE RESTRICT,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(id) ON DELETE RESTRICT,
    UNIQUE (store_id, medicine_id, batch_number)
);

-- 5. Transfer Requests
CREATE TABLE IF NOT EXISTS transfer_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_code TEXT NOT NULL UNIQUE,
    medicine_id INTEGER NOT NULL,
    batch_number TEXT NOT NULL,
    source_store_id INTEGER NOT NULL,
    destination_store_id INTEGER NOT NULL,
    source_inventory_id INTEGER NOT NULL,
    requested_quantity INTEGER NOT NULL CHECK (requested_quantity > 0),
    available_at_request INTEGER NOT NULL CHECK (available_at_request >= 0),
    expiry_date TEXT NOT NULL,
    priority_level TEXT NOT NULL DEFAULT 'High' CHECK (priority_level IN ('Critical', 'High', 'Medium', 'Upcoming', 'Normal')),
    reason TEXT,
    status TEXT NOT NULL DEFAULT 'Pending' CHECK (status IN ('Pending', 'Approved', 'Rejected', 'Cancelled')),
    requested_by TEXT NOT NULL DEFAULT 'Store Manager',
    reviewed_by TEXT,
    review_notes TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    reviewed_at TEXT,
    FOREIGN KEY (medicine_id) REFERENCES medicines(id) ON DELETE RESTRICT,
    FOREIGN KEY (source_store_id) REFERENCES stores(id) ON DELETE RESTRICT,
    FOREIGN KEY (destination_store_id) REFERENCES stores(id) ON DELETE RESTRICT,
    FOREIGN KEY (source_inventory_id) REFERENCES inventory(id) ON DELETE RESTRICT,
    CHECK (source_store_id != destination_store_id)
);

-- 6. Transfer History
CREATE TABLE IF NOT EXISTS transfer_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transfer_request_id INTEGER NOT NULL,
    medicine_id INTEGER NOT NULL,
    batch_number TEXT NOT NULL,
    source_store_id INTEGER NOT NULL,
    destination_store_id INTEGER NOT NULL,
    quantity_transferred INTEGER NOT NULL CHECK (quantity_transferred >= 0),
    unit_purchase_price REAL NOT NULL DEFAULT 0 CHECK (unit_purchase_price >= 0),
    value_saved REAL NOT NULL DEFAULT 0 CHECK (value_saved >= 0),
    expiry_date TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('Requested', 'Approved', 'Rejected', 'Cancelled')),
    performed_by TEXT NOT NULL,
    notes TEXT,
    transferred_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (transfer_request_id) REFERENCES transfer_requests(id) ON DELETE CASCADE,
    FOREIGN KEY (medicine_id) REFERENCES medicines(id) ON DELETE RESTRICT,
    FOREIGN KEY (source_store_id) REFERENCES stores(id) ON DELETE RESTRICT,
    FOREIGN KEY (destination_store_id) REFERENCES stores(id) ON DELETE RESTRICT
);

-- 7. Refrigerators
CREATE TABLE IF NOT EXISTS refrigerators (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fridge_code TEXT NOT NULL UNIQUE,
    store_id INTEGER NOT NULL,
    unit_name TEXT NOT NULL,
    model_name TEXT,
    min_safe_temp REAL NOT NULL DEFAULT 2.0,
    max_safe_temp REAL NOT NULL DEFAULT 8.0,
    status TEXT NOT NULL DEFAULT 'Normal' CHECK (status IN ('Normal', 'High Temp Warning', 'Low Temp Warning', 'Failure Warning', 'Offline')),
    last_checked_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (store_id) REFERENCES stores(id) ON DELETE RESTRICT,
    CHECK (min_safe_temp < max_safe_temp)
);

-- 8. Temperature Logs
CREATE TABLE IF NOT EXISTS temperature_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    refrigerator_id INTEGER NOT NULL,
    store_id INTEGER NOT NULL,
    temperature_c REAL NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('Normal', 'High Temp Warning', 'Low Temp Warning', 'Failure Warning')),
    source_type TEXT NOT NULL DEFAULT 'Simulator' CHECK (source_type IN ('Simulator', 'CSV_Import', 'Manual_Entry')),
    is_simulated INTEGER NOT NULL DEFAULT 1 CHECK (is_simulated IN (0, 1)),
    recorded_by TEXT NOT NULL DEFAULT 'System Simulator',
    notes TEXT,
    recorded_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (refrigerator_id) REFERENCES refrigerators(id) ON DELETE CASCADE,
    FOREIGN KEY (store_id) REFERENCES stores(id) ON DELETE RESTRICT
);

-- 9. Alerts (WhatsApp Notification History)
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_type TEXT NOT NULL CHECK (alert_type IN ('Near_Expiry', 'Critical_Expiry', 'Transfer_Request', 'Cold_Chain_High', 'Cold_Chain_Low', 'Cold_Chain_Failure', 'System_Test')),
    severity TEXT NOT NULL DEFAULT 'Warning' CHECK (severity IN ('Info', 'Warning', 'Critical')),
    store_id INTEGER,
    reference_table TEXT,
    reference_id INTEGER,
    recipient_phone TEXT NOT NULL,
    message_body TEXT NOT NULL,
    delivery_mode TEXT NOT NULL CHECK (delivery_mode IN ('Demo/Simulated', 'WhatsApp Cloud API', 'Twilio WhatsApp')),
    delivery_status TEXT NOT NULL CHECK (delivery_status IN ('Simulated', 'Sent', 'Failed')),
    provider_response TEXT,
    is_acknowledged INTEGER NOT NULL DEFAULT 0 CHECK (is_acknowledged IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (store_id) REFERENCES stores(id) ON DELETE SET NULL
);

-- 10. Users
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('Owner', 'Chain Manager', 'Store Manager', 'Pharmacist')),
    store_id INTEGER,
    phone TEXT NOT NULL,
    email TEXT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (store_id) REFERENCES stores(id) ON DELETE SET NULL
);

-- 11. Weekly Reports
CREATE TABLE IF NOT EXISTS weekly_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_code TEXT NOT NULL UNIQUE,
    report_period_start TEXT NOT NULL,
    report_period_end TEXT NOT NULL,
    total_stores INTEGER NOT NULL,
    total_inventory_units INTEGER NOT NULL,
    total_inventory_value REAL NOT NULL,
    near_expiry_count INTEGER NOT NULL,
    expired_count INTEGER NOT NULL,
    transfers_completed INTEGER NOT NULL,
    pending_transfers INTEGER NOT NULL,
    cold_chain_violations INTEGER NOT NULL,
    estimated_monthly_loss REAL NOT NULL,
    estimated_savings REAL NOT NULL,
    csv_path TEXT,
    pdf_path TEXT,
    summary_json TEXT,
    generated_by TEXT NOT NULL DEFAULT 'Chain Owner',
    generated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Helpful Indexes for Query Performance
CREATE INDEX IF NOT EXISTS idx_inventory_store ON inventory(store_id);
CREATE INDEX IF NOT EXISTS idx_inventory_medicine ON inventory(medicine_id);
CREATE INDEX IF NOT EXISTS idx_inventory_expiry ON inventory(expiry_date);
CREATE INDEX IF NOT EXISTS idx_transfer_status ON transfer_requests(status);
CREATE INDEX IF NOT EXISTS idx_temp_logs_fridge_time ON temperature_logs(refrigerator_id, recorded_at);
CREATE INDEX IF NOT EXISTS idx_alerts_created ON alerts(created_at);
