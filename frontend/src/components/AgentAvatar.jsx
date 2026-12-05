import React from 'react'

export function AgentGuardianAvatar({ size = 48 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className="shrink-0 drop-shadow-sm"
      aria-label="AgentGuard AI Security Avatar"
    >
      <defs>
        <linearGradient id="agShieldGrad" x1="8" y1="6" x2="56" y2="58" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#4F46E5" />
          <stop offset="100%" stopColor="#0EA5E9" />
        </linearGradient>
        <linearGradient id="agVisorGrad" x1="18" y1="26" x2="46" y2="34" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#34D399" />
          <stop offset="100%" stopColor="#22D3EE" />
        </linearGradient>
      </defs>
      {/* Outer Shield */}
      <path
        d="M32 4L10 13V30C10 44.5 19.5 55.8 32 60C44.5 55.8 54 44.5 54 30V13L32 4Z"
        fill="url(#agShieldGrad)"
        stroke="#A5B4FC"
        strokeWidth="2"
      />
      {/* Antenna */}
      <circle cx="32" cy="12" r="2.6" fill="#34D399" />
      <rect x="30.8" y="14" width="2.4" height="4" rx="1.2" fill="#E0E7FF" />
      {/* Agent Head */}
      <rect x="17" y="18" width="30" height="22" rx="7" fill="#0F172A" stroke="#C7D2FE" strokeWidth="1.8" />
      {/* Glowing Visor Eyes */}
      <rect x="21" y="24" width="22" height="9" rx="4.5" fill="#1E293B" />
      <circle cx="26.5" cy="28.5" r="2.6" fill="url(#agVisorGrad)" />
      <circle cx="37.5" cy="28.5" r="2.6" fill="url(#agVisorGrad)" />
      {/* Verified Check Smile / Status Bar */}
      <path
        d="M25.5 46.5L30 51L39 42"
        stroke="#34D399"
        strokeWidth="3.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export function ReviewerAvatar({ name }) {
  const parts = (name || 'U').split(' ').filter(Boolean)
  const initials =
    parts.length >= 2 ? `${parts[0][0]}${parts[1][0]}`.toUpperCase() : (parts[0]?.[0] || 'U').toUpperCase()

  const palette = name?.includes('Vanshika')
    ? 'bg-emerald-600 text-white'
    : name?.includes('Kamakshi')
    ? 'bg-amber-600 text-white'
    : 'bg-indigo-600 text-white'

  return (
    <span
      className={`inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-bold shadow-sm ${palette}`}
      title={name}
    >
      {initials}
    </span>
  )
}
