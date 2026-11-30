// Shared voice layer: one place that speaks, listens and routes what the user said.
import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { hasPrompts, prompts } from './lang.js'
import { canRecognize, hasVoiceFor, listenOnce, speak, stopListening, stopSpeaking } from './speech.js'

const VoiceCtx = createContext(null)

function loadLang() {
  try { return localStorage.getItem('whosaid.lang') || 'en-IN' } catch { return 'en-IN' }
}

export function VoiceProvider({ children }) {
  const [lang, setLangState] = useState(loadLang)
  const [state, setState] = useState('idle') // idle | listening | speaking | thinking
  const [heard, setHeard] = useState('')
  const [reply, setReply] = useState('')
  const handlerRef = useRef(null)
  const globalRef = useRef(null)
  const flowRef = useRef(0) // increments to cancel a running guided flow

  const setLang = (l) => {
    setLangState(l)
    try { localStorage.setItem('whosaid.lang', l) } catch { /* private mode */ }
  }

  // say(p => p.whoIsThis) speaks the prompt in the user's language when the device
  // has a voice for it, otherwise speaks the English version (still shows native text).
  const say = useCallback(async (what) => {
    let shown = what
    let spoken = what
    let speakLang = lang
    if (typeof what === 'function') {
      shown = what(prompts(lang))
      const canSpeakLang = hasPrompts(lang) && hasVoiceFor(lang)
      spoken = canSpeakLang ? shown : what(prompts('en-IN'))
      speakLang = canSpeakLang ? lang : 'en-IN'
    } else if (!hasVoiceFor(lang)) {
      speakLang = 'en-IN'
    }
    setReply(shown)
    setState('speaking')
    await speak(spoken, speakLang)
    setState('idle')
  }, [lang])

  const listen = useCallback(async (opts = {}) => {
    stopSpeaking()
    setHeard('')
    setState('listening')
    try {
      const text = await listenOnce({ lang, onInterim: setHeard, ...opts })
      setHeard(text)
      return text
    } catch (err) {
      setReply(err.keyNotSet ? prompts(lang).keyNotSet + ' Use the buttons or type instead.' : err.message)
      return ''
    } finally {
      setState('idle')
    }
  }, [lang])

  // Ask, listen, and retry once if nothing was heard.
  const ask = useCallback(async (question, opts) => {
    for (let attempt = 0; attempt < 2; attempt++) {
      await say(attempt === 0 ? question : (p) => p.sayAgain)
      const text = await listen(opts)
      if (text) return text
    }
    return ''
  }, [say, listen])

  const cancelFlow = useCallback(() => {
    flowRef.current += 1
    stopListening()
    stopSpeaking()
    setState('idle')
  }, [])

  // The big mic button: one utterance, routed to the current screen first.
  const tapMic = useCallback(async () => {
    if (state === 'listening' || state === 'speaking') { cancelFlow(); return }
    const text = await listen()
    if (!text) return
    setState('thinking')
    try {
      const handled = handlerRef.current && (await handlerRef.current(text))
      if (!handled && globalRef.current) await globalRef.current(text)
    } finally {
      setState((s) => (s === 'thinking' ? 'idle' : s))
    }
  }, [state, listen, cancelFlow])

  useEffect(() => () => cancelFlow(), [cancelFlow])

  const value = {
    lang, setLang, state, heard, reply, setReply, say, listen, ask, tapMic, cancelFlow, flowRef,
    canRecognize, setHandler: (fn) => { handlerRef.current = fn }, setGlobal: (fn) => { globalRef.current = fn },
  }
  return <VoiceCtx.Provider value={value}>{children}</VoiceCtx.Provider>
}

export function useVoice() {
  return useContext(VoiceCtx)
}

// Screens call this to receive anything the user says via the mic button.
export function useVoiceHandler(fn) {
  const v = useVoice()
  const ref = useRef(fn)
  ref.current = fn
  useEffect(() => {
    v.setHandler((text) => ref.current(text))
    return () => v.setHandler(null)
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
}

export function VoiceBar({ hint }) {
  const v = useVoice()
  const label = {
    listening: 'Listening…', speaking: 'Speaking…', thinking: 'Thinking…', idle: 'Tap to speak',
  }[v.state]
  return (
    <div className="voicebar" role="region" aria-label="Voice assistant">
      <div className="voicebar-text">
        {v.heard && <div className="heard">“{v.heard}”</div>}
        {v.reply && <div className="reply">{v.reply}</div>}
        {!v.heard && !v.reply && <div className="hint">{hint || 'Say "start" to record, or "add a person".'}</div>}
      </div>
      <button
        className={`mic mic-${v.state}`}
        onClick={v.tapMic}
        aria-label={label}
        title={v.canRecognize ? label : 'Voice commands use Sarvam in this browser'}
      >
        <MicIcon />
        <span>{label}</span>
      </button>
    </div>
  )
}

export function MicIcon({ size = 26 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="9" y="2" width="6" height="12" rx="3" />
      <path d="M5 10a7 7 0 0 0 14 0" />
      <line x1="12" y1="17" x2="12" y2="22" />
    </svg>
  )
}
