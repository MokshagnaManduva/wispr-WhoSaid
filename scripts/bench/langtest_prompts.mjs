// Spoken-prompt round trip for the six new languages: Sarvam TTS speaks the phrase a user would say, Sarvam STT
// (the app's /api/stt fallback, language "unknown" and the language's own code) hears it, and the app's own
// matchers in frontend/src/lang.js decide. A synthetic voice is the easy case: a pass here is necessary, not sufficient.
//   node scripts/bench/langtest_prompts.mjs [outDir]
import { mkdirSync, writeFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { join, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const L = await import(join(here, '../../frontend/src/lang.js'))
const APP = process.env.APP || 'http://localhost:3080'
const out = process.argv[2] || join(homedir(), 'projects/wisperflow-bench-data/langtest/prompts')
mkdirSync(out, { recursive: true })

// "<this is> Ramesh" built from the PREFIXES / SUFFIXES lists in lang.js
const NAME = {
  'ta-IN': ['இது ரமேஷ்', 'ரமேஷ்'], 'kn-IN': ['ಇವರು ರಮೇಶ್', 'ರಮೇಶ್'], 'mr-IN': ['हे रमेश आहेत', 'रमेश'],
  'bn-IN': ['ইনি রমেশ', 'রমেশ'], 'gu-IN': ['આ રમેશ છે', 'રમેશ'], 'ml-IN': ['ഇത് രമേശ് ആണ്', 'രമേശ്'],
}
const quoted = (s) => (s.match(/"([^"]+)"/) || [])[1]

async function tts(text, lang, file) {
  const r = await fetch(`${APP}/api/tts`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text, lang }) })
  const buf = Buffer.from(await r.arrayBuffer())
  const mp3 = r.ok && (buf.subarray(0, 3).toString() === 'ID3' || (buf[0] === 0xff && (buf[1] & 0xe0) === 0xe0))
  if (mp3) writeFileSync(join(out, file), buf)
  return { ok: r.ok && mp3, status: r.status, bytes: buf.length, type: r.headers.get('content-type'), buf, err: r.ok ? '' : buf.toString().slice(0, 200) }
}
async function stt(buf, language) {
  const fd = new FormData()
  fd.append('audio_file', new Blob([buf], { type: 'audio/mpeg' }), 'cmd.mp3')
  fd.append('language', language)
  const r = await fetch(`${APP}/api/stt`, { method: 'POST', body: fd })
  const j = await r.json().catch(() => ({}))
  return r.ok ? j : { text: '', language: '', error: `${r.status} ${JSON.stringify(j).slice(0, 200)}` }
}

const results = []
for (const lang of Object.keys(NAME)) {
  const P = L.prompts(lang)
  const row = { lang, hasPrompts: L.hasPrompts(lang), tests: [] }
  const hint = await tts(P.askHint, lang, `${lang}-askHint.mp3`)
  row.askHint = { text: P.askHint, ok: hint.ok, status: hint.status, bytes: hint.bytes, err: hint.err }
  const cases = [
    ['consent', quoted(P.saveVoice('Ramesh')), (t) => L.isAgree(t)],
    ['stop', quoted(P.anythingElse), (t) => L.isStop(t)],
    ['name', NAME[lang][0], (t) => L.extractName(t)],
  ]
  for (const [kind, phrase, fn] of cases) {
    const a = await tts(phrase, lang, `${lang}-${kind}.mp3`)
    const t = { kind, phrase, tts_ok: a.ok, tts_bytes: a.bytes, tts_err: a.err, typed: fn(phrase) }
    if (a.ok) {
      for (const mode of ['unknown', lang]) {
        const h = await stt(a.buf, mode)
        const got = fn(h.text || '')
        t[mode === 'unknown' ? 'auto' : 'fixed'] = {
          heard: h.text, detected: h.language, error: h.error, result: got,
          pass: kind === 'name' ? got === NAME[lang][1] || /^ramesh$/i.test(got) : got === true,
        }
      }
    }
    row.tests.push(t)
    console.log(lang, kind, JSON.stringify(phrase), 'typed:', t.typed, '| auto:', JSON.stringify(t.auto), '| fixed:', JSON.stringify(t.fixed))
  }
  console.log(lang, 'askHint', JSON.stringify(row.askHint))
  results.push(row)
}
writeFileSync(join(out, 'results.json'), JSON.stringify(results, null, 1))
