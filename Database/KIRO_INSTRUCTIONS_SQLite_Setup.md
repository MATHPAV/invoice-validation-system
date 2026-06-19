# Instructions for Kiro: Create SQLite Mock ERP Database

## 10 Tables to Create

### **List of Tables:**

| # | Table Name | Purpose | Records |
|---|---|---|---|
| 1 | **vendors** | Supplier master data | 5 |
| 2 | **purchase_orders** | PO master | 25 |
| 3 | **gl_codes** | Chart of accounts (GL) | 8 |
| 4 | **cost_centers** | Department/cost allocation | 5 |
| 5 | **payment_terms** | Reference data (NET_30, NET_60, etc.) | 5 |
| 6 | **po_line_items** | Line-by-line details of POs | ~50 |
| 7 | **invoices** | Received invoices (for duplicate tracking) | 0 initially |
| 8 | **invoice_line_items** | Line-by-line details of invoices | 0 initially |
| 9 | **extracted_invoices** | Agent 1 extraction output (JSON storage) | 0 initially |
| 10 | **validation_rules** | Validation rule definitions | 6 |

---

## Step-by-Step Instructions for Kiro

### **Step 1: Create Empty SQLite Database**

```bash
# In Python
import sqlite3

db_path = "./mock_erp.db"
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

print(f"✓ SQLite database created: {db_path}")
```

### **Step 2: Create Table 1 - vendors**

```sql
CREATE TABLE vendors (
    vendor_id INTEGER PRIMARY KEY AUTOINCREMENT,
    vendor_code VARCHAR(50) UNIQUE NOT NULL,
    vendor_name VARCHAR(255) NOT NULL,
    payment_terms VARCHAR(50),
    status VARCHAR(50),
    country VARCHAR(100),
    gst_registration_number VARCHAR(50),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

**Insert Data:**
```sql
INSERT INTO vendors (vendor_code, vendor_name, payment_terms, status, country, gst_registration_number) VALUES
('VEN001', 'ABC Supplies Inc.', 'NET_30', 'APPROVED', 'India', '18AABCU9603R1Z0'),
('VEN002', 'XYZ Logistics Ltd.', 'NET_60', 'APPROVED', 'India', '18XYZAL0001A1Z5'),
('VEN003', 'Tech Solutions Corp.', 'NET_45', 'APPROVED', 'India', '18TECHS2022A1Z8'),
('VEN004', 'Office Essentials Co.', 'NET_30', 'APPROVED', 'India', '18OFFIC0001A1Z2'),
('VEN005', 'Professional Services Ltd.', 'NET_90', 'APPROVED', 'India', '18PROFE0001A1Z9');
```

**Verify:** `SELECT COUNT(*) FROM vendors;` → Should return `5`

---

### **Step 3: Create Table 2 - purchase_orders**

```sql
CREATE TABLE purchase_orders (
    po_id INTEGER PRIMARY KEY AUTOINCREMENT,
    po_number VARCHAR(50) UNIQUE NOT NULL,
    vendor_id INTEGER NOT NULL,
    po_date DATE,
    po_amount FLOAT,
    currency VARCHAR(10) DEFAULT 'INR',
    status VARCHAR(50),
    approval_status VARCHAR(50),
    cost_center_id INTEGER,
    gl_code VARCHAR(50),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (vendor_id) REFERENCES vendors(vendor_id),
    FOREIGN KEY (cost_center_id) REFERENCES cost_centers(cost_center_id)
);
```

**Insert Data:** (25 rows - see below)

```sql
-- Supplier 1: ABC Supplies Inc. (VEN001) - 5 POs
INSERT INTO purchase_orders (po_number, vendor_id, po_date, po_amount, status, approval_status, cost_center_id, gl_code) VALUES
('PO-0001', 1, '2026-05-01', 5000, 'OPEN', 'APPROVED', 1, '4100'),
('PO-0002', 1, '2026-05-05', 3500, 'OPEN', 'APPROVED', 1, '4100'),
('PO-0003', 1, '2026-05-10', 7200, 'OPEN', 'APPROVED', 3, '4100'),
('PO-0004', 1, '2026-05-15', 4800, 'OPEN', 'APPROVED', 1, '4100'),
('PO-0005', 1, '2026-05-20', 6100, 'OPEN', 'APPROVED', 3, '4100'),

-- Supplier 2: XYZ Logistics Ltd. (VEN002) - 5 POs
('PO-0006', 2, '2026-05-02', 8500, 'OPEN', 'APPROVED', 3, '4500'),
('PO-0007', 2, '2026-05-08', 12000, 'OPEN', 'APPROVED', 3, '4500'),
('PO-0008', 2, '2026-05-12', 6200, 'OPEN', 'APPROVED', 3, '4500'),
('PO-0009', 2, '2026-05-18', 9800, 'OPEN', 'APPROVED', 3, '4500'),
('PO-0010', 2, '2026-05-25', 15000, 'OPEN', 'APPROVED', 3, '4500'),

-- Supplier 3: Tech Solutions Corp. (VEN003) - 5 POs
('PO-0011', 3, '2026-05-03', 25000, 'OPEN', 'APPROVED', 2, '4300'),
('PO-0012', 3, '2026-05-09', 18000, 'OPEN', 'APPROVED', 2, '4300'),
('PO-0013', 3, '2026-05-14', 32000, 'OPEN', 'APPROVED', 2, '4300'),
('PO-0014', 3, '2026-05-21', 22000, 'OPEN', 'APPROVED', 2, '4300'),
('PO-0015', 3, '2026-05-27', 28000, 'OPEN', 'APPROVED', 2, '4300'),

-- Supplier 4: Office Essentials Co. (VEN004) - 5 POs
('PO-0016', 4, '2026-05-04', 4500, 'OPEN', 'APPROVED', 4, '4100'),
('PO-0017', 4, '2026-05-11', 3200, 'OPEN', 'APPROVED', 4, '4100'),
('PO-0018', 4, '2026-05-16', 5600, 'OPEN', 'APPROVED', 1, '4100'),
('PO-0019', 4, '2026-05-22', 2800, 'OPEN', 'APPROVED', 4, '4100'),
('PO-0020', 4, '2026-05-28', 6200, 'OPEN', 'APPROVED', 1, '4100'),

-- Supplier 5: Professional Services Ltd. (VEN005) - 5 POs
('PO-0021', 5, '2026-05-06', 45000, 'OPEN', 'APPROVED', 2, '5000'),
('PO-0022', 5, '2026-05-13', 55000, 'OPEN', 'APPROVED', 2, '5000'),
('PO-0023', 5, '2026-05-19', 38000, 'OPEN', 'APPROVED', 2, '5000'),
('PO-0024', 5, '2026-05-24', 62000, 'OPEN', 'APPROVED', 2, '5000'),
('PO-0025', 5, '2026-05-29', 48000, 'OPEN', 'APPROVED', 2, '5000');
```

**Verify:** `SELECT COUNT(*) FROM purchase_orders;` → Should return `25`

---

### **Step 4: Create Table 3 - gl_codes**

```sql
CREATE TABLE gl_codes (
    gl_code VARCHAR(50) PRIMARY KEY,
    gl_description VARCHAR(255),
    account_type VARCHAR(50),
    is_active BOOLEAN DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

**Insert Data:**
```sql
INSERT INTO gl_codes (gl_code, gl_description, account_type, is_active) VALUES
('4100', 'Office Supplies Expense', 'EXPENSE', 1),
('4200', 'Travel and Meals', 'EXPENSE', 1),
('4300', 'IT Services & Support', 'EXPENSE', 1),
('4400', 'Professional Fees', 'EXPENSE', 1),
('4500', 'Logistics & Shipping', 'EXPENSE', 1),
('4600', 'Maintenance & Repairs', 'EXPENSE', 1),
('5000', 'Consulting Services', 'EXPENSE', 1),
('5100', 'Utilities', 'EXPENSE', 1);
```

**Verify:** `SELECT COUNT(*) FROM gl_codes;` → Should return `8`

---

### **Step 5: Create Table 4 - cost_centers**

```sql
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
```

**Insert Data:**
```sql
INSERT INTO cost_centers (cost_center_code, cost_center_name, manager_name, budget, spent, fiscal_year, is_active) VALUES
('CC001', 'Finance Department', 'John Smith', 500000, 150000, 2026, 1),
('CC002', 'IT Department', 'Sarah Johnson', 800000, 300000, 2026, 1),
('CC003', 'Operations', 'Mike Brown', 600000, 200000, 2026, 1),
('CC004', 'HR Department', 'Lisa White', 300000, 80000, 2026, 1),
('CC005', 'Sales & Marketing', 'Tom Green', 400000, 120000, 2026, 1);
```

**Verify:** `SELECT COUNT(*) FROM cost_centers;` → Should return `5`

---

### **Step 6: Create Table 5 - payment_terms**

```sql
CREATE TABLE payment_terms (
    term_code VARCHAR(50) PRIMARY KEY,
    term_name VARCHAR(100),
    days INTEGER,
    discount_percent FLOAT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

**Insert Data:**
```sql
INSERT INTO payment_terms (term_code, term_name, days, discount_percent) VALUES
('NET_30', 'Net 30 days', 30, 0),
('NET_45', 'Net 45 days', 45, 0),
('NET_60', 'Net 60 days', 60, 0),
('NET_90', 'Net 90 days', 90, 2),
('COD', 'Cash on Delivery', 0, 5);
```

**Verify:** `SELECT COUNT(*) FROM payment_terms;` → Should return `5`

---

### **Step 7: Create Table 6 - po_line_items**

```sql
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
```

**Insert Data:** (Optional for POC - can leave empty for now)

---

### **Step 8: Create Table 7 - invoices**

```sql
CREATE TABLE invoices (
    invoice_id INTEGER PRIMARY KEY AUTOINCREMENT,
    vendor_id INTEGER NOT NULL,
    invoice_number VARCHAR(50),
    invoice_date DATE,
    invoice_amount FLOAT,
    currency VARCHAR(10) DEFAULT 'INR',
    po_number VARCHAR(50),
    status VARCHAR(50),
    extraction_status VARCHAR(50),
    approval_status VARCHAR(50),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (vendor_id) REFERENCES vendors(vendor_id),
    FOREIGN KEY (po_number) REFERENCES purchase_orders(po_number)
);
```

**Insert Data:** (Leave empty initially - will be populated as invoices are extracted)

**Verify:** `SELECT COUNT(*) FROM invoices;` → Should return `0`

---

### **Step 9: Create Table 8 - invoice_line_items**

```sql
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
```

**Insert Data:** (Leave empty - will be populated as invoices are extracted)

---

### **Step 10: Create Table 9 - extracted_invoices**

```sql
CREATE TABLE extracted_invoices (
    extracted_id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL,
    extracted_json TEXT,
    overall_confidence FLOAT,
    total_fields_flagged INTEGER,
    extraction_timestamp TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (invoice_id) REFERENCES invoices(invoice_id)
);
```

**Insert Data:** (Leave empty - will be populated by Agent 1)

---

### **Step 11: Create Table 10 - validation_rules**

```sql
CREATE TABLE validation_rules (
    rule_id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_name VARCHAR(100),
    rule_description VARCHAR(255),
    rule_type VARCHAR(50),
    threshold_value FLOAT,
    is_mandatory BOOLEAN DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

**Insert Data:**
```sql
INSERT INTO validation_rules (rule_name, rule_description, rule_type, threshold_value, is_mandatory) VALUES
('Vendor Exists', 'Vendor must exist in vendor master', 'VENDOR_CHECK', 0, 1),
('PO Exists', 'PO number must exist and be OPEN', 'PO_MATCH', 0, 1),
('Amount Variance', 'Invoice amount should match PO within 5%', 'AMOUNT_VARIANCE', 5, 1),
('Duplicate Invoice', 'Same vendor + amount + date should not exist', 'DUPLICATE', 0, 1),
('GST Calculation', 'GST should be calculated correctly (18% for most items)', 'GST', 18, 1),
('Math Validation', 'Line totals should sum to subtotal; subtotal + tax = total', 'MATH', 0, 1);
```

**Verify:** `SELECT COUNT(*) FROM validation_rules;` → Should return `6`

---

### **Step 12: Create Indexes for Performance**

```sql
CREATE INDEX idx_vendor_code ON vendors(vendor_code);
CREATE INDEX idx_po_number ON purchase_orders(po_number);
CREATE INDEX idx_invoice_number ON invoices(invoice_number);
CREATE INDEX idx_invoice_vendor ON invoices(vendor_id);
CREATE INDEX idx_invoice_po ON invoices(po_number);
CREATE INDEX idx_invoice_status ON invoices(status);
CREATE INDEX idx_invoice_date ON invoices(invoice_date);
```

---

## Final Verification Checklist

Run these queries to verify database is correct:

```sql
-- Check all tables exist and have correct record counts
SELECT 'vendors' as table_name, COUNT(*) as count FROM vendors UNION ALL
SELECT 'purchase_orders', COUNT(*) FROM purchase_orders UNION ALL
SELECT 'gl_codes', COUNT(*) FROM gl_codes UNION ALL
SELECT 'cost_centers', COUNT(*) FROM cost_centers UNION ALL
SELECT 'payment_terms', COUNT(*) FROM payment_terms UNION ALL
SELECT 'validation_rules', COUNT(*) FROM validation_rules;
```

**Expected Output:**
```
vendors              | 5
purchase_orders      | 25
gl_codes             | 8
cost_centers         | 5
payment_terms        | 5
validation_rules     | 6
```

---

## Success Criteria

✅ `mock_erp.db` file created  
✅ All 10 tables created with correct schema  
✅ 4 tables have test data (vendors, POs, GL codes, cost centers, payment terms, rules)  
✅ 4 tables are empty (invoices, extracted_invoices, etc. - will be populated later)  
✅ All foreign keys defined correctly  
✅ Indexes created  
✅ All verification queries return expected counts  

---

## Output File

**Deliver:** `mock_erp.db` file to `/mnt/project/mock_erp.db`

This database will be used by the MCP server in the next step.
