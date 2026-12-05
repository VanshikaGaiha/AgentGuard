"""
Standalone H100 GPU Inference Worker (api/gpu_worker.py)

Uses ONLY Python standard library (http.server) + torch + transformers + verifiers.
Designed to run inside minimal HPC Conda environments (e.g., selftok on gpu01)
without needing FastAPI/Uvicorn/pandas installed on the compute node.

Run on gpu01:
    ~/.conda/envs/selftok/bin/python api/gpu_worker.py --port 8001

Forward to laptop when ready via SSH tunnel:
    ssh -L 8001:gpu01:8001 kamakshi.rautela@10.16.1.50
"""

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from verifiers.cascade import parse_tier2_extraction
from verifiers.llm_verifier import LLMSemanticVerifier

_VERIFIER = None


def get_verifier(model_id: str) -> LLMSemanticVerifier:
    global _VERIFIER
    if _VERIFIER is None:
        _VERIFIER = LLMSemanticVerifier(model_id=model_id)
    return _VERIFIER


class GPURequestHandler(BaseHTTPRequestHandler):
    model_id = "meta-llama/Llama-3.2-3B-Instruct"

    def _send_json(self, code: int, payload: dict):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            import torch

            cuda_ok = torch.cuda.is_available()
            device_name = torch.cuda.get_device_name(0) if cuda_ok else "CPU"
            self._send_json(200, {
                "status": "ok",
                "cuda_available": cuda_ok,
                "device_name": device_name,
                "model_id": self.model_id,
                "model_loaded": _VERIFIER is not None,
            })
            return
        self._send_json(404, {"error": "Not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            self._send_json(400, {"error": "Invalid JSON"})
            return

        verifier = get_verifier(self.model_id)

        if self.path == "/verify":
            res = verifier.verify_claim(
                premise_text=body.get("premise_text", ""),
                claim_field=body.get("claim_field", "income"),
                claimed_value=body.get("claimed_value"),
                applicant_id=body.get("applicant_id", "UNKNOWN"),
            )
            self._send_json(200, res)
            return

        if self.path == "/extract":
            doc_text = body.get("doc_text", "")
            field_name = body.get("field_name", "income")
            expected_type = body.get("expected_type", "float")

            sys_prompt = (
                "Extract the numeric field from the document ONLY if explicitly stated. "
                "Include an EXACT verbatim substring quote from the document. "
                "Respond ONLY with JSON: "
                '{"value": <number_or_null>, "quote": "<exact_substring>", "unit_note": "<optional>"}'
            )
            user_prompt = f"FIELD: {field_name}\nDOCUMENT:\n{doc_text}\nJSON:"
            messages = [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ]
            prompt_str = verifier.tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True
            )
            inputs = verifier.tokenizer(prompt_str, return_tensors="pt").to(verifier.device)
            with verifier._torch.no_grad():
                outputs = verifier.model.generate(
                    **inputs,
                    max_new_tokens=110,
                    do_sample=False,
                    pad_token_id=verifier.tokenizer.eos_token_id,
                )
            new_tokens = outputs[0][inputs["input_ids"].shape[1]:]
            raw_out = verifier.tokenizer.decode(new_tokens, skip_special_tokens=True).strip()
            parsed = parse_tier2_extraction(raw_out, doc_text, expected_type=expected_type)
            self._send_json(200, {
                "raw_output": raw_out,
                "verified_extraction": {
                    "value": parsed[0],
                    "quote": parsed[1],
                    "unit_note": parsed[2],
                } if parsed else None,
            })
            return

        self._send_json(404, {"error": "Not found"})


def main():
    parser = argparse.ArgumentParser(description="AgentGuard H100 GPU Inference Worker")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--model", default="meta-llama/Llama-3.2-3B-Instruct")
    parser.add_argument("--preload", action="store_true", help="Preload model onto GPU at startup")
    args = parser.parse_args()

    GPURequestHandler.model_id = args.model
    if args.preload:
        get_verifier(args.model)

    server = ThreadingHTTPServer((args.host, args.port), GPURequestHandler)
    print(f"AgentGuard GPU Worker listening on http://{args.host}:{args.port} (model={args.model})")
    server.serve_forever()


if __name__ == "__main__":
    main()
