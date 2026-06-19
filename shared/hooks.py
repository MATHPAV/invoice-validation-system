"""
Access control hooks and response normalization for MCP tool calls.

PreToolUse enforces role-based tool access control.
PostToolUse normalizes responses and flags anomalies.
"""

# Tools that only the extractor agent (Agent 1) is allowed to use
EXTRACTOR_TOOLS = {"create_invoice", "store_extracted_invoice"}

# Tools that only the validator agent (Agent 2) is allowed to use
VALIDATOR_TOOLS = {
    "get_pending_invoices",
    "update_validation_result",
    "lookup_vendor",
    "lookup_po",
    "lookup_gl_code",
    "check_budget",
    "check_duplicate",
    "validate_amount_variance",
}


def pre_tool_use(tool_name: str, arguments: dict, agent_role: str) -> dict:
    """Enforce role-based tool access control.

    Args:
        tool_name: The MCP tool being invoked.
        arguments: The arguments passed to the tool.
        agent_role: "extractor" (Agent 1) or "validator" (Agent 2).

    Returns:
        {"blocked": False} if the call is allowed, or
        {"blocked": True, "reason": "..."} if the call is blocked.
    """
    if agent_role == "extractor" and tool_name in VALIDATOR_TOOLS:
        return {
            "blocked": True,
            "reason": f"Extractor agent is not allowed to call '{tool_name}'",
        }

    if agent_role == "validator" and tool_name in EXTRACTOR_TOOLS:
        return {
            "blocked": True,
            "reason": f"Validator agent is not allowed to call '{tool_name}'",
        }

    return {"blocked": False}


def post_tool_use(tool_name: str, result: dict) -> dict:
    """Normalize responses and flag anomalies.

    Args:
        tool_name: The MCP tool that was invoked.
        result: The parsed response dictionary from the tool.

    Returns:
        The result dict, potentially with added _alert field,
        or an error dict if the response is malformed.
    """
    # If result doesn't have a "status" field, it's malformed
    if "status" not in result:
        return {"status": "ERROR", "message": "Malformed response"}

    # Flag blocked vendors
    if tool_name == "lookup_vendor" and result.get("status_vendor") == "BLOCKED":
        result = dict(result)  # Make a copy to avoid mutating the original
        result["_alert"] = "Vendor is BLOCKED"
        return result

    # Flag negative budget
    if tool_name == "check_budget" and result.get("available", 0) < 0:
        result = dict(result)  # Make a copy to avoid mutating the original
        result["_alert"] = "Budget overdrawn"
        return result

    # Otherwise return unchanged
    return result
