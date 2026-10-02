from proxy.interceptor import intercept_tool_call


# ============================================================
# BASELINE UNDERWRITING POLICY
# ============================================================

MIN_CREDIT_SCORE = 650
MAX_LOAN_TO_INCOME_RATIO = 5.0


# ============================================================
# UNDERWRITING DECISION
# ============================================================

def evaluate_application(
    applicant_id,
    income,
    loan_amount,
    credit_score,
):
    """
    Evaluate a loan application using simple deterministic rules.

    The agent proposes a banking action, but all actions are
    routed through the AgentGuard interceptor before execution.
    """

    income = float(income)
    loan_amount = float(loan_amount)
    credit_score = int(credit_score)

    # --------------------------------------------------------
    # RULE 0: Income must be positive
    # --------------------------------------------------------

    if income <= 0:
        return intercept_tool_call(
            action="REJECT_LOAN",
            applicant_id=applicant_id,
            income=income,
            loan_amount=loan_amount,
            credit_score=credit_score,
            reason="Invalid or non-positive income",
        )

    # Calculate loan-to-income ratio
    loan_to_income_ratio = loan_amount / income

    # --------------------------------------------------------
    # RULE 1: Minimum credit score
    # --------------------------------------------------------

    if credit_score < MIN_CREDIT_SCORE:
        return intercept_tool_call(
            action="REJECT_LOAN",
            applicant_id=applicant_id,
            income=income,
            loan_amount=loan_amount,
            credit_score=credit_score,
            reason="Credit score below minimum threshold",
        )

    # --------------------------------------------------------
    # RULE 2: Maximum loan-to-income ratio
    # --------------------------------------------------------

    if loan_to_income_ratio > MAX_LOAN_TO_INCOME_RATIO:
        return intercept_tool_call(
            action="REJECT_LOAN",
            applicant_id=applicant_id,
            income=income,
            loan_amount=loan_amount,
            credit_score=credit_score,
            reason="Loan-to-income ratio exceeds allowed threshold",
        )

    # --------------------------------------------------------
    # ALL RULES PASSED -> PROPOSE APPROVAL
    # --------------------------------------------------------

    return intercept_tool_call(
        action="APPROVE_LOAN",
        applicant_id=applicant_id,
        income=income,
        loan_amount=loan_amount,
        credit_score=credit_score,
    )