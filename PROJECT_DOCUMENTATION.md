# AgentGuard --- Project Documentation

## Current purpose

AgentGuard is an evidence-grounded pre-execution verification middleware
for autonomous AI agents, demonstrated in financial loan underwriting. A
consequential tool call should be intercepted and its factual claims
checked against evidence before downstream execution.

## Current validated status

``` text
Data preparation                    COMPLETE
Evidence corpus (1,200 docs)        COMPLETE
Injected-error benchmark            COMPLETE
Mock banking                        COMPLETE
Baseline underwriting               COMPLETE
Interceptor V1                      COMPLETE
Exact lookup V1                     COMPLETE
Claim verifier V1                   COMPLETE
ALLOW/BLOCK V1                      COMPLETE
Clean/corrupted regressions         PASS
V1 400-case evaluation              COMPLETE
V1 Precision/Recall/F1              1.0000 / 1.0000 / 1.0000
BM25 retrieval                      COMPLETE
BM25 1,200-query evaluation         COMPLETE
BM25 Top-1/Top-3/Top-5              1.0000 / 1.0000 / 1.0000
Dense retrieval                     COMPLETE
Dense 1,200-query evaluation        COMPLETE
Dense Top-1/Top-3/Top-5             0.6417 / 0.8225 / 0.8725
Hybrid retrieval                    IN PROGRESS
Actual MCP integration              NOT STARTED
Semantic/NLI/LLM verification       NOT STARTED
Conformal calibration               NOT STARTED
Human review                        NOT STARTED
Hash-chained audit                  NOT STARTED
```

## Repository placement

This file and `AGENTS.md` belong in the repository root beside
`README.md`, `.gitignore`, and `requirements.txt`.

## Data and evidence

The project uses Home Credit `application_train.csv` and `bureau.csv`.
The clean 400-applicant dataset contains `applicant_id`, `income`,
`loan_amount`, `credit_score`, `num_active_loans`, `avg_utilization`,
`max_days_overdue`, and `total_overdue_amount`.

The project-defined explainable score is:

``` text
900 - (max_days_overdue × 2) - (num_bad_debt × 100)
    - (total_overdue_amount / 1000) - (avg_utilization × 300)
```

It is clipped to 300--900 and is an experimental project score, not a
real FICO formula.

Each of 400 applicants has an income proof, loan application, and credit
report: 1,200 generated evidence documents total. Evidence remains
clean; corruption is injected into simulated claims.

`agent_claims_400.csv` contains 320 clean and 80 deliberately corrupted
cases. Each corrupted case modifies exactly one of income, loan amount,
or credit score.

## Runtime V1

`agent/underwriting.py` uses demonstration rules and routes every
proposed action through `proxy/interceptor.py`. The interceptor calls
`verifiers/claim_verifier.py`, which retrieves evidence through
`verifiers/evidence.py` and performs deterministic per-field comparison.

Current gate:

``` text
all fields verified → ALLOW
any contradiction   → BLOCK
```

The banking tools are mocked and in-memory only.

Regression cases:

``` text
APP-0001 clean → ALLOW → banking action executes
APP-0017 credit score 804 vs evidence 900 → BLOCK → no banking action
```

## V1 evaluation

All 400 controlled claims were evaluated:

  Metric        Result
  ----------- --------
  TP                80
  TN               320
  FP                 0
  FN                 0
  Precision     1.0000
  Recall        1.0000
  F1            1.0000
  Accuracy      1.0000
  FPR           0.0000

This is a controlled deterministic exact-match baseline, not general
real-world AgentGuard performance.

## BM25 V2

`verifiers/retrieval/bm25.py` searches the full 1,200-document corpus
using lexical BM25 retrieval.

Evaluation:

``` text
1,200 queries
Top-1 accuracy 1.0000
Top-3 recall   1.0000
Top-5 recall   1.0000
```

Each of income, loan amount, and credit score achieved 400/400 Top-1
retrieval. This is a controlled templated benchmark with explicit
applicant IDs and evidence-type terms, not general real-world retrieval
performance.

## Dense retrieval V3

`verifiers/retrieval/dense.py` embeds the full 1,200-document evidence corpus
using FastEmbed and the local `BAAI/bge-small-en-v1.5` model, ranking
documents by cosine similarity.

Evaluation on the 1,200-query benchmark (`eval/evaluate_dense.py`):

``` text
1,200 queries
Top-1 accuracy 0.6417 (770/1200)
Top-3 recall   0.8225 (987/1200)
Top-5 recall   0.8725 (1047/1200)
```

Per-type breakdown:
- Credit score: Top-1 0.6925, Top-3 0.8350, Top-5 0.8800
- Income:       Top-1 0.6375, Top-3 0.8650, Top-5 0.9125
- Loan amount:  Top-1 0.5950, Top-3 0.7675, Top-5 0.8250

**Analysis**: Dense embeddings successfully map semantic domain categories
(e.g., distinguishing loan vs income vs credit documents), but continuous vector
space compresses alphanumeric applicant identifiers (`APP-0017` vs `APP-0018`),
causing occasional near-neighbor confusion. This empirical finding provides
direct justification for **Hybrid Fusion (BM25 lexical + Dense semantic)**
as the optimal architecture.

## Retrieval roadmap

``` text
Exact lookup  COMPLETE
BM25          COMPLETE
Dense         COMPLETE
Hybrid        IN PROGRESS
```

Do not replace earlier baselines; preserve them for comparison.

## Git hygiene

Ignore `.venv/`, `.env`, caches, `data/raw/`, `data/evidence/`, and
generated evaluation outputs. The small canonical
`applicant_sample_400.csv` and `agent_claims_400.csv` may be committed.

## Immediate next milestone

1.  Ensure `verifiers/retrieval/dense.py` exists and imports.
2.  Confirm FastEmbed is installed.
3.  Load `BAAI/bge-small-en-v1.5`.
4.  Embed all 1,200 evidence documents.
5.  Test representative queries.
6.  Add `eval/evaluate_dense.py`.
7.  Measure Top-1/Top-3/Top-5 on 1,200 queries.
8.  Analyze failures.
9.  Freeze the dense baseline.
10. Only then implement BM25 + dense hybrid fusion.

## Engineering principles

Keep evidence clean; route consequential calls through the interceptor;
separate retrieval from verification; separate underwriting policy from
verification policy; preserve per-field outputs and earlier baselines;
use reproducible seeds; never call exact lookup or BM25 alone hybrid
RAG; never call regex equality NLI; never call the current Python
interceptor actual MCP integration; qualify controlled 100% metrics;
keep banking mocked; and distinguish COMPLETE, IN PROGRESS, and NOT
STARTED components.

Update this document whenever architecture, schemas, metrics, or
implementation status materially changes.
