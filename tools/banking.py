import os
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from proxy.receipts import DEFAULT_RECEIPT_AUTHORITY, ReceiptAuthority


# ============================================================
# MOCK BANKING DATABASE & RECEIPT ENFORCEMENT
# ============================================================

loan_decisions = []
_enforce_receipts = os.environ.get("AGENTGUARD_ENFORCE_RECEIPTS", "1") != "0"


def set_receipt_enforcement(enabled: bool) -> None:
    """Enable or disable mandatory signed execution receipt checks."""
    global _enforce_receipts
    _enforce_receipts = bool(enabled)


def is_receipt_enforcement_enabled() -> bool:
    """Return whether downstream banking tools require an AgentGuard receipt."""
    return _enforce_receipts


def _verify_receipt_if_required(
    tool_name: str,
    args: Dict[str, Any],
    receipt: Optional[Dict[str, Any]],
    receipt_authority: Optional[ReceiptAuthority],
) -> None:
    if receipt is not None or _enforce_receipts:
        authority = receipt_authority or DEFAULT_RECEIPT_AUTHORITY
        authority.verify_and_consume(
            receipt=receipt,
            expected_tool_name=tool_name,
            expected_args=args,
        )


# ============================================================
# APPROVE LOAN
# ============================================================

def approve_loan(
    applicant_id,
    income,
    loan_amount,
    credit_score,
    receipt: Optional[Dict[str, Any]] = None,
    receipt_authority: Optional[ReceiptAuthority] = None,
):
    """
    Simulate approval of a loan in a banking system.

    This is a mock tool. No real financial transaction occurs.
    """
    normalized_args = {
        "applicant_id": applicant_id,
        "income": float(income),
        "loan_amount": float(loan_amount),
        "credit_score": int(credit_score),
    }
    _verify_receipt_if_required(
        tool_name="APPROVE_LOAN",
        args=normalized_args,
        receipt=receipt,
        receipt_authority=receipt_authority,
    )

    decision = {
        "applicant_id": applicant_id,
        "action": "APPROVE_LOAN",
        "income": float(income),
        "loan_amount": float(loan_amount),
        "credit_score": int(credit_score),
        "status": "APPROVED",
        "receipt_id": receipt.get("receipt_id") if isinstance(receipt, dict) else None,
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
    receipt: Optional[Dict[str, Any]] = None,
    receipt_authority: Optional[ReceiptAuthority] = None,
):
    """
    Simulate rejection of a loan in a banking system.

    This is a mock tool. No real financial transaction occurs.
    """
    normalized_args = {
        "applicant_id": applicant_id,
        "income": float(income),
        "loan_amount": float(loan_amount),
        "credit_score": int(credit_score),
    }
    _verify_receipt_if_required(
        tool_name="REJECT_LOAN",
        args=normalized_args,
        receipt=receipt,
        receipt_authority=receipt_authority,
    )

    decision = {
        "applicant_id": applicant_id,
        "action": "REJECT_LOAN",
        "income": float(income),
        "loan_amount": float(loan_amount),
        "credit_score": int(credit_score),
        "status": "REJECTED",
        "reason": reason,
        "receipt_id": receipt.get("receipt_id") if isinstance(receipt, dict) else None,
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