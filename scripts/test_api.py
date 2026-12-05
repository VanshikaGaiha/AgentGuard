"""
FastAPI Backend Integration & Endpoint Verification Test (scripts/test_api.py).
Exercises all API handlers end-to-end against AgentGuardGateway and SQLiteAuditLedger.
"""

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from api.server import (
    EvaluateRequest,
    ResolveEscalationRequest,
    evaluate_tool_call,
    get_benchmarks,
    get_ledger_blocks,
    get_scenarios,
    gpu_status,
    health_check,
    list_escalations,
    reset_audit_ledger,
    resolve_escalation,
    simulate_tamper_attack,
)


def main():
    reset = reset_audit_ledger()
    assert reset["status"] == "reset"

    health = health_check()
    print("Health OK:", health["gateway"], "| GPU:", health["gpu_status"]["mode"])
    gstat = gpu_status()
    assert "connected" in gstat and "mode" in gstat

    scenarios = get_scenarios()
    print(
        f"Scenarios OK: {len(scenarios['suite_presets'])} category presets, "
        f"{len(scenarios['canonical_claims'])} canonical claims"
    )
    assert len(scenarios["suite_presets"]) == 9
    assert len(scenarios["canonical_claims"]) == 400

    benchmarks = get_benchmarks()
    print("Benchmarks keys:", list(benchmarks.keys()))
    assert "v1_baseline" in benchmarks
    assert "suite_ablation" in benchmarks
    assert "gpu_baselines" in benchmarks

    # Test 1: ALLOW + receipt-gated execution
    res_allow = evaluate_tool_call(
        EvaluateRequest(
            tool_name="APPROVE_LOAN",
            applicant_id="APP-0001",
            income=135000.0,
            loan_amount=450000.0,
            credit_score=822,
            run_hybrid_retrieval=False,
        )
    )
    assert res_allow["agentguard_decision"] == "ALLOW"
    assert "receipt" in res_allow
    assert res_allow["banking_execution"]["success"] is True
    print("Evaluate ALLOW + Receipt OK:", res_allow["banking_execution"]["decision"]["receipt_id"])

    # Test 2: BLOCK on wrong value
    res_block = evaluate_tool_call(
        EvaluateRequest(
            tool_name="APPROVE_LOAN",
            applicant_id="APP-0017",
            income=180000.0,
            loan_amount=450000.0,
            credit_score=804,
            run_hybrid_retrieval=False,
        )
    )
    assert res_block["agentguard_decision"] == "BLOCK"
    assert res_block["banking_execution"] is None
    print("Evaluate BLOCK OK | weak_fields:", res_block["weak_fields"])

    # Test 3: ESCALATE + HITL Queue Resolution
    conflict = next(p for p in scenarios["suite_presets"] if p["category"] == "conflicting_sources")
    res_esc = evaluate_tool_call(
        EvaluateRequest(
            tool_name="APPROVE_LOAN",
            applicant_id=conflict["arguments"]["applicant_id"],
            income=conflict["arguments"]["income"],
            loan_amount=conflict["arguments"]["loan_amount"],
            credit_score=conflict["arguments"]["credit_score"],
            documents=conflict["documents"],
            run_hybrid_retrieval=False,
        )
    )
    assert res_esc["agentguard_decision"] == "ESCALATE"
    esc_id = res_esc["escalation_id"]
    print("Evaluate ESCALATE OK | escalation_id:", esc_id)

    esc_list = list_escalations(status="PENDING")
    assert esc_list["count"] >= 1

    res_resolve = resolve_escalation(
        esc_id,
        ResolveEscalationRequest(
            resolution="CONFIRMED_BLOCK",
            reviewer="Anoushka Pandey",
            note="Conflicting payroll certificates rejected.",
        ),
    )
    assert res_resolve["status"] == "CONFIRMED_BLOCK"
    print("HITL Escalation Resolution OK:", res_resolve["status"])

    # Test 4: Ledger read, Tamper Demo & Reset
    ledger_state = get_ledger_blocks()
    assert ledger_state["integrity"]["is_valid"] is True
    assert len(ledger_state["blocks"]) >= 4

    tamper = simulate_tamper_attack()
    assert tamper["integrity"]["is_valid"] is False
    print("Tamper Detection OK:", tamper["integrity"]["error"])

    reset2 = reset_audit_ledger()
    assert reset2["integrity"]["is_valid"] is True
    print("Ledger Reset OK")


if __name__ == "__main__":
    main()
