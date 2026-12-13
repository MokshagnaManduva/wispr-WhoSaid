// Browser speech: hearing one utterance (hear), the always-on listener for the wake word and captions
// (listenContinuously), playing spoken replies, and microphone recording.
import { api } from './api.js'

const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition
export const canRecognize = !!Recognition

// ---- is the microphone open? ---------------------------------------------------
// Counted in one place, for the light in the top bar: every microphone stream this app opens (a recording, a
// voice being registered, the clip of a spoken command) and every browser recogniser that is running (the
// hands-free listener, the captions while recording). The light is on exactly while the count is above zero.
let micUsers = 0
const micWatchers = new Set()
function micChange(by) {
  micUsers = Math.max(0, micUsers + by)
  micWatchers.forEach((fn) => fn(micUsers > 0))
}
// onMic(fn): fn(true | false) now and on every change. Returns the function that stops watching.
export function onMic(fn) {
  micWatchers.add(fn)
  fn(micUsers > 0)
  return () => micWatchers.delete(fn)
}
// A browser recogniser counts from its "start" to its "end" (which also comes after stop, abort and errors).
function watchRecognizer(r) {
  let on = false
  r.addEventListener?.('start', () => { if (!on) { on = true; micChange(1) } })
  r.addEventListener?.('end', () => { if (on) { on = false; micChange(-1) } })
  return r
}

// ---- spoken replies ---------------------------------------------------------

export function stopSpeaking() {
  if (voiceAudio) { voiceAudio.pause(); voiceAudio.dispatchEvent(new Event('ended')) }
}

// Replies spoken by Sarvam (see /api/tts): one element, so a new reply or listening cuts the old one off.
let voiceAudio = null
export function playSpeech(blob) {
  stopSpeaking()
  return new Promise((resolve) => {
    const url = URL.createObjectURL(blob)
    const a = new Audio(url)
    voiceAudio = a
    // The speaking speed picked in Settings, beyond what the speech service itself can do (api.js `paced`).
    const rate = Number(blob.playRate) || 1
    if (rate > 1.01 && rate <= 2) { a.defaultPlaybackRate = rate; a.playbackRate = rate }
    let done = false
    const finish = () => {
      if (done) return
      done = true
      clearTimeout(guard)
      URL.revokeObjectURL(url)
      if (voiceAudio === a) voiceAudio = null
      resolve()
    }
    const guard = setTimeout(finish, 60000)
    a.onended = a.onerror = finish
    a.addEventListener('ended', finish)
    a.play().catch(finish) // autoplay blocked: show the text only
  })
}

// ---- hearing one utterance ---------------------------------------------------
//
// One way of hearing, used everywhere the app listens for one utterance: a mic tap, the answer to a question the
// app asked, what follows the wake word. The clip is recorded and sent to /api/stt (Sarvam, or the models on the
// WhoSaid computer), which hears any language; the Settings language only says which letters to prefer. The browser's own recogniser
// (Chrome sends it to Google; it hears only the Settings language) runs alongside: it shows the words as they
// are said, and its final words are used when the server can't hear the clip. A short, clear answer the app is
// waiting for ("yes", "no", "skip", "stop") is taken from the browser at once when it is sure (`quick`), without
// waiting for the server.
//
// Resolves with { text, language, english, alternatives, browser, source, offline }: `text` is '' when nothing
// was heard; `source` is 'server', 'browser' or 'quick'.

const EMPTY = Object.freeze({ text: '', browser: '', source: '' })
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

let current = null // the hearing in progress: { finish, cancel }
let oneShot = null // a browser-only recogniser in progress
let serverHears = true // false when the server has neither a Sarvam key nor its own speech models
export const setServerHears = (on) => { serverHears = !!on }

export function stopListening() {
  if (oneShot) { try { oneShot.abort() } catch { /* already stopped */ } oneShot = null }
  if (current) current.cancel()
}

// End the hearing now and use what was said so far (a second tap on the mic). False if nothing is being heard.
export function finishListening() {
  if (!current) return false
  current.finish()
  return true
}

const NO_EARS = 'Listening needs Chrome, Edge or Safari here, or a Sarvam key on the WhoSaid server. Use the buttons or type instead.'
const STT_WAIT_MS = 12000
const SERVER_DOWN = "I couldn't reach WhoSaid to hear that. Try again, or type."

// `onEnd` is called when the clip has ended and the words are being worked out (the bar stops saying "Listening").
export async function hear({ lang = 'en-IN', hint = 'any', onInterim, onEnd, quick, maxMs = 15000, pauseMs = 1100, noSpeechMs = 6000 } = {}) {
  stopListening()
  if (!serverHears) {
    if (!Recognition) throw new Error(NO_EARS)
    const text = await browserOnce({ lang, onInterim, timeoutMs: noSpeechMs + 3000 })
    return text ? { text, browser: text, source: 'browser' } : EMPTY
  }

  let endNow
  const ended = new Promise((r) => { endNow = r })
  let cancelled = false
  const me = { finish: () => endNow(), cancel: () => { cancelled = true; endNow() } }
  current = me

  // The browser's words, for show and as the fallback.
  let bFinal = ''
  let bInterim = ''
  let bAt = 0 // when the browser's recogniser last wrote something
  const browserText = () => `${bFinal} ${bInterim}`.trim()
  let live = null
  let liveDone = Promise.resolve()
  if (Recognition) {
    try {
      live = watchRecognizer(new Recognition())
      live.lang = lang
      live.continuous = true
      live.interimResults = true
      live.maxAlternatives = 1
      live.onresult = (e) => {
        let fin = ''
        let inter = ''
        for (let i = 0; i < e.results.length; i++) {
          if (e.results[i].isFinal) fin += `${e.results[i][0].transcript} `
          else inter += e.results[i][0].transcript
        }
        bFinal = fin.trim()
        bInterim = inter.trim()
        const said = browserText()
        bAt = performance.now()
        if (said) onInterim?.(said)
        if (quick && bFinal && !bInterim && quick(bFinal)) quickAt = performance.now()
      }
      live.onerror = () => {}
      liveDone = new Promise((r) => { live.onend = r })
    } catch { live = null }
  }

  // "Speaking" is a level clearly above the room's own (the floor follows the quietest recent level and creeps
  // up slowly), so the pause after the words is noticed in a hall too.
  let heard = false
  let quietSince = performance.now()
  let quickAt = 0
  const started = performance.now()
  let floor = 1
  let maxLvl = 0 // the loudest moment so far, and when the level was last near it
  let strongAt = 0
  let strongMs = 0
  let lastTick = performance.now()
  let rec
  try {
    rec = await startRecorder({
      denoise: true,
      onLevel: (lvl) => {
        const now = performance.now()
        floor = Math.min(floor * 1.003 + 0.0003, lvl)
        const loud = Math.max(0.08, floor * 1.8 + 0.03)
        if (lvl > maxLvl) maxLvl = lvl
        if (lvl > 0.08 && lvl > maxLvl * 0.5) { strongAt = now; strongMs += Math.min(60, now - lastTick) }
        lastTick = now
        if (lvl > loud) { heard = true; quietSince = now }
        // The answer had already begun when the mic opened (people answer the moment they see the question): the
        // first level became "the room", so nothing rose above it. Once the room's real level shows, well below
        // the loudest moment, those first words count as heard.
        // (A quarter of a second of it at least: the click of the tap itself is not an answer.)
        else if (!heard && strongMs > 250 && maxLvl > loud * 1.3 && maxLvl > floor * 3) { heard = true; quietSince = strongAt }
        if ((heard && now - quietSince > pauseMs)
          || (quickAt && now - quietSince > 300) // the browser already has a sure short answer
          || (!heard && !browserText() && now - started > noSpeechMs)
          // A loud room: the level never rose clearly above it, but the recogniser wrote words and has now been
          // quiet for a while. Without this the clip would run to the 15 s limit.
          || (!heard && bFinal && !bInterim && now - bAt > 1800)
          || now - started > maxMs) endNow()
      },
    })
  } catch (err) {
    if (current === me) current = null
    throw err
  }
  if (live) { try { live.start() } catch { live = null; liveDone = Promise.resolve() } }
  onInterim?.('')
  const guard = setTimeout(endNow, maxMs + 500) // the level meter stops in a hidden tab
  await ended
  clearTimeout(guard)
  if (current === me) current = null
  if (!cancelled) onEnd?.()
  // Let the browser finish its last words (stop, not abort), but never wait long for it.
  try { live?.stop() } catch { /* already stopped */ }
  const lastWords = Promise.race([liveDone, sleep(700)])
  const blob = await rec.stop()
  if (cancelled) { try { live?.abort() } catch { /* ignore */ } return EMPTY }
  if (!heard) { await lastWords; if (!browserText()) return EMPTY }
  if (quick) {
    await lastWords
    // Only words the recogniser has finished with: "No… it's Priya" must not be cut down to its "No".
    const b = bInterim ? '' : bFinal
    if (b && quick(b)) return { text: b, browser: b, source: 'quick' }
  }
  let res
  try {
    // The app language goes along as a hint, not a rule: with an English app, English said aloud comes back in
    // English letters; with a Hindi or Telugu app, never in the other one's letters.
    // Never wait long on the server: its models may be busy writing a whole recording.
    res = await Promise.race([
      api.stt(blob, lang || 'unknown', hint),
      sleep(STT_WAIT_MS).then(() => { throw new Error('timeout') }),
    ])
  } catch (err) {
    if (err.keyNotSet) serverHears = false // no key and no models there: the browser alone from now on
    await lastWords
    const b = browserText()
    if (b) return { text: b, browser: b, source: 'browser' }
    if (/microphone/i.test(err.message || '')) throw err
    throw new Error(err.keyNotSet ? NO_EARS : SERVER_DOWN)
  }
  await lastWords
  const b = browserText()
  let text = (res.text || '').trim()
  // Sarvam punctuates ("Home."): drop the full stop after a few words, keep a question mark.
  if (text.split(/\s+/).length <= 4) text = text.replace(/[.!।]+$/u, '')
  if (text) {
    const english = typeof res.english === 'string' ? res.english.trim() : ''
    const alternatives = Array.isArray(res.alternatives) ? res.alternatives.filter(Boolean).slice(0, 3) : []
    // Heard by the small models on the WhoSaid computer (Sarvam not answering), in the language the browser's
    // recogniser was listening in: the browser's words go first. On a two-second clip its recogniser is the
    // stronger of the two ("Who said Starve?" was "WhoSaid, start"; "Marioner" was "Mokshagna"). The server's
    // words stay as the other reading. Another language than the app's: the server's words, as always.
    const base = (l) => String(l || '').split('-')[0].toLowerCase()
    if (res.offline && b && base(res.language) === base(lang) && b.toLowerCase() !== text.toLowerCase()) {
      return { text: b, browser: b, source: 'browser', language: lang, offline: true, english, alternatives: [text, ...alternatives].slice(0, 3) }
    }
    return { text, browser: b, source: 'server', language: res.language || '', offline: !!res.offline, english, alternatives }
  }
  // The server wasn't sure. The browser may still have heard it (in the Settings language).
  return b ? { text: b, browser: b, source: 'browser' } : EMPTY
}

// The browser's recogniser alone, for one utterance (when the server can't hear anything).
function browserOnce({ lang, onInterim, timeoutMs }) {
  return new Promise((resolve, reject) => {
    const r = watchRecognizer(new Recognition())
    oneShot = r
    r.lang = lang
    r.interimResults = true
    r.continuous = false
    r.maxAlternatives = 1
    let finalText = ''
    let interim = ''
    let done = false
    const me = { finish: () => { try { r.stop() } catch { finish() } }, cancel: () => { finalText = ''; interim = ''; finish() } }
    current = me
    const finish = (err) => {
      if (done) return
      done = true
      clearTimeout(timer)
      if (oneShot === r) oneShot = null
      if (current === me) current = null
      try { r.abort() } catch { /* ignore */ }
      err ? reject(err) : resolve((finalText || interim).trim())
    }
    const timer = setTimeout(() => finish(), timeoutMs)
    r.onresult = (e) => {
      let fin = ''
      interim = ''
      for (let i = 0; i < e.results.length; i++) {
        if (e.results[i].isFinal) fin += `${e.results[i][0].transcript} `
        else interim += e.results[i][0].transcript
      }
      finalText = fin.trim()
      onInterim?.(`${finalText} ${interim}`.trim())
      if (e.results[e.results.length - 1].isFinal) finish()
    }
    r.onerror = (e) => {
      if (['no-speech', 'aborted'].includes(e.error)) finish()
      else if (e.error === 'not-allowed') finish(new Error('The microphone is blocked. Allow it for this site (the icon in the address bar), then try again.'))
      else if (e.error === 'language-not-supported') finish(new Error(`This browser can't listen in ${lang}. Try English in Settings.`))
      else if (e.error === 'network' || e.error === 'service-not-allowed') finish(new Error('Listening needs the internet right now. Use the buttons or type instead.'))
      else finish(new Error(`Speech recognition error: ${e.error}`))
    }
    r.onend = () => finish()
    try { r.start() } catch (err) { finish(err) }
  })
}

// Keep listening in the background (hands-free "WhoSaid, …" and live captions while recording).
// `onError(code)`: the recogniser's own error ('network' with no internet), for a screen that lends it out.
export function listenContinuously({ lang = 'en-IN', onText, onError }) {
  if (!Recognition) return () => {}
  let stopped = false
  let r = null
  const start = () => {
    if (stopped) return
    r = watchRecognizer(new Recognition())
    r.lang = lang
    r.continuous = true
    r.interimResults = true
    r.onresult = (e) => {
      for (let i = e.resultIndex; i < e.results.length; i++) {
        onText(e.results[i][0].transcript, e.results[i].isFinal)
      }
    }
    r.onerror = (e) => { if (e.error === 'not-allowed') stopped = true; onError?.(e.error) }
    r.onend = () => { if (!stopped) setTimeout(start, 300) }
    try { r.start() } catch { /* restarted too fast; onend will retry */ }
  }
  start()
  return () => { stopped = true; try { r?.abort() } catch { /* ignore */ } }
}

// A second ear for the always-on microphone (13 Dec). The browser's recogniser listens in one language, the
// app's: Telugu said to an English app comes out as English-sounding nonsense. While the always-on microphone
// is armed, this keeps the last few seconds of sound, so that a sentence the recogniser could not make sense of
// can be heard again by the server (Sarvam: any language), exactly as after a tap on the mic.
//   noteSpeech()  the recogniser is writing words: don't start the clip afresh in the middle of a sentence
//   take()        the sound since the clip began (a few seconds of lead-in and the sentence), or null
//   stop()        give the microphone back
// The clip starts afresh every `windowMs` while nobody speaks, so it never holds more than that of old sound.
export function keepClip({ windowMs = 6000 } = {}) {
  if (!serverHears || !navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) return null
  let stream = null
  let rec = null
  let chunks = []
  let startedAt = 0
  let speechAt = 0
  let stopped = false
  let timer = 0
  const mime = pickMime()
  const begin = () => {
    if (stopped || !stream) return
    chunks = []
    const mine = chunks
    try {
      rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined)
      rec.ondataavailable = (e) => { if (e.data.size) mine.push(e.data) }
      rec.start()
      startedAt = performance.now()
    } catch { rec = null }
  }
  const end = () => new Promise((resolve) => {
    const r = rec
    const mine = chunks
    rec = null
    if (!r || r.state === 'inactive') { resolve(null); return }
    r.onstop = () => resolve(mine.length ? new Blob(mine, { type: r.mimeType || 'audio/webm' }) : null)
    try { r.stop() } catch { resolve(null) }
  })
  navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
    .then((st) => {
      if (stopped) { st.getTracks().forEach((t) => t.stop()); return }
      stream = st
      begin()
      timer = setInterval(() => {
        const now = performance.now()
        if (rec && now - startedAt > windowMs && now - speechAt > 2500) end().then(begin)
      }, 500)
    })
    .catch(() => { /* no microphone for this: the recogniser's words are all there is */ })
  return {
    noteSpeech: () => { speechAt = performance.now() },
    take: async () => {
      if (stopped || !rec) return null
      const blob = await end()
      begin()
      return blob
    },
    stop: () => {
      stopped = true
      clearInterval(timer)
      try { rec?.stop() } catch { /* ignore */ }
      rec = null
      stream?.getTracks().forEach((t) => t.stop())
    },
  }
}

// The server's hearing of a clip, for the always-on microphone: { text, english, alternatives, language,
// offline } or null (nothing heard, the server slow or away).
export async function hearClip(blob, lang, waitMs = 6000) {
  if (!blob || !serverHears) return null
  try {
    const res = await Promise.race([api.stt(blob, lang || 'unknown', 'any'), sleep(waitMs).then(() => null)])
    let text = (res?.text || '').trim()
    if (!text) return null
    if (text.split(/\s+/).length <= 4) text = text.replace(/[.!।]+$/u, '')
    return { text, english: typeof res.english === 'string' ? res.english.trim() : '', language: res.language || '',
      offline: !!res.offline, alternatives: Array.isArray(res.alternatives) ? res.alternatives.filter(Boolean).slice(0, 3) : [] }
  } catch (err) {
    if (err.keyNotSet) serverHears = false
    return null
  }
}

// ---- microphone recording -------------------------------------------------

export function pickMime() {
  const types = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus']
  return types.find((t) => window.MediaRecorder?.isTypeSupported?.(t)) || ''
}

// Records from the mic; exposes a live level (0..1) for meters and noise checks. onChunk gets each
// one-second piece as it arrives (Recording keeps them in IndexedDB until the upload succeeds).
// denoise: the browser's own noise suppression. Off for conversations and voice registration, because
// it distorts voices and roughly tripled wrong names in the hall benchmark (11 Dec); on for short
// spoken questions, where only the words matter.
// `tail`: also keep the last 12 seconds of sound in memory, so `tail()` can hand back a short WAV while the
// recording goes on ("Tell me who this is" checks it against the saved voices). Off unless asked for.
export async function startRecorder({ onLevel, onChunk, denoise = false, tail = false } = {}) {
  if (!navigator.mediaDevices?.getUserMedia) {
    throw new Error('This browser cannot use the microphone here. Open the app on http://localhost or https.')
  }
  let stream
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: denoise, autoGainControl: true },
    })
  } catch (err) {
    // The browser's own words ("Permission denied", "Requested device not found") don't say what to do.
    const blocked = err.name === 'NotAllowedError' || err.name === 'SecurityError'
    const none = err.name === 'NotFoundError' || err.name === 'OverconstrainedError'
    throw Object.assign(new Error(blocked ? 'The microphone is blocked. Allow it for this site (the icon in the address bar), then try again.'
      : none ? 'No microphone was found. Plug one in or check the sound settings, then try again.'
        : 'The microphone could not be started. Close other apps that are using it, then try again.'), { name: err.name })
  }
  micChange(1) // the stream is open; given back once, in stop() or cancel() below
  let open = true
  const closed = () => { if (open) { open = false; micChange(-1) } }
  const mime = pickMime()
  const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined)
  const chunks = []
  rec.ondataavailable = (e) => {
    if (!e.data.size) return
    chunks.push(e.data)
    onChunk?.(e.data)
  }

  const ctx = new (window.AudioContext || window.webkitAudioContext)()
  const src = ctx.createMediaStreamSource(stream)
  const analyser = ctx.createAnalyser()
  analyser.fftSize = 1024
  src.connect(analyser)
  const buf = new Float32Array(analyser.fftSize)
  let raf = 0
  const tick = () => {
    analyser.getFloatTimeDomainData(buf)
    let sum = 0
    for (const x of buf) sum += x * x
    onLevel?.(Math.min(1, Math.sqrt(sum / buf.length) * 6))
    raf = requestAnimationFrame(tick)
  }
  tick()
  // The rolling tail: raw samples from the same stream, in 4096-sample blocks, oldest dropped.
  const TAIL_S = 12
  const blocks = []
  let held = 0
  let tap = null
  if (tail && ctx.createScriptProcessor) {
    try {
      tap = ctx.createScriptProcessor(4096, 1, 1)
      tap.onaudioprocess = (e) => {
        const b = new Float32Array(e.inputBuffer.getChannelData(0))
        blocks.push(b); held += b.length
        while (held - blocks[0].length > TAIL_S * ctx.sampleRate) held -= blocks.shift().length
      }
      src.connect(tap)
      tap.connect(ctx.destination) // it writes nothing to its output: silent, but the node only runs when connected
    } catch { tap = null }
  }
  // The last `seconds` of sound as a 16 kHz mono WAV, or null when there is less than 2 seconds of it.
  const tailWav = (seconds = 10) => {
    if (!tap || held < 2 * ctx.sampleRate) return null
    const all = new Float32Array(held)
    let o = 0
    for (const b of blocks) { all.set(b, o); o += b.length }
    const from = Math.max(0, all.length - Math.round(seconds * ctx.sampleRate))
    const step = ctx.sampleRate / 16000
    const n = Math.floor((all.length - from) / step)
    const view = new DataView(new ArrayBuffer(44 + n * 2))
    const str = (at, s) => { for (let i = 0; i < s.length; i++) view.setUint8(at + i, s.charCodeAt(i)) }
    str(0, 'RIFF'); view.setUint32(4, 36 + n * 2, true); str(8, 'WAVEfmt '); view.setUint32(16, 16, true)
    view.setUint16(20, 1, true); view.setUint16(22, 1, true); view.setUint32(24, 16000, true)
    view.setUint32(28, 32000, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true)
    str(36, 'data'); view.setUint32(40, n * 2, true)
    for (let i = 0; i < n; i++) {
      // the mean of the samples each output sample stands for: a plain low-pass before taking every third one
      const a = from + Math.floor(i * step)
      const z = Math.min(all.length, from + Math.floor((i + 1) * step))
      let sum = 0
      for (let k = a; k < z; k++) sum += all[k]
      const x = Math.max(-1, Math.min(1, sum / Math.max(1, z - a)))
      view.setInt16(44 + i * 2, x < 0 ? x * 0x8000 : x * 0x7fff, true)
    }
    return new Blob([view.buffer], { type: 'audio/wav' })
  }
  rec.start(1000)

  return {
    tail: tailWav,
    stop: () => new Promise((resolve) => {
      rec.onstop = () => {
        cancelAnimationFrame(raf)
        stream.getTracks().forEach((t) => t.stop())
        closed()
        ctx.close()
        resolve(new Blob(chunks, { type: rec.mimeType || 'audio/webm' }))
      }
      rec.state === 'inactive' ? rec.onstop() : rec.stop()
    }),
    cancel: () => {
      cancelAnimationFrame(raf)
      try { rec.stop() } catch { /* ignore */ }
      stream.getTracks().forEach((t) => t.stop())
      closed()
      ctx.close()
    },
  }
}
