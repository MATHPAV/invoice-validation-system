# Invoice Validation System — Architecture Document

## System Overview

A multi-agent invoice processing pipeline that automates the full lifecycle from document upload through validation to approval routing. Built using a shared database architecture with MCP (Model Context Protocol) as the communication layer between agents.

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                          INVOICE VALIDATION SYSTEM                            │
│                                                                              │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐                      │
│  │   Agent 1   │    │   Agent 2   │    │   Agent 3   │                      │
│  │ Extraction  │───▶│ Validation  │───▶│Notification │                      │
│  │  (Claude)   │    │(Deterministic)   │  (SMTP)     │                      │
│  └──────┬──────┘    └──────┬──────┘    └──────┬──────┘                      │
│         │                  │                  │                              │
│         ▼                  ▼                  ▼                              │
│  ┌────────────────────────────────────────────────────┐                      │
│  │              MCP Server (stdio transport)           │                      │
│  │         mock_erp_mcp_server.py — 10 tools          │                      │
│  └──────────────────────┬─────────────────────────────┘                      │
│                         ▼                                                    │
│                  ┌──────────────┐                                            │
│                  │  mock_erp.db │                                            │
│                  │  (SQLite)    │                                            │
│                  └──────────────┘                                            │
└──────────────────────────────────────────────────────────────────────────────┘
```

---

## Agent 1 — Invoice Data Extractor

### Purpose
Accepts invoice files (PDF, TIFF, JPG, PNG), uses Claude's vision capabilities to extract structured data, and presents results to the user.

### Technology
- **Runtime**: FastAPI (Python async)
- **AI Model**: Claude Sonnet 4 (via Anthropic API)
- **Frontend**: React + Vite + Tailwind CSS
- **File Handling**: pdfplumber (text PDFs), pypdfium2 (scanned → image)

### Capabilities
- Single invoice upload with real-time extraction
- Bulk upload (ZIP file with multiple invoices)
- Handwriting recognition using reference sheets
- 5-layer prompt injection defence
- Output validation (math checks, format verification)

### Data Flow
```
User uploads PDF → File saved to /uploads → 
  Text PDF? → pdfplumber extracts text → Claude parses structured data
  Scanned PDF? → Render as PNG → Claude vision reads image
→ Output formatted → Validation triggered → Results shown
```

### Key Files
| File | Purpose |
|------|---------|
| `main.py` | FastAPI app, /api/extract and /api/validate endpoints |
| `extraction_engine.py` | Claude API calls for text/vision extraction |
| `file_parser.py` | PDF/image parsing, text quality detection |
| `output_formatter.py` | Structures Claude's raw response into standard JSON |
| `output_validator.py` | Layer 4 — post-extraction anomaly detection |
| `input_sanitizer.py` | Layer 1 — prompt injection defence |
| `mcp_db_client.py` | Wrapper for MCP tool calls (DB writes) |

---

## Agent 2 — Invoice Validator

### Purpose
Validates extracted invoice data against ERP master data using 6 business rules. Determines if an invoice is valid for payment or needs correction.

### Technology
- **Runtime**: Python (async, standalone or inline)
- **Logic**: Deterministic rule-based (no LLM)
- **DB Access**: Via MCP tools only

### Validation Sequence (per invoice)
| # | Check | Tool Called | Pass Condition |
|---|-------|-------------|----------------|
| 1 | Vendor exists & approved | `lookup_vendor` | FOUND + status = APPROVED |
| 2 | PO exists, open, correct vendor | `lookup_po` | FOUND + OPEN + vendor matches |
| 3 | Amount within PO tolerance | `validate_amount_variance` | Invoice ≤ PO amount (or ≤5% over) |
| 4 | Not a duplicate | `check_duplicate` | No matching invoice_number or vendor+amount+date |
| 5 | GL code valid & active | `lookup_gl_code` | FOUND + is_active = 1 |
| 6 | Budget available | `check_budget` | available ≥ invoice_amount |

### Outcome Logic
- All 6 pass → **VALIDATED** (recommendation: AUTO_APPROVE)
- Any fail → **FLAGGED** (recommendation: ROUTE_TO_HUMAN_REVIEW)
- MCP error → **FLAGGED** (skip remaining, mark with error flag)

### Key Files
| File | Purpose |
|------|---------|
| `validator.py` | InvoiceValidator class — orchestrates the 6-check sequence |
| `models.py` | CheckResult, ValidationResult dataclasses |
| `config.py` | MCP server path, thresholds |
| `main.py` | Standalone entry point (also callable inline) |

---

## Agent 3 — Approval Notifier

### Purpose
Sends email notifications after validation. Routes invoices to the appropriate person based on validation outcome.

### Technology
- **Runtime**: Python
- **Email**: Gmail SMTP (TLS, App Password auth)
- **Templates**: HTML emails with inline CSS

### Routing Logic
| Validation Status | Recipient | Email Subject |
|---|---|---|
| VALIDATED | Approver | ✅ Invoice X — Ready for Approval |
| FLAGGED | Uploader | ❌ Invoice X — Rejected, Action Required |

### Email Contents
- Invoice details (number, vendor, amount, date, PO)
- Validation status badge (green/red)
- Full check results table (✅/❌ per check with message)
- Failure reasons highlighted (for FLAGGED invoices)
- Invoice PDF attached

### Key Files
| File | Purpose |
|------|---------|
| `email_sender.py` | SMTP email composition and sending |
| `config.py` | SMTP credentials, recipient addresses |
| `.env` | Secrets (sender password, email addresses) |
| `main.py` | Standalone entry point |

---

## MCP Server — Database Gateway

### Purpose
Single point of access for all database operations. Neither agent connects to SQLite directly. Provides role-based access control through tool scoping.

### Technology
- **Framework**: FastMCP (Python)
- **Transport**: stdio (subprocess)
- **Database**: SQLite (mock_erp.db)

### Tools (10 total)
| Tool | Used By | Type | Purpose |
|------|---------|------|---------|
| `create_invoice` | Agent 1 | Write | Insert new invoice record |
| `store_extracted_invoice` | Agent 1 | Write | Store extraction JSON |
| `get_pending_invoices` | Agent 2 | Read | Fetch EXTRACTED invoices for validation |
| `update_validation_result` | Agent 2 | Write | Store validation outcome |
| `lookup_vendor` | Agent 2 | Read | Check vendor exists & approved |
| `lookup_po` | Agent 2 | Read | Check PO exists, open, correct vendor |
| `validate_amount_variance` | Agent 2 | Calc | Check amount within tolerance |
| `check_duplicate` | Agent 2 | Read | Detect duplicate invoices |
| `lookup_gl_code` | Agent 2 | Read | Verify GL code active |
| `check_budget` | Agent 2 | Read | Check cost center budget |

### Access Control (PreToolUse Hook)
| Agent | Allowed Tools | Blocked From |
|-------|--------------|--------------|
| Agent 1 (extractor) | create_invoice, store_extracted_invoice | All validation tools |
| Agent 2 (validator) | All read + update_validation_result | create_invoice, store_extracted_invoice |

---

## Shared Database Schema

### Tables (10)
| Table | Purpose | Key Fields |
|-------|---------|-----------|
| `vendors` | Vendor master | vendor_id, vendor_name, status (APPROVED/BLOCKED) |
| `purchase_orders` | PO records | po_number, vendor_id, po_amount, status, gl_code, cost_center_id |
| `invoices` | Invoice lifecycle | invoice_id, vendor_id, amount, status, validation_flags, file_path |
| `extracted_invoices` | Extraction results | invoice_id (FK), extracted_json, overall_confidence |
| `po_line_items` | PO line details | po_id, product, qty, unit_price, line_total |
| `invoice_line_items` | Extracted lines | invoice_id, product, qty, unit_price, matched_po_line |
| `gl_codes` | Chart of accounts | gl_code, description, account_type, is_active |
| `cost_centers` | Budget tracking | cost_center_id, budget, spent, is_active |
| `payment_terms` | Payment rules | term_code, days, discount_percent |
| `validation_rules` | Configurable rules | rule_name, rule_type, threshold_value |

### Invoice Status Lifecycle
```
RECEIVED → EXTRACTED → VALIDATED → APPROVED → POSTED
                     ↘ FLAGGED → (correction) → re-submit
```

---

## End-to-End Data Flow

```
1. User uploads invoice PDF
         │
         ▼
2. Agent 1: File saved → Claude extracts data → Results shown in UI
         │
         ▼ (User clicks "Send to Validation")
         │
3. Agent 1: Calls MCP create_invoice + store_extracted_invoice
         │
         ▼
4. Agent 2: Runs 6 validation checks via MCP tools
         │
         ├── All pass → status = VALIDATED
         │                    │
         │                    ▼
         │              5a. Agent 3: Email to APPROVER
         │                    (invoice PDF + checks attached)
         │
         └── Any fail → status = FLAGGED
                              │
                              ▼
                        5b. Agent 3: Email to UPLOADER
                              (failure reasons + action needed)
```

---

## Security Architecture

### 5-Layer Defence Model
| Layer | What | Where |
|-------|------|-------|
| 1 | Input sanitization (strip injections) | Agent 1 — input_sanitizer.py |
| 2 | Hardened prompts (security rules in system prompt) | Agent 1 — extraction_engine.py |
| 3 | Scope limiting (agents can only access their tools) | MCP — PreToolUse hooks |
| 4 | Output validation (anomaly detection post-extraction) | Agent 1 — output_validator.py |
| 5 | Human-in-the-loop (approval before payment) | Agent 3 — email to approver |

### Credential Management
- API keys in `.env` files (not committed to git)
- Gmail App Passwords (not regular passwords)
- No credentials in source code

---

## Technology Stack

| Layer | Technology |
|-------|-----------|
| Frontend | React 18 + Vite + Tailwind CSS |
| Backend API | FastAPI (Python 3.12+) |
| AI/LLM | Claude Sonnet 4 (Anthropic API) |
| Agent Communication | MCP (Model Context Protocol) over stdio |
| Database | SQLite |
| Email | Gmail SMTP (TLS) |
| PDF Processing | pdfplumber, pypdfium2, fpdf2 |
| Testing | pytest, Hypothesis (property-based) |

---

## What's Needed for Enterprise Deployment

### 1. Database — Replace SQLite with Production DB

| Current (POC) | Enterprise |
|---------------|-----------|
| SQLite (single file) | PostgreSQL or SQL Server |
| No concurrent writes | Full ACID with concurrent access |
| No replication | Primary-replica setup |
| File-based | Managed service (AWS RDS, Azure SQL) |

**Why**: SQLite locks on writes — breaks with multiple users uploading simultaneously.

### 2. Authentication & Authorization

| Current (POC) | Enterprise |
|---------------|-----------|
| No auth | SSO (SAML/OIDC via Azure AD or Okta) |
| Anyone can upload | Role-based access (uploader, approver, admin) |
| Single approver email | Approval matrix (amount-based routing) |
| No audit trail | Full audit log (who did what, when) |

**Approval Matrix Example**:
- < ₹50,000 → Department Manager
- ₹50,000 - ₹5,00,000 → Finance Head
- > ₹5,00,000 → CFO + Finance Head

### 3. File Storage — Replace Local Disk

| Current (POC) | Enterprise |
|---------------|-----------|
| Local `/uploads` folder | S3 / Azure Blob Storage |
| Lost on server restart | Durable, versioned, encrypted at rest |
| No backup | Lifecycle policies, cross-region replication |

### 4. Queue / Async Processing

| Current (POC) | Enterprise |
|---------------|-----------|
| Synchronous (user waits) | Async with message queue |
| Single process | Celery + Redis / SQS + Lambda |
| No retry on failure | Retry with exponential backoff |
| No scaling | Horizontal autoscaling |

**Why**: At scale, extraction takes 5-10s per invoice. With 100 concurrent uploads, you need a queue.

### 5. Observability & Monitoring

| Current (POC) | Enterprise |
|---------------|-----------|
| Console logs | Structured logging (CloudWatch / Datadog) |
| No metrics | Extraction success rate, validation pass rate, latency |
| No alerting | Alert on failure spikes, queue depth, API errors |
| No tracing | Distributed tracing (OpenTelemetry) |

### 6. ERP Integration — Replace Mock Data

| Current (POC) | Enterprise |
|---------------|-----------|
| Mock SQLite with seed data | Real ERP API (SAP, Oracle, NetSuite) |
| MCP server queries SQLite | MCP server calls ERP REST/SOAP APIs |
| Static vendor/PO data | Live master data sync |

**Integration approach**: The MCP server abstraction means you only change the MCP tool implementations — Agents 1/2/3 don't change at all.

### 7. Deployment Infrastructure

| Component | Enterprise Deployment |
|-----------|---------------------|
| Agent 1 (FastAPI) | Containerized (Docker) → ECS/EKS/Azure Container Apps |
| Frontend | Static hosting (S3 + CloudFront / Azure CDN) |
| MCP Server | Sidecar container or internal service |
| Database | Managed PostgreSQL (RDS / Azure DB) |
| File Storage | S3 / Azure Blob |
| Email | SES / SendGrid (not Gmail SMTP) |
| Secrets | AWS Secrets Manager / Azure Key Vault |

### 8. Compliance & Audit

| Requirement | Implementation |
|-------------|---------------|
| Data retention | 7-year invoice retention policy |
| Immutable audit log | Every status change logged with timestamp + user |
| Access control | RBAC — separation of duties (uploader ≠ approver) |
| Encryption | TLS in transit, AES-256 at rest |
| GDPR/data privacy | PII handling for vendor contacts |

### 9. High Availability

| Current (POC) | Enterprise |
|---------------|-----------|
| Single server | Multi-AZ deployment |
| No failover | Active-passive or active-active |
| Manual restart | Auto-healing (health checks + auto-restart) |
| No load balancing | ALB/NLB in front of service fleet |

### 10. Cost Estimation (Enterprise Scale)

| Component | Monthly Cost (1,000 invoices/month) |
|-----------|-------------------------------------|
| Claude API (extraction) | ~$13-30 |
| PostgreSQL (managed) | ~$50-100 |
| Compute (containers) | ~$50-150 |
| Storage (S3) | ~$5 |
| Email (SES) | ~$1 |
| Monitoring | ~$20-50 |
| **Total** | **~$140-335/month** |

Compare to: Manual processing cost ~$2,000-5,000/month (human data entry + verification)

---

## What Stays the Same

The core architecture is enterprise-ready:
- ✅ **MCP tool abstraction** — swap SQLite for PostgreSQL without touching agents
- ✅ **Agent separation** — each agent has a single responsibility
- ✅ **Role-based access control** — PreToolUse hooks enforce scoping
- ✅ **Deterministic validation** — auditable, predictable, no LLM variance
- ✅ **Event-driven flow** — extract → validate → notify is decoupled
- ✅ **Defence-in-depth security** — 5 layers, no single point of failure

---

## Migration Path: POC → Production

```
Phase 1 (Current): POC on localhost — proves the concept works
Phase 2: Replace SQLite with PostgreSQL, add auth, deploy to cloud
Phase 3: Add queue for async processing, monitoring, ERP integration
Phase 4: Scale testing, HA setup, compliance audit
Phase 5: Production rollout with pilot users
```

Estimated timeline: 8-12 weeks from POC to production pilot.


---

## How MCP Is Used (Technical Detail)

### MCP Communication Pattern

```
Agent (Python code)
    │
    │  await mcp_client.call_tool("lookup_vendor", {"vendor_name": "ABC Supplies"})
    │
    ▼
MCPClient (shared/mcp_client.py) — manages subprocess + stdio pipes
    │
    │  JSON-RPC message over stdin →
    │
    ▼
MCP Server subprocess (mock_erp_mcp_server.py)
    │
    │  Receives request → executes function → queries SQLite
    │
    │  ← Returns JSON result over stdout
    │
    ▼
MCPClient parses response → returns Python dict to caller
```

**Key point**: This is inter-process communication over stdio — no HTTP, no network calls, no LLM. The MCP server is a local subprocess that acts as a typed API over the database.

---

## Deterministic vs LLM-Driven Agent Design

### Current Design: Deterministic (Agent 2)

```python
# Code decides which tools to call — hardcoded sequence
result1 = await mcp.call_tool("lookup_vendor", {"vendor_name": vendor})
result2 = await mcp.call_tool("lookup_po", {"po_number": po})
result3 = await mcp.call_tool("validate_amount_variance", {...})
# Always same order, same checks, same logic
```

### Alternative: LLM-Driven (Agentic)

```python
# Claude decides which tools to call — you give it tools and a goal
response = client.messages.create(
    model="claude-sonnet-4-20250514",
    system="You are an invoice validator. Use tools to validate this invoice.",
    tools=[lookup_vendor, lookup_po, validate_amount_variance, ...],
    messages=[{"role": "user", "content": f"Validate: {invoice_json}"}]
)

# Claude responds with tool_use — IT chooses what to call and when
while response.stop_reason == "tool_use":
    tool_result = await mcp.call_tool(response.tool_name, response.tool_input)
    response = client.messages.create(..., messages=[...tool_result...])

# Claude returns final verdict with reasoning
```

### Comparison

| Aspect | Deterministic (current) | LLM-driven (agentic) |
|--------|------------------------|----------------------|
| Decision maker | Your code | Claude |
| Tool call order | Fixed sequence | Model decides |
| Edge case handling | Hard-fails or returns ERROR | Reasons and adapts |
| Fuzzy matching | No ("ABC Suplies" ≠ "ABC Supplies") | Yes (understands typos) |
| Cost per invoice | $0 | ~$0.01-0.03 |
| Speed | Milliseconds | 5-15 seconds |
| Deterministic | Same input = same output always | May vary on retry |
| Auditability | 100% traceable rule-by-rule | Need to log LLM reasoning chain |
| Scalability | 10,000 invoices/min | ~4-12 invoices/min (API bound) |

### When to Use Each

| Scenario | Best Approach |
|----------|--------------|
| Standard 6-check validation | Deterministic — fast, free, auditable |
| Fuzzy vendor name matching | LLM — "ABC Suplies" likely means "ABC Supplies Inc." |
| Ambiguous dates | LLM — "15/06" interpretation requires context |
| Missing PO number | LLM — can search by line item descriptions |
| Amount judgment calls | LLM — "5.2% over but vendor always rounds up" |
| Compliance audit trail | Deterministic — every decision is a traceable rule |

### Recommended Hybrid (Enterprise)

```
Standard validation (95% of invoices):
    → Deterministic Agent 2 — fast, free, auditable

Exception handling (5% of invoices that fail standard rules):
    → Escalate to LLM for reasoning
    → Claude reviews the failure, checks if it's a genuine issue or edge case
    → Either auto-resolves or routes to human with explanation
```

This gives you the best of both: speed and auditability for routine work, intelligence for exceptions.
