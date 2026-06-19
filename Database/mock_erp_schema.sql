-- ============================================================================
-- MOCK ERP DATABASE SCHEMA FOR INVOICE VALIDATION (Agent 2)
-- ============================================================================
-- This schema provides the "ERP context" that Agent 2 validates against
-- SQLite compatible

-- 1. VENDORS (Supplier Master)
-- ============================================================================
CREATE TABLE vendors (
    vendor_id INTEGER PRIMARY KEY AUTOINCREMENT,
    vendor_code VARCHAR(50) UNIQUE NOT NULL,
    vendor_name VARCHAR(255) NOT NULL,
    payment_terms VARCHAR(50),  -- NET_30, NET_60, NET_90, COD
    status VARCHAR(50),  -- APPROVED, BLOCKED, INACTIVE
    country VARCHAR(100),
    gst_registration_number VARCHAR(50),  -- For GST validation
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. PURCHASE ORDERS (PO Master)
-- ============================================================================
CREATE TABLE purchase_orders (
    po_id INTEGER PRIMARY KEY AUTOINCREMENT,
    po_number VARCHAR(50) UNIQUE NOT NULL,
    vendor_id INTEGER NOT NULL,
    po_date DATE,
    po_amount FLOAT,
    currency VARCHAR(10) DEFAULT 'INR',
    status VARCHAR(50),  -- OPEN, PARTIALLY_RECEIVED, FULLY_RECEIVED, CLOSED, CANCELLED
    approval_status VARCHAR(50),  -- APPROVED, PENDING, REJECTED
    cost_center_id INTEGER,
    gl_code VARCHAR(50),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (vendor_id) REFERENCES vendors(vendor_id),
    FOREIGN KEY (cost_center_id) REFERENCES cost_centers(cost_center_id)
);

-- 3. INVOICES (Received Invoices - for duplicate detection)
-- ============================================================================
CREATE TABLE invoices (
    invoice_id INTEGER PRIMARY KEY AUTOINCREMENT,
    vendor_id INTEGER NOT NULL,
    invoice_number VARCHAR(50),
    invoice_date DATE,
    invoice_amount FLOAT,
    currency VARCHAR(10) DEFAULT 'INR',
    po_number VARCHAR(50),
    file_name VARCHAR(255),              -- Original uploaded file name
    file_path VARCHAR(500),              -- Path to stored file on disk
    status VARCHAR(50),  -- RECEIVED, EXTRACTED, VALIDATED, FLAGGED, APPROVED, POSTED, REJECTED
    extraction_status VARCHAR(50),  -- SUCCESS, REJECTED
    approval_status VARCHAR(50),  -- PENDING, APPROVED, REJECTED
    validation_flags TEXT,               -- JSON string with per-check results from Agent 2
    validated_at TIMESTAMP,              -- When validation completed
    approved_at TIMESTAMP,               -- When invoice was approved
    posted_at TIMESTAMP,                 -- When invoice was posted to ERP
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (vendor_id) REFERENCES vendors(vendor_id),
    FOREIGN KEY (po_number) REFERENCES purchase_orders(po_number)
);

-- 4. GL CODES (Chart of Accounts)
-- ============================================================================
CREATE TABLE gl_codes (
    gl_code VARCHAR(50) PRIMARY KEY,
    gl_description VARCHAR(255),
    account_type VARCHAR(50),  -- ASSET, LIABILITY, EQUITY, REVENUE, EXPENSE
    is_active BOOLEAN DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 5. COST CENTERS (Departments / Cost Allocation)
-- ============================================================================
CREATE TABLE cost_centers (
    cost_center_id INTEGER PRIMARY KEY AUTOINCREMENT,
    cost_center_code VARCHAR(50) UNIQUE NOT NULL,
    cost_center_name VARCHAR(255),
    manager_name VARCHAR(100),
    budget FLOAT,
    spent FLOAT DEFAULT 0,
    currency VARCHAR(10) DEFAULT 'INR',
    fiscal_year INTEGER,
    is_active BOOLEAN DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 6. LINE ITEMS (for detailed PO matching)
-- ============================================================================
CREATE TABLE po_line_items (
    line_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
    po_id INTEGER NOT NULL,
    line_number INTEGER,
    product_description VARCHAR(255),
    quantity FLOAT,
    unit_price FLOAT,
    line_total FLOAT,
    gl_code VARCHAR(50),
    FOREIGN KEY (po_id) REFERENCES purchase_orders(po_id),
    FOREIGN KEY (gl_code) REFERENCES gl_codes(gl_code)
);

-- 7. INVOICE LINE ITEMS (from extracted data - for matching)
-- ============================================================================
CREATE TABLE invoice_line_items (
    invoice_line_id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL,
    line_number INTEGER,
    product_description VARCHAR(255),
    quantity FLOAT,
    unit_price FLOAT,
    line_total FLOAT,
    matched_po_line_id INTEGER,
    FOREIGN KEY (invoice_id) REFERENCES invoices(invoice_id),
    FOREIGN KEY (matched_po_line_id) REFERENCES po_line_items(line_item_id)
);

-- 8. PAYMENT TERMS (Reference Data)
-- ============================================================================
CREATE TABLE payment_terms (
    term_code VARCHAR(50) PRIMARY KEY,
    term_name VARCHAR(100),
    days INTEGER,
    discount_percent FLOAT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 9. EXTRACTED INVOICES (From Agent 1 - stored for workflow)
-- ============================================================================
CREATE TABLE extracted_invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL,
    extracted_json TEXT NOT NULL,  -- Full JSON from Agent 1
    overall_confidence FLOAT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (invoice_id) REFERENCES invoices(invoice_id)
);

-- 10. VALIDATION RULES (for Agent 2 logic)
-- ============================================================================
CREATE TABLE validation_rules (
    rule_id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_name VARCHAR(100),
    rule_description VARCHAR(255),
    rule_type VARCHAR(50),  -- AMOUNT_VARIANCE, VENDOR_CHECK, PO_MATCH, DUPLICATE, GST, MATH
    threshold_value FLOAT,  -- e.g., for variance: 5 means 5% tolerance
    is_mandatory BOOLEAN DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- INDEXES FOR PERFORMANCE
-- ============================================================================
CREATE INDEX idx_vendor_code ON vendors(vendor_code);
CREATE INDEX idx_po_number ON purchase_orders(po_number);
CREATE INDEX idx_invoice_number ON invoices(invoice_number);
CREATE INDEX idx_invoice_vendor ON invoices(vendor_id);
CREATE INDEX idx_invoice_po ON invoices(po_number);
CREATE INDEX idx_invoice_status ON invoices(status);
CREATE INDEX idx_invoice_date ON invoices(invoice_date);
