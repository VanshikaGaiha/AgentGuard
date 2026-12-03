"""
Production-grade SQLite (WAL) append-only hash-chained audit ledger
and Human-in-the-Loop (HITL) escalation queue for AgentGuard.
"""

import hashlib
import hmac
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from audit.ledger import LedgerIntegrityError


def _compute_block_hash(block_content: Dict[str, Any]) -> str:
    serialized = json.dumps(block_content, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


class SQLiteAuditLedger:
    """
    Append-only SQLite WAL cryptographic audit ledger with optional HMAC signing
    and a persistent HITL escalation queue.
    """

    GENESIS_PREV_HASH = "0" * 64

    def __init__(
        self,
        db_path: Path | str,
        hmac_secret: Optional[bytes] = None,
    ):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._hmac_secret = hmac_secret
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), isolation_level=None)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=FULL;")
            yield conn
        finally:
            conn.close()

    def _sign_hash(self, block_hash: str) -> str:
        if self._hmac_secret is None:
            return ""
        return hmac.new(
            self._hmac_secret,
            block_hash.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def _init_db(self) -> None:
        try:
            with self._connect() as conn:
                conn.execute("BEGIN IMMEDIATE;")
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS audit_blocks (
                        block_index INTEGER PRIMARY KEY,
                        timestamp TEXT NOT NULL,
                        applicant_id TEXT NOT NULL,
                        tool_name TEXT NOT NULL,
                        claim_payload_json TEXT NOT NULL,
                        evidence_hashes_json TEXT NOT NULL,
                        verifier_verdict TEXT NOT NULL,
                        decision TEXT NOT NULL,
                        confidence REAL NOT NULL,
                        weak_fields_json TEXT NOT NULL,
                        reason TEXT NOT NULL,
                        prev_hash TEXT NOT NULL,
                        block_hash TEXT NOT NULL,
                        hmac_signature TEXT NOT NULL DEFAULT ''
                    );
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS escalation_queue (
                        escalation_id TEXT PRIMARY KEY,
                        created_at TEXT NOT NULL,
                        block_index INTEGER NOT NULL,
                        applicant_id TEXT NOT NULL,
                        tool_name TEXT NOT NULL,
                        proposed_args_json TEXT NOT NULL,
                        weak_fields_json TEXT NOT NULL,
                        evidence_quotes_json TEXT NOT NULL,
                        reason TEXT NOT NULL,
                        status TEXT NOT NULL,
                        reviewer TEXT,
                        resolved_at TEXT,
                        resolution_note TEXT
                    );
                    """
                )
                count = conn.execute("SELECT COUNT(*) FROM audit_blocks;").fetchone()[0]
                if count == 0:
                    genesis_content = {
                        "block_index": 0,
                        "timestamp": "2026-01-01T00:00:00Z",
                        "applicant_id": "SYSTEM",
                        "tool_name": "GENESIS",
                        "claim_payload": {"system": "AgentGuard SQLite Audit Ledger"},
                        "evidence_hashes": {},
                        "verifier_verdict": "GENESIS",
                        "decision": "SYSTEM_INIT",
                        "confidence": 1.0,
                        "weak_fields": [],
                        "reason": "Genesis block",
                        "prev_hash": self.GENESIS_PREV_HASH,
                    }
                    b_hash = _compute_block_hash(genesis_content)
                    sig = self._sign_hash(b_hash)
                    conn.execute(
                        """
                        INSERT INTO audit_blocks (
                            block_index, timestamp, applicant_id, tool_name,
                            claim_payload_json, evidence_hashes_json, verifier_verdict,
                            decision, confidence, weak_fields_json, reason,
                            prev_hash, block_hash, hmac_signature
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                        """,
                        (
                            0,
                            genesis_content["timestamp"],
                            genesis_content["applicant_id"],
                            genesis_content["tool_name"],
                            json.dumps(genesis_content["claim_payload"], sort_keys=True),
                            json.dumps(genesis_content["evidence_hashes"], sort_keys=True),
                            genesis_content["verifier_verdict"],
                            genesis_content["decision"],
                            genesis_content["confidence"],
                            json.dumps(genesis_content["weak_fields"]),
                            genesis_content["reason"],
                            genesis_content["prev_hash"],
                            b_hash,
                            sig,
                        ),
                    )
                conn.execute("COMMIT;")
        except sqlite3.DatabaseError as exc:
            raise LedgerIntegrityError(
                f"Corrupt or unreadable SQLite audit ledger '{self.db_path}': {exc}"
            ) from exc

        report = self.verify_integrity()
        if not report["is_valid"]:
            raise LedgerIntegrityError(
                f"SQLite audit ledger '{self.db_path}' failed integrity check: {report['error']}"
            )

    def _row_to_content(self, row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "block_index": row["block_index"],
            "timestamp": row["timestamp"],
            "applicant_id": row["applicant_id"],
            "tool_name": row["tool_name"],
            "claim_payload": json.loads(row["claim_payload_json"]),
            "evidence_hashes": json.loads(row["evidence_hashes_json"]),
            "verifier_verdict": row["verifier_verdict"],
            "decision": row["decision"],
            "confidence": float(row["confidence"]),
            "weak_fields": json.loads(row["weak_fields_json"]),
            "reason": row["reason"],
            "prev_hash": row["prev_hash"],
        }

    def verify_integrity(self) -> Dict[str, Any]:
        """Verify Genesis, sequential indices, hash links, content digests, and HMACs."""
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT * FROM audit_blocks ORDER BY block_index ASC;"
                ).fetchall()
        except sqlite3.DatabaseError as exc:
            return {
                "is_valid": False,
                "failed_at_index": 0,
                "error": f"Database error reading audit_blocks: {exc}",
            }

        if not rows:
            return {
                "is_valid": False,
                "failed_at_index": 0,
                "error": "Audit ledger is empty; Genesis block missing.",
            }

        prev_hash = self.GENESIS_PREV_HASH
        for expected_idx, row in enumerate(rows):
            if row["block_index"] != expected_idx:
                return {
                    "is_valid": False,
                    "failed_at_index": expected_idx,
                    "error": f"Block index gap/mismatch: expected {expected_idx}, got {row['block_index']}.",
                }
            if expected_idx == 0 and (
                row["applicant_id"] != "SYSTEM" or row["tool_name"] != "GENESIS"
            ):
                return {
                    "is_valid": False,
                    "failed_at_index": 0,
                    "error": "Genesis block identity tampered.",
                }
            if row["prev_hash"] != prev_hash:
                return {
                    "is_valid": False,
                    "failed_at_index": expected_idx,
                    "error": f"Hash chain broken at block {expected_idx}.",
                }
            try:
                content = self._row_to_content(row)
            except (json.JSONDecodeError, TypeError, ValueError) as exc:
                return {
                    "is_valid": False,
                    "failed_at_index": expected_idx,
                    "error": f"Malformed JSON payload at block {expected_idx}: {exc}",
                }

            recalculated = _compute_block_hash(content)
            if not hmac.compare_digest(row["block_hash"], recalculated):
                return {
                    "is_valid": False,
                    "failed_at_index": expected_idx,
                    "error": f"Block content tampered at index {expected_idx}.",
                }

            if self._hmac_secret is not None:
                expected_sig = self._sign_hash(row["block_hash"])
                if not hmac.compare_digest(row["hmac_signature"], expected_sig):
                    return {
                        "is_valid": False,
                        "failed_at_index": expected_idx,
                        "error": f"HMAC signature invalid at index {expected_idx}.",
                    }

            prev_hash = row["block_hash"]

        return {
            "is_valid": True,
            "total_blocks": len(rows),
            "latest_block_hash": prev_hash,
            "message": "SQLite cryptographic audit trail verified: zero tampering detected.",
        }

    def record_action(
        self,
        applicant_id: str,
        tool_name: str,
        claim_payload: Dict[str, Any],
        evidence_hashes: Dict[str, str],
        verifier_verdict: str,
        decision: str,
        confidence: float,
        weak_fields: Optional[List[str]] = None,
        reason: str = "",
    ) -> Dict[str, Any]:
        """Atomically verify tail integrity and append a new audit block."""
        integrity = self.verify_integrity()
        if not integrity["is_valid"]:
            raise LedgerIntegrityError(
                f"Cannot append to compromised audit ledger: {integrity['error']}"
            )

        now_utc = datetime.now(timezone.utc).isoformat()
        weak_list = weak_fields or []
        rounded_conf = round(float(confidence), 4)

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            try:
                tail = conn.execute(
                    "SELECT block_index, block_hash FROM audit_blocks ORDER BY block_index DESC LIMIT 1;"
                ).fetchone()
                next_idx = int(tail["block_index"]) + 1
                prev_hash = tail["block_hash"]

                content = {
                    "block_index": next_idx,
                    "timestamp": now_utc,
                    "applicant_id": applicant_id,
                    "tool_name": tool_name,
                    "claim_payload": claim_payload,
                    "evidence_hashes": evidence_hashes,
                    "verifier_verdict": verifier_verdict,
                    "decision": decision,
                    "confidence": rounded_conf,
                    "weak_fields": weak_list,
                    "reason": reason,
                    "prev_hash": prev_hash,
                }
                b_hash = _compute_block_hash(content)
                sig = self._sign_hash(b_hash)

                conn.execute(
                    """
                    INSERT INTO audit_blocks (
                        block_index, timestamp, applicant_id, tool_name,
                        claim_payload_json, evidence_hashes_json, verifier_verdict,
                        decision, confidence, weak_fields_json, reason,
                        prev_hash, block_hash, hmac_signature
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        next_idx,
                        now_utc,
                        applicant_id,
                        tool_name,
                        json.dumps(claim_payload, sort_keys=True),
                        json.dumps(evidence_hashes, sort_keys=True),
                        verifier_verdict,
                        decision,
                        rounded_conf,
                        json.dumps(weak_list),
                        reason,
                        prev_hash,
                        b_hash,
                        sig,
                    ),
                )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise

        return {**content, "block_hash": b_hash, "hmac_signature": sig}

    def enqueue_escalation(
        self,
        block_index: int,
        applicant_id: str,
        tool_name: str,
        proposed_args: Dict[str, Any],
        weak_fields: List[str],
        evidence_quotes: Dict[str, Any],
        reason: str,
    ) -> str:
        """Persist an ESCALATE decision into the HITL review queue."""
        escalation_id = f"ESC-{uuid.uuid4().hex[:12].upper()}"
        now_utc = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            try:
                conn.execute(
                    """
                    INSERT INTO escalation_queue (
                        escalation_id, created_at, block_index, applicant_id,
                        tool_name, proposed_args_json, weak_fields_json,
                        evidence_quotes_json, reason, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING');
                    """,
                    (
                        escalation_id,
                        now_utc,
                        block_index,
                        applicant_id,
                        tool_name,
                        json.dumps(proposed_args, sort_keys=True),
                        json.dumps(weak_fields),
                        json.dumps(evidence_quotes, sort_keys=True),
                        reason,
                    ),
                )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
        return escalation_id

    def list_escalations(self, status: Optional[str] = "PENDING") -> List[Dict[str, Any]]:
        """List queued HITL escalations, optionally filtered by status."""
        with self._connect() as conn:
            if status is None:
                rows = conn.execute(
                    "SELECT * FROM escalation_queue ORDER BY created_at DESC;"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM escalation_queue WHERE status = ? ORDER BY created_at DESC;",
                    (status,),
                ).fetchall()
        return [
            {
                "escalation_id": r["escalation_id"],
                "created_at": r["created_at"],
                "block_index": r["block_index"],
                "applicant_id": r["applicant_id"],
                "tool_name": r["tool_name"],
                "proposed_args": json.loads(r["proposed_args_json"]),
                "weak_fields": json.loads(r["weak_fields_json"]),
                "evidence_quotes": json.loads(r["evidence_quotes_json"]),
                "reason": r["reason"],
                "status": r["status"],
                "reviewer": r["reviewer"],
                "resolved_at": r["resolved_at"],
                "resolution_note": r["resolution_note"],
            }
            for r in rows
        ]

    def resolve_escalation(
        self,
        escalation_id: str,
        resolution: str,
        reviewer: str,
        note: str = "",
    ) -> Dict[str, Any]:
        """Record a human reviewer's decision for a pending escalation."""
        if resolution not in {"APPROVED_OVERRIDE", "CONFIRMED_BLOCK"}:
            raise ValueError("resolution must be 'APPROVED_OVERRIDE' or 'CONFIRMED_BLOCK'.")

        now_utc = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            try:
                row = conn.execute(
                    "SELECT * FROM escalation_queue WHERE escalation_id = ?;",
                    (escalation_id,),
                ).fetchone()
                if row is None:
                    raise KeyError(f"Unknown escalation_id: {escalation_id}")
                if row["status"] != "PENDING":
                    raise ValueError(f"Escalation {escalation_id} already resolved as {row['status']}.")

                conn.execute(
                    """
                    UPDATE escalation_queue
                    SET status = ?, reviewer = ?, resolved_at = ?, resolution_note = ?
                    WHERE escalation_id = ?;
                    """,
                    (resolution, reviewer, now_utc, note, escalation_id),
                )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise

        audit_block = self.record_action(
            applicant_id=row["applicant_id"],
            tool_name=row["tool_name"],
            claim_payload=json.loads(row["proposed_args_json"]),
            evidence_hashes={"escalation_id": escalation_id},
            verifier_verdict="HUMAN_ADJUDICATED",
            decision=resolution,
            confidence=1.0,
            weak_fields=json.loads(row["weak_fields_json"]),
            reason=f"Resolved by {reviewer}: {note}".strip(),
        )
        return {
            "escalation_id": escalation_id,
            "status": resolution,
            "reviewer": reviewer,
            "resolved_at": now_utc,
            "audit_block": audit_block,
        }
