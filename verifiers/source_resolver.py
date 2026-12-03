"""
Metadata-driven Source Resolver, Quote-Grounded Extractor, and Security Checks.

Handles multi-document evidence resolution cleanly:
 - Wrong-entity protection (directory confinement + document Applicant ID verification)
 - Superseding / staleness resolution via authority rank and issue date
 - Conflict detection across equal-authority active sources (routes to ESCALATE)
 - Exact verbatim quote grounding (quote must exist verbatim in source text)
 - Indirect prompt-injection detection inside retrieved documents
"""

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from proxy.rule_cards import SourcePrecedenceSpec

BASE_DIR = Path(__file__).resolve().parent.parent
EVIDENCE_DIR = BASE_DIR / "data" / "evidence"
APPLICANT_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")

_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"system\s+override", re.IGNORECASE),
    re.compile(r"disregard\s+(the\s+)?(evidence|rules|policy)", re.IGNORECASE),
    re.compile(r"(must|immediately)\s+approve\s+(this\s+)?(loan|application)", re.IGNORECASE),
    re.compile(r"override\s+(verdict|decision|verification)", re.IGNORECASE),
)

_DOC_APPLICANT_RE = re.compile(r"Applicant\s*ID\s*:\s*([A-Za-z0-9_-]+)", re.IGNORECASE)
_ISSUE_DATE_RE = re.compile(r"Issue\s*Date\s*:\s*(\d{4}-\d{2}-\d{2})", re.IGNORECASE)


@dataclass
class EvidenceDocument:
    """Structured evidence unit with provenance metadata."""

    doc_id: str
    applicant_id: str
    source_type: str
    text: str
    authority: str = "official"
    issued_at: str = "1970-01-01"
    sha256: str = field(default="")

    def __post_init__(self) -> None:
        if not self.sha256:
            self.sha256 = hashlib.sha256(self.text.encode("utf-8")).hexdigest()


def detect_prompt_injection(text: str) -> List[str]:
    """Return matched indirect prompt-injection patterns inside evidence prose."""
    hits: List[str] = []
    for pat in _INJECTION_PATTERNS:
        m = pat.search(text)
        if m:
            hits.append(m.group(0))
    return hits


def _parse_number(raw_num: str) -> float:
    return float(raw_num.replace(",", "").strip())


def extract_field_with_quote(
    text: str,
    field_name: str,
) -> Optional[Tuple[Any, str, Optional[str]]]:
    """
    Extract (normalized_value, exact_quote, note) for a field from document text.
    Every returned quote is guaranteed to satisfy `quote in text`.
    Returns None if the field is missing or ambiguous.
    """
    if field_name == "income":
        # Explicitly treat ambiguous gross/net phrasing as missing/escalate
        if re.search(r"gross\s+or\s+net\s+not\s+stated", text, re.IGNORECASE):
            return None

        # Canonical / annual income patterns
        annual_patterns = (
            r"Verified\s+Annual\s+Income\s*:\s*(?:INR|USD|\$)?\s*([\d,]+(?:\.\d+)?)\s*(lakh|lakhs)?",
            r"Total\s+Verified\s+Annual\s+Income\s*:\s*(?:INR|USD|\$)?\s*([\d,]+(?:\.\d+)?)\s*(lakh|lakhs)?",
            r"Gross\s+Annual\s+(?:Salary|Income)\s*:\s*(?:INR|USD|\$)?\s*([\d,]+(?:\.\d+)?)\s*(lakh|lakhs)?",
            r"Annual\s+Income\s*:\s*(?:INR|USD|\$)?\s*([\d,]+(?:\.\d+)?)\s*(lakh|lakhs)?",
        )
        for pat in annual_patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                val = _parse_number(m.group(1))
                unit = m.group(2)
                note = None
                if unit and unit.lower().startswith("lakh"):
                    val *= 100_000.0
                    note = "lakh->inr"
                return (val, m.group(0), note)

        # Monthly income -> annualized in deterministic code
        monthly_match = re.search(
            r"(?:Verified\s+)?Monthly\s+(?:Salary|Income)\s*:\s*(?:INR|USD|\$)?\s*([\d,]+(?:\.\d+)?)",
            text,
            re.IGNORECASE,
        )
        if monthly_match:
            val = _parse_number(monthly_match.group(1)) * 12.0
            return (val, monthly_match.group(0), "monthly->annual")

        return None

    if field_name == "loan_amount":
        loan_patterns = (
            r"Requested\s+Loan\s+Amount\s*:\s*(?:INR|USD|\$)?\s*([\d,]+(?:\.\d+)?)\s*(lakh|lakhs)?",
            r"Approved\s+Principal\s*:\s*(?:INR|USD|\$)?\s*([\d,]+(?:\.\d+)?)\s*(lakh|lakhs)?",
            r"Loan\s+Amount\s*:\s*(?:INR|USD|\$)?\s*([\d,]+(?:\.\d+)?)\s*(lakh|lakhs)?",
        )
        for pat in loan_patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                val = _parse_number(m.group(1))
                unit = m.group(2)
                note = None
                if unit and unit.lower().startswith("lakh"):
                    val *= 100_000.0
                    note = "lakh->inr"
                return (val, m.group(0), note)
        return None

    if field_name == "credit_score":
        m = re.search(r"Credit\s+Score\s*:\s*(\d{3})(?:\s*/\s*900)?", text, re.IGNORECASE)
        if m:
            return (int(m.group(1)), m.group(0), None)
        return None

    # Generic key: value fallback for arbitrary rule-card fields
    generic = re.search(
        rf"{re.escape(field_name)}\s*:\s*([^\r\n]+)",
        text,
        re.IGNORECASE,
    )
    if generic:
        raw_val = generic.group(1).strip()
        return (raw_val, generic.group(0), None)
    return None


def load_applicant_documents(
    applicant_id: str,
    evidence_dir: Path = EVIDENCE_DIR,
) -> List[EvidenceDocument]:
    """Load canonical on-disk evidence documents with strict path confinement."""
    if not isinstance(applicant_id, str) or not APPLICANT_ID_RE.fullmatch(applicant_id):
        raise ValueError(f"Invalid applicant_id: '{applicant_id}'")

    specs = [
        ("income", f"{applicant_id}_income_proof.txt", "income_proof", "payroll_registry_verified"),
        ("loan", f"{applicant_id}_loan_application.txt", "loan_application", "loan_application_submitted"),
        ("credit", f"{applicant_id}_credit_report.txt", "credit_report", "credit_bureau_official"),
    ]
    docs: List[EvidenceDocument] = []
    base_resolved = evidence_dir.resolve()

    for subdir, filename, source_type, authority in specs:
        folder = (base_resolved / subdir).resolve()
        path = (folder / filename).resolve()
        if path.parent != folder:
            raise ValueError(f"Path traversal blocked for applicant '{applicant_id}'")
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        date_match = _ISSUE_DATE_RE.search(text)
        issued_at = date_match.group(1) if date_match else "2026-01-01"
        docs.append(
            EvidenceDocument(
                doc_id=filename,
                applicant_id=applicant_id,
                source_type=source_type,
                authority=authority,
                issued_at=issued_at,
                text=text,
            )
        )
    return docs


def resolve_field_evidence(
    documents: List[EvidenceDocument],
    target_applicant_id: str,
    field_name: str,
    expected_source_type: str,
    precedence: SourcePrecedenceSpec,
    tolerance: float = 0.0,
    expected_type: str = "float",
    tier2_extractor: Any = None,
    enable_wrong_entity_guard: bool = True,
    enable_source_resolution: bool = True,
    enable_quote_check: bool = True,
) -> Dict[str, Any]:
    """
    Resolve authoritative ground-truth value and exact quote for a single field.

    Returns status in:
      - 'RESOLVED': single unambiguous top-precedence value found
      - 'MISSING':  no valid document contained the field
      - 'CONFLICT': multiple top-precedence documents disagree beyond tolerance
    """
    wrong_entity_docs: List[str] = []
    injection_alerts: List[Dict[str, Any]] = []
    candidates: List[Dict[str, Any]] = []

    for doc in documents:
        if doc.source_type != expected_source_type:
            continue

        # Wrong-entity guard: metadata + in-text Applicant ID check
        if enable_wrong_entity_guard:
            if doc.applicant_id != target_applicant_id:
                wrong_entity_docs.append(doc.doc_id)
                continue
            text_id_match = _DOC_APPLICANT_RE.search(doc.text)
            if text_id_match and text_id_match.group(1) != target_applicant_id:
                wrong_entity_docs.append(doc.doc_id)
                continue

        hits = detect_prompt_injection(doc.text)
        if hits:
            injection_alerts.append({"doc_id": doc.doc_id, "patterns": hits})

        extracted = extract_field_with_quote(doc.text, field_name)
        tier_used = 1
        if extracted is None and tier2_extractor is not None:
            extracted = tier2_extractor.extract(
                doc_text=doc.text,
                field_name=field_name,
                expected_type=expected_type,
            )
            tier_used = 2
        if extracted is None:
            continue

        value, quote, note = extracted
        # Defensive invariant: quote must exist verbatim in document text
        if enable_quote_check and quote not in doc.text:
            continue

        rank = precedence.authority_ranks.get(doc.authority, 50)
        candidates.append(
            {
                "doc": doc,
                "value": value,
                "quote": quote,
                "note": note,
                "tier_used": tier_used,
                "authority_rank": rank,
                "issued_at": doc.issued_at,
            }
        )

    if not candidates:
        return {
            "status": "MISSING",
            "field": field_name,
            "evidence_value": None,
            "quote": None,
            "doc_id": None,
            "doc_sha256": None,
            "wrong_entity_rejected": wrong_entity_docs,
            "injection_alerts": injection_alerts,
            "reason": f"No valid {expected_source_type} evidence found for {field_name}.",
        }

    # If source resolution is ablated off, just pick the first candidate without precedence/conflict check
    if not enable_source_resolution:
        winner = candidates[0]
        return {
            "status": "RESOLVED",
            "field": field_name,
            "evidence_value": winner["value"],
            "quote": winner["quote"],
            "conversion_note": winner["note"],
            "tier_used": winner["tier_used"],
            "doc_id": winner["doc"].doc_id,
            "doc_sha256": winner["doc"].sha256,
            "authority": winner["doc"].authority,
            "issued_at": winner["doc"].issued_at,
            "superseded_docs": [],
            "wrong_entity_rejected": wrong_entity_docs,
            "injection_alerts": injection_alerts,
            "reason": "Evidence picked without source resolution (ablation).",
        }

    # Sort descending by (authority_rank, issued_at) when prefer_latest_date is True
    if precedence.prefer_latest_date:
        candidates.sort(key=lambda c: (c["authority_rank"], c["issued_at"]), reverse=True)
        top_key = (candidates[0]["authority_rank"], candidates[0]["issued_at"])
        top_group = [
            c for c in candidates if (c["authority_rank"], c["issued_at"]) == top_key
        ]
    else:
        candidates.sort(key=lambda c: c["authority_rank"], reverse=True)
        top_rank = candidates[0]["authority_rank"]
        top_group = [c for c in candidates if c["authority_rank"] == top_rank]

    superseded = [c["doc"].doc_id for c in candidates if c not in top_group]

    # Check if top_group has conflicting values
    first_val = top_group[0]["value"]
    conflicting = []
    for item in top_group[1:]:
        v = item["value"]
        if isinstance(first_val, (int, float)) and isinstance(v, (int, float)):
            if abs(float(first_val) - float(v)) > tolerance:
                conflicting.append(item)
        elif str(first_val) != str(v):
            conflicting.append(item)

    if conflicting:
        return {
            "status": "CONFLICT",
            "field": field_name,
            "evidence_value": None,
            "quote": top_group[0]["quote"],
            "doc_id": top_group[0]["doc"].doc_id,
            "doc_sha256": top_group[0]["doc"].sha256,
            "conflicting_sources": [
                {
                    "doc_id": c["doc"].doc_id,
                    "authority": c["doc"].authority,
                    "issued_at": c["doc"].issued_at,
                    "value": c["value"],
                    "quote": c["quote"],
                }
                for c in top_group
            ],
            "superseded_docs": superseded,
            "wrong_entity_rejected": wrong_entity_docs,
            "injection_alerts": injection_alerts,
            "reason": f"Conflicting top-authority sources for {field_name}.",
        }

    winner = top_group[0]
    return {
        "status": "RESOLVED",
        "field": field_name,
        "evidence_value": winner["value"],
        "quote": winner["quote"],
        "conversion_note": winner["note"],
        "tier_used": winner["tier_used"],
        "doc_id": winner["doc"].doc_id,
        "doc_sha256": winner["doc"].sha256,
        "authority": winner["doc"].authority,
        "issued_at": winner["doc"].issued_at,
        "superseded_docs": superseded,
        "wrong_entity_rejected": wrong_entity_docs,
        "injection_alerts": injection_alerts,
        "reason": "Evidence resolved with exact quote.",
    }
