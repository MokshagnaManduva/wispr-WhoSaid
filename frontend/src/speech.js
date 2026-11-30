// Browser speech: recognition (Web Speech API, no key needed in Chrome/Edge/Safari),
// a Sarvam fallback for other browsers, text-to-speech, and microphone recording.
import { api } from './api.js'

const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition
export const canRecognize = !!Recognition

// ---- text to speech -------------------------------------------------------

let voices = []
function loadVoices() { voices = window.speechSynthesis ? window.speechSynthesis.getVoices() : [] }
if (window.speechSynthesis) {
  loadVoices()
  window.speechSynthesis.onvoiceschanged = loadVoices
}

export function hasVoiceFor(lang) {
  loadVoices()
  const base = lang.split('-')[0]
  return voices.some((v) => v.lang.replace('_', '-').startsWith(base))
}

function pickVoice(lang) {
  const norm = (l) => l.replace('_', '-').toLowerCase()
  const want = lang.toLowerCase()
  const base = want.split('-')[0]
  return voices.find((v) => norm(v.lang) === want && /google|natural|premium|enhanced/i.test(v.name))
    || voices.find((v) => norm(v.lang) === want)
    || voices.find((v) => norm(v.lang).startsWith(base))
}

export function speak(text, lang = 'en-IN') {
  return new Promise((resolve) => {
    const synth = window.speechSynthesis
    if (!synth || !text) return resolve()
    synth.cancel()
    const u = new SpeechSynthesisUtterance(text)
    const v = pickVoice(lang)
    if (v) u.voice = v
    u.lang = v ? v.lang : lang
    u.rate = 1
    let done = false
    const finish = () => { if (!done) { done = true; clearTimeout(guard); resolve() } }
    // Some browsers never fire onend; never let a prompt block the flow.
    const guard = setTimeout(finish, Math.max(2500, text.length * 95))
    u.onend = finish
    u.onerror = finish
    synth.speak(u)
  })
}

export function stopSpeaking() {
  window.speechSynthesis?.cancel()
}

// ---- listening ------------------------------------------------------------

let active = null
export function stopListening() {
  if (active) { try { active.abort() } catch { /* already stopped */ } active = null }
}

// Listen for one utterance. Resolves with the text ('' if nothing was heard).
export function listenOnce({ lang = 'en-IN', onInterim, timeoutMs = 9000 } = {}) {
  if (!Recognition) return recordAndTranscribe({ lang, onInterim })
  stopListening()
  return new Promise((resolve, reject) => {
    const r = new Recognition()
    active = r
    r.lang = lang
    r.interimResults = true
    r.continuous = false
    r.maxAlternatives = 1
    let finalText = ''
    let done = false
    const finish = (err) => {
      if (done) return
      done = true
      clearTimeout(timer)
      if (active === r) active = null
      try { r.stop() } catch { /* ignore */ }
      err ? reject(err) : resolve(finalText.trim())
    }
    const timer = setTimeout(() => finish(), timeoutMs)
    r.onresult = (e) => {
      let interim = ''
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i]
        if (res.isFinal) finalText += res[0].transcript + ' '
        else interim += res[0].transcript
      }
      onInterim?.((finalText + interim).trim())
      if (e.results[e.results.length - 1].isFinal) finish()
    }
    r.onerror = (e) => {
      if (['no-speech', 'aborted'].includes(e.error)) finish()
      else if (e.error === 'not-allowed') finish(new Error('Microphone permission was denied.'))
      else if (e.error === 'language-not-supported') finish(new Error(`This browser can't listen in ${lang}. Try English in Settings.`))
      else finish(new Error(`Speech recognition error: ${e.error}`))
    }
    r.onend = () => finish()
    try { r.start() } catch (err) { finish(err) }
  })
}

// Keep listening in the background (hands-free "WhoSaid, start/stop" and live captions).
export function listenContinuously({ lang = 'en-IN', onText }) {
  if (!Recognition) return () => {}
  let stopped = false
  let r = null
  const start = () => {
    if (stopped) return
    r = new Recognition()
    r.lang = lang
    r.continuous = true
    r.interimResults = true
    r.onresult = (e) => {
      for (let i = e.resultIndex; i < e.results.length; i++) {
        onText(e.results[i][0].transcript, e.results[i].isFinal)
      }
    }
    r.onerror = (e) => { if (e.error === 'not-allowed') stopped = true }
    r.onend = () => { if (!stopped) setTimeout(start, 300) }
    try { r.start() } catch { /* restarted too fast; onend will retry */ }
  }
  start()
  return () => { stopped = true; try { r?.abort() } catch { /* ignore */ } }
}

// ---- microphone recording -------------------------------------------------

export function pickMime() {
  const types = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus']
  return types.find((t) => window.MediaRecorder?.isTypeSupported?.(t)) || ''
}

// Records from the mic; exposes a live level (0..1) for meters and noise checks.
export async function startRecorder({ onLevel } = {}) {
  if (!navigator.mediaDevices?.getUserMedia) {
    throw new Error('This browser cannot use the microphone here. Open the app on http://localhost or https.')
  }
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  })
  const mime = pickMime()
  const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined)
  const chunks = []
  rec.ondataavailable = (e) => e.data.size && chunks.push(e.data)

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
  rec.start(1000)

  return {
    stop: () => new Promise((resolve) => {
      rec.onstop = () => {
        cancelAnimationFrame(raf)
        stream.getTracks().forEach((t) => t.stop())
        ctx.close()
        resolve(new Blob(chunks, { type: rec.mimeType || 'audio/webm' }))
      }
      rec.state === 'inactive' ? rec.onstop() : rec.stop()
    }),
    cancel: () => {
      cancelAnimationFrame(raf)
      try { rec.stop() } catch { /* ignore */ }
      stream.getTracks().forEach((t) => t.stop())
      ctx.close()
    },
  }
}

// Fallback for browsers without built-in recognition: record until a pause, send to Sarvam.
async function recordAndTranscribe({ lang, onInterim }) {
  let heard = false
  let quietSince = performance.now()
  const started = performance.now()
  let finish
  const done = new Promise((r) => { finish = r })
  const rec = await startRecorder({
    onLevel: (lvl) => {
      const now = performance.now()
      if (lvl > 0.08) { heard = true; quietSince = now }
      if ((heard && now - quietSince > 1300) || now - started > 8000) finish()
    },
  })
  onInterim?.('…')
  await done
  const blob = await rec.stop()
  if (!heard) return ''
  const res = await api.stt(blob, lang)
  return res.text || ''
}
