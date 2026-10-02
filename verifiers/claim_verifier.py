import re

from verifiers.evidence import retrieve_applicant_evidence


# ============================================================
# EXTRACT NUMERIC VALUE FROM EVIDENCE
# ============================================================

def extract_income(document):
    """Extract verified annual income from an income document."""

    match = re.search(
        r"Verified Annual Income:\s*INR\s*([\d,]+(?:\.\d+)?)",
        document,
    )

    if not match:
        raise ValueError(
            "Could not extract income from evidence."
        )

    return float(
        match.group(1).replace(",", "")
    )


def extract_loan_amount(document):
    """Extract requested loan amount from a loan document."""

    match = re.search(
        r"Requested Loan Amount:\s*INR\s*([\d,]+(?:\.\d+)?)",
        document,
    )

    if not match:
        raise ValueError(
            "Could not extract loan amount from evidence."
        )

    return float(
        match.group(1).replace(",", "")
    )


def extract_credit_score(document):
    """Extract credit score from a credit report."""

    match = re.search(
        r"Credit Score:\s*(\d+)",
        document,
    )

    if not match:
        raise ValueError(
            "Could not extract credit score from evidence."
        )

    return int(match.group(1))


# ============================================================
# VERIFY CLAIMS
# ============================================================

def verify_claims(
    applicant_id,
    income,
    loan_amount,
    credit_score,
):
    """
    Verify intercepted claims against applicant evidence.

    Returns a structured verification result for each field.
    """

    evidence = retrieve_applicant_evidence(
        applicant_id
    )

    # Extract ground-truth values from documents.
    evidence_income = extract_income(
        evidence["income"]
    )

    evidence_loan_amount = extract_loan_amount(
        evidence["loan_amount"]
    )

    evidence_credit_score = extract_credit_score(
        evidence["credit_score"]
    )

    # --------------------------------------------------------
    # VERIFY EACH FIELD
    # --------------------------------------------------------

    results = {
        "income": {
            "claimed_value": float(income),
            "evidence_value": evidence_income,
            "verified": float(income) == evidence_income,
        },

        "loan_amount": {
            "claimed_value": float(loan_amount),
            "evidence_value": evidence_loan_amount,
            "verified": float(loan_amount) == evidence_loan_amount,
        },

        "credit_score": {
            "claimed_value": int(credit_score),
            "evidence_value": evidence_credit_score,
            "verified": int(credit_score) == evidence_credit_score,
        },
    }

    # Overall result is true only if EVERY field is verified.
    all_verified = all(
        field_result["verified"]
        for field_result in results.values()
    )

    return {
        "applicant_id": applicant_id,
        "all_verified": all_verified,
        "fields": results,
    }