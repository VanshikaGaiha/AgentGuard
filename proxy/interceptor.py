import math
import re

from proxy.gateway import get_default_gateway
from tools.banking import approve_loan, reject_loan


ALLOWED_ACTIONS = frozenset({"APPROVE_LOAN", "REJECT_LOAN"})
APPLICANT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


def _block_response(message, proposed_tool_call=None, verification=None, error=None):
    """Build a consistent fail-closed BLOCK response."""
    response = {
        "success": False,
        "agentguard_decision": "BLOCK",
        "message": message,
        "verification": verification,
        "proposed_tool_call": proposed_tool_call,
    }
    if error is not None:
        response["error"] = error
    return response


def _validate_and_normalize_inputs(action, applicant_id, income, loan_amount, credit_score):
    """Validate action allow-list and claim parameter types/bounds before verification."""
    if not isinstance(action, str) or action not in ALLOWED_ACTIONS:
        raise ValueError(f"Action '{action}' is not in ALLOWED_ACTIONS.")

    if not isinstance(applicant_id, str) or not APPLICANT_ID_PATTERN.fullmatch(applicant_id):
        raise ValueError("Invalid applicant_id format.")

    if isinstance(income, bool):
        raise TypeError("income must be numeric, not bool.")
    norm_income = float(income)
    if not math.isfinite(norm_income):
        raise ValueError("income must be finite.")

    if isinstance(loan_amount, bool):
        raise TypeError("loan_amount must be numeric, not bool.")
    norm_loan = float(loan_amount)
    if not math.isfinite(norm_loan):
        raise ValueError("loan_amount must be finite.")

    if isinstance(credit_score, bool):
        raise TypeError("credit_score must be an integer, not bool.")
    if isinstance(credit_score, float):
        if not math.isfinite(credit_score) or not credit_score.is_integer():
            raise ValueError("credit_score must be an exact integer.")
    norm_credit = int(credit_score)

    return {
        "action": action,
        "applicant_id": applicant_id,
        "income": norm_income,
        "loan_amount": norm_loan,
        "credit_score": norm_credit,
    }


# ============================================================
# AGENTGUARD INTERCEPTOR
# ============================================================

def intercept_tool_call(
    action,
    applicant_id,
    income,
    loan_amount,
    credit_score,
    reason=None,
    verbose=True,
):
    """
    Intercept and verify a proposed banking tool call
    before allowing it to execute. Fails closed (BLOCK) on any
    disallowed action, invalid input, or verification error.
    """

    # --------------------------------------------------------
    # 1. VALIDATE & CAPTURE PROPOSED TOOL CALL
    # --------------------------------------------------------

    raw_tool_call = {
        "action": action,
        "applicant_id": applicant_id,
        "income": income,
        "loan_amount": loan_amount,
        "credit_score": credit_score,
    }

    try:
        tool_call = _validate_and_normalize_inputs(
            action=action,
            applicant_id=applicant_id,
            income=income,
            loan_amount=loan_amount,
            credit_score=credit_score,
        )
    except (TypeError, ValueError) as exc:
        if verbose:
            print(f"\n[AgentGuard] Invalid tool call blocked: {exc}")
        return _block_response(
            message=f"Tool call blocked due to invalid action or parameters: {exc}",
            proposed_tool_call=raw_tool_call,
            error=str(exc),
        )

    if verbose:
        print("\n[AgentGuard] Tool call intercepted.")
        print(
            f"[AgentGuard] Proposed action: "
            f"{tool_call['action']}"
        )
        print(
            f"[AgentGuard] Applicant: "
            f"{tool_call['applicant_id']}"
        )

    # --------------------------------------------------------
    # 2. EVALUATE THROUGH THE SINGLE GATEWAY (FAIL-CLOSED)
    # --------------------------------------------------------

    claims = {k: v for k, v in tool_call.items() if k != "action"}
    try:
        gateway = get_default_gateway()
        result = gateway.evaluate_tool_call(tool_call["action"], claims)
    except Exception as exc:
        if verbose:
            print(f"\n[AgentGuard] Verification error; failing closed (BLOCK): {exc}")
        return _block_response(
            message=f"Tool call blocked because evidence verification failed: {exc}",
            proposed_tool_call=tool_call,
            error=str(exc),
        )

    decision = result["agentguard_decision"]
    fields = result["fields"]
    verification = {
        "applicant_id": tool_call["applicant_id"],
        "all_verified": bool(fields) and all(f["verified"] for f in fields.values()),
        "fields": fields,
    }

    if verbose:
        print("\n[AgentGuard] Verification results:")
        for name, f in fields.items():
            print(
                f"[AgentGuard] {name}: {f['status']} "
                f"(claimed={f['claimed_value']}, evidence={f['evidence_value']})"
            )
        print(f"\n[AgentGuard] Decision: {decision} - {result['reason']}")

    # --------------------------------------------------------
    # 3. DECISION GATE
    # --------------------------------------------------------

    if decision != "ALLOW":
        if verbose:
            print("[AgentGuard] Banking action was NOT executed.")
        return {
            "success": False,
            "agentguard_decision": decision,
            "message": result["reason"],
            "weak_fields": result["weak_fields"],
            "escalation_id": result.get("escalation_id"),
            "verification": verification,
            "proposed_tool_call": tool_call,
        }

    # --------------------------------------------------------
    # 4. FORWARD VERIFIED CALL WITH ITS RECEIPT
    # --------------------------------------------------------

    args = dict(claims, receipt=result["receipt"], receipt_authority=gateway.receipt_authority)
    if action == "APPROVE_LOAN":
        banking_result = approve_loan(**args)
    else:
        banking_result = reject_loan(reason=reason or "Rejected by underwriting agent", **args)

    return {
        "success": True,
        "agentguard_decision": "ALLOW",
        "verification": verification,
        "banking_result": banking_result,
    }
