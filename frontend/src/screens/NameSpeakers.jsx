import { useEffect, useRef, useState } from 'react'
import { api, playUrl, stopAudio } from '../api.js'
import { go } from '../App.jsx'
import { speakerColor, isAgree, isNo, isSkip, isYes, spell } from '../lang.js'
import { Avatar, Icon } from '../ui.jsx'
import { smartName } from '../understand.js'
import { useVoice } from '../voice.jsx'

const needsName = (s) => s.status === 'unknown' || s.status === 'maybe'

export default function NameSpeakers({ id, auto }) {
  const v = useVoice()
  const [rec, setRec] = useState(null)
  const [current, setCurrent] = useState(null) // speaker id being named by voice
  const [typing, setTyping] = useState({})     // speaker id -> typed name
  const [running, setRunning] = useState(false)
  const started = useRef(false)

  const load = async () => {
    const r = await api.recording(id)
    setRec(r)
    return r
  }

  useEffect(() => {
    load().then((r) => {
      if (auto && !started.current && r.speakers.some(needsName)) { started.current = true; runFlow(r) }
    })
    return () => { v.cancelFlow(); stopAudio() }
  }, [id]) // eslint-disable-line react-hooks/exhaustive-deps

  const play = (s) => playUrl(api.clipUrl(id, s.clip_start, s.clip_end))

  // Guided voice flow: for each unnamed voice, play a clip, ask who it is, confirm, offer to save.
  const runFlow = async (r) => {
    const flow = ++v.flowRef.current
    const alive = () => v.flowRef.current === flow
    setRunning(true)
    try {
      for (const s of r.speakers.filter(needsName)) {
        if (!alive()) return
        setCurrent(s.id)
        document.getElementById(`sp-${s.id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
        await play(s)
        if (!alive()) return
        if (s.status === 'maybe' && s.suggested_name) {
          const ans = await v.ask((p) => p.isThis(s.suggested_name))
          if (!alive()) return
          if (isYes(ans)) { await api.confirmSpeaker(s.id, true); await load(); continue }
          if (isNo(ans)) { await api.confirmSpeaker(s.id, false) } // fall through to "who is this?"
        }
        await nameByVoice(s, alive)
        await load()
      }
      if (!alive()) return
      setCurrent(null)
      await v.say((p) => p.allNamed)
      if (alive()) go(`results/${id}`)
    } finally {
      if (alive()) setRunning(false)
    }
  }

  const nameByVoice = async (s, alive) => {
    for (let attempt = 0; attempt < 2; attempt++) {
      const ans = await v.ask(attempt === 0 ? (p) => p.whoIsThis : (p) => p.sayAgain)
      if (!alive()) return
      if (!ans || isSkip(ans)) {
        await api.skipSpeaker(s.id)
        await v.say((p) => p.skipped(s.label))
        return
      }
      const name = await smartName(ans)
      if (!name) continue
      // Already someone in this conversation? Then these are the same person: merge.
      const fresh = await api.recording(id)
      const same = fresh.speakers.find((o) => o.id !== s.id && o.label.toLowerCase() === name.toLowerCase())
      const ok = await v.ask((p) => p.confirmName(name, spell(name)))
      if (!alive()) return
      if (!isYes(ok)) continue
      if (same) {
        await api.mergeSpeaker(s.id, same.id)
        await v.say((p) => p.merged(name))
        return
      }
      await api.nameSpeaker(s.id, name, false)
      await load()
      const consent = await v.ask((p) => p.saveVoice(name))
      if (!alive()) return
      if (isAgree(consent) && !isNo(consent)) {
        await api.nameSpeaker(s.id, name, true)
        await v.say((p) => p.savedVoice(name))
      } else {
        await v.say((p) => p.notSaved)
      }
      return
    }
    // Two misses: fall back to the keyboard for this speaker.
    await v.say((p) => p.useKeyboard)
    setTyping((t) => ({ ...t, [s.id]: t[s.id] ?? '' }))
    document.getElementById(`type-${s.id}`)?.focus()
  }

  const typeName = async (s, save) => {
    const name = (typing[s.id] || '').trim()
    if (!name) return
    await api.nameSpeaker(s.id, name, save)
    setTyping((t) => { const n = { ...t }; delete n[s.id]; return n })
    await load()
  }

  if (!rec) return <div className="spinner" />
  const todo = rec.speakers.filter(needsName)

  return (
    <div className="stack">
      <h1>Name the voices</h1>
      <p className="muted">I found {rec.speakers.length} voices. Play each one and say who it is — in any language:
        “This is Ramesh”, “Ye Ramesh hai”, “Idi Ramesh”.</p>
      <div className="row">
        {!running && todo.length > 0 && (
          <button className="btn primary" onClick={() => runFlow(rec)}>Name them by voice</button>
        )}
        {running && <button className="btn" onClick={() => { v.cancelFlow(); setRunning(false); setCurrent(null) }}>Pause</button>}
        <button className="btn" onClick={() => { v.cancelFlow(); go(`results/${id}`) }}>
          {todo.length ? 'Skip to transcript' : 'See transcript'}
        </button>
      </div>

      <ul className="speakers">
        {rec.speakers.map((s) => (
          <li key={s.id} id={`sp-${s.id}`} className={`speaker-card ${current === s.id ? 'current' : ''}`}
            style={{ '--c': speakerColor(s.color) }}>
            <div className="speaker-head">
              <Avatar name={s.label} color={s.color} size={42} unsure={needsName(s)} />
              <div className="grow">
                <b>{s.label}</b>
                <div className="small muted">
                  {s.status === 'known' && `Recognised automatically (${Math.round(s.match_score * 100)}% match)`}
                  {s.status === 'maybe' && `Might be ${s.suggested_name} — please confirm`}
                  {s.status === 'unknown' && 'New voice'}
                  {s.status === 'named' && (s.person_id ? 'Named · voice saved' : 'Named')}
                  {s.status === 'skipped' && 'Skipped'}
                  {' · '}{Math.round(s.speech_seconds)}s of speech
                </div>
              </div>
              <button className="play" onClick={() => play(s)} aria-label={`Play ${s.label}`}><Icon name="play" size={16} /></button>
            </div>
            {s.status === 'maybe' && (
              <div className="row">
                <button className="btn" onClick={async () => { await api.confirmSpeaker(s.id, true); load() }}>
                  Yes, {s.suggested_name}</button>
                <button className="btn" onClick={async () => { await api.confirmSpeaker(s.id, false); load() }}>No</button>
              </div>
            )}
            {needsName(s) && (
              <form className="row" onSubmit={(e) => { e.preventDefault(); typeName(s, false) }}>
                <input id={`type-${s.id}`} placeholder="Or type a name" value={typing[s.id] || ''}
                  onChange={(e) => setTyping((t) => ({ ...t, [s.id]: e.target.value }))} />
                <button className="btn" type="submit">Save</button>
                <button className="btn" type="button" title="Only with their permission"
                  onClick={() => typeName(s, true)}>Save + remember voice</button>
              </form>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}
