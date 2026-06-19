"""FastAPI application for Invoice Data Extractor."""

import json
import logging
import uuid
import zipfile
import io
import os
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import List
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse

# Add project root to sys.path so 'shared' module is importable
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from config import Settings
from exceptions import InvoiceExtractionError, FileValidationError, QualityRejectionError
from models import RejectionDetails, RejectionResponse, BulkUploadResponse, StatusResponse
from file_parser import FileParser
from extraction_engine import ExtractionEngine
from output_formatter import OutputFormatter
from rejection_handler import RejectionHandler
from database import DatabaseManager
from mcp_db_client import MCPDBClient
from output_validator import validate_extraction_output

# Import Agent 2 validator for inline validation trigger
# Agent 2's dir must be at front of sys.path so its `from models import` resolves correctly
_agent2_dir = os.path.join(os.path.dirname(__file__), "..", "..", "Agent 2")
sys.path.insert(0, _agent2_dir)
from validator import InvoiceValidator  # noqa: imports Agent 2 models internally
sys.path.remove(_agent2_dir)  # Remove to avoid polluting Agent 1's namespace

# Import Agent 3 email sender for approval notifications
_agent3_dir = os.path.join(os.path.dirname(__file__), "..", "..", "Agent 3 - Approval Notifier")
sys.path.insert(0, _agent3_dir)
from email_sender import send_approval_email  # noqa
sys.path.remove(_agent3_dir)

# --- Logging setup ---
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("invoice_extractor")

settings = Settings()

# Pipeline components
file_parser = FileParser()
extraction_engine = ExtractionEngine(settings)
output_formatter = OutputFormatter()
rejection_handler = RejectionHandler()

# Database (kept for read-only operations: status counts, file serving)
db = DatabaseManager(settings.database_url)
db.init_db()

# MCP client for database write operations (initialized at startup)
mcp_db: MCPDBClient | None = None

# Uploads directory
UPLOADS_DIR = Path("./uploads")
UPLOADS_DIR.mkdir(exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage MCP client lifecycle — connect at startup, disconnect at shutdown."""
    global mcp_db
    mcp_server_path = os.path.join(os.path.dirname(__file__), settings.mcp_server_path)
    mcp_db = MCPDBClient(mcp_server_path)
    try:
        await mcp_db.connect()
        logger.info("MCP database client connected successfully")
    except Exception as e:
        logger.error(f"Failed to connect MCP client at startup: {e}")
        mcp_db = None

    yield

    # Shutdown: disconnect MCP client
    if mcp_db is not None:
        try:
            await mcp_db.disconnect()
            logger.info("MCP database client disconnected")
        except Exception as e:
            logger.error(f"Error disconnecting MCP client: {e}")


app = FastAPI(title="Invoice Data Extractor", lifespan=lifespan)

# Error code definitions with supplier actions
ERROR_CODES = {
    "QA_001": {
        "message": "Text illegible / quality too low",
        "action": "Re-scan the document at higher resolution (300 DPI minimum)",
    },
    "QA_002": {
        "message": "Document blurred/out of focus",
        "action": "Re-scan or re-photograph the document ensuring it is in focus",
    },
    "QA_003": {
        "message": "Document partially cut off",
        "action": "Re-scan ensuring the entire document is visible within the frame",
    },
    "QA_005": {
        "message": "Multiple documents in one upload",
        "action": "Upload each invoice as a separate file",
    },
    "EXTRACT_001": {
        "message": "Extraction failed due to API error",
        "action": "Try uploading the invoice again",
    },
    "FORMAT_001": {
        "message": "Unsupported file format",
        "action": "Upload the invoice in one of the supported formats: PDF, TIFF, JPG, or PNG",
    },
    "FORMAT_002": {
        "message": "File is corrupted or cannot be parsed",
        "action": "Re-export or re-scan the document and upload a valid file",
    },
    "SIZE_001": {
        "message": "File exceeds maximum size (10MB)",
        "action": "Reduce the file size (e.g., lower resolution or compress) and re-upload",
    },
    "SIZE_002": {
        "message": "File is empty (0 bytes)",
        "action": "Upload a valid non-empty invoice file",
    },
}

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(InvoiceExtractionError)
async def extraction_error_handler(
    request: Request, exc: InvoiceExtractionError
) -> JSONResponse:
    """Convert all extraction errors to structured REJECTED responses."""
    logger.error(f"InvoiceExtractionError: code={exc.error_code}, fields={exc.affected_fields}")

    error_info = ERROR_CODES.get(
        exc.error_code,
        {"message": "Unknown error", "action": "Contact support"},
    )

    rejection = RejectionResponse(
        status="REJECTED",
        error_code=exc.error_code,
        error_message=error_info["message"],
        supplier_action=error_info["action"],
        details=RejectionDetails(
            affected_fields=exc.affected_fields,
            quality_score=exc.quality_score,
            timestamp=datetime.now(timezone.utc).isoformat(),
        ),
    )

    return JSONResponse(status_code=422, content=rejection.model_dump())


@app.get("/api/health")
async def health_check() -> dict:
    """Returns service health status."""
    return {"status": "healthy"}


@app.get("/api/status")
async def get_status() -> StatusResponse:
    """Return aggregated invoice counts by processing status."""
    logger.info("Status query requested")
    counts = db.get_status_counts()
    return StatusResponse(**counts)


@app.get("/api/invoices/{invoice_id}/file")
async def get_invoice_file(invoice_id: int):
    """Serve the original invoice file for viewing/download."""
    session = db.get_session()
    try:
        from database import InvoiceRecord
        invoice = session.query(InvoiceRecord).filter(InvoiceRecord.invoice_id == invoice_id).first()
        if not invoice:
            raise HTTPException(status_code=404, detail="Invoice not found")
        if not invoice.file_path or not os.path.exists(invoice.file_path):
            raise HTTPException(status_code=404, detail="Invoice file not found on disk")

        return FileResponse(
            path=invoice.file_path,
            filename=invoice.file_name,
            media_type="application/octet-stream",
        )
    finally:
        session.close()


@app.post("/api/extract")
async def extract_invoice(invoice_file: UploadFile = File(...)) -> dict:
    """
    Accepts an invoice file, extracts structured data, stores in DB,
    and returns SUCCESS with extraction results or REJECTED with error details.
    """
    filename = invoice_file.filename or ""
    logger.info(f"Single extract: file={filename}")

    # 1. Validate file extension
    ext = ""
    if "." in filename:
        ext = filename.rsplit(".", 1)[-1].lower()

    allowed_extensions = {"pdf", "tiff", "tif", "jpg", "jpeg", "png"}
    if ext not in allowed_extensions:
        raise FileValidationError("FORMAT_001")

    # 2. Read file bytes and validate size
    file_bytes = await invoice_file.read()

    if len(file_bytes) == 0:
        raise FileValidationError("SIZE_002")

    if len(file_bytes) > settings.max_file_size_bytes:
        raise FileValidationError("SIZE_001")

    # 3. Save file to uploads directory
    file_path = None
    try:
        unique_name = f"{uuid.uuid4().hex}_{filename}"
        file_path = str(UPLOADS_DIR / unique_name)
        with open(file_path, "wb") as f:
            f.write(file_bytes)
        logger.info(f"Saved file: {file_path}")
    except Exception as e:
        logger.error(f"File save failed for {filename}: {e}")

    # 4. Parse file content
    logger.info(f"Parsing file: {filename}, size={len(file_bytes)} bytes")
    parse_result = file_parser.parse(file_bytes, filename)
    logger.info(f"Parse result: type={parse_result.content_type}, file_type={parse_result.file_type}")

    # 5. Extract data via Claude API
    logger.info("Calling extraction engine...")
    extraction_result = extraction_engine.extract(parse_result)
    logger.info(f"Extraction result: status={extraction_result.status}")

    # 6. Handle REJECTED status
    if extraction_result.status == "REJECTED":
        logger.warning(f"REJECTED: code={extraction_result.rejection_code}, reason={extraction_result.rejection_reason}")
        raise QualityRejectionError(
            error_code=extraction_result.rejection_code or "QA_002",
        )

    # 7. Format output
    logger.info("Formatting output...")
    result = output_formatter.format(extraction_result, parse_result, filename)

    # 8. Layer 4: Validate output for anomalies
    result = validate_extraction_output(result)

    # 9. Return extraction result (DB store + validation happens when user clicks "Send to Validation")
    logger.info(f"Extract complete: {filename}")
    return result


@app.post("/api/validate")
async def validate_invoice_data(request: Request) -> dict:
    """
    Receives extracted invoice data, stores it in the central DB,
    and triggers Agent 2 validation.
    Called when user clicks 'Send to Validation' in the UI.
    """
    extraction_data = await request.json()
    logger.info("Validate endpoint called — storing and triggering Agent 2")

    if mcp_db is None:
        return {"validation": {"status": "ERROR", "message": "MCP client not available"}}

    try:
        # Extract fields from the extraction result
        header = extraction_data.get("header_data", {})
        vendor_name = header.get("vendor_name", {}).get("value", "")
        invoice_number = header.get("invoice_id", {}).get("value", "") or "UNKNOWN"
        invoice_date = header.get("invoice_date", {}).get("value", "")
        invoice_amount_val = header.get("invoice_amount", {}).get("value", 0)
        po_number = header.get("po_number", {}).get("value", "")

        # Convert amount to float
        if isinstance(invoice_amount_val, str):
            invoice_amount_val = float(invoice_amount_val.replace(",", "").replace("$", "").replace("₹", "").strip() or "0")
        else:
            invoice_amount_val = float(invoice_amount_val or 0)

        # Lookup vendor_id from vendor name
        vendor_id = 0
        if vendor_name:
            try:
                vendor_result = await mcp_db._client.call_tool("lookup_vendor", {"vendor_name": vendor_name})
                if vendor_result.get("status") == "FOUND":
                    vendor_id = vendor_result["vendor_id"]
            except Exception as e:
                logger.warning(f"Vendor lookup failed for '{vendor_name}': {e}")

        # Create invoice record in DB
        invoice_id = await mcp_db.create_invoice(
            vendor_id=vendor_id if vendor_id > 0 else 1,
            invoice_number=invoice_number,
            invoice_date=invoice_date or "2026-01-01",
            invoice_amount=invoice_amount_val if invoice_amount_val > 0 else 1.0,
            currency="INR",
            po_number=po_number or "N/A",
            file_name=extraction_data.get("extraction_metadata", {}).get("file_name", ""),
            file_path="",
        )

        if not invoice_id:
            return {"validation": {"status": "ERROR", "message": "Failed to create invoice record"}}

        logger.info(f"Created invoice record: invoice_id={invoice_id}")

        # Store extraction JSON
        overall_confidence = extraction_data.get("extraction_metadata", {}).get("overall_confidence")
        total_fields_flagged = extraction_data.get("extraction_quality", {}).get("total_fields_flagged", 0)
        success = await mcp_db.store_extraction(
            invoice_id=invoice_id,
            extracted_json=json.dumps(extraction_data),
            overall_confidence=overall_confidence,
            total_fields_flagged=total_fields_flagged,
        )

        if not success:
            return {"validation": {"status": "ERROR", "message": "Failed to store extraction"}}

        logger.info(f"Stored extraction: invoice_id={invoice_id}")

        # Trigger Agent 2 validation
        validator = InvoiceValidator(mcp_db._client)
        invoice_data = {
            "invoice_id": invoice_id,
            "extracted_json": json.dumps(extraction_data),
        }
        validation_result = await validator.validate_invoice(invoice_data)

        # Write validation result to DB
        flags_json = json.dumps(validation_result.flags)
        await mcp_db._client.call_tool("update_validation_result", {
            "invoice_id": invoice_id,
            "status": validation_result.overall_status,
            "validation_flags": flags_json,
        })

        logger.info(f"Validation complete: invoice_id={invoice_id}, status={validation_result.overall_status}")

        # Trigger Agent 3 — send approval notification email
        checks_for_email = [
            {"name": c.check_name, "passed": c.passed, "message": c.message}
            for c in validation_result.checks
        ]
        try:
            # Find the PDF file in uploads directory
            file_name_from_meta = extraction_data.get("extraction_metadata", {}).get("file_name", "")
            pdf_path = None
            if file_name_from_meta:
                # Search uploads dir for a file containing this name
                uploads_dir = os.path.join(os.path.dirname(__file__), "uploads")
                if os.path.exists(uploads_dir):
                    for f in os.listdir(uploads_dir):
                        if file_name_from_meta in f:
                            pdf_path = os.path.join(uploads_dir, f)
                            break

            send_approval_email(
                invoice_number=invoice_number,
                vendor_name=vendor_name,
                invoice_amount=invoice_amount_val,
                invoice_date=invoice_date,
                po_number=po_number,
                validation_status=validation_result.overall_status,
                validation_checks=checks_for_email,
                validation_flags=validation_result.flags,
                pdf_path=pdf_path,
            )
            logger.info(f"Agent 3: Approval email sent for invoice {invoice_number} (pdf={'attached' if pdf_path else 'none'})")
        except Exception as email_err:
            logger.warning(f"Agent 3: Email notification failed: {email_err}")

        return {
            "invoice_id": invoice_id,
            "validation": {
                "status": validation_result.overall_status,
                "recommendation": validation_result.recommendation,
                "checks": checks_for_email,
                "flags": validation_result.flags,
            }
        }
    except Exception as e:
        logger.error(f"Validation failed: {e}")
        return {"validation": {"status": "ERROR", "message": str(e)}}


@app.post("/api/extract-bulk")
async def extract_bulk(invoice_files: List[UploadFile] = File(...)) -> dict:
    """
    Process multiple invoices sequentially. Accepts individual files or a single zip.
    Returns summary with counts.
    """
    job_id = str(uuid.uuid4())
    logger.info(f"Bulk extract started: job_id={job_id}, files_received={len(invoice_files)}")

    # Check if single zip file was uploaded
    files_to_process = []
    if len(invoice_files) == 1 and invoice_files[0].filename and invoice_files[0].filename.lower().endswith(".zip"):
        logger.info("Zip file detected — extracting contents")
        zip_bytes = await invoice_files[0].read()
        try:
            with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
                for name in zf.namelist():
                    # Skip directories and hidden files
                    if name.endswith("/") or name.startswith("__") or name.startswith("."):
                        continue
                    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
                    if ext in {"pdf", "tiff", "tif", "jpg", "jpeg", "png"}:
                        file_bytes = zf.read(name)
                        files_to_process.append((name, file_bytes))
                    else:
                        logger.warning(f"Skipping unsupported file in zip: {name}")
        except zipfile.BadZipFile:
            raise HTTPException(status_code=400, detail="Invalid zip file")
    else:
        # Multiple individual files
        for f in invoice_files:
            file_bytes = await f.read()
            files_to_process.append((f.filename or "unknown", file_bytes))

    # Validate file count
    if len(files_to_process) == 0:
        raise HTTPException(status_code=400, detail="At least one valid file is required")
    if len(files_to_process) > settings.max_bulk_files:
        raise HTTPException(status_code=400, detail=f"Maximum batch size is {settings.max_bulk_files} files")

    total = len(files_to_process)
    extracted_count = 0
    failed_count = 0
    invoice_results = []  # Per-invoice results for frontend

    logger.info(f"Processing {total} files for job {job_id}")

    # Process each file sequentially
    for idx, (filename, file_bytes) in enumerate(files_to_process, 1):
        logger.info(f"[{idx}/{total}] Processing: {filename}")

        try:
            # Validate
            ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
            if ext not in {"pdf", "tiff", "tif", "jpg", "jpeg", "png"}:
                logger.warning(f"[{idx}/{total}] Skipped (unsupported format): {filename}")
                failed_count += 1
                continue

            if len(file_bytes) == 0:
                logger.warning(f"[{idx}/{total}] Skipped (empty file): {filename}")
                failed_count += 1
                continue

            if len(file_bytes) > settings.max_file_size_bytes:
                logger.warning(f"[{idx}/{total}] Skipped (too large): {filename}")
                failed_count += 1
                continue

            # Save file
            unique_name = f"{uuid.uuid4().hex}_{filename}"
            file_path = str(UPLOADS_DIR / unique_name)
            with open(file_path, "wb") as f:
                f.write(file_bytes)

            # Parse
            parse_result = file_parser.parse(file_bytes, filename)

            # Extract
            extraction_result = extraction_engine.extract(parse_result)

            if extraction_result.status == "REJECTED":
                logger.warning(f"[{idx}/{total}] Rejected by model: {filename} ({extraction_result.rejection_code})")
                failed_count += 1
                continue

            # Format
            result = output_formatter.format(extraction_result, parse_result, filename)

            # Layer 4: Validate output
            result = validate_extraction_output(result)

            # Store in DB via MCP (after extraction, with real data)
            if mcp_db is not None:
                header = result.get("header_data", {})
                vendor_name = header.get("vendor_name", {}).get("value", "")
                invoice_number = header.get("invoice_id", {}).get("value", "") or filename
                invoice_date = header.get("invoice_date", {}).get("value", "")
                invoice_amount_val = header.get("invoice_amount", {}).get("value", 0)
                po_number = header.get("po_number", {}).get("value", "")

                if isinstance(invoice_amount_val, str):
                    invoice_amount_val = float(invoice_amount_val.replace(",", "").replace("$", "").replace("₹", "").strip() or "0")
                else:
                    invoice_amount_val = float(invoice_amount_val or 0)

                # Lookup vendor_id
                vendor_id = 0
                if vendor_name:
                    try:
                        vendor_result = await mcp_db._client.call_tool("lookup_vendor", {"vendor_name": vendor_name})
                        if vendor_result.get("status") == "FOUND":
                            vendor_id = vendor_result["vendor_id"]
                    except Exception:
                        pass

                invoice_id = await mcp_db.create_invoice(
                    vendor_id=vendor_id if vendor_id > 0 else 1,
                    invoice_number=invoice_number or filename,
                    invoice_date=invoice_date or "2026-01-01",
                    invoice_amount=invoice_amount_val if invoice_amount_val > 0 else 1.0,
                    currency="INR",
                    po_number=po_number or "N/A",
                    file_name=filename,
                    file_path=file_path,
                )

                if invoice_id:
                    # Store extraction
                    overall_confidence = result.get("extraction_metadata", {}).get("overall_confidence")
                    total_fields_flagged = result.get("extraction_quality", {}).get("total_fields_flagged", 0)
                    await mcp_db.store_extraction(
                        invoice_id=invoice_id,
                        extracted_json=json.dumps(result),
                        overall_confidence=overall_confidence,
                        total_fields_flagged=total_fields_flagged,
                    )

                    # Trigger validation
                    try:
                        validator = InvoiceValidator(mcp_db._client)
                        invoice_data = {"invoice_id": invoice_id, "extracted_json": json.dumps(result)}
                        validation_result = await validator.validate_invoice(invoice_data)
                        flags_json = json.dumps(validation_result.flags)
                        await mcp_db._client.call_tool("update_validation_result", {
                            "invoice_id": invoice_id,
                            "status": validation_result.overall_status,
                            "validation_flags": flags_json,
                        })
                        logger.info(f"[{idx}/{total}] Validated: {validation_result.overall_status}")

                        # Agent 3: Send email notification
                        checks_for_email = [
                            {"name": c.check_name, "passed": c.passed, "message": c.message}
                            for c in validation_result.checks
                        ]
                        try:
                            send_approval_email(
                                invoice_number=invoice_number or filename,
                                vendor_name=vendor_name,
                                invoice_amount=invoice_amount_val,
                                invoice_date=invoice_date,
                                po_number=po_number,
                                validation_status=validation_result.overall_status,
                                validation_checks=checks_for_email,
                                validation_flags=validation_result.flags,
                                pdf_path=file_path,
                            )
                        except Exception as email_err:
                            logger.warning(f"[{idx}/{total}] Email notification failed: {email_err}")

                        invoice_results.append({
                            "filename": filename,
                            "invoice_id": invoice_id,
                            "invoice_number": invoice_number or filename,
                            "status": validation_result.overall_status,
                            "flags": validation_result.flags,
                        })
                    except Exception as ve:
                        logger.error(f"[{idx}/{total}] Validation failed: {ve}")
                        invoice_results.append({
                            "filename": filename,
                            "invoice_id": invoice_id,
                            "invoice_number": invoice_number or filename,
                            "status": "ERROR",
                            "flags": [str(ve)],
                        })

            extracted_count += 1
            overall_conf = result.get("extraction_metadata", {}).get("overall_confidence")
            logger.info(f"[{idx}/{total}] Success: {filename} (confidence={overall_conf})")

        except Exception as e:
            logger.error(f"[{idx}/{total}] Failed: {filename} — {type(e).__name__}: {e}")
            failed_count += 1
            continue

    logger.info(f"Bulk extract complete: job_id={job_id}, total={total}, extracted={extracted_count}, failed={failed_count}")

    return {
        "total": total,
        "extracted": extracted_count,
        "failed": failed_count,
        "job_id": job_id,
        "results": invoice_results,
    }
