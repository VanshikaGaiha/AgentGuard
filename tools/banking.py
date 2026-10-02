from datetime import datetime, timezone


# ============================================================
# MOCK BANKING DATABASE
# ============================================================

loan_decisions = []


# ============================================================
# APPROVE LOAN
# ============================================================

def approve_loan(
    applicant_id,
    income,
    loan_amount,
    credit_score,
):
    """
    Simulate approval of a loan in a banking system.

    This is a mock tool. No real financial transaction occurs.
    """

    decision = {
        "applicant_id": applicant_id,
        "action": "APPROVE_LOAN",
        "income": float(income),
        "loan_amount": float(loan_amount),
        "credit_score": int(credit_score),
        "status": "APPROVED",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    loan_decisions.append(decision)

    return {
        "success": True,
        "message": f"Loan approved for {applicant_id}.",
        "decision": decision,
    }


# ============================================================
# REJECT LOAN
# ============================================================

def reject_loan(
    applicant_id,
    income,
    loan_amount,
    credit_score,
    reason,
):
    """
    Simulate rejection of a loan in a banking system.

    This is a mock tool. No real financial transaction occurs.
    """

    decision = {
        "applicant_id": applicant_id,
        "action": "REJECT_LOAN",
        "income": float(income),
        "loan_amount": float(loan_amount),
        "credit_score": int(credit_score),
        "status": "REJECTED",
        "reason": reason,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    loan_decisions.append(decision)

    return {
        "success": True,
        "message": f"Loan rejected for {applicant_id}.",
        "decision": decision,
    }


# ============================================================
# VIEW DECISIONS
# ============================================================

def get_loan_decisions():
    """Return all loan decisions made during the current run."""

    return loan_decisions.copy()