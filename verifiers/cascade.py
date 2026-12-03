"""
Tier-2 Quote-Grounded Semantic Extraction Cascade for AgentGuard.

Invoked ONLY when Tier-1 deterministic extraction cannot parse unstructured
evidence text. Every Tier-2 extraction must supply a verbatim quote that
exists in the source document; unquoted, fabricated, or malformed outputs
fail closed to MISSING/ESCALATE (never ALLOW).
"""

import json
import math
import re
from typing import Any, Callable, Dict, Optional, Tuple


ExtractorFn = Callable[[str, str], Optional[Dict[str, Any]]]


def verify_verbatim_quote(doc_text: str, quote: Any) -> bool:
    """Return True iff quote is a non-empty verbatim substring of doc_text."""
    if not isinstance(quote, str) or not quote.strip():
        return False
    return quote in doc_text


def parse_tier2_extraction(
    raw_payload: Any,
    doc_text: str,
    expected_type: str = "float",
    enforce_quote_check: bool = True,
) -> Optional[Tuple[Any, str, Optional[str]]]:
    """
    Validate a Tier-2 extractor result and enforce verbatim quote grounding.

    Expected payload schema:
      {
        "value": <number or string or null>,
        "quote": "<exact verbatim substring from doc_text>",
        "unit_note": "<optional normalization note>"
      }
    """
    if raw_payload is None:
        return None

    if isinstance(raw_payload, str):
        try:
            raw_payload = json.loads(raw_payload)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", raw_payload, re.DOTALL)
            if not match:
                return None
            try:
                raw_payload = json.loads(match.group(0))
            except json.JSONDecodeError:
                return None

    if not isinstance(raw_payload, dict):
        return None

    val = raw_payload.get("value")
    quote = raw_payload.get("quote")
    if val is None:
        return None

    if enforce_quote_check and not verify_verbatim_quote(doc_text, quote):
        return None

    quote_str = quote if isinstance(quote, str) else ""

    if expected_type in {"float", "int"}:
        if isinstance(val, bool):
            return None
        try:
            num = float(val)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(num):
            return None
        if expected_type == "int":
            if not num.is_integer():
                return None
            val = int(num)
        else:
            val = num

    note = raw_payload.get("unit_note")
    return (val, quote_str, str(note) if note else None)


class QuoteGroundedTier2Extractor:
    """
    Wraps a pluggable semantic extractor callable (e.g., local LLM or OpenAI JSON mode)
    with strict schema validation and verbatim quote verification.
    """

    def __init__(
        self,
        extractor_fn: ExtractorFn,
        enforce_quote_check: bool = True,
    ):
        self.extractor_fn = extractor_fn
        self.enforce_quote_check = enforce_quote_check

    def extract(
        self,
        doc_text: str,
        field_name: str,
        expected_type: str = "float",
    ) -> Optional[Tuple[Any, str, Optional[str]]]:
        try:
            raw = self.extractor_fn(doc_text, field_name)
        except Exception:
            return None
        return parse_tier2_extraction(
            raw_payload=raw,
            doc_text=doc_text,
            expected_type=expected_type,
            enforce_quote_check=self.enforce_quote_check,
        )
