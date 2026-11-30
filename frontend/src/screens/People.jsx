import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { go } from '../App.jsx'
import { ENROL_SENTENCES, isAgree, isNo, isYes, spell } from '../lang.js'
import { startRecorder } from '../speech.js'
import { Avatar } from '../ui.jsx'
import { smartName } from '../understand.js'
import { useVoice } from '../voice.jsx'

const MIN_SECONDS = 6
const MAX_SECONDS = 15

export default function People({ startAdding }) {
  const v = useVoice()
  const [people, setPeople] = useState([])
  const [step, setStep] = useState(null) // null | name | consent | read | saving | done
  const [name, setName] = useState('')
  const [typed, setTyped] = useState('')
  const [seconds, setSeconds] = useState(0)
  const [level, setLevel] = useState(0)
  const [error, setError] = useState('')
  const recRef = useRef(null)
  const timerRef = useRef(null)

  const load = () => api.people().then(setPeople).catch(() => {})
  useEffect(() => { load() }, [])
  useEffect(() => {
    if (startAdding) startFlow()
    return () => { v.cancelFlow(); clearInterval(timerRef.current); recRef.current?.cancel() }
  }, [startAdding]) // eslint-disable-line react-hooks/exhaustive-deps

  // "Add a person": name -> confirm -> spoken consent -> read 3 sentences -> saved.
  const startFlow = async () => {
    const flow = ++v.flowRef.current
    const alive = () => v.flowRef.current === flow
    setError('')
    setStep('name')
    let person = ''
    for (let attempt = 0; attempt < 2 && !person; attempt++) {
      const ans = await v.ask(attempt ? (p) => p.sayAgain : (p) => p.theirName)
      if (!alive()) return
      const n = await smartName(ans)
      if (!n) continue
      const ok = await v.ask((p) => p.confirmName(n, spell(n)))
      if (!alive()) return
      if (isYes(ok)) person = n
    }
    if (!person) { await v.say((p) => p.useKeyboard); return } // name input stays on screen
    await afterName(person, alive)
  }

  const afterName = async (person, alive = () => true) => {
    setName(person)
    setStep('consent')
    const consent = await v.ask((p) => p.consentEnrol(person))
    if (!alive()) return
    if (!isAgree(consent) || isNo(consent)) {
      await v.say((p) => p.noConsent)
      setStep(null)
      return
    }
    await startReading(person)
  }

  const startReading = async (person) => {
    setStep('read')
    await v.say((p) => p.readSentences)
    try {
      recRef.current = await startRecorder({ onLevel: setLevel })
    } catch (e) { setError(e.message); setStep(null); return }
    const t0 = Date.now()
    timerRef.current = setInterval(() => {
      const s = (Date.now() - t0) / 1000
      setSeconds(s)
      if (s >= MAX_SECONDS) finishReading(person)
    }, 250)
  }

  const finishReading = async (person = name) => {
    if (!recRef.current) return
    clearInterval(timerRef.current)
    const rec = recRef.current
    recRef.current = null
    setStep('saving')
    try {
      const blob = await rec.stop()
      await api.registerPerson(person, blob)
      await load()
      setStep('done')
      await v.say((p) => p.savedVoice(person))
    } catch (e) {
      setError(e.message)
      setStep(null)
    }
    setSeconds(0)
  }

  const remove = async (p) => {
    await api.deletePerson(p.id)
    load()
  }

  const sentences = ENROL_SENTENCES[v.lang] || ENROL_SENTENCES['en-IN']

  return (
    <div className="stack">
      <h1>People</h1>
      <p className="muted">Register a voice once and WhoSaid names that person automatically in every conversation.
        A voice is only saved when the person says “I agree”. Only a voiceprint is kept, not the recording.</p>

      {!step && <button className="btn primary big" onClick={startFlow}>+ Add a person</button>}

      {step && step !== 'done' && (
        <section className="enrol">
          {step === 'name' && (
            <>
              <h2>What's their name?</h2>
              <p className="muted">Say it, or type it.</p>
              <form className="row" onSubmit={(e) => { e.preventDefault(); if (typed.trim()) { v.cancelFlow(); afterName(typed.trim()) } }}>
                <input value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="Name" autoFocus />
                <button className="btn" type="submit">Next</button>
              </form>
            </>
          )}
          {step === 'consent' && (
            <>
              <h2>{name}, do you agree?</h2>
              <p>Say <b>“I agree”</b> to let WhoSaid recognise your voice in future conversations.
                You can delete it any time.</p>
              <div className="row">
                <button className="btn primary" onClick={() => { v.cancelFlow(); startReading(name) }}>{name} agrees</button>
                <button className="btn" onClick={() => { v.cancelFlow(); setStep(null) }}>Cancel</button>
              </div>
            </>
          )}
          {step === 'read' && (
            <>
              <h2>{name}, read these aloud</h2>
              <ol className="sentences">{sentences.map((s, i) => <li key={i}>{s}</li>)}</ol>
              <div className="progress"><span style={{ width: `${Math.min(100, (seconds / 10) * 100)}%` }} /></div>
              <div className="meter small" aria-hidden="true">
                {Array.from({ length: 16 }, (_, i) => <span key={i} style={{ height: `${Math.max(8, level * 100 * (0.6 + 0.4 * Math.sin(i + seconds * 5)))}%` }} />)}
              </div>
              <button className="btn primary" disabled={seconds < MIN_SECONDS} onClick={() => finishReading()}>
                {seconds < MIN_SECONDS ? `Keep reading… ${Math.ceil(MIN_SECONDS - seconds)}` : 'Done'}</button>
            </>
          )}
          {step === 'saving' && <p>Saving {name}'s voice…</p>}
        </section>
      )}
      {step === 'done' && (
        <div className="success">Saved. I'll recognise {name} from now on.
          <div className="row">
            <button className="btn" onClick={() => go('record')}>Record a conversation</button>
            <button className="btn" onClick={() => { setStep(null); setTyped('') }}>Add another</button>
          </div>
        </div>
      )}
      {error && <div className="error">{error}</div>}

      <ul className="list">
        {people.map((p, i) => (
          <li key={p.id} className="list-item">
            <Avatar name={p.name} color={i} size={38} />
            <div className="grow">
              <b>{p.name}</b> {p.is_demo && <span className="badge">demo</span>}
              <div className="small muted">{p.samples} voice sample{p.samples === 1 ? '' : 's'}
                {p.consent_at ? ` · agreed ${new Date(p.consent_at * 1000).toLocaleDateString()}` : ''}</div>
            </div>
            <button className="btn small danger" onClick={() => remove(p)} aria-label={`Delete ${p.name}'s voice`}>Delete</button>
          </li>
        ))}
        {people.length === 0 && <p className="muted">No voices registered yet.</p>}
      </ul>
    </div>
  )
}
