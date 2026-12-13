import { useEffect, useRef, useState } from 'react'
import { api, playUrl, stopAudio } from '../api.js'
import { go } from '../App.jsx'
import { fixNameByVoice } from '../fixname.js'
import { speakerColor, prompts, spell } from '../lang.js'
import { Icon, Voiceprint, initials } from '../ui.jsx'
import { forgetPeople } from '../understand.js'
import { useVoice, useVoiceHandler } from '../voice.jsx'

const needsName = (s) => s.status === 'unknown' || s.status === 'maybe'

export default function NameSpeakers({ id, auto }) {
  const v = useVoice()
  const [rec, setRec] = useState(null)
  const [current, setCurrent] = useState(null) // speaker id being named by voice
  const [typing, setTyping] = useState({})     // speaker id -> typed name
  const [running, setRunning] = useState(false)
  const [remember, setRemember] = useState({}) // speaker id -> "Remember this voice" ticked (off by default)
  const [fixing, setFixing] = useState(null)   // { id, name, error } while fixing a name's spelling
  const started = useRef(false)
  const [loadError, setLoadError] = useState('')
  const lastRun = useRef(0) // the flow id of the newest guided run

  const load = async () => {
    const r = await api.recording(id)
    setRec(r)
    return r
  }

  useEffect(() => {
    load().then((r) => {
      if (auto && !started.current && r.speakers.some(needsName)) { started.current = true; runFlow(r) }
    }).catch((e) => setLoadError(e.message))
    return () => { v.cancelFlow(); v.clearExpect(); v.setContext(null); stopAudio() }
  }, [id]) // eslint-disable-line react-hooks/exhaustive-deps

  // The voices on screen, for understanding "Speaker 2 is Ramesh" or a name already used here.
  useEffect(() => {
    if (rec) v.setContext({ speakers: rec.speakers.map((s) => s.label), naming: rec.speakers.some(needsName) })
  }, [rec]) // eslint-disable-line react-hooks/exhaustive-deps

  const play = (s) => playUrl(api.clipUrl(id, s.clip_start, s.clip_end))

  // After a pause the question still stands: a tap and a name ("that would be Mokshagna", "skip") carries on.
  const waitForName = (r) => v.expectNext({
    expect: 'name',
    asked: prompts(v.lang).whoIsThis,
    onAnswer: async (ans) => {
      if (ans.intent === 'cancel') { waitForName(); return } // "stop" while paused: stay paused
      const fresh = await load()
      if (fresh.speakers.some(needsName)) runFlow(fresh, ans.intent === 'no' ? undefined : ans)
    },
  })

  // Guided voice flow: for each unnamed voice, play a clip, ask who it is, confirm, offer to save.
  // `first`: an answer already given for the first unnamed voice (after a pause, people tap the mic and say it).
  const runFlow = async (r, first) => {
    const flow = v.startFlow()
    const { alive } = flow
    v.clearExpect()
    lastRun.current = flow
    setRunning(true)
    try {
      for (const s of r.speakers.filter(needsName)) {
        if (!alive()) return
        setCurrent(s.id)
        document.getElementById(`sp-${s.id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
        let given = first
        first = undefined
        if (!given) await play(s)
        if (!alive()) return
        if (!given && s.status === 'maybe' && s.suggested_name) {
          const ans = await v.ask((p) => p.isThis(s.suggested_name), { expect: 'yesno' })
          if (!alive()) return
          // A yes here adds this voice to the person's saved voice, so it has to be a clear one: a murmur or a
          // question ("hmm", "is it?") is asked "Who is this?" instead.
          // ("hmm" also comes back from the models on this computer as a single letter: हा, ह, హ, ఆ.)
          const murmur = (t) => /^\s*(h+m+|m+|mhm|uh+|um+|ha+n?|huh|हाँ|हां|हा|ह|हम्म|हम|హా|హ|ఆ|హ్మ్|హమ్)\s*[.!]*\s*$/iu.test(t || '')
          const clear = !murmur(ans.text) && !/[?？]/.test(ans.text || '')
          if (ans.intent === 'yes' && clear) { await api.confirmSpeaker(s.id, true); await load(); continue }
          if (ans.intent === 'cancel') return
          if (ans.intent === 'no' || ans.intent === 'name') {
            await api.confirmSpeaker(s.id, false) // then "Who is this?", or straight to the name given with the no
            if (ans.name) given = { intent: 'name', name: ans.name }
          }
        }
        const outcome = await nameByVoice(s, alive, given)
        await load()
        if (outcome === 'silence' || outcome === 'cancel') {
          // Nobody answered (twice), or "stop": don't mark the voice as skipped. Wait, so it can still be named by voice.
          if (!alive()) return
          setCurrent(null)
          // The flow is over before the words are shown: a tap on "Tap the mic" must listen, not be swallowed.
          flow.end()
          setRunning(false)
          waitForName()
          await v.say((p) => p.pausedNaming)
          return
        }
      }
      if (!alive()) return
      setCurrent(null)
      await v.say((p) => p.allNamed)
      if (alive()) go(`results/${id}`)
    } finally {
      flow.end()
      // Also when the flow was cancelled from outside (a mic tap, a voice command): the button must come back.
      if (lastRun.current === flow) { setRunning(false); setCurrent(null) }
    }
  }

  // Returns 'silence' or 'cancel' when the naming should pause, else nothing.
  const nameByVoice = async (s, alive, given) => {
    let denied = false // the last name was turned down ("no"): ask who it is then, not "say it again"
    for (let attempt = 0; attempt < 2; attempt++) {
      // `given`: the answer is already here (said after a pause, or a correction: "no, that's Priya").
      const ans = given || await v.ask(attempt === 0 ? (p) => p.whoIsThis : denied ? (p) => p.whoThen || p.whoIsThis : (p) => p.sayAgain, { expect: 'name' })
      given = undefined
      if (!alive()) return 'cancel'
      if (ans.intent === 'cancel') return 'cancel'
      // Eyes-free carries on regardless (silence = skip); otherwise silence pauses the naming.
      if (ans.intent === 'silence' && !v.eyesFree) return 'silence'
      if (ans.intent === 'silence' || ans.intent === 'skip') {
        await api.skipSpeaker(s.id)
        await v.say((p) => p.skipped(s.label))
        return
      }
      const name = ans.intent === 'name' ? ans.name : ''
      if (!name) continue
      // Already someone in this conversation? Then these are the same person: merge.
      const fresh = await api.recording(id)
      const same = fresh.speakers.find((o) => o.id !== s.id && o.label.replace(/\?$/, '').toLowerCase() === name.toLowerCase())
      const ok = await v.ask((p) => p.confirmName(name, spell(name)), { expect: 'yesno' })
      if (!alive()) return 'cancel'
      if (ok.intent === 'cancel') return 'cancel'
      if (ok.intent !== 'yes') {
        // "No, that's Priya" (or just "Priya"): the right name came with the answer. Use it instead of asking again.
        const other = ok.name && ok.name.toLowerCase() !== name.toLowerCase() ? ok.name : ''
        if (other) { given = { intent: 'name', name: other }; attempt -= 1 }
        denied = ok.intent === 'no'
        continue
      }
      if (same) {
        await api.mergeSpeaker(s.id, same.id)
        await v.say((p) => p.merged(name))
        return
      }
      await api.nameSpeaker(s.id, name, false) // the name sticks now; the voice only with their consent
      await load()
      await offerToSave(s, name, alive)
      return
    }
    // Two misses: fall back to the keyboard for this speaker.
    await v.say((p) => p.useKeyboard)
    setTyping((t) => ({ ...t, [s.id]: t[s.id] ?? '' }))
    document.getElementById(`type-${s.id}`)?.focus()
  }

  // "Save Ramesh's voice for next time? Ramesh, say I agree." One prompt, one short listen, no second try:
  // anything but a clear agreement (silence and "hmm" included) keeps the name only, so no voiceprint is ever
  // stored without the person agreeing.
  const offerToSave = async (s, name, alive) => {
    const ans = await v.ask((p) => p.saveVoice(name), { expect: 'consent', retry: false, timeoutMs: 6000 })
    if (!alive()) return
    const res = ans.intent === 'agree' ? await api.nameSpeaker(s.id, name, true) : null
    if (res?.saved) { await load(); forgetPeople() }
    // An existing person's saved voice is never changed by a voice that doesn't sound like theirs.
    await v.say((p) => (res?.saved ? p.savedVoice(name) : res?.voice_differs ? (p.voiceDiffers || prompts('en-IN').voiceDiffers)(name) : p.notSaved))
  }

  const typeName = async (s) => {
    const name = (typing[s.id] || '').trim()
    if (!name) return
    // The same name as another voice in this conversation means the same person: join them, as the spoken path does.
    const same = rec.speakers.find((o) => o.id !== s.id && o.label.toLowerCase() === name.toLowerCase())
    if (same) await api.mergeSpeaker(s.id, same.id)
    else {
      const res = await api.nameSpeaker(s.id, name, !!remember[s.id])
      if (res.voice_differs) v.setReply((prompts(v.lang).voiceDiffers || prompts('en-IN').voiceDiffers)(res.label))
    }
    setTyping((t) => { const n = { ...t }; delete n[s.id]; return n })
    setRemember((r) => ({ ...r, [s.id]: false }))
    await load()
  }

  // Fix the spelling of a name already given: a person changes in every conversation.
  const fixName = async (s) => {
    const name = (fixing?.name || '').trim()
    if (!name || name === s.label) { setFixing(null); return }
    try { await api.fixName(s, name); setFixing(null); await load() } catch (e) { setFixing({ ...fixing, error: e.message }) }
  }

  // Said on this screen outside a question: "name the voices", a name after a pause (handled by the standing
  // expectation above), "It's Ramesh, not Rames", "Speaker 2 is Ramesh".
  useVoiceHandler(async (r) => {
    if (!rec) return false
    const todo = rec.speakers.some(needsName)
    if (r.intent === 'nameVoices') {
      if (todo && !running) runFlow(rec)
      else if (!todo) await v.say((p) => p.allNamed)
      return true
    }
    // A name said when no question is waiting (naming never started, or the page was opened later).
    if ((r.intent === 'name' || r.intent === 'skip') && todo && !running) { runFlow(rec, r); return true }
    if (r.intent === 'fixName') return fixNameByVoice(v, rec.speakers, r, load)
    if (r.intent === 'speakerIs') {
      const sp = rec.speakers.find((s) => s.label.toLowerCase() === String(r.a || '').toLowerCase())
      if (!sp) { await v.say((p) => p.noSuchVoice(r.a)); return true }
      if (needsName(sp) && !running) {
        // Just that voice: confirm, name it, offer to save it.
        const flow = v.startFlow()
        setRunning(true)
        setCurrent(sp.id)
        try { await nameByVoice(sp, flow.alive, { intent: 'name', name: r.name }); await load() } finally { flow.end(); setRunning(false); setCurrent(null) }
        return true
      }
      return fixNameByVoice(v, rec.speakers, { intent: 'fixName', a: sp.label, b: r.name }, load)
    }
    return false
  })

  if (loadError && !rec) return <div className="stack"><div className="error">{loadError}</div><p><a className="btn" href="#/home">Back home</a></p></div>
  if (!rec) return <div className="spinner" />
  const todo = rec.speakers.filter(needsName)

  return (
    <div className="stack">
      <h1>Name the voices</h1>
      <p className="muted">I found {rec.speakers.length} voices. Play each one and say who it is, in any language:
        “This is Ramesh”, “Ye Ramesh hai”, “Idi Ramesh”.</p>
      <div className="row">
        {!running && todo.length > 0 && (
          <button className="btn primary" onClick={() => runFlow(rec)}>Name them by voice</button>
        )}
        {running && <button className="btn" onClick={() => { v.cancelFlow(); setRunning(false); setCurrent(null); waitForName() }}>Pause</button>}
        <button className="btn" onClick={() => { v.cancelFlow(); go(`results/${id}`) }}>
          {todo.length ? 'Skip to transcript' : 'See transcript'}
        </button>
      </div>

      <ul className="speakers">
        {rec.speakers.map((s) => (
          <li key={s.id} id={`sp-${s.id}`} className={`speaker-card ${current === s.id ? 'current' : ''}`}
            style={{ '--c': speakerColor(s.color) }}>
            <div className="speaker-head">
              <Voiceprint name={`${id}-${s.id}`} color={s.color} size={64} ticks={40}>{initials(s.label)}</Voiceprint>
              <div className="grow">
                <b>{s.label}</b>
                <div className="small muted">
                  {s.status === 'known' && `Recognised automatically (${Math.round(s.match_score * 100)}% match)`}
                  {s.status === 'maybe' && `Might be ${s.suggested_name}. Please confirm`}
                  {s.status === 'unknown' && 'New voice'}
                  {s.status === 'named' && (s.intro_line_id ? 'Named from what they said in the conversation, voice not saved'
                    : s.voice_saved ? 'Named, voice saved' : 'Named, voice not saved')}
                  {s.status === 'skipped' && 'Skipped'}
                  {', '}{Math.round(s.speech_seconds)}s of speech
                </div>
              </div>
              <button className="play" onClick={() => play(s)} aria-label={`Play ${s.label}`}><Icon name="play" size={16} /></button>
            </div>
            {(s.status === 'known' || s.status === 'named') && fixing?.id !== s.id && (
              <div className="row">
                <button className="btn small" onClick={() => setFixing({ id: s.id, name: s.label })}>
                  <Icon name="pencil" size={14} />Fix spelling</button>
                {/* a name taken from the conversation ("My name is Ravi") that is wrong: back to a new voice */}
                {s.status === 'named' && s.intro_line_id && (
                  <button className="btn small" onClick={async () => { await api.unnameSpeaker(s.id); await load() }}>
                    Not {s.label}</button>
                )}
              </div>
            )}
            {fixing?.id === s.id && (
              <form className="row" onSubmit={(e) => { e.preventDefault(); fixName(s) }}>
                <input value={fixing.name} autoFocus maxLength={60} aria-label={`Correct spelling of ${s.label}`}
                  onChange={(e) => setFixing({ ...fixing, name: e.target.value, error: '' })}
                  onKeyDown={(e) => e.key === 'Escape' && setFixing(null)} />
                <button className="btn primary" type="submit">Save</button>
                <button className="btn" type="button" onClick={() => setFixing(null)}>Cancel</button>
                <span className="small muted">{s.person_id ? 'Changes it in every conversation.' : 'Changes it in this conversation.'}</span>
                {fixing.error && <div className="error">{fixing.error}</div>}
              </form>
            )}
            {s.status === 'maybe' && (
              <div className="row">
                <button className="btn" onClick={async () => { await api.confirmSpeaker(s.id, true); load() }}>
                  Yes, {s.suggested_name}</button>
                <button className="btn" onClick={async () => { await api.confirmSpeaker(s.id, false); load() }}>No</button>
              </div>
            )}
            {(needsName(s) || s.status === 'skipped') && (
              <>
                <form className="row" onSubmit={(e) => { e.preventDefault(); typeName(s) }}>
                  <input id={`type-${s.id}`} placeholder="Or type a name" value={typing[s.id] || ''}
                    onChange={(e) => setTyping((t) => ({ ...t, [s.id]: e.target.value }))} />
                  <button className="btn" type="submit">Save</button>
                </form>
                {/* Off by default: a voiceprint is kept only when the person agreed. */}
                <label className="toggle" title="Keeps a voiceprint, never the recording.">
                  <input type="checkbox" checked={!!remember[s.id]}
                    onChange={(e) => setRemember((r) => ({ ...r, [s.id]: e.target.checked }))} />
                  <span>Remember this voice (they agreed)</span>
                </label>
              </>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}
