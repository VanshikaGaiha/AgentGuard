import React, { useEffect, useState } from 'react'
import { BarChart3, Cpu, Lock, Moon, Shield, Sun, UserCheck } from 'lucide-react'
import { AgentGuardianAvatar } from './components/AgentAvatar'
import AuditLedgerLab from './components/AuditLedgerLab'
import BenchmarkAnalytics from './components/BenchmarkAnalytics'
import FloatingBackground from './components/FloatingBackground'
import GatewayWorkbench from './components/GatewayWorkbench'
import GpuEnginePanel from './components/GpuEnginePanel'
import HitlQueue from './components/HitlQueue'

const TABS = [
  { id: 'gateway', label: 'Live Security Gateway', icon: Shield },
  { id: 'hitl', label: 'HITL Review Queue', icon: UserCheck },
  { id: 'ledger', label: 'Cryptographic Audit Ledger', icon: Lock },
  { id: 'benchmarks', label: 'Benchmarks & Ablations', icon: BarChart3 },
  { id: 'gpu', label: 'GPU Engine (H100)', icon: Cpu },
]

export default function App() {
  const [activeTab, setActiveTab] = useState('gateway')
  const [health, setHealth] = useState(null)
  const [scenarios, setScenarios] = useState(null)
  const [theme, setTheme] = useState(() => {
    try {
      return localStorage.getItem('agentguard_theme') || 'dark'
    } catch {
      return 'dark'
    }
  })

  useEffect(() => {
    const root = document.documentElement
    if (theme === 'dark') {
      root.classList.add('dark')
    } else {
      root.classList.remove('dark')
    }
    try {
      localStorage.setItem('agentguard_theme', theme)
    } catch {}
  }, [theme])

  const refreshHealth = () => {
    fetch('/api/health')
      .then((r) => r.json())
      .then(setHealth)
      .catch(() => {})
  }

  useEffect(() => {
    refreshHealth()
    fetch('/api/scenarios')
      .then((r) => r.json())
      .then(setScenarios)
      .catch(() => {})
  }, [])

  const integrityOk = health?.ledger_integrity?.is_valid !== false
  const gpuConnected = Boolean(health?.gpu_status?.connected)

  return (
    <div className="relative min-h-screen bg-slate-50 text-base text-slate-900 transition-colors duration-200 dark:bg-slate-950 dark:text-slate-100">
      {/* Contrast Floating Ambient Background */}
      <FloatingBackground />

      {/* Top Panel pinned to extreme left, full width */}
      <header className="no-print sticky top-0 z-20 w-full border-b border-slate-200/90 bg-white/85 backdrop-blur-md dark:border-slate-800/90 dark:bg-slate-950/85">
        <div className="flex w-full flex-wrap items-center justify-between gap-4 px-5 py-3.5 sm:px-8">
          {/* Extreme-Left Brand + Custom Agent Avatar */}
          <div className="flex items-center gap-3.5">
            <AgentGuardianAvatar size={48} />
            <div>
              <h1 className="text-xl font-extrabold tracking-tight text-slate-900 dark:text-white sm:text-2xl">
                AgentGuard{' '}
                <span className="text-sm font-bold text-indigo-600 dark:text-indigo-400">v2.0</span>
              </h1>
              <p className="text-sm text-slate-600 dark:text-slate-400">
                Verification Middleware for Autonomous AI Loan Agents
              </p>
            </div>
          </div>

          {/* Status Pills + GPU Status + Theme Switch */}
          <div className="flex flex-wrap items-center gap-2.5 text-sm">
            <button
              onClick={() => setActiveTab('gpu')}
              className={`rounded-full border px-3.5 py-1.5 font-semibold transition ${
                gpuConnected
                  ? 'border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-300'
                  : 'border-slate-300 bg-slate-100 text-slate-700 hover:bg-slate-200 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800'
              }`}
            >
              {gpuConnected ? 'GPU: H100 LIVE' : 'GPU: Tunnel Ready (CPU)'}
            </button>

            <span
              className={`rounded-full border px-3.5 py-1.5 font-semibold ${
                integrityOk
                  ? 'border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300'
                  : 'border-rose-300 bg-rose-50 text-rose-700 dark:border-rose-500/40 dark:bg-rose-500/15 dark:text-rose-300'
              }`}
            >
              Ledger: {integrityOk ? `VERIFIED (${health?.ledger_integrity?.total_blocks ?? 1} blocks)` : 'TAMPER ALERT'}
            </span>

            <span className="rounded-full border border-amber-300 bg-amber-50 px-3.5 py-1.5 font-semibold text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300">
              HITL Pending: {health?.pending_escalations ?? 0}
            </span>

            <button
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              aria-label="Toggle Light/Dark Theme"
              className="inline-flex items-center gap-2 rounded-full border border-slate-300 bg-slate-100 px-4 py-1.5 font-bold text-slate-800 transition hover:bg-slate-200 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:hover:bg-slate-800"
            >
              {theme === 'dark' ? (
                <>
                  <Sun className="h-4 w-4 text-amber-400" /> Light
                </>
              ) : (
                <>
                  <Moon className="h-4 w-4 text-indigo-600" /> Dark
                </>
              )}
            </button>
          </div>
        </div>

        {/* Extreme-Left Larger & Bold Navigation Tabs */}
        <nav className="flex w-full gap-2 overflow-x-auto px-5 sm:px-8">
          {TABS.map((t) => {
            const Icon = t.icon
            const active = activeTab === t.id
            return (
              <button
                key={t.id}
                onClick={() => setActiveTab(t.id)}
                className={`inline-flex items-center gap-2 whitespace-nowrap border-b-[3px] px-4 py-3.5 text-lg font-extrabold tracking-tight transition sm:text-xl ${
                  active
                    ? 'border-indigo-600 text-indigo-700 dark:border-indigo-400 dark:text-indigo-300'
                    : 'border-transparent text-slate-600 hover:text-slate-950 dark:text-slate-400 dark:hover:text-white'
                }`}
              >
                <Icon className="h-5 w-5" />
                {t.label}
                {t.id === 'hitl' && (health?.pending_escalations ?? 0) > 0 && (
                  <span className="rounded-full bg-amber-500 px-2.5 py-0.5 text-xs font-extrabold text-slate-950">
                    {health.pending_escalations}
                  </span>
                )}
              </button>
            )
          })}
        </nav>
      </header>

      {/* Print-only Formal Report Header */}
      <div className="hidden border-b border-slate-300 px-6 pb-3 pt-2 print:block">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold text-slate-900">AgentGuard v2.0 — Verification & Audit Report</h1>
            <p className="text-sm text-slate-600">
              Evidence-Grounded Pre-Execution Security Middleware • Generated {new Date().toLocaleString()}
            </p>
          </div>
          <div className="text-right text-sm text-slate-600">
            <div>Ledger Status: {integrityOk ? 'VERIFIED' : 'TAMPER ALERT'}</div>
            <div>Pending HITL: {health?.pending_escalations ?? 0}</div>
          </div>
        </div>
      </div>

      {/* Main Content above FloatingBackground */}
      <main className="relative z-10 mx-auto max-w-7xl px-5 py-6 sm:px-8">
        {activeTab === 'gateway' && (
          <GatewayWorkbench scenarios={scenarios} onEvaluated={refreshHealth} />
        )}
        {activeTab === 'hitl' && <HitlQueue onResolved={refreshHealth} />}
        {activeTab === 'ledger' && <AuditLedgerLab onChange={refreshHealth} />}
        {activeTab === 'benchmarks' && <BenchmarkAnalytics />}
        {activeTab === 'gpu' && (
          <GpuEnginePanel gpuStatus={health?.gpu_status} onStatusRefresh={refreshHealth} />
        )}
      </main>
    </div>
  )
}
