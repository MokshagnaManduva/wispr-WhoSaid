import { Fragment, useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { go } from '../App.jsx'
import { ENROL_SENTENCES, fmtLong, prompts, spell } from '../lang.js'
import { startRecorder } from '../speech.js'
import { Icon, Voiceprint, initials } from '../ui.jsx'
import Scope from '../Scope.jsx'
import { forgetPeople } from '../understand.js'
import { useVoice } from '../voice.jsx'

const MIN_SECONDS = 6
const MAX_SECONDS = 15

export default function People({ startAdding, asMe = false }) {
  const v = useVoice()
  const [people, setPeople] = useState([])
  // "Who are you?": the same registration, marked as the main user. A ref too, for the reading timer's callback.
  const [isMe, setIsMeState] = useState(asMe)
  const meRef = useRef(asMe)
  const setIsMe = (x) => { meRef.current = x; setIsMeState(x) }
  const [step, setStep] = useState(null) // null | name | read | saving | done
  const [name, setName] = useState('')
  const [typed, setTyped] = useState('')
  const [seconds, setSeconds] = useState(0)
  const [level, setLevel] = useState(0)
  const [error, setError] = useState('')
  const [confirming, setConfirming] = useState(null) // person id whose Delete is asking first
  const recRef = useRef(null)
  const timerRef = useRef(null)
  const consented = useRef(false)

  const load = () => api.people().then(setPeople).catch(() => {})
  useEffect(() => { load() }, [])
  useEffect(() => {
    if (startAdding) startFlow(asMe)
    return () => { v.cancelFlow(); clearInterval(timerRef.current); recRef.current?.cancel() }
  }, [startAdding, asMe]) // eslint-disable-line react-hooks/exhaustive-deps

  // "Add a person": name -> confirm -> read 3 sentences -> saved.
  const startFlow = async (me = false) => {
    const flow = v.startFlow()
    const { alive } = flow
    setError('')
    setIsMe(me)
    setStep('name')
    let person = ''
    let given = null
    let denied = false // the name was turned down: ask what it is then, not "say it again"
    try {
      for (let attempt = 0; attempt < 2 && !person; attempt++) {
        const ans = given || await v.ask(attempt ? (p) => (denied ? (me ? p.whoAreYou : p.theirName) : p.sayAgain) : (p) => (me ? p.whoAreYou : p.theirName), { expect: 'name' })
        given = null
        if (!alive()) return
        if (ans.intent === 'cancel' || ans.intent === 'skip') { setStep(null); return } // "cancel", "never mind"
        if (ans.intent === 'silence') break
        const n = ans.intent === 'name' ? ans.name : ''
        if (!n) continue
        const ok = await v.ask((p) => p.confirmName(n, spell(n)), { expect: 'yesno' })
        if (!alive()) return
        if (ok.intent === 'cancel') { setStep(null); return }
        if (ok.intent === 'yes') person = n
        else if (ok.name && ok.name !== n) { given = { intent: 'name', name: ok.name }; attempt -= 1 } // "no, it's Priya"
        else denied = ok.intent === 'no'
      }
    } finally { flow.end() }
    if (!person) { if (alive()) await v.say((p) => p.useKeyboard); return } // name input stays on screen
    await afterName(person, alive)
  }

  // Consent before any recording: the person says "I agree" (or taps the button). A no stops here;
  // silence leaves the buttons on screen.
  const afterName = async (person, alive = () => true) => {
    setName(person)
    if (!alive()) return
    setStep('consent')
    const flow = v.startFlow()
    let ans
    try { ans = await v.ask((p) => p.consentEnrol(person), { expect: 'consent', timeoutMs: 6000 }) } finally { flow.end() }
    if (!flow.alive()) return // answered with a button, or left
    if (ans.intent === 'agree') await decide(person, true)
    else if (ans.intent === 'no' || ans.intent === 'cancel') await decide(person, false)
    // Silence, or words that are not a clear yes: the buttons stay on screen, and the question stays open for
    // a mic tap and "I agree" (or "no").
    else v.expectNext({
      expect: 'consent',
      asked: prompts(v.lang).consentEnrol(person),
      onAnswer: (a) => decide(person, a.intent === 'agree'),
    })
  }

  const decide = async (person, agreed) => {
    v.cancelFlow()
    v.clearExpect()
    consented.current = agreed
    if (!agreed) { setStep(null); await v.say((p) => p.noConsent); return }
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
      const saved = await api.registerPerson(person, blob, consented.current, sentences.join(' '), ENROL_SENTENCES[v.lang] ? v.lang : 'en-IN')
      forgetPeople()
      const me = meRef.current && saved?.id
      if (me) await api.setMe(saved.id)
      await load()
      setStep('done')
      await v.say((p) => (me ? p.savedYou(person) : p.savedVoice(person)))
    } catch (e) {
      if (e.code === 'too_noisy' || e.code === 'not_read') {
        // Refused: too noisy for a good voiceprint, or the sentences were not heard being read (nobody spoke, or
        // only the room did). The reading step comes back to try again.
        setSeconds(0)
        setStep(e.code === 'not_read' ? 'notread' : 'noisy')
        await v.say((p) => (e.code === 'not_read' ? p.notReadEnrol : p.tooNoisyEnrol))
        return
      }
      setError(e.message)
      setStep(null)
      if (e.status === 409) await v.say(e.message) // "This voice is already saved as …"
    }
    setSeconds(0)
  }

  // Delete asks first, and whether their name should also leave the old conversations.
  const remove = async (p, keepNames) => {
    setConfirming(null)
    try { await api.deletePerson(p.id, keepNames) } catch (e) { setError(e.message) }
    load()
  }

  const sentences = ENROL_SENTENCES[v.lang] || ENROL_SENTENCES['en-IN']

  return (
    <div className="stack">
      <h1>People</h1>
      <p className="muted">Everyone you've named, across all your conversations. Save someone's voice once and WhoSaid
        names them automatically from then on.</p>

      {!step && <button className="btn primary big" onClick={() => startFlow(false)}>+ Add a person</button>}

      {step && step !== 'done' && (
        <section className="enrol">
          {step === 'name' && (
            <>
              <h2>{isMe ? 'Who are you?' : "What's their name?"}</h2>
              <p className="muted">Say it, or type it.</p>
              <form className="row" onSubmit={(e) => { e.preventDefault(); if (typed.trim()) { v.cancelFlow(); afterName(typed.trim()) } }}>
                <input value={typed} onChange={(e) => setTyped(e.target.value)} placeholder={isMe ? 'Your name' : 'Name'} autoFocus />
                <button className="btn" type="submit">Next</button>
              </form>
              <label className="toggle">
                <input type="checkbox" checked={isMe} onChange={(e) => setIsMe(e.target.checked)} />
                This is me (my promises can go into my calendar)
              </label>
            </>
          )}
          {step === 'consent' && (
            <>
              <h2>Does {name} agree?</h2>
              <p className="muted">{prompts(v.lang).consentEnrol(name)} Only a voiceprint is kept, never the recording,
                and it can be deleted at any time.</p>
              <div className="row">
                <button className="btn primary" onClick={() => decide(name, true)}>{name} agrees</button>
                <button className="btn" onClick={() => decide(name, false)}>Don't save a voice</button>
              </div>
            </>
          )}
          {step === 'read' && (
            <>
              <h2>{name}, read these aloud</h2>
              <ol className="sentences">{sentences.map((s, i) => <li key={i}>{s}</li>)}</ol>
              <div className="progress"><span style={{ width: `${Math.min(100, (seconds / 10) * 100)}%` }} /></div>
              <Scope level={level} live height={64} />
              <button className="btn primary" disabled={seconds < MIN_SECONDS} onClick={() => finishReading()}>
                {seconds < MIN_SECONDS ? `Keep reading… ${Math.ceil(MIN_SECONDS - seconds)}` : 'Done'}</button>
            </>
          )}
          {step === 'saving' && <p>Saving {name}'s voice…</p>}
          {(step === 'noisy' || step === 'notread') && (
            <>
              <div className="note" role="alert">{step === 'notread' ? prompts(v.lang).notReadEnrol : prompts(v.lang).tooNoisyEnrol}</div>
              <div className="row">
                <button className="btn primary" onClick={() => startReading(name)}>Try again</button>
                <button className="btn" onClick={() => setStep(null)}>Cancel</button>
              </div>
            </>
          )}
        </section>
      )}
      {step === 'done' && (
        <div className="success">{isMe ? `Saved. You are ${name}, and I'll recognise your voice from now on.` : `Saved. I'll recognise ${name} from now on.`}
          <div className="row">
            <button className="btn" onClick={() => go('record')}>Record a conversation</button>
            <button className="btn" onClick={() => { setStep(null); setTyped(''); setIsMe(false) }}>Add another</button>
          </div>
        </div>
      )}
      {error && <div className="error">{error}</div>}

      <ul className="list people-list">
        {people.map((p) => (
          <Fragment key={p.id}>
          <li className="list-item">
            <a className="person-row" href={`#/person/${p.id}`}>
              <Voiceprint name={p.name} color={p.id % 12} size={58} ticks={40}>{initials(p.name)}</Voiceprint>
              <div className="grow">
                <b>{p.name}</b>{p.is_owner && <span className="you-tag">you</span>} {p.is_demo && <span className="badge">demo</span>}
                <div className="small muted">
                  {p.voice_saved ? `Voice saved (${p.samples} sample${p.samples === 1 ? '' : 's'})` : 'Name only, voice not saved'}.
                  {' '}{p.conversations} conversation{p.conversations === 1 ? '' : 's'}{p.talk_seconds ? `, ${fmtLong(p.talk_seconds)} talking` : ''}
                  {p.open_tasks ? `, ${p.open_tasks} open promise${p.open_tasks === 1 ? '' : 's'}` : ''}.
                </div>
              </div>
              <Icon name="chev" size={16} />
            </a>
            <button className={`btn small danger ${confirming === p.id ? 'sure' : ''}`} aria-expanded={confirming === p.id}
              onClick={() => setConfirming(confirming === p.id ? null : p.id)}
              aria-label={p.voice_saved ? `Delete ${p.name} and their saved voice` : `Delete ${p.name}`}>Delete</button>
          </li>
          {confirming === p.id && (
            <li className="note row" role="alertdialog" aria-label={`Delete ${p.name}?`}>
              <span className="grow">
                Delete {p.name}{p.voice_saved ? ' and their saved voice' : ''}?
                {p.conversations > 0 && ` Also remove the name from ${p.conversations} conversation${p.conversations === 1 ? '' : 's'}? Those voices go back to “Speaker 1, 2…”. Their voice is erased either way.`}
              </span>
              <button className="btn small danger sure" onClick={() => remove(p, false)} autoFocus>
                {p.conversations > 0 ? 'Yes, remove it everywhere' : 'Delete'}</button>
              {p.conversations > 0 && <button className="btn small" onClick={() => remove(p, true)}>Keep the name there</button>}
              <button className="btn small" onClick={() => setConfirming(null)}>Cancel</button>
            </li>
          )}
          </Fragment>
        ))}
        {people.length === 0 && <p className="muted">Nobody yet. Add a person to save their voice, or name voices after a recording.</p>}
      </ul>
    </div>
  )
}
