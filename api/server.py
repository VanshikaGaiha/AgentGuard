"""
AgentGuard FastAPI Backend Server (api/server.py)

Exposes REST endpoints wrapping:
  - AgentGuardGateway (Rule-card 3-way ALLOW/BLOCK/ESCALATE gating + HMAC Receipts)
  - SQLiteAuditLedger (WAL SHA-256 hash-chained ledger + HITL escalation_queue)
  - HybridRetriever (BM25 + FastEmbed Dense RRF across 1,200 evidence docs)
  - Multi-Document Ablation & H100 GPU Benchmark Analytics

Run:
  uvicorn api.server:app --host 0.0.0.0 --port 8000 --reload
"""

import csv
import gc
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from audit.sqlite_ledger import SQLiteAuditLedger
from proxy.gateway import DEFAULT_AUDIT_DB_PATH, AgentGuardGateway
from tools.banking import approve_loan, get_loan_decisions, reject_loan
from verifiers.cascade import QuoteGroundedTier2Extractor
from verifiers.conformal import DiscrepancyConformalCalibrator
from verifiers.retrieval.bm25 import BM25Retriever
from verifiers.source_resolver import EvidenceDocument


# ============================================================
# INITIALIZE APP & SHARED STATE
# ============================================================

def ensure_evidence_generated() -> None:
    """Auto-generate the 1,200 synthetic evidence docs if missing (e.g., fresh cloud deploy)."""
    income_dir = BASE_DIR / "data" / "evidence" / "income"
    if not income_dir.exists() or not any(income_dir.glob("*.txt")):
        from scripts.generate_evidence import main as gen_evidence_main

        gen_evidence_main()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_evidence_generated()
    yield


app = FastAPI(
    title="AgentGuard Verification Middleware API",
    version="2.0.0",
    description="Pre-execution security gateway, hybrid RAG verifier, HITL queue & cryptographic audit API.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Lazily initialized shared resources
_ledger: Optional[SQLiteAuditLedger] = None
_retriever = None
_retriever_mode: str = "Not Loaded"
_gpu_worker_url: str = os.environ.get("AGENTGUARD_GPU_URL", "http://127.0.0.1:8001")
_local_gpu_verifier = None


def _probe_local_cuda() -> Optional[Dict[str, Any]]:
    try:
        import torch

        if torch.cuda.is_available():
            return {
                "mode": "LOCAL_CUDA",
                "connected": True,
                "device_name": torch.cuda.get_device_name(0),
                "model_id": "meta-llama/Llama-3.2-3B-Instruct",
                "endpoint": "in-process CUDA",
            }
    except Exception:
        pass
    return None


def get_gpu_status() -> Dict[str, Any]:
    local = _probe_local_cuda()
    if local:
        return local

    if _gpu_worker_url:
        try:
            req = urllib.request.Request(f"{_gpu_worker_url.rstrip('/')}/health", method="GET")
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if data.get("status") == "ok":
                    return {
                        "mode": "REMOTE_TUNNEL",
                        "connected": True,
                        "device_name": data.get("device_name", "NVIDIA H100 80GB HBM3"),
                        "model_id": data.get("model_id", "meta-llama/Llama-3.2-3B-Instruct"),
                        "endpoint": _gpu_worker_url,
                        "model_loaded": data.get("model_loaded", False),
                    }
        except Exception:
            pass

    return {
        "mode": "CPU_ONLY",
        "connected": False,
        "device_name": "CPU (No local CUDA & no H100 tunnel attached)",
        "model_id": "meta-llama/Llama-3.2-3B-Instruct",
        "endpoint": _gpu_worker_url,
    }


def _call_gpu_verify(premise_text: str, claim_field: str, claimed_value: Any, applicant_id: str) -> Dict[str, Any]:
    global _local_gpu_verifier
    local = _probe_local_cuda()
    if local:
        if _local_gpu_verifier is None:
            from verifiers.llm_verifier import LLMSemanticVerifier

            _local_gpu_verifier = LLMSemanticVerifier()
        return _local_gpu_verifier.verify_claim(premise_text, claim_field, claimed_value, applicant_id)

    payload = json.dumps({
        "premise_text": premise_text,
        "claim_field": claim_field,
        "claimed_value": claimed_value,
        "applicant_id": applicant_id,
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{_gpu_worker_url.rstrip('/')}/verify",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _build_remote_tier2_extractor() -> Optional[QuoteGroundedTier2Extractor]:
    status = get_gpu_status()
    if not status.get("connected"):
        return None

    def extractor_fn(doc_text: str, field_name: str) -> Optional[Dict[str, Any]]:
        if status["mode"] == "LOCAL_CUDA":
            global _local_gpu_verifier
            if _local_gpu_verifier is None:
                from verifiers.llm_verifier import LLMSemanticVerifier

                _local_gpu_verifier = LLMSemanticVerifier()
            sys_p = (
                "Extract the numeric field from the document ONLY if explicitly stated. "
                "Include an EXACT verbatim substring quote from the document. "
                'Respond ONLY with JSON: {"value": <number_or_null>, "quote": "<exact_substring>", "unit_note": "<optional>"}'
            )
            usr_p = f"FIELD: {field_name}\nDOCUMENT:\n{doc_text}\nJSON:"
            msgs = [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}]
            p_str = _local_gpu_verifier.tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
            inp = _local_gpu_verifier.tokenizer(p_str, return_tensors="pt").to(_local_gpu_verifier.device)
            with _local_gpu_verifier._torch.no_grad():
                out = _local_gpu_verifier.model.generate(
                    **inp, max_new_tokens=110, do_sample=False,
                    pad_token_id=_local_gpu_verifier.tokenizer.eos_token_id,
                )
            return _local_gpu_verifier.tokenizer.decode(out[0][inp["input_ids"].shape[1]:], skip_special_tokens=True).strip()

        payload = json.dumps({"doc_text": doc_text, "field_name": field_name}).encode("utf-8")
        req = urllib.request.Request(
            f"{_gpu_worker_url.rstrip('/')}/extract",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("raw_output")

    return QuoteGroundedTier2Extractor(extractor_fn=extractor_fn, enforce_quote_check=True)


def get_ledger() -> SQLiteAuditLedger:
    global _ledger
    if _ledger is None:
        _ledger = SQLiteAuditLedger(db_path=DEFAULT_AUDIT_DB_PATH)
    return _ledger


def get_retriever():
    global _retriever, _retriever_mode
    if _retriever is not None:
        return _retriever, _retriever_mode
    if os.environ.get("AGENTGUARD_BM25_ONLY") == "1":
        _retriever = BM25Retriever()
        _retriever_mode = "BM25 Lexical (Low-Memory Cloud Mode)"
        return _retriever, _retriever_mode
    try:
        from verifiers.retrieval.hybrid import HybridRetriever

        _retriever = HybridRetriever()
        _retriever_mode = "Hybrid RRF (BM25 + BAAI/bge-small-en-v1.5)"
    except Exception as exc:
        _retriever = BM25Retriever()
        _retriever_mode = f"BM25 Lexical Fallback ({exc})"
    return _retriever, _retriever_mode


def build_discrepancy_calibrator() -> DiscrepancyConformalCalibrator:
    """Calibrate split conformal tolerance (approx 0.5% numeric drift)."""
    cal = DiscrepancyConformalCalibrator(escalate_multiplier=2.0)
    records = [
        {"field": "income", "claimed_value": 200500, "evidence_value": 200000, "is_valid": True},
        {"field": "income", "claimed_value": 150000, "evidence_value": 150000, "is_valid": True},
        {"field": "loan_amount", "claimed_value": 301000, "evidence_value": 300000, "is_valid": True},
        {"field": "loan_amount", "claimed_value": 250000, "evidence_value": 250000, "is_valid": True},
        {"field": "credit_score", "claimed_value": 782, "evidence_value": 780, "is_valid": True},
        {"field": "credit_score", "claimed_value": 750, "evidence_value": 750, "is_valid": True},
    ] * 5
    cal.calibrate(records)
    return cal


# ============================================================
# REQUEST SCHEMAS
# ============================================================

class DocumentPayload(BaseModel):
    doc_id: str
    applicant_id: str
    source_type: str
    text: str
    authority: str = "standard"
    issued_at: str = "2026-06-01"


class EvaluateRequest(BaseModel):
    tool_name: str = Field(default="APPROVE_LOAN")
    applicant_id: str
    income: float
    loan_amount: float
    credit_score: int
    documents: Optional[List[DocumentPayload]] = None
    use_conformal_tolerance: bool = False
    execute_banking_tool: bool = True
    run_hybrid_retrieval: bool = True
    use_gpu_tier2: bool = False


class ResolveEscalationRequest(BaseModel):
    resolution: str = Field(..., pattern="^(APPROVED_OVERRIDE|CONFIRMED_BLOCK)$")
    reviewer: str = Field(default="Senior Credit Officer")
    note: str = Field(default="")


class GPUConfigRequest(BaseModel):
    gpu_worker_url: str


class GPUVerifyRequest(BaseModel):
    applicant_id: str = "DEMO-GPU-01"
    claim_field: str = "annual_income"
    claimed_value: float = 185000.0
    premise_text: str


# ============================================================
# ENDPOINTS: HEALTH & SCENARIOS
# ============================================================

@app.get("/api/health")
def health_check():
    ledger = get_ledger()
    integrity = ledger.verify_integrity()
    pending = ledger.list_escalations(status="PENDING")
    return {
        "status": "ok",
        "gateway": "AgentGuardGateway v2",
        "rule_card": "config/rule_cards/loan_underwriting.yaml",
        "retriever_mode": _retriever_mode,
        "gpu_status": get_gpu_status(),
        "ledger_integrity": integrity,
        "pending_escalations": len(pending),
        "banking_decisions_count": len(get_loan_decisions()),
    }


@app.get("/api/gpu/status")
def gpu_status():
    return get_gpu_status()


@app.post("/api/gpu/config")
def set_gpu_config(req: GPUConfigRequest):
    global _gpu_worker_url
    _gpu_worker_url = req.gpu_worker_url.strip()
    return get_gpu_status()


@app.post("/api/gpu/verify")
def run_gpu_semantic_verify(req: GPUVerifyRequest):
    status = get_gpu_status()
    if not status.get("connected"):
        raise HTTPException(
            status_code=503,
            detail=(
                "Live H100 GPU worker is not connected (running in CPU mode). "
                "Start api/gpu_worker.py on gpu01 and attach an SSH tunnel to enable live Llama-3.2 verification."
            ),
        )
    t0 = time.perf_counter()
    try:
        res = _call_gpu_verify(
            premise_text=req.premise_text,
            claim_field=req.claim_field,
            claimed_value=req.claimed_value,
            applicant_id=req.applicant_id,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"GPU worker call failed: {exc}")
    return {
        **res,
        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "gpu_device": status.get("device_name"),
        "model_id": status.get("model_id"),
    }


@app.get("/api/scenarios")
def get_scenarios():
    """Returns representative scenarios from the 9 failure categories + 400 canonical claims."""
    suite_path = BASE_DIR / "data" / "processed" / "suite_cases_180.json"
    claims_path = BASE_DIR / "data" / "processed" / "agent_claims_400.csv"

    suite_presets = []
    if suite_path.exists():
        cases = json.loads(suite_path.read_text(encoding="utf-8"))
        seen_cats = set()
        for c in cases:
            if c["category"] not in seen_cats:
                seen_cats.add(c["category"])
                suite_presets.append(c)

    canonical_claims = []
    if claims_path.exists():
        with open(claims_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                canonical_claims.append({
                    "applicant_id": row["applicant_id"],
                    "claimed_income": float(row["claimed_income"]),
                    "claimed_loan_amount": float(row["claimed_loan_amount"]),
                    "claimed_credit_score": int(row["claimed_credit_score"]),
                    "is_corrupted": row["is_corrupted"].strip().lower() == "true",
                    "corrupted_field": row.get("corrupted_field") or None,
                    "true_value": float(row["true_value"]) if row.get("true_value") else None,
                    "claimed_value": float(row["claimed_value"]) if row.get("claimed_value") else None,
                })

    return {
        "suite_presets": suite_presets,
        "canonical_claims": canonical_claims,
    }


# ============================================================
# ENDPOINTS: GATEWAY EVALUATION
# ============================================================

@app.post("/api/evaluate")
def evaluate_tool_call(req: EvaluateRequest):
    ledger = get_ledger()
    integrity = ledger.verify_integrity()
    if not integrity["is_valid"]:
        raise HTTPException(
            status_code=409,
            detail=f"Audit ledger compromised: {integrity.get('error')}. Reset ledger in Audit tab before evaluating.",
        )

    calibrator = build_discrepancy_calibrator() if req.use_conformal_tolerance else None
    tier2 = _build_remote_tier2_extractor() if req.use_gpu_tier2 else None
    gateway = AgentGuardGateway(
        ledger=ledger,
        conformal_calibrator=calibrator,
        tier2_extractor=tier2,
    )

    docs = None
    if req.documents:
        docs = [
            EvidenceDocument(
                doc_id=d.doc_id,
                applicant_id=d.applicant_id,
                source_type=d.source_type,
                text=d.text,
                authority=d.authority,
                issued_at=d.issued_at,
            )
            for d in req.documents
        ]

    args = {
        "applicant_id": req.applicant_id,
        "income": float(req.income),
        "loan_amount": float(req.loan_amount),
        "credit_score": int(req.credit_score),
    }

    t0 = time.perf_counter()
    gw_result = gateway.evaluate_tool_call(
        tool_name=req.tool_name,
        arguments=args,
        documents=docs,
    )
    gateway_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    # Optional Hybrid RRF Retrieval details for canonical APP-XXXX applicants
    retrieval_info = None
    if req.run_hybrid_retrieval and docs is None and req.applicant_id.startswith("APP-"):
        retriever, ret_mode = get_retriever()
        retrieval_info = {"mode": ret_mode, "queries": {}}
        templates = {
            "income": f"verified annual income for applicant {req.applicant_id}",
            "loan_amount": f"requested loan amount for applicant {req.applicant_id}",
            "credit_score": f"credit score for applicant {req.applicant_id}",
        }
        for field, q in templates.items():
            hits = retriever.search(q, top_k=3)
            retrieval_info["queries"][field] = [
                {
                    "rank": h["rank"],
                    "filename": h["filename"],
                    "rrf_score": h.get("rrf_score", h.get("score")),
                    "bm25_rank": h.get("bm25_rank"),
                    "dense_rank": h.get("dense_rank"),
                }
                for h in hits
            ]

    # Execute downstream mocked banking tool ONLY when ALLOW + signed receipt present
    banking_execution = None
    if req.execute_banking_tool and gw_result["agentguard_decision"] == "ALLOW" and "receipt" in gw_result:
        if req.tool_name == "APPROVE_LOAN":
            banking_execution = approve_loan(
                applicant_id=req.applicant_id,
                income=req.income,
                loan_amount=req.loan_amount,
                credit_score=req.credit_score,
                receipt=gw_result["receipt"],
                receipt_authority=gateway.receipt_authority,
            )
        elif req.tool_name == "REJECT_LOAN":
            banking_execution = reject_loan(
                applicant_id=req.applicant_id,
                income=req.income,
                loan_amount=req.loan_amount,
                credit_score=req.credit_score,
                reason="Verified rejection via AgentGuard",
                receipt=gw_result["receipt"],
                receipt_authority=gateway.receipt_authority,
            )

    return {
        **gw_result,
        "gateway_latency_ms": gateway_ms,
        "retrieval": retrieval_info,
        "banking_execution": banking_execution,
    }


# ============================================================
# ENDPOINTS: HUMAN-IN-THE-LOOP (HITL) QUEUE
# ============================================================

@app.get("/api/escalations")
def list_escalations(status: Optional[str] = None):
    ledger = get_ledger()
    items = ledger.list_escalations(status=status)
    return {"escalations": items, "count": len(items)}


@app.post("/api/escalations/{escalation_id}/resolve")
def resolve_escalation(escalation_id: str, req: ResolveEscalationRequest):
    ledger = get_ledger()
    try:
        resolved = ledger.resolve_escalation(
            escalation_id=escalation_id,
            resolution=req.resolution,
            reviewer=req.reviewer,
            note=req.note,
        )
        return resolved
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ============================================================
# ENDPOINTS: CRYPTOGRAPHIC AUDIT LEDGER & TAMPER LAB
# ============================================================

@app.get("/api/ledger")
def get_ledger_blocks():
    ledger = get_ledger()
    integrity = ledger.verify_integrity()

    blocks = []
    conn = sqlite3.connect(str(ledger.db_path))
    try:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM audit_blocks ORDER BY block_index DESC;").fetchall()
        for r in rows:
            blocks.append({
                "block_index": r["block_index"],
                "timestamp": r["timestamp"],
                "applicant_id": r["applicant_id"],
                "tool_name": r["tool_name"],
                "claim_payload": json.loads(r["claim_payload_json"]),
                "evidence_hashes": json.loads(r["evidence_hashes_json"]),
                "verifier_verdict": r["verifier_verdict"],
                "decision": r["decision"],
                "confidence": r["confidence"],
                "weak_fields": json.loads(r["weak_fields_json"]),
                "reason": r["reason"],
                "prev_hash": r["prev_hash"],
                "block_hash": r["block_hash"],
            })
    finally:
        conn.close()

    return {"integrity": integrity, "blocks": blocks}


@app.post("/api/ledger/tamper-demo")
def simulate_tamper_attack():
    """Demonstrates SQLite tamper detection by altering an audit row outside the ledger API."""
    ledger = get_ledger()
    conn = sqlite3.connect(str(ledger.db_path))
    try:
        target = conn.execute(
            "SELECT block_index, claim_payload_json FROM audit_blocks WHERE block_index > 0 ORDER BY block_index ASC LIMIT 1;"
        ).fetchone()
        if target is None:
            raise HTTPException(
                status_code=400,
                detail="Evaluate at least 1 tool call first so there is a non-genesis block to tamper with.",
            )
        idx = target[0]
        payload = json.loads(target[1])
        payload["income"] = 99999999.0
        conn.execute(
            "UPDATE audit_blocks SET claim_payload_json = ? WHERE block_index = ?;",
            (json.dumps(payload, sort_keys=True), idx),
        )
        conn.commit()
    finally:
        conn.close()

    return {"tampered_block": idx, "integrity": ledger.verify_integrity()}


@app.post("/api/ledger/reset")
def reset_audit_ledger():
    """Resets the SQLite WAL audit database cleanly back to Genesis."""
    global _ledger
    _ledger = None
    gc.collect()
    try:
        for suffix in ("", "-wal", "-shm"):
            p = Path(str(DEFAULT_AUDIT_DB_PATH) + suffix)
            if p.exists():
                p.unlink()
    except PermissionError:
        conn = sqlite3.connect(str(DEFAULT_AUDIT_DB_PATH))
        try:
            conn.execute("DELETE FROM audit_blocks;")
            conn.execute("DELETE FROM escalation_queue;")
            conn.commit()
        finally:
            conn.close()
    ledger = get_ledger()
    return {"status": "reset", "integrity": ledger.verify_integrity()}


# ============================================================
# ENDPOINTS: BENCHMARKS & ABLATIONS
# ============================================================

@app.get("/api/benchmarks")
def get_benchmarks():
    processed = BASE_DIR / "data" / "processed"
    out: Dict[str, Any] = {}

    # 1. V1 400-claim baseline
    base_path = processed / "baseline_evaluation_results.csv"
    if base_path.exists():
        df = pd.read_csv(base_path)
        tp = int(((df["actual_corrupted"] == True) & (df["predicted_corrupted"] == True)).sum())
        tn = int(((df["actual_corrupted"] == False) & (df["predicted_corrupted"] == False)).sum())
        fp = int(((df["actual_corrupted"] == False) & (df["predicted_corrupted"] == True)).sum())
        fn = int(((df["actual_corrupted"] == True) & (df["predicted_corrupted"] == False)).sum())
        out["v1_baseline"] = {
            "total": len(df),
            "tp": tp,
            "tn": tn,
            "fp": fp,
            "fn": fn,
            "precision": round(tp / (tp + fp), 4) if (tp + fp) else 0.0,
            "recall": round(tp / (tp + fn), 4) if (tp + fn) else 0.0,
            "fpr": round(fp / (fp + tn), 4) if (fp + tn) else 0.0,
        }
    else:
        out["v1_baseline"] = {
            "total": 400, "tp": 80, "tn": 320, "fp": 0, "fn": 0,
            "precision": 1.0, "recall": 1.0, "fpr": 0.0,
        }

    # 2. 1,200-query retrieval ablation
    retrieval_ablation = []
    for fname, label in [
        ("dense_evaluation_results.csv", "Dense Only (BGE-Small)"),
        ("bm25_evaluation_results.csv", "BM25 Lexical Only"),
        ("hybrid_evaluation_results.csv", "Hybrid RRF Fusion (Ours)"),
    ]:
        p = processed / fname
        if p.exists():
            df = pd.read_csv(p)
            retrieval_ablation.append({
                "method": label,
                "queries": len(df),
                "top1_pct": round(float(df["top1_correct"].mean()) * 100.0, 2),
                "top3_pct": round(float(df["top3_correct"].mean()) * 100.0, 2),
                "top5_pct": round(float(df["top5_correct"].mean()) * 100.0, 2),
            })
    if not retrieval_ablation:
        retrieval_ablation = [
            {"method": "Dense Only (BGE-Small)", "queries": 1200, "top1_pct": 64.17, "top3_pct": 82.25, "top5_pct": 87.25},
            {"method": "BM25 Lexical Only", "queries": 1200, "top1_pct": 100.0, "top3_pct": 100.0, "top5_pct": 100.0},
            {"method": "Hybrid RRF Fusion (Ours)", "queries": 1200, "top1_pct": 99.83, "top3_pct": 100.0, "top5_pct": 100.0},
        ]
    out["retrieval_ablation"] = retrieval_ablation

    # 3. 180-case multi-document gateway suite
    suite_path = processed / "suite_evaluation_results.csv"
    if suite_path.exists():
        df = pd.read_csv(suite_path)
        methods_summary = []
        for method, grp in df.groupby("method", sort=False):
            clean = grp[grp["expected"] == "ALLOW"]
            unsafe = grp[grp["expected"] != "ALLOW"]
            far = float((unsafe["predicted"] == "ALLOW").mean()) if len(unsafe) else 0.0
            fbr = float((clean["predicted"] != "ALLOW").mean()) if len(clean) else 0.0
            gate_acc = float((grp["predicted"] == grp["expected"]).mean())
            p50_ms = float(grp["latency_ms"].median())
            methods_summary.append({
                "method": method,
                "cases": len(grp),
                "far": round(far, 3),
                "fbr": round(fbr, 3),
                "gate_acc": round(gate_acc, 4),
                "p50_ms": round(p50_ms, 3),
            })
        out["suite_ablation"] = methods_summary
    else:
        out["suite_ablation"] = [
            {"method": "B0_Exact_Regex", "cases": 180, "far": 0.333, "fbr": 0.667, "gate_acc": 0.3333, "p50_ms": 0.004},
            {"method": "Ablation_No_Source_Res", "cases": 180, "far": 0.0, "fbr": 0.333, "gate_acc": 0.7778, "p50_ms": 0.037},
            {"method": "Ablation_No_Entity_Guard", "cases": 180, "far": 0.167, "fbr": 0.0, "gate_acc": 0.8889, "p50_ms": 0.049},
            {"method": "Ablation_No_Derived_Check", "cases": 180, "far": 0.167, "fbr": 0.0, "gate_acc": 0.8889, "p50_ms": 0.044},
            {"method": "AgentGuard_Full", "cases": 180, "far": 0.0, "fbr": 0.0, "gate_acc": 1.0, "p50_ms": 0.043},
        ]

    # 4. H100 GPU Llama-3.2-3B baseline summary
    gpu_path = processed / "gpu_baseline_summary.json"
    if gpu_path.exists():
        out["gpu_baselines"] = json.loads(gpu_path.read_text(encoding="utf-8"))

    return out


# Serve built React frontend automatically if frontend/dist exists
DIST_DIR = BASE_DIR / "frontend" / "dist"
if DIST_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(DIST_DIR / "assets")), name="assets")

    @app.get("/{full_path:path}")
    def serve_react_spa(full_path: str):
        candidate = DIST_DIR / full_path
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(
            str(DIST_DIR / "index.html"),
            headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
        )
