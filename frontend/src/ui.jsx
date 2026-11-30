// Small shared pieces: avatars, line icons and the light/dark switch.
import { useEffect, useState } from 'react'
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

const PATHS = {
  list: <><path d="M8 6h13M8 12h13M8 18h13" /><circle cx="3.5" cy="6" r="1" /><circle cx="3.5" cy="12" r="1" /><circle cx="3.5" cy="18" r="1" /></>,
  people: <><circle cx="9" cy="8" r="4" /><path d="M2 21a7 7 0 0 1 14 0" /><path d="M16 4a4 4 0 0 1 0 8M22 21a7 7 0 0 0-4-6.3" /></>,
  settings: <><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" /></>,
  plus: <path d="M12 5v14M5 12h14" />,
  upload: <><path d="M12 16V4M7 9l5-5 5 5" /><path d="M4 16v4h16v-4" /></>,
  play: <path d="M7 4.5v15l12-7.5z" fill="currentColor" stroke="none" />,
  search: <><circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" /></>,
  share: <><circle cx="18" cy="5" r="3" /><circle cx="6" cy="12" r="3" /><circle cx="18" cy="19" r="3" /><path d="m8.6 13.5 6.8 4M15.4 6.5l-6.8 4" /></>,
  trash: <><path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14" /></>,
  globe: <><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18" /></>,
  sparkle: <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" />,
  chev: <path d="m9 6 6 6-6 6" />,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>,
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
export function ThemeToggle() {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme || 'light')
  const next = theme === 'dark' ? 'light' : 'dark'
  // The sidebar and the phone top bar each have a switch; keep both icons in step.
  useEffect(() => {
    const sync = () => setTheme(document.documentElement.dataset.theme)
    window.addEventListener('whosaid-theme', sync)
    return () => window.removeEventListener('whosaid-theme', sync)
  }, [])
  const flip = () => {
    document.documentElement.dataset.theme = next
    document.querySelectorAll('meta[name="theme-color"]').forEach((m) => { m.content = next === 'dark' ? '#000000' : '#f4f4f5' })
    try { localStorage.setItem('whosaid.theme', next) } catch { /* private mode */ }
    setTheme(next)
    window.dispatchEvent(new Event('whosaid-theme'))
  }
  return (
    <button type="button" className="theme-btn" onClick={flip} aria-label={`Switch to ${next} mode`} title={`Switch to ${next} mode`}>
      <Icon name={theme === 'dark' ? 'sun' : 'moon'} size={17} />
    </button>
  )
}

// Shown in the browser-only demo build for things that need the server (recording, uploads, new voices).
export function FullAppOnly({ what = 'This' }) {
  return (
    <div className="stack">
      <h1>{what} needs the full app</h1>
      <div className="note">
        This online version runs the four demos in your browser, with no server. {what} uses WhoSaid's voice
        models on a server. Run the full app on your computer with one command:
        <pre><code>git clone https://github.com/MokshagnaManduva/wispr-WhoSaid{'\n'}cd wispr-WhoSaid{'\n'}docker compose up --build</code></pre>
        Then open <code>http://localhost:3000</code>.
      </div>
      <a className="btn primary" href="#/home">Try a demo instead</a>
    </div>
  )
}
