"""
Database initialization script for Mock ERP SQLite database.

Executes mock_erp_schema.sql and mock_erp_test_data.sql to produce mock_erp.db,
then verifies the database structure and data integrity.
"""

import sqlite3
import os
import sys

# Paths
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(SCRIPT_DIR, "mock_erp.db")
SCHEMA_PATH = os.path.join(SCRIPT_DIR, "mock_erp_schema.sql")
TEST_DATA_PATH = os.path.join(SCRIPT_DIR, "mock_erp_test_data.sql")

# Expected tables
EXPECTED_TABLES = [
    "vendors",
    "purchase_orders",
    "invoices",
    "po_line_items",
    "gl_codes",
    "cost_centers",
    "payment_terms",
    "validation_rules",
    "extracted_invoices",
    "invoice_line_items",
]

# Expected record counts for populated tables
EXPECTED_COUNTS = {
    "vendors": 5,
    "purchase_orders": 25,
    "gl_codes": 8,
    "cost_centers": 5,
    "payment_terms": 5,
    "validation_rules": 6,

}

# Tables that should be empty
EXPECTED_EMPTY_TABLES = ["invoices", "invoice_line_items", "extracted_invoices"]

# Expected indexes
EXPECTED_INDEXES = [
    "idx_vendor_code",
    "idx_po_number",
    "idx_invoice_number",
    "idx_invoice_vendor",
    "idx_invoice_po",
    "idx_invoice_status",
    "idx_invoice_date",
]


def create_database():
    """Create the database by executing schema and test data SQL files."""
    # Remove existing database if present
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
        print(f"Removed existing database: {DB_PATH}")

    # Read SQL files
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    with open(TEST_DATA_PATH, "r", encoding="utf-8") as f:
        test_data_sql = f.read()

    # Create database and execute SQL
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.executescript(schema_sql)
        print("Schema executed successfully.")

        conn.executescript(test_data_sql)
        print("Test data inserted successfully.")

        conn.commit()
    finally:
        conn.close()

    print(f"Database created at: {DB_PATH}")


def verify_tables(conn):
    """Verify all 10 expected tables exist."""
    cursor = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    )
    actual_tables = [row[0] for row in cursor.fetchall()]

    print("\n--- Table Verification ---")
    all_found = True
    for table in EXPECTED_TABLES:
        if table in actual_tables:
            print(f"  [OK] {table}")
        else:
            print(f"  [FAIL] {table} - NOT FOUND")
            all_found = False

    if all_found:
        print(f"  All {len(EXPECTED_TABLES)} tables verified.")
    else:
        print("  ERROR: Some tables are missing!")

    return all_found


def verify_record_counts(conn):
    """Verify expected record counts in populated tables."""
    print("\n--- Record Count Verification ---")
    all_correct = True
    for table, expected_count in EXPECTED_COUNTS.items():
        cursor = conn.execute(f"SELECT COUNT(*) FROM {table}")
        actual_count = cursor.fetchone()[0]
        if actual_count == expected_count:
            print(f"  [OK] {table}: {actual_count} records")
        else:
            print(
                f"  [FAIL] {table}: expected {expected_count}, got {actual_count}"
            )
            all_correct = False

    return all_correct


def verify_empty_tables(conn):
    """Verify that invoices, invoice_line_items, and extracted_invoices are empty."""
    print("\n--- Empty Table Verification ---")
    all_empty = True
    for table in EXPECTED_EMPTY_TABLES:
        cursor = conn.execute(f"SELECT COUNT(*) FROM {table}")
        count = cursor.fetchone()[0]
        if count == 0:
            print(f"  [OK] {table}: empty (0 records)")
        else:
            print(f"  [FAIL] {table}: expected 0 records, got {count}")
            all_empty = False

    return all_empty


def verify_foreign_keys(conn):
    """Verify foreign key relationships are defined."""
    print("\n--- Foreign Key Verification ---")

    expected_fks = {
        "purchase_orders": ["vendors", "cost_centers"],
        "invoices": ["vendors", "purchase_orders"],
        "extracted_invoices": ["invoices"],
        "invoice_line_items": ["invoices", "po_line_items"],
    }

    all_correct = True
    for table, expected_refs in expected_fks.items():
        cursor = conn.execute(f"PRAGMA foreign_key_list({table})")
        fk_rows = cursor.fetchall()
        # Column index 2 is the referenced table
        referenced_tables = [row[2] for row in fk_rows]

        for ref_table in expected_refs:
            if ref_table in referenced_tables:
                print(f"  [OK] {table} -> {ref_table}")
            else:
                print(f"  [FAIL] {table} -> {ref_table} - NOT FOUND")
                all_correct = False

    return all_correct


def verify_indexes(conn):
    """Verify performance indexes are in place."""
    print("\n--- Index Verification ---")
    cursor = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%'"
    )
    actual_indexes = [row[0] for row in cursor.fetchall()]

    all_found = True
    for index_name in EXPECTED_INDEXES:
        if index_name in actual_indexes:
            print(f"  [OK] {index_name}")
        else:
            print(f"  [FAIL] {index_name} - NOT FOUND")
            all_found = False

    if all_found:
        print(f"  All {len(EXPECTED_INDEXES)} indexes verified.")

    return all_found


def verify_database():
    """Run all verification checks on the database."""
    if not os.path.exists(DB_PATH):
        print(f"ERROR: Database not found at {DB_PATH}")
        return False

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")

    try:
        results = []
        results.append(verify_tables(conn))
        results.append(verify_record_counts(conn))
        results.append(verify_empty_tables(conn))
        results.append(verify_foreign_keys(conn))
        results.append(verify_indexes(conn))

        print("\n" + "=" * 50)
        if all(results):
            print("ALL VERIFICATIONS PASSED")
        else:
            print("SOME VERIFICATIONS FAILED")
        print("=" * 50)

        return all(results)
    finally:
        conn.close()


def main():
    """Main entry point: create and verify the database."""
    print("=" * 50)
    print("Mock ERP Database Initialization")
    print("=" * 50)

    # Create the database
    create_database()

    # Verify the database
    success = verify_database()

    if success:
        print("\nDatabase initialization complete.")
        return 0
    else:
        print("\nDatabase initialization completed with errors.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
