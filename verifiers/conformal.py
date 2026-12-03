"""
AgentGuard - Role-Stratified Conformal Risk Calibration
Implements finite-sample statistical risk control for autonomous agent claim verification.
Stratifies error budgets across decision roles/fields:
 - income:        alpha = 0.05 (95% statistical coverage)
 - credit_score:  alpha = 0.05 (95% statistical coverage)
 - loan_amount:   alpha = 0.05 (95% statistical coverage)

Computes nonconformity quantiles:
    q_hat_k = Quantile({s_i}, ceil((n_k + 1)(1 - alpha_k)) / n_k)
where nonconformity score s_i = 1 - confidence_i.

Decision Gating:
 - ENTAILMENT with s <= q_hat_k  ==> APPROVE (Statistical Guarantee)
 - CONTRADICTION                 ==> REJECT (Hard Block)
 - Ambiguous / s > q_hat_k       ==> ESCALATE (Human-in-the-Loop Review)
"""

import math
from typing import Dict, List, Any, Optional
import numpy as np


class RoleStratifiedConformalCalibrator:
    """
    Role-Stratified Conformal Calibration Engine for AgentGuard.
    Calibrates empirical risk quantiles per financial field to guarantee
    finite-sample false-approval control under distribution exchangeability.
    """

    DEFAULT_ALPHA = {
        "income": 0.05,
        "loan_amount": 0.05,
        "credit_score": 0.05,
    }

    def __init__(
        self,
        alpha_dict: Optional[Dict[str, float]] = None,
    ):
        """
        Initialize the calibrator with field-specific significance levels (alpha).
        """
        self.alpha_dict = alpha_dict if alpha_dict is not None else self.DEFAULT_ALPHA.copy()
        self.quantiles: Dict[str, float] = {}
        self.calibration_sizes: Dict[str, int] = {}
        self.is_calibrated = False

    def calibrate(
        self,
        calibration_records: List[Dict[str, Any]],
    ) -> Dict[str, float]:
        """
        Calibrate nonconformity quantiles from labeled calibration data.

        Each record must contain:
          - 'field': str ('income', 'loan_amount', 'credit_score')
          - 'confidence': float in [0.0, 1.0]
          - 'is_correct': bool (True if verifier verdict matched ground truth)

        Returns:
            Dict mapping field name to computed conformal threshold q_hat.
        """
        stratified_scores: Dict[str, List[float]] = {
            field: [] for field in self.alpha_dict.keys()
        }

        # Compute nonconformity scores s_i = 1 - confidence for correctly verified claims
        for record in calibration_records:
            field = record.get("field")
            if field not in stratified_scores:
                stratified_scores[field] = []

            conf = float(record.get("confidence", 0.0))
            is_correct = bool(record.get("is_correct", False))

            # Nonconformity score: lower score means more conforming (higher confidence)
            # For conformal risk control on valid claims, s = 1 - confidence
            if is_correct:
                s_i = 1.0 - conf
            else:
                s_i = 1.0  # Maximum nonconformity on verifier error

            stratified_scores[field].append(s_i)

        # Compute finite-sample conformal quantile for each field
        for field, scores in stratified_scores.items():
            n = len(scores)
            self.calibration_sizes[field] = n

            if n == 0:
                # Default conservative quantile if no calibration data for field
                self.quantiles[field] = 0.15
                continue

            alpha = self.alpha_dict.get(field, 0.05)
            # Finite-sample adjusted quantile level: ceil((n + 1)(1 - alpha)) / n
            quantile_level = min(1.0, math.ceil((n + 1) * (1.0 - alpha)) / n)

            sorted_scores = sorted(scores)
            idx = int(math.ceil(quantile_level * n)) - 1
            idx = min(max(0, idx), n - 1)
            q_hat = float(sorted_scores[idx])

            self.quantiles[field] = round(q_hat, 4)

        self.is_calibrated = True
        return self.quantiles

    def evaluate_gate(
        self,
        field: str,
        verdict: str,
        confidence: float,
    ) -> Dict[str, Any]:
        """
        Applies role-stratified conformal gating rule to an individual claim.

        Decision Rules:
          1. CONTRADICTION ==> REJECT (tool call blocked)
          2. ENTAILMENT and (1 - confidence) <= q_hat ==> APPROVE (tool call allowed)
          3. ENTAILMENT and (1 - confidence) > q_hat  ==> ESCALATE (human-in-the-loop review)
          4. UNSUPPORTED / Low confidence             ==> ESCALATE (insufficient evidence)
        """
        verdict_upper = verdict.strip().upper()
        conf = max(0.0, min(1.0, float(confidence)))
        s_score = 1.0 - conf

        # Fallback quantile if uncalibrated
        q_hat = self.quantiles.get(field, 0.15)
        alpha = self.alpha_dict.get(field, 0.05)

        if verdict_upper == "CONTRADICTION":
            decision = "REJECT"
            reason = f"Ground-truth contradiction detected in {field}."
        elif verdict_upper == "ENTAILMENT":
            if s_score <= q_hat:
                decision = "APPROVE"
                reason = (
                    f"Claim verified with statistical guarantee: nonconformity {s_score:.4f} <= "
                    f"conformal threshold {q_hat:.4f} (coverage 1 - alpha = {1 - alpha:.2%})."
                )
            else:
                decision = "ESCALATE"
                reason = (
                    f"Confidence {conf:.2f} insufficient for statistical risk guarantee: "
                    f"nonconformity {s_score:.4f} exceeds threshold {q_hat:.4f}. Routed to human underwriter."
                )
        else:
            decision = "ESCALATE"
            reason = f"Ambiguous verdict '{verdict}' on {field}. Routed to human underwriter."

        return {
            "decision": decision,
            "field": field,
            "verdict": verdict_upper,
            "confidence": conf,
            "nonconformity_score": round(s_score, 4),
            "conformal_threshold_q_hat": q_hat,
            "alpha": alpha,
            "reason": reason,
        }


class DiscrepancyConformalCalibrator:
    """
    Role-stratified split conformal calibrator operating on empirical normalized
    claim-vs-evidence discrepancy:
        S_j = |c_j - e_j| / max(|c_j|, |e_j|, eps)

    Unlike raw LLM confidence calibration, this measures actual numerical drift
    between agent claims and ground-truth evidence, gating the boundary between:
      - ALLOW    (S_j <= q_hat_j)
      - ESCALATE (q_hat_j < S_j <= escalate_upper_j)
      - BLOCK    (S_j > escalate_upper_j)
    """

    DEFAULT_ALPHA = {
        "income": 0.05,
        "loan_amount": 0.05,
        "credit_score": 0.05,
    }

    def __init__(
        self,
        alpha_dict: Optional[Dict[str, float]] = None,
        escalate_multiplier: float = 2.0,
        eps: float = 1.0,
    ):
        self.alpha_dict = alpha_dict.copy() if alpha_dict is not None else self.DEFAULT_ALPHA.copy()
        self.escalate_multiplier = max(1.0, float(escalate_multiplier))
        self.eps = max(1e-9, float(eps))
        self.quantiles: Dict[str, float] = {}
        self.calibration_sizes: Dict[str, int] = {}
        self.is_calibrated = False

    def compute_discrepancy(self, claimed_value: float, evidence_value: float) -> float:
        c = float(claimed_value)
        e = float(evidence_value)
        denom = max(abs(c), abs(e), self.eps)
        return abs(c - e) / denom

    def calibrate(self, calibration_records: List[Dict[str, Any]]) -> Dict[str, float]:
        """
        Calibrate per-field quantiles from valid (acceptable) claim-evidence pairs.
        Each record requires: 'field', 'claimed_value', 'evidence_value',
        and optional 'is_valid' (defaults True).
        """
        stratified: Dict[str, List[float]] = {k: [] for k in self.alpha_dict}
        for rec in calibration_records:
            if not rec.get("is_valid", True):
                continue
            field = str(rec["field"])
            stratified.setdefault(field, [])
            score = self.compute_discrepancy(rec["claimed_value"], rec["evidence_value"])
            stratified[field].append(score)

        for field, scores in stratified.items():
            n = len(scores)
            self.calibration_sizes[field] = n
            if n == 0:
                self.quantiles[field] = 0.0
                continue
            alpha = self.alpha_dict.get(field, 0.05)
            q_level = min(1.0, math.ceil((n + 1) * (1.0 - alpha)) / n)
            sorted_scores = sorted(scores)
            idx = min(max(0, int(math.ceil(q_level * n)) - 1), n - 1)
            self.quantiles[field] = round(float(sorted_scores[idx]), 6)

        self.is_calibrated = True
        return self.quantiles

    def evaluate_field(
        self,
        field: str,
        claimed_value: float,
        evidence_value: float,
    ) -> Dict[str, Any]:
        """Classify a numerical comparison into ALLOW, ESCALATE, or BLOCK."""
        s = self.compute_discrepancy(claimed_value, evidence_value)
        q_hat = self.quantiles.get(field, 0.0)
        escalate_cap = q_hat * self.escalate_multiplier if q_hat > 0 else 0.0

        if s <= q_hat:
            decision = "ALLOW"
        elif s <= escalate_cap:
            decision = "ESCALATE"
        else:
            decision = "BLOCK"

        return {
            "decision": decision,
            "field": field,
            "discrepancy": round(s, 6),
            "q_hat": q_hat,
            "escalate_cap": round(escalate_cap, 6),
        }
