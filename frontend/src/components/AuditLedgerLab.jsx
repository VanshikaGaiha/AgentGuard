import React, { useEffect, useState } from 'react'
import { AlertOctagon, Download, Info, Lock, RefreshCw, RotateCcw, ShieldCheck } from 'lucide-react'

export default function AuditLedgerLab({ onChange }) {
  const [blocks, setBlocks] = useState([])
  const [integrity, setIntegrity] = useState(null)
  const [loading, setLoading] = useState(false)

  const fetchLedger = async () => {
    setLoading(true)
    try {
      const resp = await fetch('/api/ledger')
      const data = await resp.json()
      setBlocks(data.blocks || [])
      setIntegrity(data.integrity || null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchLedger()
  }, [])

  const triggerTamper = async () => {
    const resp = await fetch('/api/ledger/tamper-demo', { method: 'POST' })
    const data = await resp.json()
    if (!resp.ok) {
      alert(data.detail || 'Evaluate at least 1 tool call first!')
      return
    }
    fetchLedger()
    if (onChange) onChange()
  }

  const resetLedger = async () => {
    await fetch('/api/ledger/reset', { method: 'POST' })
    fetchLedger()
    if (onChange) onChange()
  }

  const handleExportPdf = () => {
    const prevTitle = document.title
    document.title = 'AgentGuard_Cryptographic_Audit_Ledger'
    window.print()
    document.title = prevTitle
  }

  return (
    <div className="space-y-6">
      <div className="no-print flex items-start gap-3 rounded-xl border border-indigo-200 bg-indigo-50/70 px-5 py-4 text-sm text-indigo-950 dark:border-indigo-500/25 dark:bg-indigo-500/10 dark:text-indigo-100">
        <Info className="mt-0.5 h-5 w-5 shrink-0 text-indigo-600 dark:text-indigo-400" />
        <span>
          <strong>Tamper-Proof Audit Trail:</strong> Every gateway check &amp; human decision is chained using SHA-256 hashes (each block stores its own hash + the previous block&apos;s hash). Use <strong>Simulate Tamper Attack</strong> to test altering Block #1 directly in SQLite.
        </span>
      </div>

      <div className="no-print flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900/70 dark:shadow-none">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-bold text-slate-900 dark:text-white sm:text-xl">
            <Lock className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
            SQLite WAL Cryptographic Hash Chain
          </h2>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Verify chain integrity, test tamper detection, or download the full audit ledger as PDF.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            onClick={fetchLedger}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-slate-100 px-3.5 py-2 text-sm font-bold text-slate-700 hover:bg-slate-200 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
            Verify Chain
          </button>
          <button
            onClick={triggerTamper}
            className="inline-flex items-center gap-1.5 rounded-lg border border-rose-300 bg-rose-50 px-3.5 py-2 text-sm font-bold text-rose-700 hover:bg-rose-100 dark:border-rose-500/40 dark:bg-rose-500/15 dark:text-rose-300 dark:hover:bg-rose-500/25"
          >
            <AlertOctagon className="h-4 w-4" />
            Simulate Tamper Attack
          </button>
          <button
            onClick={resetLedger}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-bold text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <RotateCcw className="h-4 w-4" />
            Reset to Genesis
          </button>
          <button
            onClick={handleExportPdf}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-bold text-white hover:bg-indigo-500"
          >
            <Download className="h-4 w-4" />
            Download PDF
          </button>
        </div>
      </div>

      {integrity && (
        <div
          className={`print-reset rounded-xl border p-4 ${
            integrity.is_valid
              ? 'border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-500/40 dark:bg-emerald-500/10 dark:text-emerald-300'
              : 'border-rose-300 bg-rose-50 text-rose-900 dark:border-rose-500/50 dark:bg-rose-500/15 dark:text-rose-200'
          }`}
        >
          {integrity.is_valid ? (
            <div className="flex flex-wrap items-center justify-between gap-2 text-base">
              <span className="flex items-center gap-2 font-bold">
                <ShieldCheck className="h-5 w-5" />
                {integrity.message}
              </span>
              <span className="font-mono text-sm">
                Total Blocks: {integrity.total_blocks} • Head Hash: {integrity.latest_block_hash?.slice(0, 18)}...
              </span>
            </div>
          ) : (
            <div className="text-base">
              <div className="font-extrabold">
                CRYPTOGRAPHIC TAMPER ALERT at Block #{integrity.failed_at_index}
              </div>
              <div className="mt-1 font-mono text-sm">{integrity.error}</div>
            </div>
          )}
        </div>
      )}

      <div className="print-reset overflow-x-auto rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900/70 dark:shadow-none">
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-slate-600 dark:border-slate-800 dark:text-slate-400">
              <th className="py-2.5 pr-3">Block #</th>
              <th className="py-2.5 pr-3">Applicant</th>
              <th className="py-2.5 pr-3">Action</th>
              <th className="py-2.5 pr-3">Decision</th>
              <th className="py-2.5 pr-3">Flagged Fields</th>
              <th className="py-2.5 pr-3">Block Hash</th>
              <th className="py-2.5">Prev Hash</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800/70">
            {blocks.map((b) => (
              <tr key={b.block_index} className="text-slate-800 dark:text-slate-200">
                <td className="py-3 pr-3 font-mono font-bold text-indigo-700 dark:text-indigo-300">
                  #{b.block_index}
                </td>
                <td className="py-3 pr-3 font-mono">{b.applicant_id}</td>
                <td className="py-3 pr-3 font-mono text-xs">{b.tool_name}</td>
                <td className="py-3 pr-3">
                  <span
                    className={`rounded border px-2.5 py-0.5 text-xs font-bold ${
                      b.decision === 'ALLOW' || b.decision === 'APPROVED_OVERRIDE'
                        ? 'border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-300'
                        : b.decision === 'BLOCK' || b.decision === 'CONFIRMED_BLOCK'
                        ? 'border-rose-300 bg-rose-50 text-rose-700 dark:border-rose-500/40 dark:bg-rose-500/15 dark:text-rose-300'
                        : b.decision === 'ESCALATE'
                        ? 'border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-500/40 dark:bg-amber-500/15 dark:text-amber-300'
                        : 'border-slate-300 bg-slate-100 text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300'
                    }`}
                  >
                    {b.decision}
                  </span>
                </td>
                <td className="py-3 pr-3 font-mono text-xs text-slate-600 dark:text-slate-400">
                  {b.weak_fields?.length ? b.weak_fields.join(', ') : '—'}
                </td>
                <td className="py-3 pr-3 font-mono text-xs text-emerald-700 dark:text-emerald-300">
                  {b.block_hash.slice(0, 16)}...
                </td>
                <td className="py-3 font-mono text-xs text-slate-500">
                  {b.prev_hash.slice(0, 16)}...
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
