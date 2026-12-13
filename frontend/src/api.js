// Thin wrapper over the WhoSaid backend.
// The server's reason as a sentence. FastAPI's own validation errors (422) arrive as a list, not a sentence.
const detailOf = (data, status) => (typeof data.detail === 'string' ? data.detail : status === 422 ? "That address or request isn't valid." : '')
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
    const err = new Error(detailOf(data, res.status) || `Request failed (${res.status})`)
    err.keyNotSet = !!data.key_not_set
    err.status = res.status
    err.code = data.code // e.g. 'too_noisy' from registration
    throw err
  }
  return data
}

// Upload a recording, trying 3 times (waits of 1 s and 3 s) when the network drops or the server is busy
// or failing. A refusal such as "too short" (4xx) is final at once.
async function uploadWithRetry(blob, title, onRetry, tries = 3) {
  for (let i = 1; ; i++) {
    try {
      return await call('POST', '/api/recordings', audioForm(blob, { title }))
    } catch (e) {
      const retryable = !e.status || e.status === 408 || e.status === 429 || e.status >= 500
      if (!e.status) e.message = "Couldn't reach WhoSaid. Check the connection."
      if (!retryable || i >= tries) throw e
      onRetry?.(i)
      await new Promise((r) => setTimeout(r, 1000 * 3 ** (i - 1)))
    }
  }
}

// For endpoints that answer with audio: the blob, plus the response for headers.
async function callBlob(method, url, body) {
  const res = await fetch(url, { method, headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    const err = new Error(detailOf(data, res.status) || `Request failed (${res.status})`)
    err.keyNotSet = !!data.key_not_set
    throw err
  }
  return { blob: await res.blob(), res }
}

function audioForm(blob, fields = {}) {
  const fd = new FormData()
  // A file the user picked keeps its own ending (the server tells audio from video by it); a recording made
  // here is named by its type.
  const own = /\.([a-z0-9]{2,5})$/i.exec(blob.name || '')?.[1]?.toLowerCase()
  const ext = own || (blob.type.includes('mp4') ? 'mp4' : blob.type.includes('ogg') ? 'ogg' : blob.type.includes('wav') ? 'wav' : 'webm')
  fd.append('audio_file', blob, `audio.${ext}`)
  Object.entries(fields).forEach(([k, v]) => fd.append(k, v))
  return fd
}

// How fast the app speaks, picked in Settings: 1 to 2 times its usual pace (null = never set: the usual pace,
// and the "Tell me who this is" recap a little faster). The speech service itself goes up to about 1.66 times
// the app's usual pace, so above that the rest is made up by playing the audio faster (speech.js playSpeech
// reads `playRate` off the blob; the browser keeps the pitch).
const SERVICE_MAX = 1.66
export const speakSpeed = () => {
  try { const x = parseFloat(localStorage.getItem('whosaid.speed')); return x >= 1 && x <= 2 ? x : null } catch { return null }
}
export const setSpeakSpeed = (x) => { try { localStorage.setItem('whosaid.speed', String(x)) } catch { /* private mode */ } }
const paced = (blob, total, served) => { try { blob.playRate = total / served } catch { /* played as it is */ } return blob }

// The voice picked in Settings for spoken replies ('' = the app's own choice).
export const pickedVoice = () => { try { return localStorage.getItem('whosaid.voice') || '' } catch { return '' } }
export const pickVoice = (id) => { try { id ? localStorage.setItem('whosaid.voice', id) : localStorage.removeItem('whosaid.voice') } catch { /* private mode */ } }

export const api = {
  // speed: times the app's usual speaking pace (1 = as everywhere else).
  // The voice is the one picked in Settings (kept in this browser; the server ignores one it does not offer).
  // speed: this reply's own speed, used when no speaking speed has been picked in Settings (the recap's 1.07).
  tts: async (text, lang, speed = 1) => {
    const total = speakSpeed() ?? speed
    const served = Math.min(total, SERVICE_MAX)
    return paced((await callBlob('POST', '/api/tts', { text, lang, speed: served, voice: pickedVoice() })).blob, total, served)
  },
  voices: () => call('GET', '/api/voices'),
  audioSummary: async (id, lang) => {
    const { blob, res } = await callBlob('POST', `/api/recordings/${id}/audio-summary`, { lang, tz: new Date().getTimezoneOffset() })
    const name = /filename="?([^";]+)/.exec(res.headers.get('content-disposition') || '')?.[1] || 'whosaid-summary.mp3'
    // The voice note is made at the usual pace (it is also what gets shared); read aloud here, it plays at the
    // picked speed.
    return { blob: paced(blob, speakSpeed() ?? 1, 1), name, text: decodeURIComponent(res.headers.get('x-recap-text') || '') }
  },
  // The named transcript as plain text. view: original | english | both.
  transcriptUrl: (id, view = 'original', download = true) => `/api/recordings/${id}/transcript.txt?view=${view}&tz=${new Date().getTimezoneOffset()}${download ? '' : '&download=false'}`,
  transcriptText: async (id, view = 'original') => {
    const res = await fetch(`/api/recordings/${id}/transcript.txt?view=${view}&download=false&tz=${new Date().getTimezoneOffset()}`)
    if (!res.ok) throw new Error("Couldn't get the transcript.")
    return res.text()
  },
  minutesUrl: (id, download = true) => `/api/recordings/${id}/minutes.md?tz=${new Date().getTimezoneOffset()}${download ? '' : '&download=false'}`,
  status: () => call('GET', '/api/status'),
  people: () => call('GET', '/api/people'),
  // consent = the person said "I agree" (or the consent button was pressed); the server refuses without it.
  // `expected`: the sentences shown to be read aloud, `language` their language: the server checks they were read.
  registerPerson: (name, blob, consent, expected = '', language = '') =>
    call('POST', '/api/people', audioForm(blob, { name, consent: String(!!consent), expected, language })),
  // Erases their voice everywhere; keepNames leaves the name on old conversations (else they become Speaker N).
  deletePerson: (id, keepNames = false) => call('DELETE', `/api/people/${id}${keepNames ? '?keep_names=true' : ''}`),
  renamePerson: (id, name) => call('PATCH', `/api/people/${id}`, { name }),
  // Fix a misspelt name: a person changes everywhere; a voice linked to nobody changes in its conversation.
  fixName: (speaker, name) => (speaker.person_id
    ? call('PATCH', `/api/people/${speaker.person_id}`, { name })
    : call('PATCH', `/api/speakers/${speaker.id}`, { label: name })),
  recordings: () => call('GET', '/api/recordings'),
  recording: (id) => call('GET', `/api/recordings/${id}`),
  deleteRecording: (id) => call('DELETE', `/api/recordings/${id}`),
  renameRecording: (id, title) => call('PATCH', `/api/recordings/${id}`, { title }),
  peaks: (id) => call('GET', `/api/recordings/${id}/peaks`),
  editLine: (segId, text) => call('PATCH', `/api/segments/${segId}`, { text }),
  undoEdit: (segId) => call('PATCH', `/api/segments/${segId}`, { revert: true }),
  audioUrl: (id) => `/api/recordings/${id}/audio`,
  person: (id) => call('GET', `/api/people/${id}`),
  search: (q, person) => call('GET', `/api/search?q=${encodeURIComponent(q)}${person ? `&person=${person}` : ''}`),
  tasks: (done) => call('GET', `/api/tasks${done === undefined ? '' : `?done=${done}`}`),
  setTask: (id, done) => call('PATCH', `/api/tasks/${id}`, { done }),
  me: () => call('GET', '/api/me'),
  setMe: (personId) => call('PUT', '/api/me', { person_id: personId ?? null }),
  myTasksIcsUrl: '/api/tasks/ics',
  askAll: (question, personId) => call('POST', '/api/ask', { question, person_id: personId || null }),
  upload: (blob, title = '', onRetry) => uploadWithRetry(blob, title, onRetry),
  demos: () => call('GET', '/api/demos'),
  loadDemo: (id = 'clinic') => call('POST', '/api/recordings/demo', { id }),
  // What an utterance means (see understand.js): { text, english, alternatives, screen, expect, asked, lang, speakers, people }.
  understand: (body) => call('POST', '/api/understand', body),
  nameSpeaker: (sid, name, saveVoice = false) => call('POST', `/api/speakers/${sid}/name`, { name, save_voice: saveVoice }),
  confirmSpeaker: (sid, yes) => call('POST', `/api/speakers/${sid}/confirm`, { yes }),
  skipSpeaker: (sid) => call('POST', `/api/speakers/${sid}/skip`),
  // A name the app took from the conversation and got wrong: back to "Speaker N".
  unnameSpeaker: (sid) => call('POST', `/api/speakers/${sid}/unname`),
  mergeSpeaker: (sid, into) => call('POST', `/api/speakers/${sid}/merge`, { into }),
  reassign: (segId, speakerId) => call('POST', `/api/segments/${segId}/speaker`, { speaker_id: speakerId }),
  insights: (id) => call('POST', `/api/recordings/${id}/insights`),
  // voices: ids of people whose saved voice was heard in the last while (whoisVoice), surest first.
  whois: (text, prev = '', voices = []) => call('POST', '/api/whois', { text, prev, voices }),
  // The last few seconds of the recording in progress (a WAV), checked against the saved voices.
  whoisVoice: (wav) => { const f = new FormData(); f.append('audio_file', wav, 'tail.wav'); return call('POST', '/api/whois/voice', f) },
  // The visit report for a clinic or hospital conversation; ai: have a model write the clinic demo's too.
  report: (id, ai = false) => call('POST', `/api/recordings/${id}/report`, { ai }),
  freshDemo: (id) => call('POST', `/api/recordings/${id}/fresh`),
  ask: (id, question) => call('POST', `/api/recordings/${id}/ask`, { question }),
  translate: (id, target = 'en-IN') => call('POST', `/api/recordings/${id}/translate`, { target }),
  transcribe: (id) => call('POST', `/api/recordings/${id}/transcribe`),
  // hint: what the app is listening for (name | yesno | consent | command | question), to help the server hear it.
  stt: (blob, language = 'unknown', hint = '') => call('POST', '/api/stt', audioForm(blob, hint ? { language, hint } : { language })),
  // The original audio of a slice, as MP3, to send as proof.
  clipBlob: async (id, start, end) => {
    const res = await fetch(`/api/recordings/${id}/clip?start=${start.toFixed(2)}&end=${end.toFixed(2)}&format=mp3`)
    if (!res.ok) throw new Error("Couldn't make the clip.")
    return res.blob()
  },
  clipUrl: (id, start, end) => `/api/recordings/${id}/clip?start=${start.toFixed(2)}&end=${end.toFixed(2)}`,
}

// Play an audio URL and resolve when it finishes (or fails).
let currentAudio = null
let currentDone = null
export function playUrl(url) {
  stopAudio()
  return new Promise((resolve) => {
    const a = new Audio(url)
    currentAudio = a
    currentDone = resolve
    a.onended = a.onerror = () => { if (currentAudio === a) { currentAudio = null; currentDone = null } resolve() }
    a.play().catch(() => resolve())
  })
}
// Stopping a clip also ends the wait on it (pause() fires no "ended"): the naming flow goes on to its question.
export function stopAudio() {
  if (currentAudio) { currentAudio.pause(); currentAudio = null }
  const done = currentDone
  currentDone = null
  done?.()
}
