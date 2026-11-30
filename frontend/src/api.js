// Thin wrapper over the WhoSaid backend. The browser-only build (VITE_STATIC) swaps in staticApi.js.
import { staticApi } from './staticApi.js'

async function call(method, url, body) {
  const opts = { method, headers: {} }
  if (body instanceof FormData) opts.body = body
  else if (body !== undefined) {
    opts.headers['content-type'] = 'application/json'
    opts.body = JSON.stringify(body)
  }
  const res = await fetch(url, opts)
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const err = new Error(data.detail || `Request failed (${res.status})`)
    err.keyNotSet = !!data.key_not_set
    throw err
  }
  return data
}

function audioForm(blob, fields = {}) {
  const fd = new FormData()
  const ext = blob.type.includes('mp4') ? 'mp4' : blob.type.includes('ogg') ? 'ogg' : blob.type.includes('wav') ? 'wav' : 'webm'
  fd.append('audio_file', blob, `audio.${ext}`)
  Object.entries(fields).forEach(([k, v]) => fd.append(k, v))
  return fd
}

const serverApi = {
  static: false,
  status: () => call('GET', '/api/status'),
  people: () => call('GET', '/api/people'),
  registerPerson: (name, blob) => call('POST', '/api/people', audioForm(blob, { name, consent: 'true' })),
  deletePerson: (id) => call('DELETE', `/api/people/${id}`),
  recordings: () => call('GET', '/api/recordings'),
  recording: (id) => call('GET', `/api/recordings/${id}`),
  deleteRecording: (id) => call('DELETE', `/api/recordings/${id}`),
  upload: (blob, title = '') => call('POST', '/api/recordings', audioForm(blob, { title })),
  demos: () => call('GET', '/api/demos'),
  loadDemo: (id = 'clinic') => call('POST', '/api/recordings/demo', { id }),
  understand: (text, expect = 'command') => call('POST', '/api/understand', { text, expect }),
  nameSpeaker: (sid, name, saveVoice = false) => call('POST', `/api/speakers/${sid}/name`, { name, save_voice: saveVoice }),
  confirmSpeaker: (sid, yes) => call('POST', `/api/speakers/${sid}/confirm`, { yes }),
  skipSpeaker: (sid) => call('POST', `/api/speakers/${sid}/skip`),
  mergeSpeaker: (sid, into) => call('POST', `/api/speakers/${sid}/merge`, { into }),
  reassign: (segId, speakerId) => call('POST', `/api/segments/${segId}/speaker`, { speaker_id: speakerId }),
  insights: (id) => call('POST', `/api/recordings/${id}/insights`),
  ask: (id, question) => call('POST', `/api/recordings/${id}/ask`, { question }),
  translate: (id, target = 'en-IN') => call('POST', `/api/recordings/${id}/translate`, { target }),
  stt: (blob, language) => call('POST', '/api/stt', audioForm(blob, { language })),
  clipUrl: (id, start, end) => `/api/recordings/${id}/clip?start=${start.toFixed(2)}&end=${end.toFixed(2)}`,
}

export const api = import.meta.env.VITE_STATIC ? staticApi : serverApi

// Play an audio URL and resolve when it finishes (or fails). A "#t=start,end" URL plays just that part:
// the file is fetched once and played from memory, so seeking works on any static host.
let currentAudio = null
const blobs = {}
export function playUrl(url) {
  stopAudio()
  const m = /^(.*)#t=([\d.]+),([\d.]+)$/.exec(url)
  return new Promise((resolve) => {
    let done = false
    let a = null
    const finish = () => { if (!done) { done = true; a?.pause(); resolve() } }
    const start = (src, from, to) => {
      if (done) return
      a = new Audio(src)
      currentAudio = a
      a.onended = a.onerror = finish
      if (to != null) {
        a.addEventListener('loadedmetadata', () => { a.currentTime = from })
        a.addEventListener('timeupdate', () => { if (a.currentTime >= to) finish() })
      }
      a.play().catch(finish)
    }
    currentAudio = { pause: finish }
    if (!m) return start(url)
    const [, file, from, to] = m
    ;(blobs[file] ||= fetch(file).then((r) => r.blob()).then((b) => URL.createObjectURL(b)))
      .then((src) => start(src, parseFloat(from), parseFloat(to)), finish)
  })
}
export function stopAudio() {
  if (currentAudio) { currentAudio.pause(); currentAudio = null }
}
