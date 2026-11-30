"""
AgentGuard - Cryptographic Audit Ledger
Implements an append-only, tamper-evident hash-chained audit trail for financial agent actions.
Every tool call interception records:
 - Block index & ISO-8601 Timestamp
 - Applicant ID & Tool Name (e.g. 'approve_loan', 'disburse_funds')
 - Claim Payload & Extracted Field Values
 - Retrieved Evidence Document ID & SHA-256 Document Content Hash
 - Verifier Verdict & Conformal Risk Decision (APPROVE, REJECT, ESCALATE)
 - Cryptographic Parent Hash (prev_hash) and Block Hash (hash)
"""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Any, Optional


class AuditBlock:
    """
    Individual block in the AgentGuard Cryptographic Audit Ledger.
    """

    def __init__(
        self,
        index: int,
        timestamp: str,
        applicant_id: str,
        tool_name: str,
        claim_payload: Dict[str, Any],
        evidence_doc_id: str,
        evidence_content_hash: str,
        verifier_verdict: str,
        conformal_decision: str,
        conformal_confidence: float,
        prev_hash: str,
        block_hash: Optional[str] = None,
    ):
        self.index = index
        self.timestamp = timestamp
        self.applicant_id = applicant_id
        self.tool_name = tool_name
        self.claim_payload = claim_payload
        self.evidence_doc_id = evidence_doc_id
        self.evidence_content_hash = evidence_content_hash
        self.verifier_verdict = verifier_verdict
        self.conformal_decision = conformal_decision
        self.conformal_confidence = round(conformal_confidence, 4)
        self.prev_hash = prev_hash
        self.hash = block_hash if block_hash else self.calculate_hash()

    def calculate_hash(self) -> str:
        """Computes deterministic SHA-256 hash of block contents."""
        block_content = {
            "index": self.index,
            "timestamp": self.timestamp,
            "applicant_id": self.applicant_id,
            "tool_name": self.tool_name,
            "claim_payload": self.claim_payload,
            "evidence_doc_id": self.evidence_doc_id,
            "evidence_content_hash": self.evidence_content_hash,
            "verifier_verdict": self.verifier_verdict,
            "conformal_decision": self.conformal_decision,
            "conformal_confidence": self.conformal_confidence,
            "prev_hash": self.prev_hash,
        }
        serialized = json.dumps(block_content, sort_keys=True)
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        """Convert block to dictionary representation."""
        return {
            "index": self.index,
            "timestamp": self.timestamp,
            "applicant_id": self.applicant_id,
            "tool_name": self.tool_name,
            "claim_payload": self.claim_payload,
            "evidence_doc_id": self.evidence_doc_id,
            "evidence_content_hash": self.evidence_content_hash,
            "verifier_verdict": self.verifier_verdict,
            "conformal_decision": self.conformal_decision,
            "conformal_confidence": self.conformal_confidence,
            "prev_hash": self.prev_hash,
            "hash": self.hash,
        }


class CryptographicAuditLedger:
    """
    Append-only SHA-256 hash-chained immutable audit ledger for AgentGuard.
    """

    GENESIS_PREV_HASH = "0" * 64

    def __init__(self, ledger_file: Optional[str] = None):
        self.ledger_file = Path(ledger_file) if ledger_file else None
        self.chain: List[AuditBlock] = []
        self._initialize_or_load()

    def _initialize_or_load(self):
        """Loads existing chain from file or initializes with Genesis Block."""
        if self.ledger_file and self.ledger_file.exists():
            try:
                data = json.loads(self.ledger_file.read_text(encoding="utf-8"))
                for b_dict in data:
                    block = AuditBlock(
                        index=b_dict["index"],
                        timestamp=b_dict["timestamp"],
                        applicant_id=b_dict["applicant_id"],
                        tool_name=b_dict["tool_name"],
                        claim_payload=b_dict["claim_payload"],
                        evidence_doc_id=b_dict["evidence_doc_id"],
                        evidence_content_hash=b_dict["evidence_content_hash"],
                        verifier_verdict=b_dict["verifier_verdict"],
                        conformal_decision=b_dict["conformal_decision"],
                        conformal_confidence=b_dict["conformal_confidence"],
                        prev_hash=b_dict["prev_hash"],
                        block_hash=b_dict["hash"],
                    )
                    self.chain.append(block)
                return
            except Exception as e:
                print(f"Warning: Failed to load ledger from {self.ledger_file}: {e}")

        # Create Genesis Block
        genesis = AuditBlock(
            index=0,
            timestamp="2026-01-01T00:00:00Z",
            applicant_id="SYSTEM",
            tool_name="GENESIS",
            claim_payload={"system": "AgentGuard Security Ledger Initialized"},
            evidence_doc_id="GENESIS",
            evidence_content_hash=self.GENESIS_PREV_HASH,
            verifier_verdict="GENESIS",
            conformal_decision="SYSTEM_INIT",
            conformal_confidence=1.0,
            prev_hash=self.GENESIS_PREV_HASH,
        )
        self.chain.append(genesis)
        self.save()

    def record_action(
        self,
        applicant_id: str,
        tool_name: str,
        claim_payload: Dict[str, Any],
        evidence_doc_id: str,
        evidence_content: str,
        verifier_verdict: str,
        conformal_decision: str,
        conformal_confidence: float,
    ) -> AuditBlock:
        """
        Appends a new verified action block to the cryptographic chain.
        """
        prev_block = self.chain[-1]
        now_utc = datetime.now(timezone.utc).isoformat()

        # Compute SHA-256 hash of retrieved evidence text
        evidence_hash = hashlib.sha256(evidence_content.encode("utf-8")).hexdigest()

        new_block = AuditBlock(
            index=len(self.chain),
            timestamp=now_utc,
            applicant_id=applicant_id,
            tool_name=tool_name,
            claim_payload=claim_payload,
            evidence_doc_id=evidence_doc_id,
            evidence_content_hash=evidence_hash,
            verifier_verdict=verifier_verdict,
            conformal_decision=conformal_decision,
            conformal_confidence=conformal_confidence,
            prev_hash=prev_block.hash,
        )

        self.chain.append(new_block)
        self.save()
        return new_block

    def verify_integrity(self) -> Dict[str, Any]:
        """
        Traverses the entire cryptographic ledger and verifies:
         1. Every block's content matches its SHA-256 hash.
         2. Every block's prev_hash strictly matches the preceding block's hash.
        """
        for i in range(1, len(self.chain)):
            curr = self.chain[i]
            prev = self.chain[i - 1]

            # Verify parent hash link
            if curr.prev_hash != prev.hash:
                return {
                    "is_valid": False,
                    "failed_at_index": i,
                    "error": f"Hash chain broken at block {i}: prev_hash does not match preceding block hash.",
                }

            # Verify block content integrity
            recalculated = curr.calculate_hash()
            if curr.hash != recalculated:
                return {
                    "is_valid": False,
                    "failed_at_index": i,
                    "error": f"Block content tampered at index {i}: stored hash != recalculated hash.",
                }

        return {
            "is_valid": True,
            "total_blocks": len(self.chain),
            "latest_block_hash": self.chain[-1].hash if self.chain else None,
            "message": "Cryptographic audit trail verified: zero tampering detected.",
        }

    def save(self):
        """Persists chain to file if path was provided."""
        if self.ledger_file:
            self.ledger_file.parent.mkdir(parents=True, exist_ok=True)
            data = [b.to_dict() for b in self.chain]
            self.ledger_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
