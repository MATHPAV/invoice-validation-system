"""
Agent 2 Validation Orchestrator — Entry Point

Initializes MCP client, runs validation on all pending invoices,
updates results in the database, and prints JSON output.
"""

import asyncio
import json
import logging
import os
import sys

# Add project root to sys.path so 'shared' is importable
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

# Add Agent 2 directory to sys.path for local imports
AGENT2_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AGENT2_DIR)

from shared.mcp_client import MCPClient, MCPClientError
from config import settings
from validator import InvoiceValidator
from models import ValidationResult, CheckResult

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="[Agent2] %(levelname)s: %(message)s"
)
logger = logging.getLogger(__name__)


def result_to_dict(result: ValidationResult) -> dict:
    """Convert a ValidationResult to a JSON-serializable dictionary."""
    return {
        "invoice_id": result.invoice_id,
        "overall_status": result.overall_status,
        "checks": [
            {
                "check_name": c.check_name,
                "passed": c.passed,
                "message": c.message,
            }
            for c in result.checks
        ],
        "flags": result.flags,
        "recommendation": result.recommendation,
    }


async def run_validation():
    """Main validation workflow."""
    server_path = settings.mcp_server_path
    logger.info(f"Connecting to MCP server at: {server_path}")

    async with MCPClient(server_path) as client:
        validator = InvoiceValidator(client)

        # Validate all pending invoices
        logger.info("Starting validation of pending invoices...")
        results = await validator.validate_all_pending()

        if not results:
            logger.info("No pending invoices to validate.")
            print(json.dumps({"results": [], "count": 0}, indent=2))
            return

        # Update validation results in database
        for result in results:
            try:
                flags_json = json.dumps(result.flags)
                await client.call_tool("update_validation_result", {
                    "invoice_id": result.invoice_id,
                    "status": result.overall_status,
                    "validation_flags": flags_json,
                })
                logger.info(
                    f"Invoice {result.invoice_id}: {result.overall_status} "
                    f"({result.recommendation})"
                )
            except MCPClientError as e:
                logger.error(
                    f"Failed to update validation result for invoice "
                    f"{result.invoice_id}: {e}"
                )

        # Print JSON output of all results
        output = {
            "results": [result_to_dict(r) for r in results],
            "count": len(results),
        }
        print(json.dumps(output, indent=2))


if __name__ == "__main__":
    asyncio.run(run_validation())
