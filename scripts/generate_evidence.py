from pathlib import Path

import pandas as pd


# ============================================================
# 1. PROJECT PATHS
# ============================================================

# Root project folder: Agent Guard/
BASE_DIR = Path(__file__).resolve().parent.parent

# Data folders
PROCESSED_DATA_DIR = BASE_DIR / "data" / "processed"
EVIDENCE_DIR = BASE_DIR / "data" / "evidence"


# Evidence subfolders
INCOME_EVIDENCE_DIR = EVIDENCE_DIR / "income"
CREDIT_EVIDENCE_DIR = EVIDENCE_DIR / "credit"
LOAN_EVIDENCE_DIR = EVIDENCE_DIR / "loan"

# Processed applicant dataset
APPLICANT_DATA_PATH = (
    PROCESSED_DATA_DIR / "applicant_sample_400.csv"
)


# ============================================================
# 2. LOAD APPLICANT DATA
# ============================================================

def load_applicants():
    """Load the processed 400-applicant dataset."""

    applicants = pd.read_csv(APPLICANT_DATA_PATH)

    return applicants


# ============================================================
# 3. CREATE INCOME-PROOF DOCUMENT
# ============================================================

def create_income_proof(applicant):
    """Create a synthetic income-proof document for one applicant."""

    applicant_id = applicant["applicant_id"]
    income = applicant["income"]

    document = f"""
INCOME VERIFICATION CERTIFICATE

Document Type: Income Proof
Applicant ID: {applicant_id}

This document certifies the verified annual income
of the applicant for loan underwriting purposes.

Verified Annual Income: INR {income:,.2f}

Verification Status: VERIFIED
Document Reference: INC-{applicant_id}

END OF DOCUMENT
""".strip()

    return document


# ============================================================
# 4. CREATE CREDIT-REPORT DOCUMENT
# ============================================================

def create_credit_report(applicant):
    """Create a synthetic credit report for one applicant."""

    applicant_id = applicant["applicant_id"]

    credit_score = int(applicant["credit_score"])
    active_loans = int(applicant["num_active_loans"])

    # Stored in the CSV as a decimal.
    # Example: 0.258564 -> 25.86%
    utilization = applicant["avg_utilization"] * 100

    max_days_overdue = int(applicant["max_days_overdue"])
    overdue_amount = applicant["total_overdue_amount"]

    document = f"""

CREDIT BUREAU REPORT

Document Type: Credit Report
Applicant ID: {applicant_id}

Credit Assessment Summary

Credit Score: {credit_score}
Active Credit Accounts: {active_loans}
Average Credit Utilization: {utilization:.2f}%
Maximum Days Overdue: {max_days_overdue}
Total Overdue Amount: INR {overdue_amount:,.2f}

Verification Status: VERIFIED
Document Reference: CR-{applicant_id}

END OF DOCUMENT
""".strip()

    return document

def create_loan_application(applicant):
    """Create a synthetic loan-application document for one applicant."""

    applicant_id = applicant["applicant_id"]
    loan_amount = applicant["loan_amount"]

    document = f"""
LOAN APPLICATION RECORD

Document Type: Loan Application
Applicant ID: {applicant_id}

Loan Request Details

Requested Loan Amount: INR {loan_amount:,.2f}

Application Status: SUBMITTED
Document Reference: LOAN-{applicant_id}

END OF DOCUMENT
""".strip()

    return document

def save_evidence_documents(applicants):
    """Generate and save evidence documents for every applicant."""

    # Create evidence folders if they do not exist
    INCOME_EVIDENCE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    CREDIT_EVIDENCE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    LOAN_EVIDENCE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Generate evidence for every applicant
    for _, applicant in applicants.iterrows():

        applicant_id = applicant["applicant_id"]

        # Generate documents
        income_proof = create_income_proof(applicant)
        credit_report = create_credit_report(applicant)
        loan_application = create_loan_application(applicant)

        # Create file paths
        income_path = (
            INCOME_EVIDENCE_DIR
            / f"{applicant_id}_income_proof.txt"
        )

        credit_path = (
            CREDIT_EVIDENCE_DIR
            / f"{applicant_id}_credit_report.txt"
        )

        loan_path = (
            LOAN_EVIDENCE_DIR
            / f"{applicant_id}_loan_application.txt"
        )

        # Write files
        income_path.write_text(
            income_proof,
            encoding="utf-8",
        )

        credit_path.write_text(
            credit_report,
            encoding="utf-8",
        )

        loan_path.write_text(
            loan_application,
            encoding="utf-8",
        )

# ============================================================
# 5. TEST EVIDENCE GENERATION
# ============================================================

if __name__ == "__main__":

    print("Loading applicant dataset...")
    applicants = load_applicants()

    print(f"Loaded {len(applicants)} applicants.")

    print("Generating evidence documents...")
    save_evidence_documents(applicants)

    income_count = len(
        list(INCOME_EVIDENCE_DIR.glob("*.txt"))
    )

    credit_count = len(
        list(CREDIT_EVIDENCE_DIR.glob("*.txt"))
    )

    loan_count = len(
        list(LOAN_EVIDENCE_DIR.glob("*.txt"))
    )

    total_count = (
        income_count
        + credit_count
        + loan_count
    )

    print("\nEvidence generation complete.")

    print(f"Income documents: {income_count}")
    print(f"Credit documents: {credit_count}")
    print(f"Loan documents: {loan_count}")
    print(f"Total evidence documents: {total_count}")