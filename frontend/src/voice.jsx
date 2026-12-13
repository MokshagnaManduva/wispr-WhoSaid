// The voice layer: one place that speaks, hears, understands and routes what the user said.
//
//   Hear        speech.hear(): the clip to /api/stt, the browser's words live (and as the fallback).
//   Understand  understand.js: rules for short sure answers, the language model for the rest, rules offline.
//   Act         one dispatcher with dialogue state, in this order:
//                 1. an answer to the question the app is waiting on (ask(), or a standing expectNext()),
//                 2. the current screen's actions (useVoiceHandler),
//                 3. the commands every screen knows, questions, and "not understood" (App.jsx setGlobal).
//   Show        one voice bar: listening (with the words as they come), thinking, the reply.
import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { api, stopAudio } from './api.js'
import { prompts, wakeCommand } from './lang.js'
import { quickRule } from './rules.js'
import { canRecognize, finishListening, hear, hearClip, keepClip, listenContinuously, playSpeech, setServerHears, stopListening, stopSpeaking } from './speech.js'
import { setAi, understand } from './understand.js'

const VoiceCtx = createContext(null)
// 'reply' mode: how long after the user last spoke WhoSaid keeps answering aloud. Long enough to cover a
// recording being processed after "WhoSaid, stop" and the naming that follows.
const REPLY_WINDOW_MS = 120000

// Which screen is open, in the words /api/understand uses.
export function screenOf(path = window.location.pathname) {
  const name = path.replace(/^#?\/*/, '').split('/')[0]
  if (!name) return 'welcome'
  return ['home', 'record', 'processing', 'name', 'results', 'people', 'person', 'search', 'tasks', 'settings'].includes(name) ? name : 'home'
}

// The intents that answer each kind of question.
const ANSWERS = {
  name: ['name', 'skip', 'no', 'cancel'],
  yesno: ['yes', 'no', 'name', 'skip', 'cancel'],
  consent: ['agree', 'no', 'cancel'],
  command: ['stop'],
}
// Commands said instead of an answer: done at once (the question is dropped).
const ELSEWHERE = ['home', 'back', 'people', 'promises', 'search', 'settings', 'addPerson', 'demo', 'start']

// A short answer the browser may decide alone, before the server has heard the clip (speech.hear `quick`).
// Only words the rules are sure of, and never a name: names need the server's spelling.
function quickFor(expect, screen) {
  const ok = {
    yesno: ['no', 'skip', 'cancel'], // never a quick "yes": it writes a name or sends something, so both hearings are read
    consent: ['no'], // never a quick "agree": consent waits for the server's hearing too, and both must agree
    name: ['skip', 'cancel'],
    command: ['stop'],
    any: ['start', 'home', 'back', 'people', 'promises', 'search', 'settings', 'help', 'demo', 'english', 'original', 'play', 'pause', 'summary'],
  }[expect] || []
  return (t) => {
    if (t.trim().split(/\s+/).length > 3) return false
    const r = quickRule({ text: t }, { expect, screen })
    return !!r && ok.includes(r.intent) && !r.name
  }
}

// One line under the words: who heard them and who understood them. Half of what WhoSaid does with speech happens
// on this computer; without this line nobody would know.
function howLine(h, r) {
  if (!h?.text || !r) return ''
  const heardBy = h.source === 'quick' || h.source === 'browser' ? 'the browser' : h.offline ? 'this computer' : 'Sarvam'
  const understoodBy = r.source === 'empty' ? '' : r.where === 'browser' ? 'rules in the app'
    : r.source === 'rules' ? 'rules on this computer' : r.source === 'claude' ? 'Claude' : r.source === 'sarvam' ? "Sarvam's model" : 'the language model'
  return understoodBy ? `Heard by ${heardBy} · understood by ${understoodBy}` : ''
}

function loadLang() {
  try { return localStorage.getItem('whosaid.lang') || 'en-IN' } catch { return 'en-IN' }
}

export function VoiceProvider({ children }) {
  const [lang, setLangState] = useState(loadLang)
  const [state, setStateRaw] = useState('idle') // idle | listening | thinking | speaking
  const stateRef = useRef('idle')
  const setState = (s) => { stateRef.current = s; setStateRaw(s) }
  const [heard, setHeard] = useState('')
  const [reply, setReply] = useState('')
  const [how, setHow] = useState('') // who heard and understood the last utterance (howLine)
  const handlerRef = useRef(null)
  const globalRef = useRef(null)
  const flowRef = useRef(0) // increments to cancel a running guided flow
  const activeFlow = useRef(0) // the flow id of a guided flow in progress (startFlow), 0 when none
  const guided = useRef(0) // > 0 while a question WhoSaid asked is being spoken or listened for
  const standing = useRef(null) // { expect, asked, onAnswer }: an answer still welcome after the question ended
  const context = useRef({}) // { speakers, naming }: what the open screen shows, for understanding
  const dispatchTicket = useRef(0)
  const understanding = useRef(false) // the understanding step of a dispatch is running (a tap may replace it)

  // Spoken replies: Sarvam's voices, only when a Sarvam key is set AND the user chose them in Settings (off by
  // default). Three settings: 'off' (on screen only), 'reply' (aloud only after the user has spoken to WhoSaid:
  // it answers a voice with a voice, and never talks to someone who is tapping), 'on' (always aloud).
  const [canSpeak, setCanSpeak] = useState(false)
  const [speakMode, setSpeakModeState] = useState(() => {
    try { const m = localStorage.getItem('whosaid.speak'); return m === 'on' || m === 'reply' ? m : 'off' } catch { return 'off' }
  })
  const speakOn = speakMode === 'on'
  // What the server can do right now. Spoken replies need Sarvam to be answering: while it refuses the key (no
  // credit) or can't be reached, no reply is even tried (each try would only add a wait before the text).
  const noteStatus = useCallback((st) => {
    if (!st) return
    setCanSpeak(!!st.sarvam && st.sarvam_state !== 'refused' && st.sarvam_state !== 'unreachable')
    setServerHears(!!(st.sarvam || st.offline_stt))
    setAi(!!st.llm)
  }, [])
  useEffect(() => { api.status().then(noteStatus).catch(() => {}) }, [noteStatus])
  const setSpeakMode = (m) => {
    setSpeakModeState(m)
    if (m === 'off') stopSpeaking()
    try { localStorage.setItem('whosaid.speak', m) } catch { /* private mode */ }
  }
  const setSpeakOn = (on) => setSpeakMode(on ? 'on' : 'off')
  // When the user last said something to WhoSaid (a command, a name, a question, "WhoSaid, start").
  const heardAt = useRef(0)
  const aloud = useRef(false) // a reply is being spoken right now (not just shown)
  const shownWait = useRef(null) // ends the wait while a reply is only shown (a tap skips it)
  const lender = useRef(null) // { listen, cancel } from a screen whose own recogniser is running (Recording)
  const noteHeard = useCallback(() => { heardAt.current = Date.now() }, [])

  // Eyes-free: after a recording WhoSaid carries on by voice alone (names the new voices, reads the summary,
  // takes questions). It needs spoken replies, so it speaks even when "Speak replies aloud" is off.
  const [eyesFree, setEyesFreeState] = useState(() => { try { return localStorage.getItem('whosaid.eyesfree') === 'on' } catch { return false } })
  const setEyesFree = (on) => {
    setEyesFreeState(on)
    if (!on && !speakOn) stopSpeaking()
    try { localStorage.setItem('whosaid.eyesfree', on ? 'on' : 'off') } catch { /* private mode */ }
  }

  // Hands-free: while nothing else is going on, keep listening for the app's name ("WhoSaid, go to promises",
  // "WhoSaid, start", "WhoSaid, who will book the test?"). Off by default: the browser's recogniser then hears
  // the room the whole time. Eyes-free includes it. Paused on the recording screen (it has its own listener).
  const [handsFree, setHandsFreeState] = useState(() => { try { return localStorage.getItem('whosaid.handsfree') === 'on' } catch { return false } })
  const setHandsFree = (on) => {
    setHandsFreeState(on)
    try { localStorage.setItem('whosaid.handsfree', on ? 'on' : 'off') } catch { /* private mode */ }
  }
  // With the always-on microphone, must a sentence start with the app's name? Off by default (13 Dec): whatever is
  // said is read, and acted on when it is a command or a question the rules know. On (Settings): only "WhoSaid, …".
  const [wakeWord, setWakeWordState] = useState(() => { try { return localStorage.getItem('whosaid.wakeword') === 'on' } catch { return false } })
  const setWakeWord = (on) => {
    setWakeWordState(on)
    try { localStorage.setItem('whosaid.wakeword', on ? 'on' : 'off') } catch { /* private mode */ }
  }
  const ambientBusy = useRef(false)
  // What the always-on microphone is doing right now, for the bar: { phase: 'hearing' | 'checking' | 'ignored',
  // text }. 'hearing': words are coming in (shown as they come); 'checking': the sentence is being read;
  // 'ignored': it was not a command or a question here (said so for a moment, then the bar goes back).
  const [ambient, setAmbientRaw] = useState(null)
  const ambientTimer = useRef(null)
  const setAmbient = (a, clearAfterMs = 0) => {
    clearTimeout(ambientTimer.current)
    setAmbientRaw(a)
    if (a && clearAfterMs) ambientTimer.current = setTimeout(() => setAmbientRaw(null), clearAfterMs)
  }
  const [wakePaused, setWakePaused] = useState(false)
  const [wakeTick, setWakeTick] = useState(0)
  const [shownOnly, setShownOnly] = useState(false) // a reply is on screen but not being spoken
  const wakeStop = useRef(null)
  const tapRef = useRef(null)

  const setLang = (l) => {
    setLangState(l)
    try { localStorage.setItem('whosaid.lang', l) } catch { /* private mode */ }
  }

  // say(p => p.whoIsThis) shows the prompt in the user's language and, when spoken replies are on (and a Sarvam
  // key is set), speaks it. It resolves when the speech ends, so the app never listens to, or records, its own
  // voice. `bar: false`: another surface shows it (the answer panel), so the bar doesn't repeat it.
  const say = useCallback(async (what, { force = false, bar = true } = {}) => {
    const text = typeof what === 'function' ? what(prompts(lang)) : what
    if (bar) setReply(text)
    setState('speaking')
    let spoken = false
    const spokenTo = speakMode === 'reply' && Date.now() - heardAt.current < REPLY_WINDOW_MS
    if (canSpeak && (force || speakOn || eyesFree || spokenTo) && text) {
      try {
        const audio = await api.tts(String(text).slice(0, 800), lang)
        aloud.current = true
        await playSpeech(audio)
        spoken = true
      } catch { /* text only */ } finally { aloud.current = false }
    }
    // Shown only: keep it up long enough to read (0.7 s for "Who is this?", up to 2.6 s for a long sentence).
    if (!spoken && bar) {
      setShownOnly(true) // nothing is being said aloud: hands-free may listen meanwhile
      await new Promise((r) => {
        const t = setTimeout(r, Math.max(700, Math.min(2600, String(text || '').length * 45)))
        shownWait.current = () => { clearTimeout(t); r() }
      })
      shownWait.current = null
      setShownOnly(false)
    }
    if (stateRef.current === 'speaking') setState('idle') // a mic tap may have started listening meanwhile
  }, [lang, canSpeak, speakMode, speakOn, eyesFree]) // eslint-disable-line react-hooks/exhaustive-deps

  const ctxFor = (extra = {}) => ({
    screen: screenOf(), lang, speakers: context.current.speakers || [], naming: !!context.current.naming, ...extra,
  })

  // Hear one utterance. Returns what speech.hear returns ({ text, … }), with `error` when something failed.
  // `keepThinking`: the caller goes straight on to understanding, so the bar stays on "thinking" when words came.
  const hearOnce = useCallback(async ({ expect = 'any', timeoutMs, keepThinking = false } = {}) => {
    if (wakeStop.current) { wakeStop.current(); wakeStop.current = null } // one recogniser at a time
    stopSpeaking()
    stopAudio() // a clip still playing would be recorded with the words
    let h
    setHeard('')
    setHow('')
    setState('listening')
    try {
      // A screen that is already listening all the time (Recording, for captions and "WhoSaid, stop") lends its
      // recogniser: a browser runs one at a time, and a second one would cut the first off.
      if (lender.current) {
        const text = await lender.current.listen({ onInterim: setHeard })
        h = { text, browser: text, source: text ? 'browser' : '' }
      } else {
        h = await hear({
          lang, hint: expect === 'any' ? '' : expect, onInterim: setHeard, quick: quickFor(expect, screenOf()),
          // The clip is over and its words are being worked out: no longer "Listening… tap again when you are
          // done" (a tap then would have nothing to end).
          onEnd: () => { if (stateRef.current === 'listening') setState('thinking') },
          ...(timeoutMs ? { noSpeechMs: timeoutMs } : {}),
          ...(['yesno', 'consent', 'name', 'command'].includes(expect) ? { pauseMs: 1000 } : {}),
        })
      }
      setHeard(h.text)
      if (h.text) heardAt.current = Date.now()
      return h
    } catch (err) {
      setReply(err.keyNotSet ? `${prompts(lang).keyNotSet} Use the buttons or type instead.` : err.message)
      return { text: '', error: err.message || 'error' }
    } finally {
      const st = stateRef.current
      if (st === 'listening' || (st === 'thinking' && !(keepThinking && h?.text))) setState('idle')
    }
  }, [lang])

  // For the small "ask by voice" buttons and eyes-free questions: the words only.
  const listen = useCallback(async ({ timeoutMs, expect = 'question' } = {}) => (await hearOnce({ expect, timeoutMs })).text, [hearOnce])

  // A guided flow (naming the voices, registering a voice, the eyes-free readout). `alive()` turns false when it
  // is cancelled (Pause, leaving the screen, another flow starting); call `end()` when it finishes.
  const startFlow = useCallback(() => {
    const id = ++flowRef.current
    activeFlow.current = id
    return { alive: () => flowRef.current === id, end: () => { if (activeFlow.current === id) activeFlow.current = 0 } }
  }, [])

  const cancelFlow = useCallback(() => {
    flowRef.current += 1
    activeFlow.current = 0
    lender.current?.cancel()
    stopListening()
    stopSpeaking()
    shownWait.current?.()
    setState('idle')
  }, [])

  // Ask the user something and wait for the answer, understood. Returns the understanding result
  // ({ intent, name, … }); intent 'silence' when nothing was heard (asked twice unless retry is false), 'cancel'
  // when the flow was cancelled or the user went somewhere else instead of answering.
  const ask = useCallback(async (question, { expect = 'name', retry = true, timeoutMs } = {}) => {
    const flow = flowRef.current
    const asked = typeof question === 'function' ? question(prompts(lang)) : question
    const CANCELLED = { intent: 'cancel', text: '', name: '' }
    guided.current += 1
    try {
      let misses = 0
      let reasked = false
      for (let turn = 0; turn < 4; turn++) {
        await say(turn === 0 ? asked : misses ? (p) => p.sayAgain : asked)
        if (flowRef.current !== flow) return CANCELLED
        const h = await hearOnce({ expect, timeoutMs, keepThinking: true })
        if (flowRef.current !== flow) return CANCELLED
        if (h.error) return { intent: 'silence', text: '', name: '', error: h.error }
        if (!h.text) {
          if (!retry || ++misses >= 2) return { intent: 'silence', text: '', name: '' }
          continue
        }
        setState('thinking')
        const r = await understand(h, ctxFor({ expect, asked }))
        setHow(howLine(h, r))
        if (stateRef.current === 'thinking') setState('idle')
        if (flowRef.current !== flow) return CANCELLED
        if (r.intent === 'repeat' || r.intent === 'wake') continue // "WhoSaid" alone: ask again
        // A yes/no (or, where it is asked twice, a consent) that wasn't understood: once more, not dropped.
        if (r.intent === 'unknown' && retry && (expect === 'yesno' || expect === 'consent') && !reasked) { reasked = true; misses = 1; continue }
        if (r.intent === 'cancel') { setReply(prompts(lang).okStopped); return r } // "cancel", "never mind"
        if (r.intent === 'help') { await say((p) => (p.help || {})[screenOf()] || asked); continue }
        if (ELSEWHERE.includes(r.intent) && !(ANSWERS[expect] || []).includes(r.intent)) {
          // "Go to promises" instead of a name: do that, and drop the question.
          await globalRef.current?.(r, {})
          return { ...r, intent: 'cancel', redirected: true }
        }
        return r
      }
      return { intent: 'silence', text: '', name: '' }
    } finally {
      guided.current -= 1
      if (stateRef.current === 'thinking') setState('idle')
    }
  }, [say, hearOnce, lang]) // eslint-disable-line react-hooks/exhaustive-deps

  // What was said goes, understood, to: the standing question, the current screen, then the app-wide commands.
  // `opts.wake`: it came through the wake word, not a tap, so words nobody understands are let go quietly.
  const dispatch = useCallback(async (h, opts = {}) => {
    if (typeof h === 'string') h = { text: h, browser: h, source: 'browser' }
    const ticket = ++dispatchTicket.current
    setState('thinking')
    const exp = standing.current
    const screen = screenOf()
    let r
    understanding.current = true
    try {
      r = await understand(h, ctxFor({ expect: screen === 'record' ? 'command' : exp?.expect || 'any', asked: exp?.asked || '' }))
    } finally { understanding.current = false }
    if (ticket !== dispatchTicket.current) return // a newer tap took over while this was being understood
    setHow(howLine(h, r))
    await act(r, opts, exp)
  }, [lang]) // eslint-disable-line react-hooks/exhaustive-deps

  // Act on what was understood: the standing question, then the screen, then the app-wide commands.
  const act = async (r, opts = {}, exp = standing.current) => {
    window.__whosaidLast = r // what the last utterance was understood as (read by the voice scenario suite)
    // The app's name alone ("WhoSaid?"): listen for what comes next, as after a tap.
    if (r.intent === 'wake') { if (stateRef.current === 'thinking') setState('idle'); setTimeout(() => tapRef.current?.(), 0); return }
    try {
      if (exp && standing.current === exp && (ANSWERS[exp.expect] || []).includes(r.intent)) {
        standing.current = null
        await exp.onAnswer(r)
        return
      }
      const handled = handlerRef.current && (await handlerRef.current(r, opts))
      if (!handled && globalRef.current) await globalRef.current(r, opts)
    } finally {
      if (stateRef.current === 'thinking') setState('idle')
    }
  }

  // The big mic button: one utterance, understood and acted on.
  const tapMic = useCallback(async () => {
    const st = stateRef.current
    // A second tap while listening ends the utterance and answers it.
    // (Borrowing a screen's recogniser, there is nothing to end early: the tap lets go of it. Otherwise a tap
    // that finds nothing to end is ignored: it must never throw the answer away.)
    if (st === 'listening') { if (!finishListening() && lender.current) cancelFlow(); return }
    // WhoSaid has asked something ("Who is this?") and is waiting for the answer. People tap the mic to answer:
    // that must not cancel the question. While it is still speaking, the tap skips to listening.
    if (guided.current > 0) { if (st === 'speaking') { stopSpeaking(); shownWait.current?.() } return }
    if (st === 'thinking') {
      if (!understanding.current) return // already acting on it
      dispatchTicket.current += 1 // drop that one; listen to this
    }
    if (st === 'speaking') {
      // A reply spoken aloud: the tap stops the voice. A reply only shown: the tap means "listen to me", unless
      // a guided flow is between two questions (it is about to listen anyway).
      if (aloud.current) { stopSpeaking(); return }
      shownWait.current?.()
      if (activeFlow.current && activeFlow.current === flowRef.current) return
    }
    // A guided flow is between two questions (the voice's clip is playing): the tap skips the clip, and the
    // flow asks its question now. Listening here as well would be cut off by that question a moment later.
    if (activeFlow.current && activeFlow.current === flowRef.current && guided.current === 0) { stopAudio(); return }
    const exp = standing.current
    setReply(exp?.asked || '') // the last reply is done with; a question still waiting stays in view
    const h = await hearOnce({ expect: screenOf() === 'record' ? 'command' : exp?.expect || 'any', keepThinking: true })
    if (!h.text) {
      if (!h.error) setReply(prompts(lang).couldntHear)
      return
    }
    await dispatch(h)
  }, [hearOnce, dispatch, cancelFlow, lang])
  tapRef.current = tapMic

  const wakeOn = canRecognize && (handsFree || (canSpeak && eyesFree))
  useEffect(() => {
    // Not while the app listens, thinks or talks aloud (it would hear itself). A reply that is only shown is fine.
    if (!wakeOn || wakePaused || !(state === 'idle' || (state === 'speaking' && shownOnly))) return
    // The browser's recogniser hears one language, the app's. A second ear keeps the last few seconds of sound,
    // so a sentence the recogniser's words made no sense of (Telugu said to an English app) is heard again by
    // the server, which hears any language, as after a tap (13 Dec).
    const ear = keepClip()
    const again = async (said) => {
      // An English app asks for the words as English reads them (the rules are strongest there); a Hindi or
      // Telugu app has already listened in its own language, so the server is left to tell the language itself.
      const got = ear ? await hearClip(await ear.take(), String(lang).startsWith('en') ? lang : 'unknown') : null
      if (!got || got.text.toLowerCase() === (said || '').toLowerCase()) return null
      return { text: got.text, browser: said, source: 'server', language: got.language, offline: got.offline,
        english: got.english, alternatives: [said, ...got.alternatives].filter(Boolean).slice(0, 3) }
    }
    const stopEars = listenContinuously({
      lang,
      onText: (text, isFinal) => {
        if (!isFinal) {
          ear?.noteSpeech()
          // Words are coming in: show them as they come, so it is plain that the app is hearing. With the wake
          // word required, only once the sentence has started with it.
          const t = (text || '').trim()
          if (t && !ambientBusy.current && (!wakeWord || wakeCommand(t) !== null)) setAmbient({ phase: 'hearing', text: t }, 6000)
          return
        }
        const rest = wakeCommand(text)
        if (rest === null) {
          if (wakeWord) { setAmbient(null); return } // not said to the app
          // No wake word needed: read it with the rules, without touching the bar or the listener. Only when it
          // means something here (a command, an answer that is awaited, a question) is it shown and acted on;
          // ordinary talk is let go without a trace.
          const said = (text || '').trim()
          if (!said || ambientBusy.current) return
          ambientBusy.current = true
          const exp = standing.current
          let h = { text: said, browser: said, source: 'browser' }
          setAmbient({ phase: 'checking', text: said }, 12000)
          const began = Date.now()
          const ctx = () => ctxFor({ expect: exp?.expect || 'any', asked: exp?.asked || '', ambient: true })
          understand(h, ctx())
            .then(async (r) => {
              // The recogniser's words mean nothing here: perhaps they were said in another language. The
              // server hears the same sound again, and its words are read by the same rules.
              if ((!r || r.intent === 'unknown') && ear) {
                const h2 = await again(said)
                if (h2) {
                  const r2 = await understand(h2, ctx()).catch(() => null)
                  if (r2 && r2.intent !== 'unknown') { h = h2; r = r2; setAmbient({ phase: 'checking', text: h2.text }, 8000) }
                }
              }
              const shown = h.text
              // The rules answer in a few milliseconds: keep "checking" up long enough to be seen.
              await new Promise((res) => setTimeout(res, Math.max(0, 450 - (Date.now() - began))))
              if (stateRef.current === 'listening' || stateRef.current === 'thinking') { setAmbient(null); return }
              if (!r || r.intent === 'unknown') { setAmbient({ phase: 'ignored', text: said }, 2200); return }
              setAmbient(null)
              stop()
              wakeStop.current = null
              heardAt.current = Date.now()
              setHeard(shown)
              setHow(howLine(h, r))
              shownWait.current?.()
              setState('thinking')
              await act(r, { wake: true }, exp)
              setWakeTick((n) => n + 1)
            })
            .catch(() => { setAmbient(null) })
            .finally(() => { ambientBusy.current = false })
          return
        }
        setAmbient(null)
        heardAt.current = Date.now()
        setHeard(text)
        shownWait.current?.()
        // The name alone: listen for what comes next, as after a tap. Otherwise act on the words after it: the
        // server's hearing of them when it has one (the words after "WhoSaid" may be in another language than
        // the recogniser's), else the recogniser's.
        const heardAgain = rest && ear ? again(rest).catch(() => null) : Promise.resolve(null)
        heardAgain.then((h2) => {
          stop()
          wakeStop.current = null
          if (!rest) return tapRef.current?.()
          const words = h2 ? (wakeCommand(h2.text) ?? h2.text) : ''
          if (h2 && words) { setHeard(words); return dispatch({ ...h2, text: words }, { wake: true }) }
          return dispatch({ text: rest, browser: rest, source: 'browser' }, { wake: true })
        }).finally(() => setWakeTick((n) => n + 1))
      },
    })
    const stop = () => { stopEars(); ear?.stop() }
    wakeStop.current = stop
    return () => { stop(); if (wakeStop.current === stop) wakeStop.current = null }
  }, [wakeOn, wakePaused, state, shownOnly, lang, dispatch, wakeTick, wakeWord]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => () => cancelFlow(), [cancelFlow])

  const value = {
    lang, setLang, state, heard, how, reply, setReply, say, listen, ask, act, tapMic, noteStatus, cancelFlow, startFlow, flowRef, canSpeak, speakOn, setSpeakOn,
    speakMode, setSpeakMode, noteHeard,
    eyesFree: canSpeak && eyesFree, setEyesFree,
    canRecognize, setHandler: (fn) => { handlerRef.current = fn }, setGlobal: (fn) => { globalRef.current = fn },
    setLender: (l) => { lender.current = l },
    // What the open screen shows (voice labels), so "Speaker 2 is Ramesh" can be understood in context.
    setContext: (c) => { context.current = c || {} },
    // An answer still welcome after the question was let go ("Who is this?" then a pause: a tap and a name
    // carries on). Cleared when it is answered, on leaving the screen, or with clearExpect().
    expectNext: (e) => { standing.current = e },
    clearExpect: () => { standing.current = null },
    clearHeard: () => { setHeard(''); setHow('') },
    handsFree, setHandsFree, wakeOn: wakeOn && !wakePaused, setWakePaused, wakeWord, setWakeWord,
    // only while the always-on microphone is the one listening (a tap or a guided question has its own states)
    ambient: wakeOn && !wakePaused && (state === 'idle' || (state === 'speaking' && shownOnly)) ? ambient : null,
  }
  return <VoiceCtx.Provider value={value}>{children}</VoiceCtx.Provider>
}

export function useVoice() {
  return useContext(VoiceCtx)
}

// Screens call this to receive what the user says, understood: handler(result, opts) where result is
// { intent, name, a, b, to, question, scope, text, … }. Return true when the screen acted on it.
export function useVoiceHandler(fn) {
  const v = useVoice()
  const ref = useRef(fn)
  ref.current = fn
  useEffect(() => {
    v.setHandler((r, opts) => ref.current(r, opts))
    return () => v.setHandler(null)
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
}

export function VoiceBar({ hint }) {
  const v = useVoice()
  const p = prompts(v.lang)
  const amb = v.ambient // the always-on microphone is hearing, checking, or has just let something go
  const armed = v.wakeOn && v.state === 'idle' && !amb // always on, waiting for words
  const label = {
    listening: 'Listening… tap again when you are done', speaking: 'Speaking…', thinking: 'Thinking…',
    idle: amb ? 'Hearing you…' : armed ? 'The microphone is on. Tap to speak now' : 'Tap to speak',
  }[v.state]
  const micClass = amb ? (amb.phase === 'checking' ? 'mic-thinking' : amb.phase === 'hearing' ? 'mic-hearing' : 'mic-armed') : armed ? 'mic-armed' : `mic-${v.state}`
  return (
    <div className={`voicebar vb-${v.state} ${amb ? `vb-amb vb-amb-${amb.phase}` : ''} ${armed ? 'vb-armed' : ''}`} role="region" aria-label="Voice assistant"
      data-state={v.state} data-ambient={amb ? amb.phase : armed ? 'armed' : ''}>
      <div className="voicebar-text" aria-live="polite">
        {amb ? (
          // The always-on microphone at work: the words as they come, then what became of them.
          <>
            <div className="amb-line">
              <span className="amb-tag">{amb.phase === 'hearing' ? 'Hearing' : amb.phase === 'checking' ? 'Checking' : 'Not for me'}</span>
              {amb.phase === 'checking' && <span className="thinking-dots" aria-hidden="true"><i /><i /><i /></span>}
            </div>
            <div className={`heard amb-words ${amb.phase}`}>“{amb.text}”</div>
            {amb.phase === 'ignored' && <div className="hint">That isn’t a command or a question here, so I left it. Say “help” for what works.</div>}
          </>
        ) : (
          <>
            {v.state === 'listening' && v.reply && <div className="reply asked">{v.reply}</div>}
            {v.state === 'listening' && !v.heard && <div className="hint listening-hint">{p.listening || 'Listening…'}</div>}
            {v.heard && <div className="heard">“{v.heard}”</div>}
            {v.heard && v.how && v.state !== 'listening' && <div className="how">{v.how}</div>}
            {v.state === 'thinking' && <div className="reply thinking-dots" aria-label="Thinking"><i /><i /><i /></div>}
            {v.state !== 'thinking' && v.state !== 'listening' && v.reply && <div className="reply">{v.reply}</div>}
            {!v.heard && !v.reply && v.state === 'idle' && (
              <div className="hint">
                {v.wakeOn && <span className="amb-live"><i aria-hidden="true" />{v.wakeWord ? 'Listening for “Note, …”. ' : 'Listening: just say it. '}</span>}
                {hint || 'Say "start" to record, or "add a person".'}
              </div>
            )}
          </>
        )}
      </div>
      <button
        className={`mic ${micClass}`}
        onClick={v.tapMic}
        aria-label={label}
        title={label}
        data-state={v.state}
      >
        <span className="mic-wave" aria-hidden="true">{[0, 1, 2, 3, 4].map((i) => <i key={i} style={{ '--b': i }} />)}</span>
        <MicIcon />
        <span className="mic-label">{label}</span>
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
