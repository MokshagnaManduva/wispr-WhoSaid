// Small shared pieces: avatars, line icons and the light/dark switch.
import { useEffect, useState } from 'react'
import { flushSync } from 'react-dom'
import { revealFrom } from './motion.js'
import { speakerColor } from './lang.js'

export function initials(name = '') {
  const m = name.match(/^Speaker\s*(\d+)/i)
  if (m) return `S${m[1]}`
  const parts = name.trim().split(/\s+/).filter(Boolean)
  return ((parts[0]?.[0] || '?') + (parts[1]?.[0] || '')).toUpperCase()
}

export function Avatar({ name, color, size = 28, unsure = false }) {
  return (
    <span className={`av ${unsure ? 'unsure' : ''}`} aria-hidden="true"
      style={{ '--c': speakerColor(color), width: size, height: size, fontSize: Math.round(size * 0.38) }}>
      {initials(name)}
    </span>
  )
}

export function AvatarStack({ names = [], colors = [], size = 24, max = 4 }) {
  return (
    <span className="av-stack">
      {names.slice(0, max).map((n, i) => <Avatar key={i} name={n} color={colors[i] ?? i} size={size} />)}
      {names.length > max && <span className="av more" style={{ width: size, height: size }}>+{names.length - max}</span>}
    </span>
  )
}

// Small seeded random numbers, so a name or title always draws the same shape.
export function seeded(str = '') {
  let h = 2166136261
  for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619) }
  return () => { h ^= h << 13; h ^= h >>> 17; h ^= h << 5; return ((h >>> 0) % 10000) / 10000 }
}

// The WhoSaid mark: one sound, three voices.
export function Mark({ size = 26 }) {
  const bars = [[1, 9, 0], [6, 17, 0], [11, 26, 1], [16, 13, 1], [21, 22, 2], [26, 10, 2]]
  return (
    <svg className="mark" width={size} height={size} viewBox="0 0 29 28" aria-hidden="true">
      {bars.map(([x, h, c]) => <rect key={x} x={x} y={14 - h / 2} width="3" height={h} rx="1.5" fill={`var(--spk-${c})`} />)}
    </svg>
  )
}

// A voiceprint: a ring of ticks whose lengths come from the name, so each person has their own shape.
export function Voiceprint({ name = '', color, size = 92, ticks = 56, children, draw = false }) {
  const rnd = seeded(name)
  const r0 = 34, c = 50
  return (
    <span className={`vp ${draw ? 'draw' : ''}`} style={{ '--c': speakerColor(color), width: size, height: size }}>
      <svg viewBox="0 0 100 100" aria-hidden="true">
        {Array.from({ length: ticks }, (_, i) => {
          const a = (i / ticks) * Math.PI * 2 - Math.PI / 2
          const len = 3 + rnd() * 11 * (0.55 + 0.45 * Math.sin(i * 0.9) ** 2)
          return <line key={i} style={{ '--i': i }} x1={c + Math.cos(a) * r0} y1={c + Math.sin(a) * r0}
            x2={c + Math.cos(a) * (r0 + len)} y2={c + Math.sin(a) * (r0 + len)} />
        })}
      </svg>
      <span className="vp-in">{children}</span>
    </span>
  )
}

// A small waveform for a conversation: bar heights come from the title, colours run in turns between its speakers.
export function WaveStrip({ seed = '', colors = [0], bars = 36 }) {
  const rnd = seeded(seed)
  let who = 0, left = 0
  return (
    <svg className="wstrip" viewBox={`0 0 ${bars * 4} 24`} preserveAspectRatio="none" aria-hidden="true">
      {Array.from({ length: bars }, (_, i) => {
        if (left-- <= 0) { who = Math.floor(rnd() * colors.length); left = 2 + Math.floor(rnd() * 5) }
        const h = 4 + rnd() * 18
        return <rect key={i} x={i * 4 + 0.75} y={12 - h / 2} width="2.5" height={h} rx="1.25" fill={speakerColor(colors[who] ?? who)} />
      })}
    </svg>
  )
}

const PATHS = {
  list: <><path d="M8 6h13M8 12h13M8 18h13" /><circle cx="3.5" cy="6" r="1" /><circle cx="3.5" cy="12" r="1" /><circle cx="3.5" cy="18" r="1" /></>,
  mic: <><rect x="9" y="2" width="6" height="12" rx="3" /><path d="M5 10a7 7 0 0 0 14 0" /><path d="M12 17v5" /></>,
  people: <><circle cx="9" cy="8" r="4" /><path d="M2 21a7 7 0 0 1 14 0" /><path d="M16 4a4 4 0 0 1 0 8M22 21a7 7 0 0 0-4-6.3" /></>,
  settings: <><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" /></>,
  plus: <path d="M12 5v14M5 12h14" />,
  upload: <><path d="M12 16V4M7 9l5-5 5 5" /><path d="M4 16v4h16v-4" /></>,
  play: <path d="M7 4.5v15l12-7.5z" fill="currentColor" stroke="none" />,
  search: <><circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" /></>,
  whatsapp: <path d="M20 11.6A8.4 8.4 0 0 1 7.6 19L3.5 20.5 5 16.6A8.4 8.4 0 1 1 20 11.6Z M9 8.5c0 3.4 2.6 6.5 6.5 6.5l1-1.5-2-1-1 .8a5 5 0 0 1-2.8-2.8l.8-1-1-2Z" />,
  copy: <><rect x="9" y="9" width="11" height="11" rx="2" /><path d="M5 15V5a1 1 0 0 1 1-1h9" /></>,
  wave: <path d="M3 12h2M7 8v8M11 5v14M15 9v6M19 7v10M21 12h0" />,
  doc: <><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8Z" /><path d="M14 3v5h5M9 13h6M9 17h6" /></>,
  download: <path d="M12 4v11m0 0-4-4m4 4 4-4M5 20h14" />,
  print: <><path d="M7 9V4h10v5" /><rect x="4" y="9" width="16" height="8" rx="2" /><path d="M7 14h10v6H7Z" /></>,
  share: <><circle cx="18" cy="5" r="3" /><circle cx="6" cy="12" r="3" /><circle cx="18" cy="19" r="3" /><path d="m8.6 13.5 6.8 4M15.4 6.5l-6.8 4" /></>,
  trash: <><path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14" /></>,
  globe: <><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18" /></>,
  sparkle: <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" />,
  chev: <path d="m9 6 6 6-6 6" />,
  check: <path d="m5 12.5 4.5 4.5L19 7" />,
  close: <path d="M6 6l12 12M18 6 6 18" />,
  tasks: <><circle cx="6" cy="7" r="2.2" /><path d="M11 7h9M11 17h9" /><path d="m4 17 1.6 1.6L8.5 15.5" /></>,
  back: <path d="m15 6-6 6 6 6" />,
  pause: <><rect x="6" y="4.5" width="4" height="15" rx="1" fill="currentColor" stroke="none" /><rect x="14" y="4.5" width="4" height="15" rx="1" fill="currentColor" stroke="none" /></>,
  pencil: <><path d="M4 20h4L19 9l-4-4L4 16z" /><path d="m13.5 6.5 4 4" /></>,
  undo: <><path d="M9 14 4 9l5-5" /><path d="M4 9h11a5 5 0 0 1 0 10h-3" /></>,
  swap: <><path d="M7 4 3 8l4 4" /><path d="M3 8h14" /><path d="m17 20 4-4-4-4" /><path d="M21 16H7" /></>,
  subtitles: <><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M7 13h4M14 13h3M7 16h10" /></>,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>,
  ear: <path d="M3 12h2M7 8v8M11 5v14M15 9v6M19 7v10" />,
  moon: <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />,
}

export function Icon({ name, size = 18 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="icon">
      {PATHS[name]}
    </svg>
  )
}

// Light/dark switch. The choice is saved; until someone picks, the system setting is used (see index.html).
export function ThemeToggle({ withLabel = false }) {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme || 'light')
  const next = theme === 'dark' ? 'light' : 'dark'
  // The sidebar and the phone top bar each have a switch; keep both icons in step.
  useEffect(() => {
    const sync = () => setTheme(document.documentElement.dataset.theme)
    window.addEventListener('whosaid-theme', sync)
    return () => window.removeEventListener('whosaid-theme', sync)
  }, [])
  // The new theme grows as a circle out of the button that was pressed.
  const flip = (e) => {
    const b = e.currentTarget.getBoundingClientRect()
    const x = e.detail ? e.clientX : b.left + b.width / 2, y = e.detail ? e.clientY : b.top + b.height / 2
    revealFrom(x, y, () => flushSync(apply))
  }
  const apply = () => {
    document.documentElement.dataset.theme = next
    document.querySelectorAll('meta[name="theme-color"]').forEach((m) => { m.content = next === 'dark' ? '#0b0c0e' : '#f5f5f6' })
    try { localStorage.setItem('whosaid.theme', next) } catch { /* private mode */ }
    setTheme(next)
    window.dispatchEvent(new Event('whosaid-theme'))
  }
  return (
    <button type="button" className={`theme-btn ${withLabel ? 'ico' : ''}`} onClick={flip} aria-label={`Switch to ${next} mode`}>
      <Icon name={theme === 'dark' ? 'sun' : 'moon'} size={withLabel ? 20 : 17} />
      {withLabel && <span className="lbl" aria-hidden="true">{theme === 'dark' ? 'Light mode' : 'Dark mode'}</span>}
    </button>
  )
}
