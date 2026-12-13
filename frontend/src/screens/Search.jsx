// Search every line of every conversation (any language), or ask a question about all of them.
import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { fmtDay, fmtLong } from '../lang.js'
import { AskAll, LineCard, personColor } from '../memory.jsx'
import { Avatar, Icon } from '../ui.jsx'

const KEY = 'whosaid.search'

export default function Search() {
  const [q, setQ] = useState(() => { try { return sessionStorage.getItem(KEY) || '' } catch { return '' } })
  const [res, setRes] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const input = useRef(null)

  useEffect(() => { input.current?.focus() }, [])
  useEffect(() => {
    try { sessionStorage.setItem(KEY, q) } catch { /* private mode */ }
    if (!q.trim()) { setRes(null); return }
    setBusy(true)
    const t = setTimeout(() => {
      api.search(q.trim()).then((r) => { setRes(r); setError('') }).catch((e) => setError(e.message)).finally(() => setBusy(false))
    }, 220)
    return () => clearTimeout(t)
  }, [q])

  const nothing = res && !res.count && !res.conversations.length && !res.people.length

  return (
    <div className="find">
      <header>
        <h1>Search</h1>
        <p className="muted">Find who said something, in any conversation and any language.</p>
      </header>
      <label className="search big">
        <Icon name="search" size={20} />
        <input ref={input} value={q} onChange={(e) => setQ(e.target.value)} placeholder="demo, रिपोर्ट, Friday…"
          aria-label="Search every conversation" />
        {busy && <span className="small shimmer">Searching…</span>}
      </label>

      <AskAll voice title="Ask about all your conversations" placeholder="Who promised to send the report?"
        hint="Ask by voice or type, in any language. The answer names who said it and plays the clip." />

      {error && <div className="error">{error}</div>}
      {nothing && <p className="muted empty">Nothing matches “{res.query}”. Try another word, or ask a question above.</p>}

      {res?.people.length > 0 && (
        <section className="card">
          <h2>People</h2>
          <div className="chips">
            {res.people.map((p) => (
              <a key={p.id} className="chip" href={`#/person/${p.id}`} style={{ '--c': personColor(p.id) }}>
                <Avatar name={p.name} color={p.id % 12} size={22} />{p.name}</a>
            ))}
          </div>
        </section>
      )}
      {res?.conversations.length > 0 && (
        <section className="card">
          <h2>Conversations</h2>
          <ul className="p-convs">
            {res.conversations.map((c) => (
              <li key={c.id}><a href={`#/results/${c.id}`}>
                <span className="grow ellipsis"><b>{c.title}</b></span>
                <span className="muted small nowrap">{fmtDay(c.created_at)}, {fmtLong(c.duration)}</span></a></li>
            ))}
          </ul>
        </section>
      )}
      {res?.count > 0 && (
        <section className="said">
          <h2>{res.count} line{res.count === 1 ? '' : 's'}</h2>
          {res.groups.map((g) => (
            <div key={g.recording_id} className="said-group">
              <h3><a href={`#/results/${g.recording_id}`}>{g.title}</a> <span className="muted small">{fmtDay(g.created_at)}</span></h3>
              <ul className="mlines">{g.lines.map((ln) => <LineCard key={ln.id} hl line={{ ...ln, recording_id: g.recording_id }} />)}</ul>
            </div>
          ))}
        </section>
      )}
    </div>
  )
}
