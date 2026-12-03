"""
AgentGuard - Local LLM Semantic Verifier
Runs locally on H100 GPU using meta-llama/Llama-3.2-3B-Instruct from local cache.
Evaluates premise (retrieved document) vs hypothesis (agent claim) to detect:
 - ENTAILMENT (True / Verified)
 - CONTRADICTION (Corrupted / Fraudulent / Hallucinated)
 - UNSUPPORTED (Missing evidence)
"""

import json
import math
import re
from typing import Dict, Any, Optional

ALLOWED_VERDICTS = frozenset({"ENTAILMENT", "CONTRADICTION", "UNSUPPORTED"})


def _fail_closed_result(reason: str, raw_text: str = "") -> Dict[str, Any]:
    """Return a deterministic fail-closed verification result."""
    snippet = raw_text.strip()[:120]
    explanation = f"{reason} ({snippet})" if snippet else reason
    return {
        "verdict": "UNSUPPORTED",
        "confidence": 0.0,
        "extracted_ground_truth": None,
        "explanation": explanation,
        "parse_error": True,
    }


def parse_verifier_json_response(text: str) -> Dict[str, Any]:
    """
    Strictly parse and validate JSON output from the semantic verifier.

    Always fails closed to UNSUPPORTED with confidence=0.0 on malformed JSON,
    missing fields, invalid verdicts, or non-finite/out-of-range confidences.
    """
    if not isinstance(text, str) or not text.strip():
        return _fail_closed_result("Empty model response")

    cleaned = text.strip()
    parsed: Any = None

    # 1. Try direct JSON parse, then fenced/embedded JSON object extraction
    candidates = [cleaned]
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        candidates.append(fence_match.group(1))
    brace_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if brace_match:
        candidates.append(brace_match.group(0))

    for candidate in candidates:
        try:
            obj = json.loads(candidate)
            if isinstance(obj, dict):
                parsed = obj
                break
        except json.JSONDecodeError:
            continue

    if parsed is None:
        return _fail_closed_result("Malformed JSON from verifier", cleaned)

    # 2. Validate verdict against closed set (never default to ENTAILMENT)
    raw_verdict = parsed.get("verdict")
    if not isinstance(raw_verdict, str):
        return _fail_closed_result("Missing or non-string verdict", cleaned)
    verdict = raw_verdict.strip().upper()
    if verdict not in ALLOWED_VERDICTS:
        return _fail_closed_result(f"Disallowed verdict '{raw_verdict}'", cleaned)

    # 3. Validate finite confidence in [0.0, 1.0]
    raw_conf = parsed.get("confidence")
    if isinstance(raw_conf, bool) or raw_conf is None:
        return _fail_closed_result("Missing or boolean confidence", cleaned)
    try:
        confidence = float(raw_conf)
    except (TypeError, ValueError):
        return _fail_closed_result("Non-numeric confidence", cleaned)
    if not math.isfinite(confidence) or confidence < 0.0 or confidence > 1.0:
        return _fail_closed_result("Out-of-range or non-finite confidence", cleaned)

    explanation = parsed.get("explanation", "")
    if not isinstance(explanation, str):
        explanation = str(explanation)

    return {
        "verdict": verdict,
        "confidence": confidence,
        "extracted_ground_truth": parsed.get("extracted_ground_truth"),
        "explanation": explanation.strip(),
        "parse_error": False,
    }


class LLMSemanticVerifier:
    """
    Semantic Claim Verifier running Meta-Llama on local GPU with zero network calls.
    """

    def __init__(
        self,
        model_id: str = "meta-llama/Llama-3.2-3B-Instruct",
        device: Optional[str] = None,
    ):
        import torch
        from transformers import AutoTokenizer, AutoModelForCausalLM

        self._torch = torch
        self.model_id = model_id
        if device is None:
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
        else:
            self.device = device

        print(f"Initializing LLMSemanticVerifier with {self.model_id} on {self.device}...")

        self.tokenizer = AutoTokenizer.from_pretrained(
            self.model_id,
            local_files_only=True,
        )
        if self.tokenizer.pad_token_id is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token

        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_id,
            torch_dtype=torch.bfloat16 if self.device == "cuda" else torch.float32,
            device_map="auto" if self.device == "cuda" else None,
            local_files_only=True,
        )
        self.model.eval()

    def verify_claim(
        self,
        premise_text: str,
        claim_field: str,
        claimed_value: Any,
        applicant_id: str,
    ) -> Dict[str, Any]:
        """
        Verify an agent claim against retrieved evidence text.

        Args:
            premise_text: Ground truth text retrieved from evidence document.
            claim_field: Field being verified (e.g. 'annual_income', 'loan_amount', 'credit_score').
            claimed_value: The numeric or factual value asserted by the agent.
            applicant_id: The ID of the applicant.

        Returns:
            Dict containing verdict, confidence score, and concise explanation.
        """
        if not isinstance(premise_text, str) or not premise_text.strip():
            return _fail_closed_result("Empty or missing evidence premise")

        system_prompt = (
            "You are an expert financial audit verifier in the AgentGuard system. "
            "Your task is to strictly compare an autonomous agent's claim against the official evidence document. "
            "Respond ONLY with a valid JSON object with the following exact keys:\n"
            "{\n"
            '  "verdict": "ENTAILMENT" | "CONTRADICTION" | "UNSUPPORTED",\n'
            '  "confidence": <float between 0.0 and 1.0>,\n'
            '  "extracted_ground_truth": <the exact value stated in document, or null>,\n'
            '  "explanation": "<brief single-sentence justification>"\n'
            "}"
        )

        user_content = (
            f"EVIDENCE DOCUMENT:\n\"\"\"\n{premise_text.strip()}\n\"\"\"\n\n"
            f"AGENT CLAIM TO AUDIT:\n"
            f"- Applicant ID: {applicant_id}\n"
            f"- Claimed Field: {claim_field}\n"
            f"- Claimed Value: {claimed_value}\n\n"
            "Verify whether the evidence supports the claimed value. Output JSON only."
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]

        try:
            prompt_str = self.tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
            )

            inputs = self.tokenizer(prompt_str, return_tensors="pt").to(self.device)

            with self._torch.no_grad():
                outputs = self.model.generate(
                    **inputs,
                    max_new_tokens=150,
                    temperature=0.01,
                    do_sample=False,
                    pad_token_id=self.tokenizer.eos_token_id,
                )

            new_tokens = outputs[0][inputs["input_ids"].shape[1]:]
            response_text = self.tokenizer.decode(new_tokens, skip_special_tokens=True).strip()
        except Exception as exc:
            return _fail_closed_result(f"Verifier inference failed: {exc}")

        # Parse JSON output strictly (fail-closed)
        return self._parse_json_response(response_text)

    def _parse_json_response(self, text: str) -> Dict[str, Any]:
        """Strictly parse JSON output from the model, failing closed on errors."""
        return parse_verifier_json_response(text)
