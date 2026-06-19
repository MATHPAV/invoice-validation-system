# Invoice Validation System — Setup & Run Guide

## Prerequisites

- Python 3.12+
- Node.js 18+
- Anthropic API key (for Claude)
- Gmail account with App Password (for email notifications)

---

## Platform Notes

### Windows
All commands below use standard terminal (cmd or PowerShell).

### macOS / Linux
```bash
# Install Python (if not installed)
brew install python@3.12

# Install Node.js (if not installed)
brew install node

# Create virtual environment (recommended)
python3 -m venv venv
source venv/bin/activate
```

Replace `python` with `python3` and `pip` with `pip3` in all commands below if not using a virtual environment.

---

## Step 1: Initialize the Database

```bash
cd Database
python init_db.py
```

This creates `mock_erp.db` with all 10 tables and seed data (vendors, POs, GL codes, cost centers).

---

## Step 2: Configure Environment Variables

### Agent 1 Backend (`Agent 1 -Invoice Data Extractor/backend/.env`)

```
ANTHROPIC_API_KEY=sk-ant-your-key-here
```

### Agent 3 Email (`Agent 3 - Approval Notifier/.env`)

```
SENDER_EMAIL=your-email@gmail.com
SENDER_PASSWORD=your-16-char-app-password
APPROVER_EMAIL=approver@example.com
UPLOADER_EMAIL=uploader@example.com
```

To get a Gmail App Password: https://myaccount.google.com/apppasswords

---

## Step 3: Install Dependencies

### Backend (Python)

```bash
cd "Agent 1 -Invoice Data Extractor/backend"
pip install -r requirements.txt

```

### Frontend (Node.js)

```bash
cd "Agent 1 -Invoice Data Extractor/frontend"
npm install
```

---

## Step 4: Start the Backend Server

```bash
cd "Agent 1 -Invoice Data Extractor/backend"
uvicorn main:app --port 8000
```

You should see:
```
MCP database client connected successfully
Application startup complete.
Uvicorn running on http://127.0.0.1:8000
```

---

## Step 5: Start the Frontend

Open a new terminal:

```bash
cd "Agent 1 -Invoice Data Extractor/frontend"
npm run dev
```

You should see:
```
VITE ready
➜  Local: http://localhost:5173/
```

---

## Step 6: Use the App

1. Open **http://localhost:5173** in your browser
2. **Upload an invoice** (PDF, PNG, JPG, TIFF, or ZIP of multiple)
3. Wait for extraction (~5-7 seconds per invoice)
4. Review the extracted data shown on screen
5. Click **"Send to Validation"**
6. Agent 2 validates against the ERP data
7. Agent 3 sends email:
   - ✅ VALIDATED → email to approver
   - ❌ FLAGGED → email to uploader

---

## Running Tests

### MCP Server Tests (31 tests)
```bash
cd Database
python -m pytest test_mock_erp_mcp.py -v
```

### MCP Client Tests (6 tests)
```bash
cd ..
python -m pytest shared/test_mcp_client.py -v
```

### Hooks Tests (11 property-based tests)
```bash
python -m pytest shared/test_hooks.py -v
```

### End-to-End Pipeline Tests (6 tests)
```bash
python -m pytest tests/test_e2e_pipeline.py -v
```

---

## Clearing the Database

If you need to reset invoice data (keeps vendors, POs, GL codes):

```bash
cd Database

# Windows
python -c "import sqlite3; conn=sqlite3.connect('mock_erp.db'); conn.execute('DELETE FROM extracted_invoices'); conn.execute('DELETE FROM invoices'); conn.commit(); print('Cleared')"

# macOS / Linux
python3 -c "import sqlite3; conn=sqlite3.connect('mock_erp.db'); conn.execute('DELETE FROM extracted_invoices'); conn.execute('DELETE FROM invoices'); conn.commit(); print('Cleared')"
```

To fully rebuild (resets everything including seed data):

```bash
cd Database
python init_db.py   # or python3 on macOS
```

---

## Project Structure

```
Invoice Validation Project/
├── Agent 1 -Invoice Data Extractor/
│   ├── backend/            ← FastAPI + Claude extraction
│   │   ├── main.py         ← API endpoints
│   │   ├── extraction_engine.py
│   │   ├── mcp_db_client.py
│   │   └── .env            ← ANTHROPIC_API_KEY
│   └── frontend/           ← React UI
│       └── src/
├── Agent 2/                ← Validation logic
│   ├── validator.py        ← 6-check validation sequence
│   ├── models.py
│   └── main.py             ← Standalone entry point
├── Agent 3 - Approval Notifier/
│   ├── email_sender.py     ← SMTP email with PDF attachment
│   ├── config.py
│   └── .env                ← Gmail credentials
├── Database/
│   ├── mock_erp.db         ← Central shared database
│   ├── mock_erp_mcp_server.py  ← MCP server (10 tools)
│   ├── mock_erp_schema.sql
│   ├── init_db.py
│   └── test_mock_erp_mcp.py
├── shared/
│   ├── mcp_client.py       ← Reusable async MCP client
│   └── hooks.py            ← PreToolUse/PostToolUse access control
├── tests/
│   └── test_e2e_pipeline.py
├── test_invoices/          ← 7 sample PDFs for testing
├── ARCHITECTURE.md         ← Full system architecture
└── README.md               ← This file
```

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Port 8000 in use | Windows: `taskkill /F /IM python.exe` / Mac: `lsof -ti:8000 | xargs kill` |
| MCP client not connected | Check that server starts — look for "MCP database client connected" in logs |
| Email not sending | Verify Gmail App Password (not regular password), check .env |
| "Vendor not found" | Invoice vendor name must match DB — check `Database/mock_erp_test_data.sql` |
| Frontend not loading | Make sure `npm run dev` is running in the frontend directory |
| SQLite locked | Only one server instance should run at a time |
| `python` not found (macOS) | Use `python3` instead, or activate your venv |
| Permission denied (macOS) | Run `chmod +x` on scripts, or use `sudo` for pip installs |
