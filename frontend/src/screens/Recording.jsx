import { useEffect, useRef, useState } from 'react'
import { api, speakSpeed } from '../api.js'
import { go } from '../App.jsx'
import { fmtTime, isStopOnly, norm, prompts, wakeCommand } from '../lang.js'
import { recordingFileName, saveBlob, startSession } from '../pending.js'
import { listenContinuously, playSpeech, startRecorder } from '../speech.js'
import { useVoice, useVoiceHandler } from '../voice.jsx'
import { getWhisper, useWhisper } from '../whisper.js'
import Scope from '../Scope.jsx'

// "Tell me who this is": say the brief in the earphones. The app's own voice (Sarvam, /api/tts) first, else the
// browser's; if neither works the card on screen is enough. Never throws: the recording matters more.
const BRIEF_SPEED = 1.07   // the recap is read 1.07 times faster than the app's other speech (13 Dec: asked for; 1.25 was tried first and was too fast)
async function speakBrief(text, lang) {
  try {
    const audio = await api.tts(String(text).slice(0, 800), lang, BRIEF_SPEED)
    await playSpeech(audio)
    return
  } catch { /* no Sarvam key or no internet: try the browser's voice */ }
  try {
    const s = window.speechSynthesis
    if (!s || !window.SpeechSynthesisUtterance) return
    s.cancel()
    const u = new window.SpeechSynthesisUtterance(text)
    u.lang = lang
    u.rate = speakSpeed() ?? BRIEF_SPEED
    s.speak(u)
  } catch { /* the card alone */ }
}

// What the always-on captions take as "stop": the starting word first ("Note"; "WhoSaid" works too), then nothing
// but a stop ("Note, stop", "Note, we're done"), or "stop recording" said on its own. A bare "stop", "बस" or "रुको" is ordinary talk
// in a conversation ("who said to stop the medicine?"), so it no longer ends the recording: tap the mic and
// say it, or press Stop.
function isStopCommand(text) {
  const rest = wakeCommand(text)
  if (rest !== null) return isStopOnly(rest)
  const t = norm(text).trim()
  return /^(please )?(stop|end) (the )?recording( now| please)?$/.test(t) || /^(रिकॉर्डिंग (बंद|रोको|रोक दो|बंद करो)|రికార్డింగ్ (ఆపు|ఆపండి))$/.test(t)
}

export default function Recording() {
  const v = useVoice()
  const [phase, setPhase] = useState('starting') // starting | recording | uploading | unsent | error
  const [seconds, setSeconds] = useState(0)
  const [level, setLevel] = useState(0)
  const [captions, setCaptions] = useState([])
  const [interim, setInterim] = useState('')
  const [warning, setWarning] = useState('')
  const [error, setError] = useState('')
  const [retrying, setRetrying] = useState(0)
  const recRef = useRef(null)
  const waiter = useRef(null) // a mic tap waiting for the next words the caption recogniser hears
  const session = useRef(null) // the IndexedDB copy (pending.js), kept until the server has the recording
  const blob = useRef(null)
  const title = useRef(`Conversation, ${new Date().toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}`)
  const levels = useRef([])
  const stopping = useRef(false)
  const timer = useRef(0)
  const [whisperOn, setWhisperOn] = useWhisper()
  const [brief, setBrief] = useState(null) // { name, brief } of the person just recognised
  const told = useRef(new Set()) // person ids already told about during this recording
  const lastCaption = useRef('')
  // Saved voices heard lately: person id -> { score, at }. Filled in the background while the switch is on, so
  // that when a name is asked for the app may already know who is speaking. It never speaks on its own.
  const heard = useRef(new Map())
  const listening = useRef(false)
  const hearVoices = async () => {
    if (!getWhisper() || listening.current) return
    const wav = recRef.current?.tail?.(10)
    if (!wav) return
    listening.current = true
    try {
      const r = await api.whoisVoice(wav)
      for (const p of r?.people || []) heard.current.set(p.person_id, { score: p.score, at: Date.now() })
    } catch { /* silent: the recording matters more */ } finally { listening.current = false }
  }

  // A finished caption: is someone giving their name, and do we know them? Only with the switch on; any
  // failure is swallowed (never touches the recording).
  const whoIs = async (text) => {
    const prev = lastCaption.current
    lastCaption.current = text
    if (!getWhisper()) return
    try {
      // Voices heard in the last 15 seconds, surest first: the person speaking now, not one who spoke a minute
      // ago and has gone (a new person giving a new name must not be told "this sounds like" the last one).
      const voices = [...heard.current].filter(([, h]) => Date.now() - h.at < 15000)
        .sort((a, b) => b[1].score - a[1].score).map(([id]) => id)
      const r = await api.whois(text, prev, voices)
      if (!r || !r.brief || r.person_id == null || told.current.has(r.person_id)) return
      told.current.add(r.person_id)
      setBrief({ name: r.name, brief: r.brief, by: r.by })
      speakBrief(r.brief, v.lang)
    } catch { /* silent: the recording matters more */ }
  }

  useEffect(() => {
    let cancelled = false
    let stopCaptions = () => {}
    ;(async () => {
      // Announce first, then record, so the app's own voice isn't in the recording.
      await v.say((p) => p.recording)
      if (cancelled) return
      const keep = startSession(title.current)
      try {
        recRef.current = await startRecorder({
          onLevel: (l) => { setLevel(l); levels.current.push(l) },
          onChunk: (b) => keep.add(b),
          tail: true, // the last seconds of sound, for "Tell me who this is" (kept in memory only)
        })
      } catch (e) {
        keep.remove()
        setError(e.message || 'Could not use the microphone.')
        setPhase('error')
        return
      }
      session.current = keep
      if (cancelled) { keep.remove(); recRef.current.cancel(); return }
      setPhase('recording')
      const t0 = Date.now()
      timer.current = setInterval(() => {
        const s = (Date.now() - t0) / 1000
        setSeconds(s)
        checkSound(s)
        if (Math.round(s * 2) % 12 === 0) hearVoices() // every 6 seconds; does nothing with the switch off
      }, 500)
      stopCaptions = listenContinuously({
        lang: v.lang,
        // No internet: Chrome's recogniser hears nothing. Stop lending it, so a mic tap records a clip for the
        // models on the WhoSaid computer instead ("stop" still works by voice).
        onError: (code) => { if (code === 'network' || code === 'service-not-allowed') { v.setLender(null); waiter.current?.resolve(''); waiter.current = null } },
        onText: (text, isFinal) => {
          // After a mic tap, the next thing heard is for the app, not the captions (see the lender below).
          const w = waiter.current
          if (w) {
            if (!isFinal) { w.onInterim?.(text); return }
            waiter.current = null
            w.resolve(text)
            return
          }
          if (isFinal) {
            if (isStopCommand(text)) { v.noteHeard(); stop(); return }
            setCaptions((c) => [...c.slice(-5), text])
            setInterim('')
            whoIs(text)
          } else setInterim(text)
        },
      })
    })()
    // The mic button borrows the caption recogniser while recording: two recognisers can't run together.
    if (v.canRecognize) {
      v.setLender({
        listen: ({ onInterim, timeoutMs = 7000 } = {}) => new Promise((resolve) => {
          waiter.current?.resolve('')
          const t = setTimeout(() => { if (waiter.current === mine) waiter.current = null; resolve('') }, timeoutMs)
          const mine = { onInterim, resolve: (text) => { clearTimeout(t); resolve(text) } }
          waiter.current = mine
        }),
        cancel: () => { const w = waiter.current; waiter.current = null; w?.resolve('') },
      })
    }
    return () => {
      cancelled = true
      v.setLender(null)
      waiter.current?.resolve('')
      waiter.current = null
      clearInterval(timer.current)
      stopCaptions()
      // Leaving mid-recording keeps what was recorded: it waits on Home under "Not sent yet".
      if (!stopping.current) recRef.current?.cancel()
    }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // Noise / silence checks over the last few seconds of mic level.
  const checkSound = (s) => {
    const recent = levels.current.slice(-180)
    levels.current = recent
    if (s < 6 || recent.length < 60) return
    const avg = recent.reduce((a, b) => a + b, 0) / recent.length
    const floor = Math.min(...recent)
    const p = prompts(v.lang)
    if (floor > 0.3) setWarning(p.tooNoisy)
    else if (avg < 0.015) setWarning(p.cantHear)
    else setWarning('')
  }

  const stop = async () => {
    if (stopping.current || !recRef.current) return
    stopping.current = true
    clearInterval(timer.current) // the clock shows the recording's length, not the upload time
    setPhase('uploading')
    blob.current = await recRef.current.stop()
    setLevel(0)
    await session.current?.flush()
    await send()
  }

  // Upload (api.upload tries 3 times). The copy on this phone is deleted only once the server has it.
  const send = async () => {
    setPhase('uploading')
    setError('')
    setRetrying(0)
    try {
      const { id } = await api.upload(blob.current, title.current, setRetrying)
      await session.current?.remove()
      go(`processing/${id}`, { replace: true })
    } catch (e) {
      setError(e.message)
      if (e.status === 400) { // refused for good (too short, empty, unreadable): nothing to send again
        session.current?.remove()
        setPhase('error')
        return
      }
      setPhase('unsent')
      await v.say((p) => (session.current?.stored ? p.notSent : p.notSentMemory))
    }
  }

  const saveFile = () => saveBlob(blob.current, recordingFileName(title.current, blob.current.type))

  // After a mic tap the user is talking to the app: "stop", "we're done", "end the meeting" all stop it
  // (understood with expect "command": nothing else means anything while recording).
  useVoiceHandler(async (r) => {
    if (r.intent === 'stop') { v.noteHeard(); await stop(); return true }
    return false
  })

  return (
    <div className="stack center rec-screen">
      <div className={`rec-indicator ${phase === 'recording' ? 'on' : ''}`} role="status">
        <span className="dot" /> {phase === 'recording' ? 'Recording. Everyone here can see this' :
          phase === 'uploading' ? 'Saving…' : phase === 'unsent' ? 'Not uploaded yet' :
          phase === 'error' ? 'Stopped' : 'Getting ready…'}
      </div>
      <div className="timer">{fmtTime(seconds)}</div>
      <Scope level={level} live={phase === 'recording'} />
      {warning && <div className="warning">{warning}</div>}
      {error && phase === 'error' && <div className="error">{error}</div>}

      {phase === 'recording' && (
        <button className="stop-btn" onClick={stop}><span className="square" /> Stop</button>
      )}
      {phase === 'recording' && (
        <label className="toggle whisper-toggle">
          <input type="checkbox" checked={whisperOn} onChange={(e) => setWhisperOn(e.target.checked)} />
          Tell me who this is
        </label>
      )}
      {brief && phase === 'recording' && (
        <div className="whisper-card" role="status">
          <button className="whisper-close" onClick={() => setBrief(null)} aria-label="Close">×</button>
          <b>{brief.name}</b>
          {brief.by && <span className="small muted"> · known by {brief.by}</span>}
          <div className="small">{brief.brief}</div>
        </div>
      )}
      {phase === 'unsent' && (
        <div className="note unsent" role="alert">
          <b>{session.current?.stored ? prompts(v.lang).notSent : prompts(v.lang).notSentMemory}</b>
          {error && <div className="small">{error}</div>}
        </div>
      )}
      {phase === 'unsent' && (
        <div className="row">
          <button className="btn primary" onClick={send}>Try again</button>
          <button className="btn" onClick={saveFile}>Save as file</button>
          <button className="btn" onClick={() => go('home')}>Back home</button>
        </div>
      )}
      {phase === 'error' && (
        <div className="row">
          {blob.current && <button className="btn" onClick={saveFile}>Save as file</button>}
          <button className="btn" onClick={() => go('home')}>Back home</button>
        </div>
      )}
      {phase === 'uploading' && <p className="muted">{retrying ? `Uploading… trying again (${retrying + 1} of 3)` : 'Uploading…'}</p>}

      {(captions.length > 0 || interim) && (
        <section className="captions">
          <div className="muted small">Live captions (names are added after you stop)</div>
          {captions.map((c, i) => <p key={i}>{c}</p>)}
          {interim && <p className="muted">{interim}</p>}
        </section>
      )}
    </div>
  )
}
