// Thin wrapper over the WhoSaid backend.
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

export const api = {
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

// Play an audio URL and resolve when it finishes (or fails).
let currentAudio = null
export function playUrl(url) {
  stopAudio()
  return new Promise((resolve) => {
    const a = new Audio(url)
    currentAudio = a
    a.onended = a.onerror = () => resolve()
    a.play().catch(() => resolve())
  })
}
export function stopAudio() {
  if (currentAudio) { currentAudio.pause(); currentAudio = null }
}
