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

``` text
agent/underwriting.py
→ proxy/interceptor.py
→ verifiers/claim_verifier.py
→ verifiers/evidence.py
→ ALLOW / BLOCK
→ tools/banking.py
```

BM25 is a separately validated retrieval baseline. Dense retrieval is in
progress.

## Repository rules

-   `agent/`: never call banking directly; route through the
    interceptor.
-   `proxy/`: pre-execution trust boundary.
-   `verifiers/evidence.py`: exact lookup baseline.
-   `verifiers/claim_verifier.py`: deterministic per-field comparison.
-   `verifiers/retrieval/bm25.py`: validated lexical retrieval.
-   `verifiers/retrieval/dense.py`: in progress until independently
    evaluated.
-   `tools/`: mocked downstream actions only.
-   `data/raw/`: source data; keep out of Git.
-   `data/evidence/`: clean generated evidence; never inject
    experimental errors here.
-   `eval/`: reproducible benchmarks.
-   `scripts/`: generation and regression/component tests.
-   `audit/`, `api/`, `config/`, `ui/`: future phases; folder existence
    does not imply implementation.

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

Current gate:

``` text
all_verified True  → ALLOW
all_verified False → BLOCK
```

ESCALATE is not implemented.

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
Hybrid       IN PROGRESS
```

Preserve each baseline and evaluate retrieval separately from
verification.

## Immediate task

Implement BM25 + Dense Hybrid Fusion (Reciprocal Rank Fusion / RRF)
and benchmark it on the same 1,200 queries to demonstrate combined
lexical-semantic superiority.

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
