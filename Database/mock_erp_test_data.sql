-- ============================================================================
-- MOCK ERP TEST DATA FOR POC DEMO
-- 5 Suppliers × 5 Invoices each = 25 total invoices
-- ============================================================================

-- INSERT VENDORS (5 suppliers)
INSERT INTO vendors (vendor_code, vendor_name, payment_terms, status, country, gst_registration_number) VALUES
('600001', 'ABC Supplies Inc.', 'NET_30', 'APPROVED', 'India', '18AABCU9603R1Z0'),
('600002', 'XYZ Logistics Ltd.', 'NET_60', 'APPROVED', 'India', '18XYZAL0001A1Z5'),
('600003', 'Tech Solutions Corp.', 'NET_45', 'APPROVED', 'India', '18TECHS2022A1Z8'),
('600004', 'Office Essentials Co.', 'NET_30', 'APPROVED', 'India', '18OFFIC0001A1Z2'),
('600005', 'Professional Services Ltd.', 'NET_90', 'APPROVED', 'India', '18PROFE0001A1Z9');

-- INSERT GL CODES (Chart of Accounts)
INSERT INTO gl_codes (gl_code, gl_description, account_type, is_active) VALUES
('4100', 'Office Supplies Expense', 'EXPENSE', 1),
('4200', 'Travel and Meals', 'EXPENSE', 1),
('4300', 'IT Services & Support', 'EXPENSE', 1),
('4400', 'Professional Fees', 'EXPENSE', 1),
('4500', 'Logistics & Shipping', 'EXPENSE', 1),
('4600', 'Maintenance & Repairs', 'EXPENSE', 1),
('5000', 'Consulting Services', 'EXPENSE', 1),
('5100', 'Utilities', 'EXPENSE', 1);

-- INSERT COST CENTERS (Departments)
INSERT INTO cost_centers (cost_center_code, cost_center_name, manager_name, budget, spent, fiscal_year, is_active) VALUES
('CC001', 'Finance Department', 'John Smith', 500000, 150000, 2026, 1),
('CC002', 'IT Department', 'Sarah Johnson', 800000, 300000, 2026, 1),
('CC003', 'Operations', 'Mike Brown', 600000, 200000, 2026, 1),
('CC004', 'HR Department', 'Lisa White', 300000, 80000, 2026, 1),
('CC005', 'Sales & Marketing', 'Tom Green', 400000, 120000, 2026, 1);

-- INSERT PURCHASE ORDERS (25 POs for 25 invoices)
-- Supplier 1 (ABC Supplies Inc.) - 5 POs
INSERT INTO purchase_orders (po_number, vendor_id, po_date, po_amount, status, approval_status, cost_center_id, gl_code) VALUES
('PO-0001', 1, '2026-05-01', 5000, 'OPEN', 'APPROVED', 1, '4100'),
('PO-0002', 1, '2026-05-05', 3500, 'OPEN', 'APPROVED', 1, '4100'),
('PO-0003', 1, '2026-05-10', 7200, 'OPEN', 'APPROVED', 3, '4100'),
('PO-0004', 1, '2026-05-15', 4800, 'OPEN', 'APPROVED', 1, '4100'),
('PO-0005', 1, '2026-05-20', 6100, 'OPEN', 'APPROVED', 3, '4100');

-- Supplier 2 (XYZ Logistics Ltd.) - 5 POs
INSERT INTO purchase_orders (po_number, vendor_id, po_date, po_amount, status, approval_status, cost_center_id, gl_code) VALUES
('PO-0006', 2, '2026-05-02', 8500, 'OPEN', 'APPROVED', 3, '4500'),
('PO-0007', 2, '2026-05-08', 12000, 'OPEN', 'APPROVED', 3, '4500'),
('PO-0008', 2, '2026-05-12', 6200, 'OPEN', 'APPROVED', 3, '4500'),
('PO-0009', 2, '2026-05-18', 9800, 'OPEN', 'APPROVED', 3, '4500'),
('PO-0010', 2, '2026-05-25', 15000, 'OPEN', 'APPROVED', 3, '4500');

-- Supplier 3 (Tech Solutions Corp.) - 5 POs
INSERT INTO purchase_orders (po_number, vendor_id, po_date, po_amount, status, approval_status, cost_center_id, gl_code) VALUES
('PO-0011', 3, '2026-05-03', 25000, 'OPEN', 'APPROVED', 2, '4300'),
('PO-0012', 3, '2026-05-09', 18000, 'OPEN', 'APPROVED', 2, '4300'),
('PO-0013', 3, '2026-05-14', 32000, 'OPEN', 'APPROVED', 2, '4300'),
('PO-0014', 3, '2026-05-21', 22000, 'OPEN', 'APPROVED', 2, '4300'),
('PO-0015', 3, '2026-05-27', 28000, 'OPEN', 'APPROVED', 2, '4300');

-- Supplier 4 (Office Essentials Co.) - 5 POs
INSERT INTO purchase_orders (po_number, vendor_id, po_date, po_amount, status, approval_status, cost_center_id, gl_code) VALUES
('PO-0016', 4, '2026-05-04', 4500, 'OPEN', 'APPROVED', 4, '4100'),
('PO-0017', 4, '2026-05-11', 3200, 'OPEN', 'APPROVED', 4, '4100'),
('PO-0018', 4, '2026-05-16', 5600, 'OPEN', 'APPROVED', 1, '4100'),
('PO-0019', 4, '2026-05-22', 2800, 'OPEN', 'APPROVED', 4, '4100'),
('PO-0020', 4, '2026-05-28', 6200, 'OPEN', 'APPROVED', 1, '4100');

-- Supplier 5 (Professional Services Ltd.) - 5 POs
INSERT INTO purchase_orders (po_number, vendor_id, po_date, po_amount, status, approval_status, cost_center_id, gl_code) VALUES
('PO-0021', 5, '2026-05-06', 45000, 'OPEN', 'APPROVED', 2, '5000'),
('PO-0022', 5, '2026-05-13', 55000, 'OPEN', 'APPROVED', 2, '5000'),
('PO-0023', 5, '2026-05-19', 38000, 'OPEN', 'APPROVED', 2, '5000'),
('PO-0024', 5, '2026-05-24', 62000, 'OPEN', 'APPROVED', 2, '5000'),
('PO-0025', 5, '2026-05-29', 48000, 'OPEN', 'APPROVED', 2, '5000');

-- INSERT PAYMENT TERMS (Reference data)
INSERT INTO payment_terms (term_code, term_name, days, discount_percent) VALUES
('NET_30', 'Net 30 days', 30, 0),
('NET_45', 'Net 45 days', 45, 0),
('NET_60', 'Net 60 days', 60, 0),
('NET_90', 'Net 90 days', 90, 2),
('COD', 'Cash on Delivery', 0, 5);

-- INSERT VALIDATION RULES (for Agent 2)
INSERT INTO validation_rules (rule_name, rule_description, rule_type, threshold_value, is_mandatory) VALUES
('Vendor Exists', 'Vendor must exist in vendor master', 'VENDOR_CHECK', 0, 1),
('PO Exists', 'PO number must exist and be OPEN', 'PO_MATCH', 0, 1),
('Amount Variance', 'Invoice amount should match PO within 5%', 'AMOUNT_VARIANCE', 5, 1),
('Duplicate Invoice', 'Same vendor + amount + date should not exist', 'DUPLICATE', 0, 1),
('GST Calculation', 'GST should be calculated correctly (18% for most items)', 'GST', 18, 1),
('Math Validation', 'Line totals should sum to subtotal; subtotal + tax = total', 'MATH', 0, 1);

-- ============================================================================
-- NOTES FOR AGENT 2 VALIDATION:
-- ============================================================================
-- Agent 2 will validate extracted invoices against this mock ERP:
--
-- 1. VENDOR VALIDATION:
--    - Check if extracted vendor_name exists in vendors table
--    - Check if vendor status is "APPROVED"
--
-- 2. PO VALIDATION:
--    - Check if extracted po_number exists in purchase_orders table
--    - Check if PO status is "OPEN" (not closed/cancelled)
--    - Validate PO belongs to the correct vendor
--
-- 3. AMOUNT VALIDATION:
--    - Extract: $5000, PO: $5000 → Match (0% variance)
--    - Extract: $5000, PO: $4800 → Within 5% tolerance ✓
--    - Extract: $5000, PO: $4000 → Outside tolerance ✗
--
-- 4. DUPLICATE DETECTION:
--    - Check if invoice with same vendor_id, invoice_amount, invoice_date exists
--    - Flag as potential duplicate
--
-- 5. GL CODE VALIDATION:
--    - Check if GL code from PO exists in gl_codes table
--    - Check if GL code is active (is_active = 1)
--
-- 6. COST CENTER VALIDATION:
--    - Check if cost center has remaining budget
--    - Flag if budget exceeded
-- ============================================================================
