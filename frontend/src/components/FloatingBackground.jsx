import React from 'react'

/**
 * Floating ambient contrast backdrop for both Light and Dark themes.
 * Uses subtle radial glow orbs + floating geometric accents + faint grid.
 */
export default function FloatingBackground() {
  return (
    <div
      aria-hidden="true"
      className="no-print pointer-events-none fixed inset-0 z-0 overflow-hidden"
    >
      {/* Subtle architectural contrast grid */}
      <div
        className="absolute inset-0 opacity-[0.35] dark:opacity-[0.18]"
        style={{
          backgroundImage:
            'radial-gradient(circle at 1px 1px, rgba(99, 102, 241, 0.28) 1px, transparent 0)',
          backgroundSize: '32px 32px',
        }}
      />

      {/* Top-left floating indigo contrast orb */}
      <div className="animate-float-a absolute -left-24 -top-24 h-96 w-96 rounded-full bg-indigo-500/25 blur-3xl dark:bg-indigo-500/20" />

      {/* Bottom-right floating emerald/cyan contrast orb */}
      <div className="animate-float-b absolute -bottom-28 -right-24 h-[28rem] w-[28rem] rounded-full bg-cyan-500/20 blur-3xl dark:bg-emerald-500/15" />

      {/* Center-right floating contrast orb */}
      <div className="animate-float-c absolute right-1/4 top-1/3 h-72 w-72 rounded-full bg-violet-500/15 blur-3xl dark:bg-sky-500/15" />

      {/* Subtle floating glass rings for visual contrast */}
      <div className="animate-float-b absolute left-[8%] top-[58%] h-40 w-40 rounded-full border border-indigo-400/25 bg-indigo-500/5 dark:border-indigo-400/15" />
      <div className="animate-float-a absolute right-[10%] top-[22%] h-28 w-28 rounded-2xl rotate-12 border border-cyan-500/25 bg-cyan-500/5 dark:border-emerald-400/15" />
    </div>
  )
}
