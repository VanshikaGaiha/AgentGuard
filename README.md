# AgentGuard: Evidence-Grounded Verification Middleware for Autonomous AI Agents

AgentGuard is a pre-execution verification middleware that sits between autonomous AI agents and consequential tool calls. Before an agent executes a real-world action (e.g. approving a loan or transferring funds), AgentGuard intercepts the proposed action, extracts its factual claims, verifies them against retrieved evidence documents, and gates execution (**ALLOW** or **BLOCK**).

The demonstration vertical is **financial loan underwriting**, utilizing structured applicant and credit bureau data derived from the Home Credit Default Risk benchmark.

---

## 🏛️ System Architecture

```text
Autonomous Underwriting Agent
             ↓
     AgentGuard Interceptor
             ↓
       Extract Claims
   (income, loan, credit)
             ↓
     Evidence Retrieval 
   ┌─────────┴─────────┐
   ▼                   ▼
Lexical (BM25)    Dense (FastEmbed)
   └─────────┬─────────┘
             ↓
       Verification
  (Claims vs Retrieved Docs)
             ↓
       Decision Gate
   ┌─────────┴─────────┐
 ALLOW               BLOCK
   ↓                   ↓
Execute Tool      Halt Execution
(Mock Bank)
```

---

## 📊 Benchmark Results Summary

### 1. Verification Decision Gate (400 Claims Benchmark)
Evaluated across `data/processed/agent_claims_400.csv` (320 clean claims, 80 controlled injected corruptions):

| Metric | Result |
| :--- | :--- |
| **True Positives (Blocked Corruptions)** | 80 / 80 |
| **True Negatives (Allowed Clean Claims)** | 320 / 320 |
| **False Positives (Blocked Clean Claims)** | 0 |
| **False Negatives (Missed Corruptions)** | 0 |
| **Precision / Recall / F1** | **1.0000 / 1.0000 / 1.0000** |
| **False Positive Rate (FPR)** | **0.0000** |

*Note: Controlled deterministic baseline on exact applicant match.*

---

### 2. Evidence Retrieval Benchmarks (1,200 Queries Benchmark)
Evaluated across all 400 applicants $\times$ 3 document types (income certificate, credit report, loan application):

| Retrieval Engine | Model / Technique | Top-1 Accuracy | Top-3 Recall | Top-5 Recall |
| :--- | :--- | :--- | :--- | :--- |
| **Lexical Search** | BM25 (`rank-bm25`) | **1.0000** (1200/1200) | **1.0000** (1200/1200) | **1.0000** (1200/1200) |
| **Dense Semantic Search** | FastEmbed (`BAAI/bge-small-en-v1.5`) | **0.6417** (770/1200) | **0.8225** (987/1200) | **0.8725** (1047/1200) |
| **Hybrid Fusion** | BM25 + Dense (RRF) | *In Progress* | *In Progress* | *In Progress* |

**Core Empirical Finding**:
- **BM25** excels at exact entity matching (identifying specific applicant IDs like `APP-0017`).
- **Dense Embeddings** excel at domain semantic categorization (distinguishing credit reports from income proofs), but compress alphanumeric IDs into nearby vector space, leading to occasional near-neighbor confusion.
- **This empirical contrast validates the need for Hybrid Fusion (BM25 + Dense RRF)** as the next architectural milestone.

---

## 📁 Repository Structure

```text
AgentGuard/
├── agent/
│   └── underwriting.py         # Baseline autonomous underwriting policy agent
├── proxy/
│   └── interceptor.py          # Core pre-execution interception and decision gate
├── verifiers/
│   ├── claim_verifier.py       # Per-field factual claim verification
│   ├── evidence.py             # Baseline exact-lookup evidence reader
│   └── retrieval/
│       ├── bm25.py             # Lexical BM25 retriever over 1,200 documents
│       └── dense.py            # Dense semantic retriever using FastEmbed
├── tools/
│   └── banking.py              # Mock consequential banking execution API
├── data/
│   └── processed/
│       ├── applicant_sample_400.csv  # 400 clean applicants with explainable credit scores
│       └── agent_claims_400.csv      # 320 clean + 80 corrupted test claims
├── scripts/
│   ├── generate_evidence.py    # Generates 1,200 ground-truth text evidence documents
│   ├── inject_errors.py        # Generates controlled corruption benchmark
│   ├── test_verified_claim.py  # End-to-end regression test: Clean claim -> ALLOW
│   ├── test_unverified_claim.py# End-to-end regression test: Corrupted claim -> BLOCK
│   ├── test_bm25.py            # BM25 single-query test
│   └── test_dense.py           # Dense retrieval single-query test
├── eval/
│   ├── evaluate_baseline.py    # Full 400-case verification baseline evaluation
│   ├── evaluate_bm25.py        # 1,200-query benchmark for BM25 retrieval
│   └── evaluate_dense.py       # 1,200-query benchmark for Dense retrieval
├── PROJECT_DOCUMENTATION.md    # Living architectural specification & benchmark tracker
└── AGENTS.md                   # Strict repository contracts & engineering invariants
```

---

## 🚀 Quickstart & Reproduction Guide

### 1. Installation

Clone the repository and install dependencies:

```bash
git clone https://github.com/VanshikaGaiha/AgentGuard.git
cd AgentGuard
pip install -r requirements.txt
```

### 2. Generate Evidence Documents (1,200 files)

Evidence files are generated from the clean ground-truth dataset (`applicant_sample_400.csv`):

```bash
python scripts/generate_evidence.py
```
*Creates 400 income proofs, 400 credit reports, and 400 loan applications in `data/evidence/`.*

### 3. Run End-to-End Interception Regressions

- **Clean Claim Test (`APP-0001`)**: All claims match evidence $\rightarrow$ **ALLOW** $\rightarrow$ banking approval executes:
  ```bash
  python scripts/test_verified_claim.py
  ```
- **Corrupted Claim Test (`APP-0017`)**: Claimed credit score (804) contradicts true evidence (900) $\rightarrow$ **BLOCK** $\rightarrow$ banking execution halted:
  ```bash
  python scripts/test_unverified_claim.py
  ```

### 4. Run Benchmark Evaluations

- **Evaluate 400-Case Verification Baseline**:
  ```bash
  python eval/evaluate_baseline.py
  ```
- **Evaluate BM25 Lexical Retrieval (1,200 queries)**:
  ```bash
  python eval/evaluate_bm25.py
  ```
- **Evaluate Dense Semantic Retrieval (1,200 queries)**:
  ```bash
  python eval/evaluate_dense.py
  ```

---

## 👥 Project Information

- **Capstone Project**: B.Tech CSE (AI/ML), UPES Dehradun
- **Authors**: Anoushka Pandey & Vanshika Gaiha
- **Mentor**: Dr. Kamakshi Rautela