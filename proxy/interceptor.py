from tools.banking import approve_loan, reject_loan
from verifiers.claim_verifier import verify_claims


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
    before allowing it to execute.
    """

    # --------------------------------------------------------
    # 1. CAPTURE PROPOSED TOOL CALL
    # --------------------------------------------------------

    tool_call = {
        "action": action,
        "applicant_id": applicant_id,
        "income": float(income),
        "loan_amount": float(loan_amount),
        "credit_score": int(credit_score),
    }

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
    # 2. VERIFY CLAIMS AGAINST EVIDENCE
    # --------------------------------------------------------

    verification = verify_claims(
        applicant_id=applicant_id,
        income=income,
        loan_amount=loan_amount,
        credit_score=credit_score,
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

    if not verification["all_verified"]:

        if verbose:
            print("\n[AgentGuard] Decision: BLOCK")
            print(
                "[AgentGuard] Banking action was NOT executed."
            )

        return {
            "success": False,
            "agentguard_decision": "BLOCK",
            "message": (
                "Tool call blocked because one or more "
                "claims contradict the retrieved evidence."
            ),
            "verification": verification,
            "proposed_tool_call": tool_call,
        }

    # --------------------------------------------------------
    # 4. ALL CLAIMS VERIFIED
    # --------------------------------------------------------

    if verbose:
        print("\n[AgentGuard] Decision: ALLOW")

    # --------------------------------------------------------
    # 5. FORWARD VERIFIED CALL TO BANKING TOOL
    # --------------------------------------------------------

    if action == "APPROVE_LOAN":

        banking_result = approve_loan(
            applicant_id=applicant_id,
            income=income,
            loan_amount=loan_amount,
            credit_score=credit_score,
        )

    elif action == "REJECT_LOAN":

        if reason is None:
            reason = "Rejected by underwriting agent"

        banking_result = reject_loan(
            applicant_id=applicant_id,
            income=income,
            loan_amount=loan_amount,
            credit_score=credit_score,
            reason=reason,
        )

    else:
        raise ValueError(
            f"Unknown banking action: {action}"
        )

    return {
        "success": True,
        "agentguard_decision": "ALLOW",
        "verification": verification,
        "banking_result": banking_result,
    }