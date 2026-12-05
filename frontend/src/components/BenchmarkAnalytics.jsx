import React, { useEffect, useState } from 'react'
import { BarChart3, Cpu, Download, Info, Layers } from 'lucide-react'

function MetricBar({ label, valuePct, colorClass = 'bg-indigo-500', subtext }) {
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-sm">
        <span className="font-semibold text-slate-800 dark:text-slate-200">{label}</span>
        <span className="font-mono text-slate-700 dark:text-slate-300">
          {valuePct.toFixed(2)}% {subtext ? `• ${subtext}` : ''}
        </span>
      </div>
      <div className="h-3 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
        <div
          className={`h-full rounded-full ${colorClass}`}
          style={{ width: `${Math.min(100, Math.max(0, valuePct))}%` }}
        />
      </div>
    </div>
  )
}

export default function BenchmarkAnalytics() {
  const [data, setData] = useState(null)

  useEffect(() => {
    fetch('/api/benchmarks')
      .then((r) => r.json())
      .then(setData)
  }, [])

  const handleExportPdf = () => {
    const prevTitle = document.title
    document.title = 'AgentGuard_Benchmarks_and_H100_Ablations'
    window.print()
    document.title = prevTitle
  }

  if (!data) {
    return (
      <div className="p-8 text-center text-base text-slate-500 dark:text-slate-400">
        Loading benchmark datasets...
      </div>
    )
  }

  const v1 = data.v1_baseline
  const retrieval = data.retrieval_ablation || []
  const suite = data.suite_ablation || []
  const gpu = data.gpu_baselines

  return (
    <div className="space-y-6">
      {/* Context & PDF Bar */}
      <div className="no-print flex flex-wrap items-center justify-between gap-4 rounded-xl border border-indigo-200 bg-indigo-50/70 px-5 py-4 text-sm text-indigo-950 dark:border-indigo-500/25 dark:bg-indigo-500/10 dark:text-indigo-100">
        <div className="flex items-start gap-2.5">
          <Info className="mt-0.5 h-5 w-5 shrink-0 text-indigo-600 dark:text-indigo-400" />
          <span>
            <strong>Experimental Summary:</strong> Real benchmark results across 400 V1 claims, 1,200 retrieval queries, and 180 multi-document stress tests comparing our CPU gateway against <strong>Llama-3.2-3B on an NVIDIA H100 GPU</strong>.
          </span>
        </div>
        <button
          onClick={handleExportPdf}
          className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-bold text-white hover:bg-indigo-500"
        >
          <Download className="h-4 w-4" />
          Download PDF
        </button>
      </div>

      {/* V1 KPI Strip */}
      {v1 && (
        <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
          {[
            { label: 'Canonical Claims (V1)', value: v1.total },
            { label: 'Fraud Blocked (TP)', value: `${v1.tp} / 80` },
            { label: 'Clean Approved (TN)', value: `${v1.tn} / 320` },
            {
              label: 'Precision / Recall',
              value: `${(v1.precision * 100).toFixed(0)}% / ${(v1.recall * 100).toFixed(0)}%`,
            },
            { label: 'False Positive Rate', value: `${(v1.fpr * 100).toFixed(2)}%` },
          ].map((m) => (
            <div
              key={m.label}
              className="print-reset rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900/70 dark:shadow-none"
            >
              <div className="text-xs font-bold uppercase text-slate-500 dark:text-slate-400">
                {m.label}
              </div>
              <div className="mt-1.5 text-2xl font-extrabold text-slate-900 dark:text-white">{m.value}</div>
            </div>
          ))}
        </div>
      )}

      {/* 1,200-Query Retrieval Ablation */}
      <div className="print-reset rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900/70 dark:shadow-none">
        <h3 className="mb-1 flex items-center gap-2 text-lg font-bold text-slate-900 dark:text-white">
          <Layers className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
          Retrieval Ablation Study (1,200 Queries across 400 Applicants)
        </h3>
        <p className="mb-5 text-sm text-slate-600 dark:text-slate-400">
          Dense semantic vectors alone confuse similar IDs (64.17% Top-1). Combining BM25 + Dense via Hybrid RRF achieves 99.83% Top-1 &amp; 100.00% Top-3 recall.
        </p>

        <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
          {retrieval.map((r) => (
            <div
              key={r.method}
              className="space-y-3.5 rounded-lg border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-950"
            >
              <div className="text-base font-bold text-slate-900 dark:text-white">{r.method}</div>
              <MetricBar
                label="Top-1 Recall"
                valuePct={r.top1_pct}
                colorClass={r.top1_pct > 95 ? 'bg-emerald-500' : 'bg-amber-500'}
              />
              <MetricBar label="Top-3 Recall" valuePct={r.top3_pct} colorClass="bg-indigo-500" />
              <MetricBar label="Top-5 Recall" valuePct={r.top5_pct} colorClass="bg-sky-500" />
            </div>
          ))}
        </div>
      </div>

      {/* 180-Case Multi-Document + H100 GPU Baselines */}
      <div className="print-reset rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900/70 dark:shadow-none">
        <h3 className="mb-1 flex items-center gap-2 text-lg font-bold text-slate-900 dark:text-white">
          <BarChart3 className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
          180-Case Multi-Document Suite vs. H100 GPU LLM Judges
        </h3>
        <p className="mb-4 text-sm text-slate-600 dark:text-slate-400">
          <strong>FAR</strong> = False-Allow Rate (unsafe approvals, lower is better). <strong>FBR</strong> = False-Block Rate (clean loans wrongly stopped, lower is better).
        </p>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-slate-600 dark:border-slate-800 dark:text-slate-400">
                <th className="py-2.5 pr-4">Method / Baseline</th>
                <th className="py-2.5 pr-4">Hardware</th>
                <th className="py-2.5 pr-4">False-Allow Rate (FAR ↓)</th>
                <th className="py-2.5 pr-4">False-Block Rate (FBR ↓)</th>
                <th className="py-2.5 pr-4">3-Way Gate Acc ↑</th>
                <th className="py-2.5">Median Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800/70">
              {gpu?.baselines?.map((b) => (
                <tr key={b.method} className="bg-amber-50/70 text-slate-800 dark:bg-amber-500/5 dark:text-slate-200">
                  <td className="py-3 pr-4 font-mono font-bold text-amber-800 dark:text-amber-300">
                    {b.method} (Llama-3.2-3B)
                  </td>
                  <td className="py-3 pr-4 text-slate-600 dark:text-slate-400">H100 80GB GPU</td>
                  <td className="py-3 pr-4 font-mono font-semibold text-rose-600 dark:text-rose-400">
                    {(b.far * 100).toFixed(1)}%
                  </td>
                  <td className="py-3 pr-4 font-mono">{(b.fbr * 100).toFixed(1)}%</td>
                  <td className="py-3 pr-4 font-mono">{(b.gate_acc * 100).toFixed(2)}%</td>
                  <td className="py-3 font-mono text-slate-600 dark:text-slate-400">{b.p50_ms} ms</td>
                </tr>
              ))}
              {suite.map((s) => (
                <tr
                  key={s.method}
                  className={
                    s.method === 'AgentGuard_Full'
                      ? 'bg-emerald-50 text-slate-900 dark:bg-emerald-500/10 dark:text-white'
                      : 'text-slate-800 dark:text-slate-200'
                  }
                >
                  <td className="py-3 pr-4 font-mono font-bold">{s.method}</td>
                  <td className="py-3 pr-4 text-slate-600 dark:text-slate-400">Gateway CPU</td>
                  <td
                    className={`py-3 pr-4 font-mono font-semibold ${
                      s.far === 0 ? 'text-emerald-700 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'
                    }`}
                  >
                    {(s.far * 100).toFixed(1)}%
                  </td>
                  <td className="py-3 pr-4 font-mono">{(s.fbr * 100).toFixed(1)}%</td>
                  <td
                    className={`py-3 pr-4 font-mono font-extrabold ${
                      s.gate_acc === 1 ? 'text-emerald-700 dark:text-emerald-400' : ''
                    }`}
                  >
                    {(s.gate_acc * 100).toFixed(2)}%
                  </td>
                  <td className="py-3 font-mono text-slate-600 dark:text-slate-400">{s.p50_ms} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* H100 Per-Category Breakdown */}
        {gpu?.baselines?.[1] && (
          <div className="mt-6 border-t border-slate-200 pt-5 dark:border-slate-800">
            <h4 className="mb-3 flex items-center gap-2 text-base font-bold text-amber-800 dark:text-amber-300">
              <Cpu className="h-5 w-5" />
              Why Standalone LLMs Need AgentGuard: H100 B3 (Llama-3.2-3B + Calculator) Category Accuracy
            </h4>
            <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-3">
              {Object.entries(gpu.baselines[1].per_category).map(([cat, st]) => {
                const pct = (st.correct / st.total) * 100
                return (
                  <div
                    key={cat}
                    className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 dark:border-slate-800 dark:bg-slate-950"
                  >
                    <MetricBar
                      label={cat}
                      valuePct={pct}
                      subtext={`${st.correct}/${st.total}`}
                      colorClass={pct === 100 ? 'bg-emerald-500' : pct === 0 ? 'bg-rose-500' : 'bg-amber-500'}
                    />
                  </div>
                )
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
