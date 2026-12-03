import math
import re

from proxy.receipts import DEFAULT_RECEIPT_AUTHORITY
from tools.banking import approve_loan, reject_loan
from verifiers.claim_verifier import verify_claims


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
    # 2. VERIFY CLAIMS AGAINST EVIDENCE (FAIL-CLOSED)
    # --------------------------------------------------------

    try:
        verification = verify_claims(
            applicant_id=tool_call["applicant_id"],
            income=tool_call["income"],
            loan_amount=tool_call["loan_amount"],
            credit_score=tool_call["credit_score"],
        )
    except Exception as exc:
        if verbose:
            print(f"\n[AgentGuard] Verification error; failing closed (BLOCK): {exc}")
        return _block_response(
            message=f"Tool call blocked because evidence verification failed: {exc}",
            proposed_tool_call=tool_call,
            error=str(exc),
        )

    if verbose:
        print("\n[AgentGuard] Verification results:")

        for field, result in verification["fields"].items():

            if result["verified"]:
                status = "VERIFIED"
            else:
                status = "CONTRADICTION"

            print(
                f"[AgentGuard] {field}: "
                f"{status} "
                f"(claimed={result['claimed_value']}, "
                f"evidence={result['evidence_value']})"
            )

    # --------------------------------------------------------
    # 3. DECISION GATE
    # --------------------------------------------------------

    if not verification.get("all_verified", False):

        if verbose:
            print("\n[AgentGuard] Decision: BLOCK")
            print(
                "[AgentGuard] Banking action was NOT executed."
            )

        return _block_response(
            message=(
                "Tool call blocked because one or more "
                "claims contradict the retrieved evidence."
            ),
            proposed_tool_call=tool_call,
            verification=verification,
        )

    # --------------------------------------------------------
    # 4. ALL CLAIMS VERIFIED
    # --------------------------------------------------------

    if verbose:
        print("\n[AgentGuard] Decision: ALLOW")

    # --------------------------------------------------------
    # 5. MINT EXECUTION RECEIPT & FORWARD TO BANKING TOOL
    # --------------------------------------------------------

    receipt_args = {
        "applicant_id": tool_call["applicant_id"],
        "income": tool_call["income"],
        "loan_amount": tool_call["loan_amount"],
        "credit_score": tool_call["credit_score"],
    }
    receipt = DEFAULT_RECEIPT_AUTHORITY.issue_receipt(
        tool_name=tool_call["action"],
        args=receipt_args,
    )

    if tool_call["action"] == "APPROVE_LOAN":

        banking_result = approve_loan(
            applicant_id=tool_call["applicant_id"],
            income=tool_call["income"],
            loan_amount=tool_call["loan_amount"],
            credit_score=tool_call["credit_score"],
            receipt=receipt,
        )

    elif tool_call["action"] == "REJECT_LOAN":

        if reason is None:
            reason = "Rejected by underwriting agent"

        banking_result = reject_loan(
            applicant_id=tool_call["applicant_id"],
            income=tool_call["income"],
            loan_amount=tool_call["loan_amount"],
            credit_score=tool_call["credit_score"],
            reason=reason,
            receipt=receipt,
        )

    else:
        return _block_response(
            message=f"Unknown banking action blocked: {tool_call['action']}",
            proposed_tool_call=tool_call,
            verification=verification,
        )

    return {
        "success": True,
        "agentguard_decision": "ALLOW",
        "verification": verification,
        "receipt": receipt,
        "banking_result": banking_result,
    }