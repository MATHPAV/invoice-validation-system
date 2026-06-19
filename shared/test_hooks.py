"""
Property-based tests for shared/hooks.py using Hypothesis.

Tests verify:
- pre_tool_use correctly blocks/allows based on role
- post_tool_use is idempotent on valid responses
- post_tool_use adds _alert for blocked vendor
- post_tool_use adds _alert for negative budget
"""

import pytest
from hypothesis import given, assume, settings
from hypothesis import strategies as st

from shared.hooks import (
    pre_tool_use,
    post_tool_use,
    EXTRACTOR_TOOLS,
    VALIDATOR_TOOLS,
)


# --- Strategies ---

# All known tool names
ALL_TOOLS = list(EXTRACTOR_TOOLS | VALIDATOR_TOOLS)

extractor_tool_st = st.sampled_from(sorted(EXTRACTOR_TOOLS))
validator_tool_st = st.sampled_from(sorted(VALIDATOR_TOOLS))
any_tool_st = st.sampled_from(sorted(ALL_TOOLS))
unknown_tool_st = st.text(min_size=1, max_size=30).filter(
    lambda t: t not in EXTRACTOR_TOOLS and t not in VALIDATOR_TOOLS
)

role_st = st.sampled_from(["extractor", "validator"])
arguments_st = st.dictionaries(
    keys=st.text(min_size=1, max_size=20),
    values=st.one_of(st.text(max_size=50), st.integers(), st.floats(allow_nan=False)),
    max_size=5,
)

# Valid result dicts (have a "status" field, no alert-triggering conditions)
valid_status_st = st.sampled_from(["OK", "CREATED", "UPDATED", "ERROR", "FOUND", "NOT_FOUND"])
valid_result_st = st.fixed_dictionaries(
    {"status": valid_status_st},
    optional={"message": st.text(max_size=50), "data": st.text(max_size=50)},
)

# Tool names that are NOT lookup_vendor or check_budget (for idempotence tests)
neutral_tool_st = st.sampled_from(sorted(
    t for t in ALL_TOOLS if t not in ("lookup_vendor", "check_budget")
))


# --- Property Tests for pre_tool_use ---


class TestPreToolUseProperties:
    """**Validates: Requirements 6.1, 6.2, 6.3, 6.4**"""

    @given(tool_name=validator_tool_st, arguments=arguments_st)
    @settings(max_examples=100)
    def test_extractor_blocked_from_validator_tools(self, tool_name, arguments):
        """Extractor agent must be blocked from using validator tools."""
        result = pre_tool_use(tool_name, arguments, "extractor")
        assert result["blocked"] is True
        assert "reason" in result
        assert tool_name in result["reason"]

    @given(tool_name=extractor_tool_st, arguments=arguments_st)
    @settings(max_examples=100)
    def test_validator_blocked_from_extractor_tools(self, tool_name, arguments):
        """Validator agent must be blocked from using extractor tools."""
        result = pre_tool_use(tool_name, arguments, "validator")
        assert result["blocked"] is True
        assert "reason" in result
        assert tool_name in result["reason"]

    @given(tool_name=extractor_tool_st, arguments=arguments_st)
    @settings(max_examples=100)
    def test_extractor_allowed_own_tools(self, tool_name, arguments):
        """Extractor agent is allowed to use extractor tools."""
        result = pre_tool_use(tool_name, arguments, "extractor")
        assert result["blocked"] is False

    @given(tool_name=validator_tool_st, arguments=arguments_st)
    @settings(max_examples=100)
    def test_validator_allowed_own_tools(self, tool_name, arguments):
        """Validator agent is allowed to use validator tools."""
        result = pre_tool_use(tool_name, arguments, "validator")
        assert result["blocked"] is False

    @given(tool_name=unknown_tool_st, arguments=arguments_st, role=role_st)
    @settings(max_examples=100)
    def test_unknown_tools_allowed_for_any_role(self, tool_name, arguments, role):
        """Tools not in either set are allowed for any role."""
        result = pre_tool_use(tool_name, arguments, role)
        assert result["blocked"] is False


# --- Property Tests for post_tool_use ---


class TestPostToolUseProperties:
    """**Validates: Requirements 7.4**"""

    @given(result=st.dictionaries(
        keys=st.text(min_size=1, max_size=20).filter(lambda k: k != "status"),
        values=st.text(max_size=50),
        max_size=5,
    ), tool_name=any_tool_st)
    @settings(max_examples=100)
    def test_malformed_response_without_status(self, result, tool_name):
        """Responses without 'status' field return error dict."""
        assume("status" not in result)
        output = post_tool_use(tool_name, result)
        assert output["status"] == "ERROR"
        assert output["message"] == "Malformed response"

    @given(tool_name=neutral_tool_st, result=valid_result_st)
    @settings(max_examples=100)
    def test_idempotent_on_valid_responses(self, tool_name, result):
        """Valid responses that don't trigger alerts are returned unchanged."""
        output = post_tool_use(tool_name, result)
        assert output == result

    @given(tool_name=neutral_tool_st, result=valid_result_st)
    @settings(max_examples=100)
    def test_double_application_idempotent(self, tool_name, result):
        """Applying post_tool_use twice gives the same result as once."""
        first = post_tool_use(tool_name, result)
        second = post_tool_use(tool_name, first)
        assert first == second

    @given(
        extra_fields=st.dictionaries(
            keys=st.text(min_size=1, max_size=20).filter(
                lambda k: k not in ("status", "status_vendor", "available", "_alert")
            ),
            values=st.text(max_size=50),
            max_size=3,
        )
    )
    @settings(max_examples=100)
    def test_blocked_vendor_adds_alert(self, extra_fields):
        """lookup_vendor with status_vendor=BLOCKED adds _alert field."""
        result = {"status": "FOUND", "status_vendor": "BLOCKED", **extra_fields}
        output = post_tool_use("lookup_vendor", result)
        assert "_alert" in output
        assert "BLOCKED" in output["_alert"]
        # Original fields preserved
        assert output["status"] == "FOUND"
        assert output["status_vendor"] == "BLOCKED"

    @given(
        available=st.integers(max_value=-1),
        extra_fields=st.dictionaries(
            keys=st.text(min_size=1, max_size=20).filter(
                lambda k: k not in ("status", "available", "_alert")
            ),
            values=st.text(max_size=50),
            max_size=3,
        ),
    )
    @settings(max_examples=100)
    def test_negative_budget_adds_alert(self, available, extra_fields):
        """check_budget with negative available adds _alert field."""
        result = {"status": "OK", "available": available, **extra_fields}
        output = post_tool_use("check_budget", result)
        assert "_alert" in output
        assert "overdrawn" in output["_alert"].lower() or "Budget" in output["_alert"]
        # Original fields preserved
        assert output["status"] == "OK"
        assert output["available"] == available

    @given(
        available=st.integers(min_value=0),
        extra_fields=st.dictionaries(
            keys=st.text(min_size=1, max_size=20).filter(
                lambda k: k not in ("status", "available", "_alert")
            ),
            values=st.text(max_size=50),
            max_size=3,
        ),
    )
    @settings(max_examples=100)
    def test_non_negative_budget_no_alert(self, available, extra_fields):
        """check_budget with non-negative available does NOT add _alert."""
        result = {"status": "OK", "available": available, **extra_fields}
        output = post_tool_use("check_budget", result)
        assert "_alert" not in output
