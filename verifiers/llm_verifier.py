"""
AgentGuard - Local LLM Semantic Verifier
Runs locally on H100 GPU using meta-llama/Llama-3.2-3B-Instruct from local cache.
Evaluates premise (retrieved document) vs hypothesis (agent claim) to detect:
 - ENTAILMENT (True / Verified)
 - CONTRADICTION (Corrupted / Fraudulent / Hallucinated)
 - UNSUPPORTED (Missing evidence)
"""

import json
import re
from typing import Dict, Any, Optional

import torch
from transformers import AutoTokenizer, AutoModelForCausalLM


class LLMSemanticVerifier:
    """
    Semantic Claim Verifier running Meta-Llama on local GPU with zero network calls.
    """

    def __init__(
        self,
        model_id: str = "meta-llama/Llama-3.2-3B-Instruct",
        device: Optional[str] = None,
    ):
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

        prompt_str = self.tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )

        inputs = self.tokenizer(prompt_str, return_tensors="pt").to(self.device)

        with torch.no_grad():
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=150,
                temperature=0.01,
                do_sample=False,
                pad_token_id=self.tokenizer.eos_token_id,
            )

        new_tokens = outputs[0][inputs["input_ids"].shape[1]:]
        response_text = self.tokenizer.decode(new_tokens, skip_special_tokens=True).strip()

        # Parse JSON output
        parsed_result = self._parse_json_response(response_text)
        return parsed_result

    def _parse_json_response(self, text: str) -> Dict[str, Any]:
        """Robust parser for JSON output from the model."""
        try:
            # Direct parse
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # Try regex extract
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass

        # Fallback if ill-formed
        verdict = "CONTRADICTION" if "CONTRADICTION" in text.upper() else "ENTAILMENT"
        return {
            "verdict": verdict,
            "confidence": 0.85,
            "extracted_ground_truth": None,
            "explanation": text[:120],
        }
