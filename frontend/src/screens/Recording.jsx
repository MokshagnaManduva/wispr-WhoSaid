import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { go } from '../App.jsx'
import { fmtTime, isStop, norm, prompts } from '../lang.js'
import { listenContinuously, startRecorder } from '../speech.js'
import { useVoice, useVoiceHandler } from '../voice.jsx'

// "WhoSaid, stop" / "stop recording" / a bare "stop" — but not "stop" inside a longer sentence.
function isStopCommand(text) {
  const t = norm(text).trim()
  if (!isStop(t)) return false
  return /who ?said|whosaid|recording|रिकॉर्डिंग|రికార్డింగ్/.test(t) || t.split(' ').length <= 2
}

export default function Recording() {
  const v = useVoice()
  const [phase, setPhase] = useState('starting') // starting | recording | uploading | error
  const [seconds, setSeconds] = useState(0)
  const [level, setLevel] = useState(0)
  const [captions, setCaptions] = useState([])
  const [interim, setInterim] = useState('')
  const [warning, setWarning] = useState('')
  const [error, setError] = useState('')
  const recRef = useRef(null)
  const levels = useRef([])
  const stopping = useRef(false)

  useEffect(() => {
    let cancelled = false
    let stopCaptions = () => {}
    let timer
    ;(async () => {
      // Announce first, then record, so the app's own voice isn't in the recording.
      await v.say((p) => p.recording)
      if (cancelled) return
      try {
        recRef.current = await startRecorder({ onLevel: (l) => { setLevel(l); levels.current.push(l) } })
      } catch (e) {
        setError(e.message || 'Could not use the microphone.')
        setPhase('error')
        return
      }
      if (cancelled) { recRef.current.cancel(); return }
      setPhase('recording')
      const t0 = Date.now()
      timer = setInterval(() => {
        const s = (Date.now() - t0) / 1000
        setSeconds(s)
        checkSound(s)
      }, 500)
      stopCaptions = listenContinuously({
        lang: v.lang,
        onText: (text, isFinal) => {
          if (isFinal) {
            if (isStopCommand(text)) { stop(); return }
            setCaptions((c) => [...c.slice(-5), text])
            setInterim('')
          } else setInterim(text)
        },
      })
    })()
    return () => {
      cancelled = true
      clearInterval(timer)
      stopCaptions()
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
    setPhase('uploading')
    try {
      const blob = await recRef.current.stop()
      const title = `Conversation, ${new Date().toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}`
      const { id } = await api.upload(blob, title)
      go(`processing/${id}`)
    } catch (e) {
      setError(e.message)
      setPhase('error')
    }
  }

  useVoiceHandler(async (text) => {
    if (isStop(text)) { await stop(); return true }
    return false
  })

  const bars = Array.from({ length: 24 }, (_, i) => Math.max(0.08, level * (0.6 + 0.4 * Math.sin(i * 1.7 + seconds * 6))))

  return (
    <div className="stack center">
      <div className={`rec-indicator ${phase === 'recording' ? 'on' : ''}`} role="status">
        <span className="dot" /> {phase === 'recording' ? 'Recording — everyone here can see this' :
          phase === 'uploading' ? 'Saving…' : phase === 'error' ? 'Stopped' : 'Getting ready…'}
      </div>
      <div className="timer">{fmtTime(seconds)}</div>
      <div className="meter" aria-hidden="true">
        {bars.map((h, i) => <span key={i} style={{ height: `${Math.round(h * 100)}%` }} />)}
      </div>
      {warning && <div className="warning">{warning}</div>}
      {error && <div className="error">{error}</div>}

      {phase === 'recording' && (
        <button className="stop-btn" onClick={stop}><span className="square" /> Stop</button>
      )}
      {phase === 'error' && <button className="btn" onClick={() => go('home')}>Back home</button>}
      {phase === 'uploading' && <p className="muted">Uploading…</p>}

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
