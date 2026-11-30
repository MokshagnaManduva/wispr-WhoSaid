// The browser-only build (npm run build:static): the same app with no server.
// The four demos were processed ahead of time by the real pipeline (scripts/export_static_demo.py) and are
// loaded from ./demo-data/. Naming, merging, moving lines and keyword Q&A run here, and the visitor's changes
// are kept in this browser only. Recording, uploads and adding voices need the full app (docker compose up).

const DATA = './demo-data'
const KEY = 'whosaid.static.v3' // v3: real Birthday plan demo replaces the synthetic clinic visit
export const FULL_APP_URL = 'https://github.com/MokshagnaManduva/wispr-WhoSaid'
const NEEDS_SERVER = 'This online version runs the demos in your browser. Recording, uploading and adding '
  + 'voices need the full app: run it from GitHub with one command (docker compose up).'

let state = null
let catalogue = null

function blank() { return { next: 1, recs: {}, people: null } }
function load() {
  if (state) return state
  try { state = JSON.parse(localStorage.getItem(KEY)) || blank() } catch { state = blank() }
  // One copy per demo: drop older duplicates saved by earlier versions (keep the newest).
  const seen = new Set()
  Object.values(state.recs).sort((a, b) => b.created_at - a.created_at).forEach((r) => {
    if (seen.has(r.demo_id)) delete state.recs[r.id]
    else seen.add(r.demo_id)
  })
  return state
}
function save() {
  try { localStorage.setItem(KEY, JSON.stringify(state)) } catch { /* private mode: keep it in memory */ }
}
async function getCatalogue() {
  if (!catalogue) catalogue = await fetch(`${DATA}/demos.json`).then((r) => r.json())
  return catalogue
}
async function people() {
  const s = load()
  if (!s.people) { s.people = (await getCatalogue()).people; save() }
  return s.people
}
function fail(msg, status = 400, keyNotSet = false) {
  const e = new Error(msg)
  e.status = status
  e.keyNotSet = keyNotSet
  throw e
}
function rec(id) {
  const r = load().recs[id]
  if (!r) fail('Recording not found', 404)
  return r
}
function speaker(sid) {
  for (const r of Object.values(load().recs)) {
    const sp = r.speakers.find((x) => x.id === sid)
    if (sp) return [r, sp]
  }
  return fail('Speaker not found', 404)
}
function cleanName(name) {
  const n = (name || '').replace(/\s+/g, ' ').replace(/^[ .,!?"']+|[ .,!?"']+$/g, '')
  if (!n || n.length > 60) fail('Please give a name (up to 60 characters).')
  return n[0].toUpperCase() + n.slice(1)
}
function nextLabel(r) {
  const nums = r.speakers.map((s) => /^Speaker (\d+)$/.exec(s.label)).filter(Boolean).map((m) => +m[1])
  return `Speaker ${Math.max(0, ...nums) + 1}`
}

// ---- keyword Q&A (same rules as backend/app/insights.py keyword_answer) ----
const STOP = new Set(`a an the is are was were be to of in on at for and or but what when where who whom which why how
did do does say said tell me about please that this it there their they he she his her i you we
kya kab kahan kaun kaise kitna kitni kitne ne ki ka ke ko se hai tha thi the bola boli bole bataya
mein main hum tum aap ye yeh wo woh aur bhi to toh na nahi haan`.split(/\s+/))
const tokens = (t) => new Set(((t || '').toLowerCase().match(/[\p{L}\p{M}\p{N}_]+/gu) || [])
  .filter((w) => !STOP.has(w) && w.length > 1))

function keywordAnswer(r, question) {
  const q = tokens(question)
  const named = new Set(r.speakers.filter((s) => [...tokens(s.label.replace(/\?$/, ''))].some((w) => q.has(w))).map((s) => s.id))
  r.speakers.forEach((s) => tokens(s.label).forEach((w) => q.delete(w)))
  if (named.size) ['ji', 'sahab', 'doctor', 'dr'].forEach((w) => q.delete(w))
  const lines = r.segments.filter((s) => s.text)
  const bags = lines.map((ln) => new Set([...tokens(ln.text), ...tokens(ln.translation)]))
  const idf = {}
  q.forEach((w) => { idf[w] = Math.log((1 + lines.length) / (1 + bags.filter((b) => b.has(w)).length)) + 1 })
  const scored = []
  lines.forEach((ln, i) => {
    let hits = 0
    q.forEach((w) => {
      if (bags[i].has(w)) hits += idf[w]
      bags[i].forEach((x) => { if (w.length > 3 && w !== x && (w.includes(x) || x.includes(w))) hits += 0.5 * idf[w] })
    })
    if (named.size && named.has(ln.speaker_id)) hits += 1.5
    if (hits) scored.push([hits, ln])
  })
  scored.sort((a, b) => b[0] - a[0] || a[1].start - b[1].start)
  const top = scored.slice(0, 2).filter(([h]) => h >= 1 && h >= scored[0][0] * 0.75).map(([, ln]) => ln)
  if (!top.length) return { answer: "I couldn't find that in this conversation.", found: false, line_ids: [], source: 'keywords' }
  return {
    answer: top.map((ln) => `[S${ln.speaker_id}] said: “${ln.translation || ln.text}”`).join(' '),
    found: true, line_ids: top.map((ln) => ln.id), source: 'keywords',
    clip: { start: top[0].start, end: top[0].end },
  }
}

// ---- the same interface as api.js ----
export const staticApi = {
  static: true,
  status: async () => ({ sarvam: false, claude: false, llm: false, demo: true, static: true,
    limits: { upload_mb: 0, minutes: 0 } }),
  people,
  registerPerson: async () => fail(NEEDS_SERVER),
  deletePerson: async (id) => {
    const s = load()
    s.people = (await people()).filter((p) => p.id !== id)
    Object.values(s.recs).forEach((r) => r.speakers.forEach((sp) => {
      if (sp.person_id === id && sp.status === 'known') sp.status = 'unknown'
    }))
    save()
    return { ok: true }
  },
  recordings: async () => Object.values(load().recs).sort((a, b) => b.created_at - a.created_at).map((r) => {
    const sp = [...r.speakers].sort((a, b) => a.color - b.color)
    return { id: r.id, title: r.title, created_at: r.created_at, duration: r.duration, status: r.status,
      is_demo: 1, speakers: sp.map((s) => s.label), colors: sp.map((s) => s.color) }
  }),
  recording: async (id) => structuredClone(rec(+id)),
  deleteRecording: async (id) => { delete load().recs[+id]; save(); return { ok: true } },
  upload: async () => fail(NEEDS_SERVER),
  demos: async () => (await getCatalogue()).demos,
  loadDemo: async (demoId = 'clinic') => {
    const cat = await getCatalogue()
    if (!cat.demos.some((d) => d.id === demoId)) demoId = cat.demos[0].id  // e.g. "demo" by voice
    // Already open: reopen it (with any names given) instead of adding a duplicate.
    const open = Object.values(load().recs).find((r) => r.demo_id === demoId)
    if (open) return { id: open.id }
    const snap = await fetch(`${DATA}/${demoId}.json`).then((r) => r.json())
    await people()
    const s = load()
    const id = s.next++
    // Give every speaker and line an id unique to this copy, so a demo can be loaded more than once.
    const off = id * 100000
    const sid = (x) => (x == null ? x : x + off)
    const retag = (t) => (typeof t === 'string' ? t.replace(/\[S(\d+)\]|\bS(\d+)\b/g, (m, a, b) => (a ? `[S${+a + off}]` : `S${+b + off}`)) : t)
    const deep = (v) => (Array.isArray(v) ? v.map(deep) : v && typeof v === 'object'
      ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, deep(x)])) : retag(v))
    s.recs[id] = {
      ...snap, id, created_at: Date.now() / 1000, status: 'ready', stage: '',
      speakers: snap.speakers.map((sp) => ({ ...sp, id: sid(sp.id) })),
      segments: snap.segments.map((sg) => ({ ...sg, id: sg.id + off, speaker_id: sid(sg.speaker_id) })),
      insights: snap.insights ? deep(snap.insights) : null,
    }
    save()
    return { id }
  },
  understand: async () => fail('Not available in the online version', 503, true),
  nameSpeaker: async (sidIn, name, saveVoice = false) => {
    const [, sp] = speaker(sidIn)
    const n = cleanName(name)
    const list = await people()
    let person = list.find((p) => p.name.toLowerCase() === n.toLowerCase())
    if (saveVoice && !person) {
      person = { id: Math.max(1000, ...list.map((p) => p.id)) + 1, name: n, is_demo: false,
        consent_at: null, created_at: Date.now() / 1000, samples: 1 }
      list.push(person)
    }
    Object.assign(sp, { label: n, person_id: person ? person.id : null, suggested_person_id: null, status: 'named' })
    save()
    return { ok: true, label: n, saved: saveVoice }
  },
  confirmSpeaker: async (sidIn, yes) => {
    const [r, sp] = speaker(sidIn)
    const person = (await people()).find((p) => p.id === sp.suggested_person_id)
    if (yes && person) Object.assign(sp, { label: person.name, person_id: person.id, suggested_person_id: null, status: 'known' })
    else Object.assign(sp, { label: nextLabel(r), suggested_person_id: null, status: 'unknown' })
    save()
    return { ok: true, label: sp.label }
  },
  skipSpeaker: async (sidIn) => { speaker(sidIn)[1].status = 'skipped'; save(); return { ok: true } },
  mergeSpeaker: async (sidIn, into) => {
    const [r, a] = speaker(sidIn)
    const b = r.speakers.find((x) => x.id === into)
    if (!b || a.id === b.id) fail("Those speakers can't be merged")
    r.segments.forEach((sg) => { if (sg.speaker_id === a.id) sg.speaker_id = b.id })
    b.speech_seconds += a.speech_seconds
    r.speakers = r.speakers.filter((x) => x.id !== a.id)
    save()
    return { ok: true }
  },
  reassign: async (segId, speakerId) => {
    const [r] = speaker(speakerId)
    const sg = r.segments.find((x) => x.id === segId)
    if (!sg) fail("Can't move that line")
    sg.speaker_id = speakerId
    save()
    return { ok: true }
  },
  insights: async (id) => rec(+id).insights || fail('Summaries need the full app with a key.', 503, true),
  ask: async (id, question) => {
    if (!question.trim()) fail('Ask a question')
    return keywordAnswer(rec(+id), question.trim())
  },
  translate: async (id) => {
    const r = rec(+id)
    if (r.segments.some((s) => s.text && !s.translation)) fail('Translation needs the full app with a key.', 503, true)
    return { translated: 0 }
  },
  stt: async () => fail('Not available in the online version', 503, true),
  // Media fragments: the browser plays just this part of the demo's audio file (see playUrl).
  clipUrl: (id, start, end) => `${DATA}/${load().recs[+id]?.demo_id}.mp3#t=${start.toFixed(2)},${end.toFixed(2)}`,
}
