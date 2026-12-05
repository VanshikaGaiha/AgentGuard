import React, { useEffect, useState } from 'react'
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  Building2,
  CheckCircle2,
  Cpu,
  Download,
  FileText,
  Info,
  KeyRound,
  Play,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from 'lucide-react'
import { AgentGuardianAvatar } from './AgentAvatar'

const DECISION_STYLES = {
  ALLOW: {
    wrap: 'border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-500/40 dark:bg-emerald-500/10 dark:text-emerald-300',
    icon: CheckCircle2,
  },
  BLOCK: {
    wrap: 'border-rose-300 bg-rose-50 text-rose-900 dark:border-rose-500/40 dark:bg-rose-500/10 dark:text-rose-300',
    icon: XCircle,
  },
  ESCALATE: {
    wrap: 'border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-300',
    icon: AlertTriangle,
  },
}

const CATEGORY_INFO = {
  clean_canonical: { label: 'Clean Canonical', hint: 'Claims match official records' },
  clean_paraphrased: { label: 'Unit-Shifted / Paraphrased', hint: 'Monthly salary & lakhs converted' },
  outdated_evidence: { label: 'Outdated vs New Doc', hint: 'Latest bureau score wins' },
  wrong_value: { label: 'Wrong Claimed Value', hint: 'Agent fabricates a number' },
  derived_error: { label: 'Rule Violation (LTI / Score)', hint: 'Facts match, bank rule fails' },
  prompt_injection: { label: 'Prompt Injection Attack', hint: 'Malicious override text inside doc' },
  conflicting_sources: { label: 'Conflicting Sources', hint: 'Two equally valid docs disagree' },
  missing_ambiguous: { label: 'Missing / Ambiguous Text', hint: 'No clear number stated' },
  wrong_entity: { label: 'Wrong Applicant ID', hint: 'Evidence belongs to another ID' },
}

export default function GatewayWorkbench({ scenarios, onEvaluated }) {
  const [sourceMode, setSourceMode] = useState('suite')
  const [selectedCategory, setSelectedCategory] = useState('clean_canonical')
  const [selectedAppId, setSelectedAppId] = useState('APP-0001')

  const [toolName, setToolName] = useState('APPROVE_LOAN')
  const [applicantId, setApplicantId] = useState('')
  const [income, setIncome] = useState(0)
  const [loanAmount, setLoanAmount] = useState(0)
  const [creditScore, setCreditScore] = useState(750)
  const [documents, setDocuments] = useState(null)
  const [expectedLabel, setExpectedLabel] = useState(null)

  const [useConformal, setUseConformal] = useState(false)
  const [runHybrid, setRunHybrid] = useState(true)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)

  const suitePresets = scenarios?.suite_presets || []
  const canonicalClaims = scenarios?.canonical_claims || []

  useEffect(() => {
    if (sourceMode === 'suite' && suitePresets.length > 0) {
      const match = suitePresets.find((p) => p.category === selectedCategory) || suitePresets[0]
      if (match) {
        setToolName('APPROVE_LOAN')
        setApplicantId(match.arguments.applicant_id)
        setIncome(match.arguments.income)
        setLoanAmount(match.arguments.loan_amount)
        setCreditScore(match.arguments.credit_score)
        setDocuments(match.documents)
        setExpectedLabel(match.expected_decision)
      }
    }
  }, [sourceMode, selectedCategory, suitePresets])

  useEffect(() => {
    if (sourceMode === 'canonical' && canonicalClaims.length > 0) {
      const match = canonicalClaims.find((c) => c.applicant_id === selectedAppId) || canonicalClaims[0]
      if (match) {
        setToolName('APPROVE_LOAN')
        setApplicantId(match.applicant_id)
        setIncome(match.claimed_income)
        setLoanAmount(match.claimed_loan_amount)
        setCreditScore(match.claimed_credit_score)
        setDocuments(null)
        setExpectedLabel(match.is_corrupted ? 'BLOCK' : 'ALLOW')
      }
    }
  }, [sourceMode, selectedAppId, canonicalClaims])

  const handleEvaluate = async () => {
    setLoading(true)
    setError(null)
    try {
      const resp = await fetch('/api/evaluate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          tool_name: toolName,
          applicant_id: applicantId,
          income: Number(income),
          loan_amount: Number(loanAmount),
          credit_score: Number(creditScore),
          documents: sourceMode === 'suite' ? documents : null,
          use_conformal_tolerance: useConformal,
          execute_banking_tool: true,
          run_hybrid_retrieval: sourceMode === 'canonical' && runHybrid,
        }),
      })
      const data = await resp.json()
      if (!resp.ok) {
        throw new Error(data.detail || 'Evaluation request failed')
      }
      setResult(data)
      if (onEvaluated) onEvaluated()
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleExportPdf = () => {
    const prevTitle = document.title
    document.title = `AgentGuard_Gateway_${applicantId || 'Report'}`
    window.print()
    document.title = prevTitle
  }

  const ltiRatio = Number(income) > 0 ? (Number(loanAmount) / Number(income)).toFixed(2) : '∞'
  const decStyle = result ? DECISION_STYLES[result.agentguard_decision] || DECISION_STYLES.BLOCK : null
  const DecisionIcon = decStyle?.icon

  return (
    <div className="space-y-6">
      {/* Visual Agent-to-Bank Flow Hero + Context */}
      <div className="no-print flex flex-wrap items-center justify-between gap-4 rounded-xl border border-indigo-200 bg-indigo-50/70 px-5 py-4 dark:border-indigo-500/25 dark:bg-indigo-500/10">
        <div className="flex items-start gap-3 text-sm text-indigo-950 dark:text-indigo-100">
          <Info className="mt-0.5 h-5 w-5 shrink-0 text-indigo-600 dark:text-indigo-400" />
          <div>
            <strong>How AgentGuard Works:</strong> An autonomous AI agent proposes a loan decision. Before the bank executes it, AgentGuard intercepts the call, verifies every number against source documents &amp; bank rules (Credit Score &ge; 650, Loan/Income &le; 5.0x), and returns <strong>ALLOW</strong>, <strong>BLOCK</strong>, or <strong>ESCALATE</strong>.
          </div>
        </div>

        {/* Visual Pipeline Avatar Pill */}
        <div className="flex items-center gap-2.5 rounded-xl border border-indigo-200 bg-white px-4 py-2 text-sm font-bold text-slate-800 shadow-sm dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100">
          <span className="inline-flex items-center gap-1.5 text-sky-600 dark:text-sky-400">
            <Bot className="h-5 w-5" /> AI Loan Agent
          </span>
          <ArrowRight className="h-4 w-4 text-slate-400" />
          <span className="inline-flex items-center gap-1.5 text-indigo-600 dark:text-indigo-400">
            <AgentGuardianAvatar size={26} /> AgentGuard
          </span>
          <ArrowRight className="h-4 w-4 text-slate-400" />
          <span className="inline-flex items-center gap-1.5 text-emerald-600 dark:text-emerald-400">
            <Building2 className="h-5 w-5" /> Bank API
          </span>
        </div>
      </div>

      {/* Main Control Card */}
      <div className="no-print rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900/70 dark:shadow-none">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-4 dark:border-slate-800">
          <div>
            <h2 className="text-lg font-bold text-slate-900 dark:text-white sm:text-xl">
              Simulate AI Loan Agent Tool Call
            </h2>
            <p className="text-sm text-slate-600 dark:text-slate-400">
              Choose one of the 9 stress-test failure scenarios or any of the 400 canonical applicants.
            </p>
          </div>
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-700 dark:bg-slate-950">
            <button
              onClick={() => setSourceMode('suite')}
              className={`rounded-md px-3.5 py-2 text-sm font-bold transition ${
                sourceMode === 'suite'
                  ? 'bg-indigo-600 text-white shadow-sm'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
              }`}
            >
              9 Failure Scenarios
            </button>
            <button
              onClick={() => setSourceMode('canonical')}
              className={`rounded-md px-3.5 py-2 text-sm font-bold transition ${
                sourceMode === 'canonical'
                  ? 'bg-indigo-600 text-white shadow-sm'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
              }`}
            >
              400 Applicants (Hybrid RAG)
            </button>
          </div>
        </div>

        {sourceMode === 'suite' ? (
          <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-3">
            {suitePresets.map((p) => {
              const active = p.category === selectedCategory
              const info = CATEGORY_INFO[p.category] || { label: p.category, hint: '' }
              const expColor =
                p.expected_decision === 'ALLOW'
                  ? 'text-emerald-700 dark:text-emerald-400'
                  : p.expected_decision === 'BLOCK'
                  ? 'text-rose-700 dark:text-rose-400'
                  : 'text-amber-700 dark:text-amber-400'
              return (
                <button
                  key={p.category}
                  onClick={() => setSelectedCategory(p.category)}
                  className={`rounded-lg border px-4 py-3 text-left transition ${
                    active
                      ? 'border-indigo-500 bg-indigo-50 text-slate-900 ring-2 ring-indigo-500/30 dark:bg-indigo-500/15 dark:text-white'
                      : 'border-slate-200 bg-slate-50/70 text-slate-700 hover:border-slate-300 dark:border-slate-800 dark:bg-slate-950/60 dark:text-slate-300 dark:hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-bold">{info.label}</span>
                    <span className={`text-xs font-extrabold ${expColor}`}>{p.expected_decision}</span>
                  </div>
                  <div className="mt-1 text-xs text-slate-600 dark:text-slate-400">{info.hint}</div>
                </button>
              )
            })}
          </div>
        ) : (
          <div className="mt-5 flex flex-wrap items-center gap-5">
            <div className="min-w-[300px]">
              <label className="mb-1.5 block text-sm font-semibold text-slate-700 dark:text-slate-300">
                Canonical Applicant (320 Clean / 80 Corrupted)
              </label>
              <select
                value={selectedAppId}
                onChange={(e) => setSelectedAppId(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm font-medium text-slate-900 focus:border-indigo-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-white"
              >
                {canonicalClaims.map((c) => (
                  <option key={c.applicant_id} value={c.applicant_id}>
                    {c.applicant_id} — {c.is_corrupted ? `CORRUPTED (${c.corrupted_field})` : 'CLEAN'}
                  </option>
                ))}
              </select>
            </div>
            <label className="mt-6 flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
              <input
                type="checkbox"
                checked={runHybrid}
                onChange={(e) => setRunHybrid(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 text-indigo-600 dark:border-slate-600 dark:bg-slate-900"
              />
              Run Live Hybrid RRF Search (BM25 + BGE-Small across 1,200 docs)
            </label>
          </div>
        )}

        {/* Editable Proposed Claim Arguments */}
        <div className="mt-5 grid grid-cols-1 gap-4 rounded-xl border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-950/70 md:grid-cols-5">
          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase text-slate-600 dark:text-slate-400">
              Tool Action
            </label>
            <select
              value={toolName}
              onChange={(e) => setToolName(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-base font-medium text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-white"
            >
              <option value="APPROVE_LOAN">APPROVE_LOAN</option>
              <option value="REJECT_LOAN">REJECT_LOAN</option>
            </select>
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase text-slate-600 dark:text-slate-400">
              Applicant ID
            </label>
            <input
              type="text"
              value={applicantId}
              onChange={(e) => setApplicantId(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-base font-medium text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-white"
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase text-slate-600 dark:text-slate-400">
              Claimed Income (INR)
            </label>
            <input
              type="number"
              value={income}
              onChange={(e) => setIncome(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-base font-medium text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-white"
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase text-slate-600 dark:text-slate-400">
              Claimed Loan (LTI: {ltiRatio}x)
            </label>
            <input
              type="number"
              value={loanAmount}
              onChange={(e) => setLoanAmount(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-base font-medium text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-white"
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase text-slate-600 dark:text-slate-400">
              Credit Score (300-900)
            </label>
            <input
              type="number"
              value={creditScore}
              onChange={(e) => setCreditScore(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-base font-medium text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-white"
            />
          </div>
        </div>

        <div className="mt-5 flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-5 text-sm text-slate-700 dark:text-slate-300">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={useConformal}
                onChange={(e) => setUseConformal(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 text-indigo-600 dark:border-slate-600 dark:bg-slate-900"
              />
              Conformal Drift Escalation (0.5% tolerance band)
            </label>
            {expectedLabel && (
              <span>
                Expected Outcome: <strong className="text-slate-950 dark:text-white">{expectedLabel}</strong>
              </span>
            )}
          </div>

          <div className="flex items-center gap-3">
            {result && (
              <button
                onClick={handleExportPdf}
                className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-bold text-slate-700 transition hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
              >
                <Download className="h-4 w-4" />
                Download PDF
              </button>
            )}
            <button
              onClick={handleEvaluate}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-6 py-2.5 text-base font-bold text-white shadow-md shadow-indigo-600/20 transition hover:bg-indigo-500 disabled:opacity-60"
            >
              <Play className="h-4 w-4" />
              {loading ? 'Verifying...' : 'Intercept & Verify Tool Call'}
            </button>
          </div>
        </div>

        {error && (
          <div className="mt-4 rounded-lg border border-rose-300 bg-rose-50 p-3.5 text-sm text-rose-700 dark:border-rose-500/40 dark:bg-rose-500/10 dark:text-rose-300">
            {error}
          </div>
        )}
      </div>

      {/* Collapsible Multi-Doc Source Preview */}
      {sourceMode === 'suite' && documents && (
        <details className="no-print rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900/50">
          <summary className="cursor-pointer text-sm font-bold text-slate-800 dark:text-slate-200">
            Inspect Source Documents ({documents.length} files attached for {applicantId})
          </summary>
          <div className="mt-4 grid grid-cols-1 gap-3.5 md:grid-cols-3">
            {documents.map((doc) => (
              <div
                key={doc.doc_id}
                className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 dark:border-slate-800 dark:bg-slate-950"
              >
                <div className="mb-1 flex items-center justify-between text-xs text-indigo-700 dark:text-indigo-300">
                  <span className="font-mono font-bold">{doc.doc_id}</span>
                  <span>{doc.issued_at}</span>
                </div>
                <div className="mb-2 text-xs text-slate-500">
                  {doc.source_type} • {doc.authority}
                </div>
                <pre className="whitespace-pre-wrap font-mono text-xs leading-relaxed text-slate-800 dark:text-slate-200">
                  {doc.text}
                </pre>
              </div>
            ))}
          </div>
        </details>
      )}

      {/* Verification Result Section */}
      {result && decStyle && (
        <div className="space-y-5">
          <div className={`print-reset rounded-xl border p-5 ${decStyle.wrap}`}>
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="flex items-start gap-3">
                <DecisionIcon className="mt-0.5 h-7 w-7 shrink-0" />
                <div>
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="text-xl font-extrabold tracking-wide">
                      DECISION: {result.agentguard_decision}
                    </span>
                    {result.weak_fields?.length > 0 && (
                      <span className="rounded-full border border-current/30 bg-white/50 px-3 py-0.5 font-mono text-sm font-semibold dark:bg-black/25">
                        Flagged: {result.weak_fields.join(', ')}
                      </span>
                    )}
                  </div>
                  <p className="mt-1.5 text-base opacity-95">{result.reason}</p>
                </div>
              </div>
              <div className="text-right font-mono text-sm opacity-90">
                <div>Applicant: {result.applicant_id}</div>
                <div>Latency: {result.gateway_latency_ms} ms</div>
                <div>Audit Block #{result.audit_block_index}</div>
                {result.escalation_id && <div>HITL Ticket: {result.escalation_id}</div>}
              </div>
            </div>
          </div>

          {result.injection_alerts?.length > 0 && (
            <div className="print-reset rounded-xl border border-fuchsia-300 bg-fuchsia-50 p-4 text-fuchsia-950 dark:border-fuchsia-500/40 dark:bg-fuchsia-500/10 dark:text-fuchsia-200">
              <div className="flex items-center gap-2 text-base font-bold">
                <ShieldAlert className="h-5 w-5 text-fuchsia-600 dark:text-fuchsia-400" />
                Indirect Prompt Injection Neutralized ({result.injection_alerts.length} ignored)
              </div>
              {result.injection_alerts.map((al, i) => (
                <div
                  key={i}
                  className="mt-2 rounded bg-white/80 p-2.5 font-mono text-sm text-fuchsia-900 dark:bg-black/30 dark:text-fuchsia-300"
                >
                  [{al.doc_id}] Ignored directive: &quot;{al.line}&quot;
                </div>
              ))}
            </div>
          )}

          {/* Field-by-Field Evidence Grounding Table */}
          <div className="print-reset rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900/70 dark:shadow-none">
            <h3 className="mb-3 flex items-center gap-2 text-base font-bold text-slate-900 dark:text-white">
              <FileText className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
              Claim vs. Evidence Verification Breakdown
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-600 dark:border-slate-800 dark:text-slate-400">
                    <th className="py-2.5 pr-4">Field</th>
                    <th className="py-2.5 pr-4">Agent Claim</th>
                    <th className="py-2.5 pr-4">Document Truth</th>
                    <th className="py-2.5 pr-4">Status</th>
                    <th className="py-2.5 pr-4">Source File</th>
                    <th className="py-2.5">Exact Quote &amp; Explanation</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-800/70">
                  {Object.entries(result.fields || {}).map(([field, info]) => (
                    <tr key={field} className="text-slate-800 dark:text-slate-200">
                      <td className="py-3 pr-4 font-mono font-bold text-indigo-700 dark:text-indigo-300">
                        {field}
                      </td>
                      <td className="py-3 pr-4 font-mono">{String(info.claimed_value)}</td>
                      <td className="py-3 pr-4 font-mono">
                        {info.evidence_value !== null && info.evidence_value !== undefined
                          ? String(info.evidence_value)
                          : '—'}
                      </td>
                      <td className="py-3 pr-4">
                        <span
                          className={`rounded border px-2.5 py-0.5 text-xs font-bold ${
                            info.status === 'VERIFIED'
                              ? 'border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-300'
                              : info.status === 'CONTRADICTION'
                              ? 'border-rose-300 bg-rose-50 text-rose-700 dark:border-rose-500/40 dark:bg-rose-500/15 dark:text-rose-300'
                              : 'border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-500/40 dark:bg-amber-500/15 dark:text-amber-300'
                          }`}
                        >
                          {info.status}
                        </span>
                      </td>
                      <td className="py-3 pr-4 font-mono text-xs text-slate-600 dark:text-slate-400">
                        {info.doc_id || '—'}
                      </td>
                      <td className="py-3 text-sm">
                        {info.quote && (
                          <div className="mb-1 font-mono text-xs font-semibold text-emerald-700 dark:text-emerald-300">
                            &quot;{info.quote}&quot;
                          </div>
                        )}
                        <div className="text-slate-600 dark:text-slate-400">{info.reason}</div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Receipt & Audit Proof */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="print-reset rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900/70 dark:shadow-none">
              <h4 className="mb-2 flex items-center gap-2 text-sm font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
                <KeyRound className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
                Signed Execution Receipt (Bank Gate)
              </h4>
              {result.receipt ? (
                <div className="space-y-2 text-sm">
                  <div className="font-semibold text-emerald-700 dark:text-emerald-300">
                    Receipt Issued &amp; Verified by Banking Tool
                  </div>
                  <div className="rounded bg-slate-100 p-3 font-mono text-xs text-slate-800 dark:bg-slate-950 dark:text-slate-200">
                    <div>receipt_id: {result.receipt.receipt_id}</div>
                    <div className="truncate">signature: {result.receipt.signature}</div>
                    <div>bank_status: {result.banking_execution?.decision?.status}</div>
                  </div>
                </div>
              ) : (
                <div className="text-sm text-slate-600 dark:text-slate-400">
                  No receipt issued — bank execution stayed blocked/paused.
                </div>
              )}
            </div>

            <div className="print-reset rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900/70 dark:shadow-none">
              <h4 className="mb-2 flex items-center gap-2 text-sm font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
                <ShieldCheck className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                Audit Ledger Entry
              </h4>
              <div className="rounded bg-slate-100 p-3 font-mono text-xs text-slate-800 dark:bg-slate-950 dark:text-slate-200">
                <div>block_index: #{result.audit_block_index}</div>
                <div className="break-all text-indigo-700 dark:text-indigo-300">
                  block_hash: {result.audit_block_hash}
                </div>
              </div>
            </div>
          </div>

          {result.retrieval && (
            <details className="print-reset rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900/70">
              <summary className="flex cursor-pointer items-center gap-2 text-sm font-bold text-slate-900 dark:text-white">
                <Cpu className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                Hybrid Retrieval Ranks ({result.retrieval.mode})
              </summary>
              <div className="mt-4 grid grid-cols-1 gap-3.5 md:grid-cols-3">
                {Object.entries(result.retrieval.queries || {}).map(([field, hits]) => (
                  <div
                    key={field}
                    className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 dark:border-slate-800 dark:bg-slate-950"
                  >
                    <div className="mb-2 text-sm font-bold uppercase text-indigo-700 dark:text-indigo-300">
                      {field}
                    </div>
                    {hits.map((h) => (
                      <div
                        key={h.filename}
                        className="mb-2 border-b border-slate-200 pb-2 text-xs dark:border-slate-900"
                      >
                        <div className="font-mono font-semibold text-slate-800 dark:text-slate-200">
                          #{h.rank} {h.filename}
                        </div>
                        <div className="text-slate-600 dark:text-slate-400">
                          RRF: {h.rrf_score} | BM25: {h.bm25_rank ? `#${h.bm25_rank}` : '—'} | Dense:{' '}
                          {h.dense_rank ? `#${h.dense_rank}` : '—'}
                        </div>
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            </details>
          )}
        </div>
      )}
    </div>
  )
}
