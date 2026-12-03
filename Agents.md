# AGENTS.md --- AgentGuard Repository Instructions

## Mission

AgentGuard is evidence-grounded pre-execution verification middleware.
Loan underwriting is a controlled demonstration domain.

**Core invariant:** consequential tool calls must pass through
AgentGuard and have factual claims checked against evidence before
downstream execution.

## Location

Keep this file at the repository root beside `PROJECT_DOCUMENTATION.md`,
`README.md`, `requirements.txt`, and `.gitignore`.

## Validated runtime

V1 baseline runtime (preserved):

``` text
agent/underwriting.py
→ proxy/interceptor.py
→ verifiers/claim_verifier.py
→ verifiers/evidence.py
→ ALLOW / BLOCK
→ tools/banking.py
```

V2 Gateway & MCP runtime (implemented & tested):

``` text
MCP JSON-RPC 2.0 client
→ proxy/mcp_server.py
→ proxy/gateway.py (config/rule_cards/loan_underwriting.yaml)
→ verifiers/source_resolver.py (+ optional verifiers/cascade.py & DiscrepancyConformalCalibrator)
→ ALLOW (signed receipt) / BLOCK / ESCALATE (HITL queue)
→ audit/sqlite_ledger.py (SQLite WAL hash-chained ledger)
→ tools/banking.py (receipt-enforced when enabled)
```

BM25, Dense, and Hybrid RRF retrieval are implemented in
`verifiers/retrieval/`.

## Repository rules

-   `agent/`: never call banking directly; route through the
    interceptor or MCP gateway.
-   `proxy/`: pre-execution trust boundary (`interceptor.py` V1,
    `gateway.py`, `rule_cards.py`, `receipts.py`, `mcp_server.py`).
-   `verifiers/evidence.py`: exact lookup baseline.
-   `verifiers/claim_verifier.py`: deterministic per-field comparison.
-   `verifiers/source_resolver.py`: metadata precedence, wrong-entity
    guard, quote grounding, and indirect injection detection.
-   `verifiers/cascade.py`: Tier-2 quote-verified semantic fallback.
-   `verifiers/conformal.py`: `RoleStratifiedConformalCalibrator` and
    `DiscrepancyConformalCalibrator`.
-   `verifiers/retrieval/`: `bm25.py`, `dense.py`, and `hybrid.py`.
-   `audit/`: `ledger.py` (JSON) and `sqlite_ledger.py` (SQLite WAL +
    HITL escalation queue).
-   `config/rule_cards/`: declarative YAML tool verification contracts.
-   `tools/`: mocked downstream actions only (supports HMAC receipt
    enforcement).
-   `data/raw/`: source data; keep out of Git.
-   `data/evidence/`: clean generated evidence; never inject
    experimental errors here.
-   `eval/`: reproducible benchmarks (`evaluate_baseline.py`,
    `evaluate_bm25.py`, `evaluate_dense.py`, `evaluate_hybrid.py`,
    `evaluate_suite.py`).
-   `scripts/`: generation and regression/component tests.
-   `api/`, `ui/`: future phases; folder existence does not imply
    implementation.

## Contracts

Core claims:

``` text
applicant_id
income
loan_amount
credit_score
```

Evidence mapping:

``` text
income        → income proof
loan_amount   → loan application
credit_score  → credit report
```

Preserve per-field verification output containing claimed value,
evidence value, and verified status.

Current gates:

- V1 (`proxy/interceptor.py`): `all_verified True → ALLOW`, `False → BLOCK` (fail-closed on errors/invalid inputs).
- V2 (`proxy/gateway.py` & `proxy/mcp_server.py`): `ALLOW` (with single-use HMAC receipt), `BLOCK` (contradiction / schema / derived-check failure), or `ESCALATE` (missing, ambiguous, or conflicting authoritative evidence → SQLite HITL queue).

## Regression cases

``` text
APP-0001 clean → ALLOW → bank executes
APP-0017 claimed credit 804 vs evidence 900 → BLOCK → no bank execution
```

Rerun these after changes to interception, verification, evidence
handling, or banking routing.

## Frozen baselines

V1 controlled exact-match verification:

``` text
TP 80, TN 320, FP 0, FN 0
Precision 1.0000
Recall 1.0000
F1 1.0000
Accuracy 1.0000
FPR 0.0000
```

BM25 controlled retrieval:

``` text
1,200 queries
Top-1 1.0000
Top-3 1.0000
Top-5 1.0000
```

Dense semantic retrieval (FastEmbed BAAI/bge-small-en-v1.5):

``` text
1,200 queries
Top-1 0.6417
Top-3 0.8225
Top-5 0.8725
```

Never present either 100% result as general real-world performance.

## Retrieval progression

``` text
Exact lookup COMPLETE
BM25         COMPLETE
Dense        COMPLETE
Hybrid RRF   COMPLETE (verifiers/retrieval/hybrid.py)
```

Preserve each baseline and evaluate retrieval separately from
verification.

## Immediate task

Run live GPU/API baselines (`B1` DeBERTa-v3 NLI, `B2` LLM Judge, `B3`
LLM Judge + Calculator) against `AgentGuardGateway` on a human-authored
held-out multi-document test set with inter-annotator agreement.

## Non-negotiable rules

1.  Keep clean evidence immutable during corruption experiments.
2.  Route consequential banking calls through the interceptor.
3.  Keep retrieval separate from verification.
4.  Keep underwriting policy separate from verification policy.
5.  Preserve per-field verification.
6.  Preserve earlier baselines.
7.  Use reproducible seeds.
8.  Do not call exact lookup hybrid RAG.
9.  Do not call BM25 alone hybrid RAG.
10. Do not call regex equality NLI/semantic verification.
11. Do not call the current Python interceptor an MCP implementation.
12. Do not claim conformal guarantees before calibration/evaluation.
13. Qualify all controlled 100% metrics.
14. Keep banking actions mocked.
15. Evaluate a new retriever independently before integration.
16. Do not describe planned/stub components as implemented.
17. Update both documentation files when implementation status
    materially changes.

## Git hygiene

Ignore `.venv/`, `.env`, caches, `data/raw/`, `data/evidence/`, and
generated evaluation-result CSVs. The small canonical
`applicant_sample_400.csv` and `agent_claims_400.csv` may be committed.

Implementation accuracy is more important than making the project sound
complete.
