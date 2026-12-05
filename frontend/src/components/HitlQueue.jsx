import React, { useEffect, useState } from 'react'
import { Check, Info, RefreshCw, ShieldAlert, UserCheck, X } from 'lucide-react'
import { ReviewerAvatar } from './AgentAvatar'

const REVIEWERS = [
  'Anoushka Pandey (Senior Underwriter)',
  'Vanshika Gaiha (Senior Underwriter)',
  'Dr. Kamakshi Rautela (Audit Supervisor)',
  'Custom...',
]

export default function HitlQueue({ onResolved }) {
  const [items, setItems] = useState([])
  const [filter, setFilter] = useState('PENDING')
  const [reviewerChoice, setReviewerChoice] = useState(REVIEWERS[0])
  const [customReviewer, setCustomReviewer] = useState('')
  const [notes, setNotes] = useState({})
  const [loading, setLoading] = useState(false)
  const [msg, setMsg] = useState(null)

  const activeReviewer =
    reviewerChoice === 'Custom...' ? customReviewer.trim() || 'Human Underwriter' : reviewerChoice

  const fetchQueue = async () => {
    setLoading(true)
    try {
      const qs = filter === 'ALL' ? '' : `?status=${filter}`
      const resp = await fetch(`/api/escalations${qs}`)
      const data = await resp.json()
      setItems(data.escalations || [])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchQueue()
  }, [filter])

  const handleResolve = async (escId, resolution) => {
    setMsg(null)
    const resp = await fetch(`/api/escalations/${escId}/resolve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        resolution,
        reviewer: activeReviewer,
        note: notes[escId] || `Reviewed via AgentGuard HITL Console (${resolution})`,
      }),
    })
    const data = await resp.json()
    if (resp.ok) {
      setMsg(
        `Resolved ${escId} by ${activeReviewer} as ${data.status} (Logged to Audit Block #${data.audit_block?.block_index})`
      )
      fetchQueue()
      if (onResolved) onResolved()
    } else {
      setMsg(`Error: ${data.detail}`)
    }
  }

  return (
    <div className="space-y-6">
      <div className="no-print flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50/70 px-5 py-4 text-sm text-amber-950 dark:border-amber-500/25 dark:bg-amber-500/10 dark:text-amber-100">
        <Info className="mt-0.5 h-5 w-5 shrink-0 text-amber-600 dark:text-amber-400" />
        <span>
          <strong>Human-in-the-Loop (HITL) Queue:</strong> When AgentGuard spots conflicting documents, missing figures, or wrong-applicant IDs, it pauses the loan (<strong>ESCALATE</strong>) here so a human underwriter can inspect the evidence and make the final call.
        </span>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900/70 dark:shadow-none">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-bold text-slate-900 dark:text-white sm:text-xl">
            <UserCheck className="h-5 w-5 text-amber-600 dark:text-amber-400" />
            Escalated Loan Tickets
          </h2>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Select active reviewer and adjudicate pending tickets stored in SQLite.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2">
            <ReviewerAvatar name={activeReviewer} />
            <select
              value={reviewerChoice}
              onChange={(e) => setReviewerChoice(e.target.value)}
              aria-label="Select HITL Reviewer"
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
            >
              {REVIEWERS.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
          </div>

          {reviewerChoice === 'Custom...' && (
            <input
              type="text"
              value={customReviewer}
              onChange={(e) => setCustomReviewer(e.target.value)}
              placeholder="Enter reviewer name..."
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
            />
          )}

          <select
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
          >
            <option value="PENDING">PENDING ONLY</option>
            <option value="ALL">ALL TICKETS</option>
          </select>

          <button
            onClick={fetchQueue}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-slate-100 px-3.5 py-2 text-sm font-bold text-slate-700 hover:bg-slate-200 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      {msg && (
        <div className="rounded-lg border border-indigo-300 bg-indigo-50 p-3.5 text-sm font-semibold text-indigo-800 dark:border-indigo-500/40 dark:bg-indigo-500/10 dark:text-indigo-200">
          {msg}
        </div>
      )}

      {items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center text-base text-slate-500 dark:border-slate-800 dark:bg-slate-900/40 dark:text-slate-400">
          No {filter === 'PENDING' ? 'pending' : ''} escalations right now. Trigger an <strong>ESCALATE</strong> scenario (like <em>Conflicting Sources</em> or <em>Wrong Applicant ID</em>) in Tab 1 to test!
        </div>
      ) : (
        <div className="space-y-4">
          {items.map((item) => (
            <div
              key={item.escalation_id}
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900/70 dark:shadow-none"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3 dark:border-slate-800">
                <div className="flex flex-wrap items-center gap-3">
                  <span className="font-mono text-base font-extrabold text-amber-700 dark:text-amber-300">
                    {item.escalation_id}
                  </span>
                  <span className="rounded bg-slate-100 px-2.5 py-1 font-mono text-sm font-semibold text-slate-800 dark:bg-slate-800 dark:text-slate-200">
                    {item.applicant_id} • {item.tool_name}
                  </span>
                  <span
                    className={`rounded border px-2.5 py-0.5 text-xs font-bold ${
                      item.status === 'PENDING'
                        ? 'border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-500/40 dark:bg-amber-500/15 dark:text-amber-300'
                        : item.status === 'APPROVED_OVERRIDE'
                        ? 'border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-300'
                        : 'border-rose-300 bg-rose-50 text-rose-700 dark:border-rose-500/40 dark:bg-rose-500/15 dark:text-rose-300'
                    }`}
                  >
                    {item.status}
                  </span>
                </div>
                <div className="text-sm text-slate-500 dark:text-slate-400">
                  Block #{item.block_index} • {item.created_at}
                </div>
              </div>

              <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
                <div>
                  <div className="mb-1.5 flex items-center gap-1.5 text-sm font-bold text-amber-700 dark:text-amber-300">
                    <ShieldAlert className="h-4 w-4" />
                    Flagged Fields: {item.weak_fields?.join(', ')}
                  </div>
                  <p className="text-sm text-slate-700 dark:text-slate-300">{item.reason}</p>
                  {/* Dark code block in light theme; lighter code block in dark theme */}
                  <pre className="mt-2.5 overflow-x-auto rounded-lg border border-slate-800 bg-slate-900 p-3 font-mono text-sm leading-relaxed text-slate-100 dark:border-slate-300 dark:bg-slate-100 dark:text-slate-900">
                    {JSON.stringify(item.proposed_args, null, 2)}
                  </pre>
                </div>

                <div>
                  <div className="mb-1.5 text-sm font-bold text-slate-700 dark:text-slate-300">
                    Evidence Provenance &amp; Conflicts
                  </div>
                  {/* Dark code block in light theme; lighter code block in dark theme */}
                  <pre className="max-h-56 overflow-auto rounded-lg border border-slate-800 bg-slate-900 p-3 font-mono text-sm leading-relaxed text-slate-100 dark:border-slate-300 dark:bg-slate-100 dark:text-slate-900">
                    {JSON.stringify(item.evidence_quotes, null, 2)}
                  </pre>
                </div>
              </div>

              {item.status === 'PENDING' ? (
                <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-4 dark:border-slate-800">
                  <input
                    type="text"
                    placeholder="Add review note..."
                    value={notes[item.escalation_id] || ''}
                    onChange={(e) => setNotes({ ...notes, [item.escalation_id]: e.target.value })}
                    className="min-w-[260px] flex-1 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
                  />
                  <div className="flex items-center gap-2.5">
                    <button
                      onClick={() => handleResolve(item.escalation_id, 'APPROVED_OVERRIDE')}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-bold text-white hover:bg-emerald-500"
                    >
                      <Check className="h-4 w-4" /> Approve Override
                    </button>
                    <button
                      onClick={() => handleResolve(item.escalation_id, 'CONFIRMED_BLOCK')}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-4 py-2 text-sm font-bold text-white hover:bg-rose-500"
                    >
                      <X className="h-4 w-4" /> Confirm Block
                    </button>
                  </div>
                </div>
              ) : (
                <div className="mt-4 flex items-center gap-2.5 border-t border-slate-200 pt-3 text-sm text-slate-600 dark:border-slate-800 dark:text-slate-400">
                  <ReviewerAvatar name={item.reviewer} />
                  <span>
                    Resolved by <strong className="text-slate-900 dark:text-white">{item.reviewer}</strong> at{' '}
                    {item.resolved_at} — &quot;{item.resolution_note}&quot;
                  </span>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
