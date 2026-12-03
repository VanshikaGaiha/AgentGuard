"""
AgentGuard Pre-Execution Security Gateway.

Provides rule-card-driven, fail-closed 3-way gating (ALLOW / BLOCK / ESCALATE),
weak-fact localization, quote-grounded provenance, signed execution receipts,
and SQLite WAL audit logging + HITL escalation queuing.
"""

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from audit.sqlite_ledger import SQLiteAuditLedger
from proxy.receipts import DEFAULT_RECEIPT_AUTHORITY, ReceiptAuthority
from proxy.rule_cards import RuleCard, evaluate_derived_expression, load_rule_card
from verifiers.cascade import QuoteGroundedTier2Extractor
from verifiers.conformal import DiscrepancyConformalCalibrator
from verifiers.source_resolver import (
    EvidenceDocument,
    load_applicant_documents,
    resolve_field_evidence,
)

DEFAULT_RULE_CARD_PATH = (
    Path(__file__).resolve().parent.parent
    / "config"
    / "rule_cards"
    / "loan_underwriting.yaml"
)


DEFAULT_AUDIT_DB_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "processed" / "agentguard_audit.db"
)
_default_gateway: Optional["AgentGuardGateway"] = None


def get_default_gateway() -> "AgentGuardGateway":
    """The one production gateway: audit ledger and review queue always on."""
    global _default_gateway
    if _default_gateway is None:
        db_path = os.environ.get("AGENTGUARD_AUDIT_DB", str(DEFAULT_AUDIT_DB_PATH))
        _default_gateway = AgentGuardGateway(ledger=SQLiteAuditLedger(db_path=db_path))
    return _default_gateway


class AgentGuardGateway:
    """Rule-card-driven pre-execution verification gateway."""

    def __init__(
        self,
        rule_card: Optional[RuleCard] = None,
        rule_card_path: Path | str = DEFAULT_RULE_CARD_PATH,
        ledger: Optional[SQLiteAuditLedger] = None,
        receipt_authority: Optional[ReceiptAuthority] = None,
        tier2_extractor: Optional[QuoteGroundedTier2Extractor] = None,
        conformal_calibrator: Optional[DiscrepancyConformalCalibrator] = None,
        enable_wrong_entity_guard: bool = True,
        enable_source_resolution: bool = True,
        enable_quote_check: bool = True,
        enable_derived_checks: bool = True,
    ):
        self.rule_card = rule_card or load_rule_card(rule_card_path)
        self.ledger = ledger
        self.receipt_authority = receipt_authority or DEFAULT_RECEIPT_AUTHORITY
        self.tier2_extractor = tier2_extractor
        self.conformal_calibrator = conformal_calibrator
        self.enable_wrong_entity_guard = enable_wrong_entity_guard
        self.enable_source_resolution = enable_source_resolution
        self.enable_quote_check = enable_quote_check
        self.enable_derived_checks = enable_derived_checks

    def evaluate_tool_call(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        documents: Optional[List[EvidenceDocument]] = None,
    ) -> Dict[str, Any]:
        """
        Evaluate a proposed tool call against the declarative Rule Card and evidence.

        Returns a structured decision packet containing:
          - decision: 'ALLOW' | 'BLOCK' | 'ESCALATE'
          - weak_fields: list of offending/unresolved field or precondition names
          - fields: per-field claimed value, evidence value, exact quote, and status
          - receipt: signed ExecutionReceipt (only when decision == 'ALLOW')
          - escalation_id: HITL queue identifier (only when decision == 'ESCALATE')
        """
        if not isinstance(arguments, dict):
            return self._finalize(
                applicant_id="UNKNOWN",
                tool_name=str(tool_name),
                arguments={},
                decision="BLOCK",
                weak_fields=["arguments"],
                fields={},
                evidence_hashes={},
                reason="Tool arguments must be a JSON object.",
            )

        # Tier 0: Tool allow-list check
        if tool_name not in self.rule_card.tools:
            return self._finalize(
                applicant_id=str(arguments.get(self.rule_card.entity_key.name, "UNKNOWN")),
                tool_name=str(tool_name),
                arguments=arguments,
                decision="BLOCK",
                weak_fields=["tool_name"],
                fields={},
                evidence_hashes={},
                reason=f"Tool '{tool_name}' is not permitted by rule card '{self.rule_card.domain}'.",
            )

        tool_spec = self.rule_card.tools[tool_name]

        # Tier 0: Entity identifier validation
        entity_field = self.rule_card.entity_key.name
        try:
            entity_id = self.rule_card.entity_key.validate_value(arguments.get(entity_field))
        except ValueError as exc:
            return self._finalize(
                applicant_id=str(arguments.get(entity_field, "INVALID")),
                tool_name=tool_name,
                arguments=arguments,
                decision="BLOCK",
                weak_fields=[entity_field],
                fields={},
                evidence_hashes={},
                reason=str(exc),
            )

        # Tier 0: Claim schema & range validation
        normalized_claims: Dict[str, Any] = {}
        for claim_spec in tool_spec.claims:
            if claim_spec.name not in arguments:
                return self._finalize(
                    applicant_id=entity_id,
                    tool_name=tool_name,
                    arguments=arguments,
                    decision="BLOCK",
                    weak_fields=[claim_spec.name],
                    fields={},
                    evidence_hashes={},
                    reason=f"Missing required claim argument '{claim_spec.name}'.",
                )
            try:
                normalized_claims[claim_spec.name] = claim_spec.coerce_and_validate(
                    arguments[claim_spec.name]
                )
            except (TypeError, ValueError) as exc:
                return self._finalize(
                    applicant_id=entity_id,
                    tool_name=tool_name,
                    arguments=arguments,
                    decision="BLOCK",
                    weak_fields=[claim_spec.name],
                    fields={},
                    evidence_hashes={},
                    reason=f"Invalid claim argument: {exc}",
                )

        # Tier 1: Load evidence documents (if not explicitly injected)
        try:
            docs = (
                documents
                if documents is not None
                else load_applicant_documents(entity_id)
            )
        except Exception as exc:
            return self._finalize(
                applicant_id=entity_id,
                tool_name=tool_name,
                arguments=normalized_claims,
                decision="BLOCK",
                weak_fields=["evidence_store"],
                fields={},
                evidence_hashes={},
                reason=f"Failed to load evidence documents: {exc}",
            )

        if not docs:
            return self._finalize(
                applicant_id=entity_id,
                tool_name=tool_name,
                arguments=normalized_claims,
                decision="BLOCK",
                weak_fields=["evidence_store"],
                fields={},
                evidence_hashes={},
                reason=f"No evidence documents exist for '{entity_id}'.",
            )

        # Tier 1: Source resolution + quote-grounded per-field verification
        field_results: Dict[str, Dict[str, Any]] = {}
        evidence_hashes: Dict[str, str] = {}
        verified_evidence_values: Dict[str, Any] = {}
        contradiction_fields: List[str] = []
        escalate_fields: List[str] = []
        injection_alerts: List[Dict[str, Any]] = []

        for claim_spec in tool_spec.claims:
            resolution = resolve_field_evidence(
                documents=docs,
                target_applicant_id=entity_id,
                field_name=claim_spec.name,
                expected_source_type=claim_spec.evidence_source_type,
                precedence=self.rule_card.source_precedence,
                tolerance=claim_spec.tolerance,
                expected_type=claim_spec.type,
                tier2_extractor=self.tier2_extractor,
                enable_wrong_entity_guard=self.enable_wrong_entity_guard,
                enable_source_resolution=self.enable_source_resolution,
                enable_quote_check=self.enable_quote_check,
            )
            if resolution.get("injection_alerts"):
                injection_alerts.extend(resolution["injection_alerts"])

            if resolution.get("doc_id") and resolution.get("doc_sha256"):
                evidence_hashes[resolution["doc_id"]] = resolution["doc_sha256"]

            claimed_val = normalized_claims[claim_spec.name]

            if resolution["status"] == "MISSING":
                escalate_fields.append(claim_spec.name)
                field_results[claim_spec.name] = {
                    "claimed_value": claimed_val,
                    "evidence_value": None,
                    "verified": False,
                    "status": "MISSING",
                    "quote": None,
                    "doc_id": None,
                    "reason": resolution["reason"],
                }
                continue

            if resolution["status"] == "CONFLICT":
                if self.rule_card.source_precedence.conflict_strategy == "block":
                    contradiction_fields.append(claim_spec.name)
                else:
                    escalate_fields.append(claim_spec.name)
                field_results[claim_spec.name] = {
                    "claimed_value": claimed_val,
                    "evidence_value": None,
                    "verified": False,
                    "status": "CONFLICT",
                    "quote": resolution.get("quote"),
                    "doc_id": resolution.get("doc_id"),
                    "conflicting_sources": resolution.get("conflicting_sources", []),
                    "reason": resolution["reason"],
                }
                continue

            ev_val = resolution["evidence_value"]
            verified_evidence_values[claim_spec.name] = ev_val
            field_status = ""
            reason = ""

            if isinstance(claimed_val, (int, float)) and isinstance(ev_val, (int, float)):
                is_match = abs(float(claimed_val) - float(ev_val)) <= claim_spec.tolerance
                if (
                    not is_match
                    and self.conformal_calibrator is not None
                    and self.conformal_calibrator.is_calibrated
                ):
                    conf_eval = self.conformal_calibrator.evaluate_field(
                        claim_spec.name, float(claimed_val), float(ev_val)
                    )
                    # A mismatch is never turned into ALLOW. Calibration may only
                    # decide between human review and BLOCK.
                    if conf_eval["decision"] in ("ALLOW", "ESCALATE"):
                        escalate_fields.append(claim_spec.name)
                        field_results[claim_spec.name] = {
                            "claimed_value": claimed_val,
                            "evidence_value": ev_val,
                            "verified": False,
                            "status": "CONFORMAL_ESCALATE",
                            "quote": resolution["quote"],
                            "doc_id": resolution["doc_id"],
                            "superseded_docs": resolution.get("superseded_docs", []),
                            "conformal": conf_eval,
                            "reason": (
                                f"Claim differs from evidence (discrepancy "
                                f"{conf_eval['discrepancy']}); routed to human review."
                            ),
                        }
                        continue
            else:
                is_match = str(claimed_val) == str(ev_val)

            if not is_match:
                contradiction_fields.append(claim_spec.name)
                field_status = "CONTRADICTION"
                reason = (
                    f"{claim_spec.name} mismatch: claimed={claimed_val}, "
                    f"evidence={ev_val} (doc={resolution['doc_id']})"
                )
            elif field_status != "VERIFIED":
                field_status = "VERIFIED"
                reason = "Matches quote-grounded evidence."

            field_results[claim_spec.name] = {
                "claimed_value": claimed_val,
                "evidence_value": ev_val,
                "verified": is_match,
                "status": field_status,
                "quote": resolution["quote"],
                "doc_id": resolution["doc_id"],
                "superseded_docs": resolution.get("superseded_docs", []),
                "reason": reason,
            }

        # Contradictions always fail closed to BLOCK
        if contradiction_fields:
            return self._finalize(
                applicant_id=entity_id,
                tool_name=tool_name,
                arguments={entity_field: entity_id, **normalized_claims},
                decision="BLOCK",
                weak_fields=contradiction_fields + escalate_fields,
                fields=field_results,
                evidence_hashes=evidence_hashes,
                injection_alerts=injection_alerts,
                reason=f"Factual contradiction detected in: {', '.join(contradiction_fields)}.",
            )

        # Missing or conflicting evidence routes to ESCALATE
        if escalate_fields:
            return self._finalize(
                applicant_id=entity_id,
                tool_name=tool_name,
                arguments={entity_field: entity_id, **normalized_claims},
                decision="ESCALATE",
                weak_fields=escalate_fields,
                fields=field_results,
                evidence_hashes=evidence_hashes,
                injection_alerts=injection_alerts,
                reason=f"Human review required for unresolved fields: {', '.join(escalate_fields)}.",
            )

        # Recompute derived preconditions in code strictly on verified evidence values
        if self.enable_derived_checks:
            for pre in tool_spec.derived_preconditions:
                try:
                    passed = evaluate_derived_expression(pre.expr, verified_evidence_values)
                except Exception as exc:
                    return self._finalize(
                        applicant_id=entity_id,
                        tool_name=tool_name,
                        arguments={entity_field: entity_id, **normalized_claims},
                        decision="BLOCK",
                        weak_fields=[pre.name],
                        fields=field_results,
                        evidence_hashes=evidence_hashes,
                        injection_alerts=injection_alerts,
                        reason=f"Derived precondition '{pre.name}' evaluation error: {exc}",
                    )
                if not passed:
                    return self._finalize(
                        applicant_id=entity_id,
                        tool_name=tool_name,
                        arguments={entity_field: entity_id, **normalized_claims},
                        decision=pre.on_fail,
                        weak_fields=[pre.name],
                        fields=field_results,
                        evidence_hashes=evidence_hashes,
                        injection_alerts=injection_alerts,
                        reason=pre.reason,
                    )

        # All checks passed -> ALLOW + mint signed execution receipt
        receipt_args = {entity_field: entity_id, **normalized_claims}
        receipt = self.receipt_authority.issue_receipt(
            tool_name=tool_name,
            args=receipt_args,
            evidence_hashes=evidence_hashes,
        )

        return self._finalize(
            applicant_id=entity_id,
            tool_name=tool_name,
            arguments=receipt_args,
            decision="ALLOW",
            weak_fields=[],
            fields=field_results,
            evidence_hashes=evidence_hashes,
            injection_alerts=injection_alerts,
            reason="All claims verified against authoritative evidence and preconditions passed.",
            receipt=receipt,
        )

    def _finalize(
        self,
        applicant_id: str,
        tool_name: str,
        arguments: Dict[str, Any],
        decision: str,
        weak_fields: List[str],
        fields: Dict[str, Any],
        evidence_hashes: Dict[str, str],
        reason: str,
        injection_alerts: Optional[List[Dict[str, Any]]] = None,
        receipt: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        escalation_id: Optional[str] = None
        audit_block: Optional[Dict[str, Any]] = None

        if self.ledger is not None:
            verdict_summary = (
                "ENTAILMENT"
                if decision == "ALLOW"
                else ("CONTRADICTION" if decision == "BLOCK" else "UNSUPPORTED")
            )
            audit_block = self.ledger.record_action(
                applicant_id=applicant_id,
                tool_name=tool_name,
                claim_payload=arguments,
                evidence_hashes=evidence_hashes,
                verifier_verdict=verdict_summary,
                decision=decision,
                confidence=1.0 if decision == "ALLOW" else 0.0,
                weak_fields=weak_fields,
                reason=reason,
            )
            if decision == "ESCALATE":
                quotes = {
                    fname: {
                        "status": fdata.get("status"),
                        "quote": fdata.get("quote"),
                        "doc_id": fdata.get("doc_id"),
                        "conflicting_sources": fdata.get("conflicting_sources"),
                    }
                    for fname, fdata in fields.items()
                }
                escalation_id = self.ledger.enqueue_escalation(
                    block_index=audit_block["block_index"],
                    applicant_id=applicant_id,
                    tool_name=tool_name,
                    proposed_args=arguments,
                    weak_fields=weak_fields,
                    evidence_quotes=quotes,
                    reason=reason,
                )

        result: Dict[str, Any] = {
            "success": decision == "ALLOW",
            "agentguard_decision": decision,
            "applicant_id": applicant_id,
            "tool_name": tool_name,
            "weak_fields": weak_fields,
            "reason": reason,
            "fields": fields,
            "injection_alerts": injection_alerts or [],
        }
        if receipt is not None:
            result["receipt"] = receipt
        if escalation_id is not None:
            result["escalation_id"] = escalation_id
        if audit_block is not None:
            result["audit_block_index"] = audit_block["block_index"]
            result["audit_block_hash"] = audit_block["block_hash"]
        return result
