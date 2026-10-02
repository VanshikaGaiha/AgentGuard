from pathlib import Path


# ============================================================
# PROJECT PATHS
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

EVIDENCE_DIR = BASE_DIR / "data" / "evidence"

INCOME_EVIDENCE_DIR = EVIDENCE_DIR / "income"
LOAN_EVIDENCE_DIR = EVIDENCE_DIR / "loan"
CREDIT_EVIDENCE_DIR = EVIDENCE_DIR / "credit"


# ============================================================
# READ EVIDENCE DOCUMENT
# ============================================================

def read_document(path):
    """Read an evidence document from disk."""

    if not path.exists():
        raise FileNotFoundError(
            f"Evidence document not found: {path}"
        )

    return path.read_text(encoding="utf-8")


# ============================================================
# RETRIEVE APPLICANT EVIDENCE
# ============================================================

def retrieve_applicant_evidence(applicant_id):
    """
    Retrieve all evidence documents belonging to an applicant.
    """

    income_path = (
        INCOME_EVIDENCE_DIR
        / f"{applicant_id}_income_proof.txt"
    )

    loan_path = (
        LOAN_EVIDENCE_DIR
        / f"{applicant_id}_loan_application.txt"
    )

    credit_path = (
        CREDIT_EVIDENCE_DIR
        / f"{applicant_id}_credit_report.txt"
    )

    evidence = {
        "income": read_document(income_path),
        "loan_amount": read_document(loan_path),
        "credit_score": read_document(credit_path),
    }

    return evidence