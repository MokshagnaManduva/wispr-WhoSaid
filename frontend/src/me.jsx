// The main user ("you") and their calendar. No account: a dated promise opens a prefilled Google Calendar
// page (Android, desktop) or a one-event .ics that Calendar opens (iPhone, iPad). Nothing is added without a tap.
import { useEffect, useState } from 'react'
import { api } from './api.js'
import { go } from './App.jsx'

// iPhone and iPad (iPadOS reports itself as a Mac with touch).
export const isAppleMobile = () => /iPad|iPhone|iPod/.test(navigator.userAgent)
  || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)

export function useMe() {
  const [state, setState] = useState(null) // { me, suggestion }
  const reload = () => api.me().then(setState).catch(() => setState({ me: null, suggestion: null }))
  useEffect(() => { reload() }, [])
  return [state, reload]
}

// "Sat 19 Dec" (+ time) from YYYY-MM-DD and HH:MM, read as a calendar day (no time-zone shift).
export function fmtDue(t) {
  if (!t.due_date) return ''
  const [y, m, d] = t.due_date.split('-').map(Number)
  const date = new Date(y, m - 1, d)
  const sameYear = y === new Date().getFullYear()
  let s = date.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short', year: sameYear ? undefined : 'numeric' })
  if (t.due_time) {
    const [h, min] = t.due_time.split(':').map(Number)
    s += `, ${new Date(y, m - 1, d, h, min).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })}`
  }
  if (t.repeats && t.repeat_until) {
    const [uy, um, ud] = t.repeat_until.split('-').map(Number)
    s += ` – ${new Date(uy, um - 1, ud).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}, ${t.repeats}`
  }
  return s
}

// One dated promise -> the user's calendar. Only shown for promises with a clear date.
export function CalendarLink({ task }) {
  if (!task.calendar) return null
  const apple = isAppleMobile()
  return (
    <a className="cal-link" href={apple ? task.calendar.ics : task.calendar.google}
      target={apple ? undefined : '_blank'} rel="noopener noreferrer"
      title={`Opens your calendar with “${task.calendar.title}” filled in, the words it came from and a link back. Check it, then save.`}>
      + Add to calendar</a>
  )
}

// "Who are you?": register your voice (the usual flow, marked as you) or pick yourself from People.
// The app may suggest whoever is in most conversations, but it asks and never assumes.
export function WhoAreYou({ state, onChange, onDismiss, title = 'Who are you?' }) {
  const [people, setPeople] = useState(null)
  const [busy, setBusy] = useState(false)
  const choose = async (id) => {
    setBusy(true)
    try { onChange?.(await api.setMe(id)) } finally { setBusy(false) }
  }
  const s = state?.suggestion
  return (
    <div className="card who-you">
      <b>{title}</b>
      <span>Tell WhoSaid which voice is yours. Promises you make, and promises made to you, are then marked
        “You”, and the ones with a clear date can go into your calendar.</span>
      {s && (
        <span className="row">
          Is this you? <b>{s.name}</b> is in {s.conversations} of your conversations.
          <button className="btn small primary" disabled={busy} onClick={() => choose(s.id)}>Yes, that's me</button>
        </span>
      )}
      <span className="row">
        <button className="btn small" onClick={() => go('people/0/me')}>Register my voice</button>
        {people === null
          ? <button className="btn small" onClick={() => api.people().then(setPeople).catch(() => setPeople([]))}>I'm already in People</button>
          : (
            <select aria-label="Pick yourself" defaultValue="" disabled={busy}
              onChange={(e) => e.target.value && choose(Number(e.target.value))}>
              <option value="" disabled>{people.length ? 'Pick yourself…' : 'Nobody in People yet'}</option>
              {people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          )}
        {onDismiss && <button className="btn small" onClick={onDismiss}>Not now</button>}
      </span>
    </div>
  )
}

// Settings: who you are, change it, or clear it.
export function YouSettings() {
  const [state, reload] = useMe()
  const [changing, setChanging] = useState(false)
  if (!state) return null
  return (
    <section>
      <h2>You</h2>
      {state.me && !changing ? (
        <>
          <p className="muted">You are <a href={`#/person/${state.me.id}`}><b>{state.me.name}</b></a>
            {state.me.voice_saved ? ' (voice saved)' : ' (name only: save your voice when naming yourself, or register it)'}.
            Promises you make and promises made to you are marked “You”; the ones with a clear date can go into your calendar.</p>
          <div className="row">
            <button className="btn small" onClick={() => setChanging(true)}>Change</button>
            <button className="btn small" onClick={async () => { await api.setMe(null); reload() }}>That's not me</button>
          </div>
        </>
      ) : (
        <WhoAreYou state={state} title={state.me ? 'Who are you?' : 'Who are you? Not set yet.'}
          onChange={() => { setChanging(false); reload() }} onDismiss={state.me ? () => setChanging(false) : undefined} />
      )}
    </section>
  )
}

// Shown once on Home until answered or dismissed.
export function FirstRunWhoAreYou() {
  const [state, reload] = useMe()
  const [hidden, setHidden] = useState(() => localStorage.getItem('whosaid.meAsked') === '1')
  if (hidden || !state || state.me) return null
  const dismiss = () => { localStorage.setItem('whosaid.meAsked', '1'); setHidden(true) }
  return <WhoAreYou state={state} onChange={() => { dismiss(); reload() }} onDismiss={dismiss} />
}
