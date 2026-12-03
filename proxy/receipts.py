"""
Cryptographic Execution Receipts for AgentGuard.

Prevents proxy bypass by binding downstream tool execution to an explicit,
short-lived, single-use HMAC-SHA256 receipt minted only on ALLOW decisions.
"""

import hashlib
import hmac
import json
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Set


class ReceiptError(PermissionError):
    """Raised when an execution receipt is missing, invalid, expired, or replayed."""


def canonical_args_hash(args: Dict[str, Any]) -> str:
    """Compute deterministic SHA-256 digest of normalized tool arguments."""
    payload = json.dumps(args, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class ReceiptAuthority:
    """Mints and verifies HMAC-SHA256 execution receipts with replay protection."""

    def __init__(self, secret_key: Optional[bytes] = None):
        if secret_key is not None:
            self._secret = secret_key
        else:
            env_secret = os.environ.get("AGENTGUARD_RECEIPT_SECRET")
            self._secret = (
                env_secret.encode("utf-8") if env_secret else secrets.token_bytes(32)
            )
        self._consumed_ids: Set[str] = set()

    def _sign_body(self, body: Dict[str, Any]) -> str:
        serialized = json.dumps(body, sort_keys=True, separators=(",", ":"))
        return hmac.new(
            self._secret,
            serialized.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def issue_receipt(
        self,
        tool_name: str,
        args: Dict[str, Any],
        evidence_hashes: Optional[Dict[str, str]] = None,
        ttl_seconds: int = 60,
    ) -> Dict[str, Any]:
        """Mint a signed single-use ALLOW execution receipt bound to tool & args."""
        now = datetime.now(timezone.utc)
        expires = now + timedelta(seconds=ttl_seconds)

        body = {
            "receipt_id": uuid.uuid4().hex,
            "tool_name": tool_name,
            "args_sha256": canonical_args_hash(args),
            "evidence_hashes": evidence_hashes or {},
            "decision": "ALLOW",
            "issued_at": now.isoformat(),
            "expires_at": expires.isoformat(),
        }
        signature = self._sign_body(body)
        return {**body, "signature": signature}

    def verify_and_consume(
        self,
        receipt: Optional[Dict[str, Any]],
        expected_tool_name: str,
        expected_args: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Verify receipt signature, expiry, tool/arg binding, and single-use nonce."""
        if not isinstance(receipt, dict):
            raise ReceiptError("Missing or malformed execution receipt.")

        required_keys = {
            "receipt_id",
            "tool_name",
            "args_sha256",
            "evidence_hashes",
            "decision",
            "issued_at",
            "expires_at",
            "signature",
        }
        if not required_keys.issubset(receipt.keys()):
            raise ReceiptError("Execution receipt missing required fields.")

        body = {k: receipt[k] for k in required_keys if k != "signature"}
        expected_sig = self._sign_body(body)
        if not hmac.compare_digest(str(receipt["signature"]), expected_sig):
            raise ReceiptError("Execution receipt signature verification failed.")

        if receipt["decision"] != "ALLOW":
            raise ReceiptError(f"Execution receipt decision is not ALLOW: {receipt['decision']}")

        if receipt["tool_name"] != expected_tool_name:
            raise ReceiptError(
                f"Receipt bound to '{receipt['tool_name']}', not '{expected_tool_name}'."
            )

        expected_hash = canonical_args_hash(expected_args)
        if not hmac.compare_digest(str(receipt["args_sha256"]), expected_hash):
            raise ReceiptError("Execution receipt arguments do not match tool call payload.")

        try:
            expires_dt = datetime.fromisoformat(str(receipt["expires_at"]))
        except ValueError as exc:
            raise ReceiptError("Invalid receipt expiration timestamp.") from exc

        if datetime.now(timezone.utc) > expires_dt:
            raise ReceiptError("Execution receipt has expired.")

        receipt_id = str(receipt["receipt_id"])
        if receipt_id in self._consumed_ids:
            raise ReceiptError(f"Execution receipt '{receipt_id}' has already been consumed.")

        self._consumed_ids.add(receipt_id)
        return body


DEFAULT_RECEIPT_AUTHORITY = ReceiptAuthority()
