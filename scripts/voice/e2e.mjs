#!/usr/bin/env node
// Voice scenario suite, end-to-end layer: real recorded clips played into the app's microphone, through the
// REAL server (speech-to-text, understanding, naming, questions). Nothing is stubbed. The browser recogniser
// is present but hears nothing, so every word comes from the server's speech-to-text.
//
//   node scripts/voice/e2e.mjs --base http://127.0.0.1:3105 --corpus <dir with the clips and manifest.json>
//
// Spends paid credit when the server has a working Sarvam key (each clip is sent once, about 1 to 3 s each,
// plus one language-model call per clip at most). Prints the audio seconds sent.
import { openPage, tap, state, bar, hash, last, sleep, waitFor, waitListening } from './lib.mjs'
import fs from 'node:fs'

const arg = (n, d) => { const i = process.argv.indexOf(`--${n}`); return i > 0 ? process.argv[i + 1] : d }
const BASE = arg('base', 'http://127.0.0.1:3105')
const CORPUS = arg('corpus', '')
const ONLY = arg('only', '')
if (!CORPUS || !fs.existsSync(`${CORPUS}/manifest.json`)) { console.error('--corpus <dir> with manifest.json is needed'); process.exit(2) }
const DUR = Object.fromEntries(JSON.parse(fs.readFileSync(`${CORPUS}/manifest.json`, 'utf8')).map((c) => [c.file, c.dur || 2]))

const api = async (path, opts = {}) => {
  const r = await fetch(BASE + path, { headers: { 'content-type': 'application/json' }, ...opts })
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`)
  return r.json()
}

// [id, ui, steps]. Steps as in scenarios.mjs, plus ['clip', file] (tap first when not answering a question).
const E2E = [
  ['e2e.home.start.en', 'en-IN', [['goto', 'home'], ['tap'], ['clip', 'en_cmd_start.wav'], ['expect', { hash: /#\/record/ }]]],
  ['e2e.home.start.hi', 'hi-IN', [['goto', 'home'], ['tap'], ['clip', 'hi_cmd_start.wav'], ['expect', { hash: /#\/record/ }]]],
  ['e2e.home.promises.en', 'en-IN', [['goto', 'home'], ['tap'], ['clip', 'en_cmd_promises.wav'], ['expect', { hash: /#\/tasks/ }]]],
  ['e2e.home.add.en', 'en-IN', [['goto', 'home'], ['tap'], ['clip', 'en_cmd_add.wav'], ['expect', { hash: /#\/people/ }]]],
  ['e2e.home.settings.en', 'en-IN', [['goto', 'home'], ['tap'], ['clip', 'en_cmd_settings.wav'], ['expect', { hash: /#\/settings/ }]]],
  ['e2e.name.mokshagna.en', 'en-IN', [['demo'], ['goto', 'name/{rec}/auto'], ['expect', { bar: /Who is this/ }], ['clip', 'en_name_moksh.wav'],
    ['expect', { bar: /Correct\?/, askAll: 0 }], ['clip', 'en_yes.wav'], ['expect', { bar: /next time/ }], ['clip', 'en_hmm.wav'],
    ['expect', { bar: /won't save/i }], ['expect', { noPerson: /.+/ }]]],
  ['e2e.name.mokshagna2.en', 'en-IN', [['demo'], ['goto', 'name/{rec}/auto'], ['expect', { bar: /Who is this/ }], ['clip', 'en_name_moksh2.wav'], ['expect', { bar: /Correct\?/, askAll: 0 }]]],
  ['e2e.name.ramesh.hi', 'hi-IN', [['demo'], ['goto', 'name/{rec}/auto'], ['expect', { bar: /कौन/ }], ['clip', 'hi_name_ramesh.wav'], ['expect', { bar: /सही है\?/, askAll: 0 }],
    ['clip', 'hi_haan.wav'], ['expect', { bar: /अगली बार/ }]]],
  ['e2e.name.lakshmi.te', 'te-IN', [['demo'], ['goto', 'name/{rec}/auto'], ['expect', { bar: /ఎవరు/ }], ['clip', 'te_name_lakshmi.wav'], ['expect', { bar: /సరైనదేనా/, askAll: 0 }],
    ['clip', 'te_avunu.wav'], ['expect', { bar: /సారి|సేవ్/ }]]],
  ['e2e.name.correction.en', 'en-IN', [['demo'], ['goto', 'name/{rec}/auto'], ['expect', { bar: /Who is this/ }], ['clip', 'en_name_ramesh.wav'], ['expect', { bar: /Correct\?/ }],
    ['clip', 'en_corr_priya.wav'], ['expect', { bar: /Correct\?/, askAll: 0 }]]],
  ['e2e.conv.ask.en', 'en-IN', [['demo'], ['goto', 'results/{rec}'], ['tap'], ['clip', 'en_q_tablets.wav'], ['expect', { ask: 1, askAll: 0 }]]],
  ['e2e.conv.ask.hi', 'hi-IN', [['demo'], ['goto', 'results/{rec}'], ['tap'], ['clip', 'hi_q_test.wav'], ['expect', { ask: 1, askAll: 0 }]]],
  ['e2e.conv.ask.te', 'te-IN', [['demo'], ['goto', 'results/{rec}'], ['tap'], ['clip', 'te_q_doctor.wav'], ['expect', { ask: 1, askAll: 0 }]]],
  ['e2e.conv.speaker-is.en', 'en-IN', [['demo'], ['goto', 'results/{rec}'], ['tap'], ['clip', 'en_corr_spk2.wav'], ['expect', { bar: /Correct\?/, ask: 0 }]]],
  ['e2e.conv.add-person.en', 'en-IN', [['demo'], ['goto', 'results/{rec}'], ['tap'], ['clip', 'en_cmd_add.wav'], ['expect', { hash: /#\/people/, ask: 0 }]]],
]

let audioSeconds = 0
async function runOne([id, ui, steps]) {
  const t = await openPage({ base: BASE, mode: 'live', ui, corpus: CORPUS })
  const { page, st } = t
  const people = new Set((await api('/api/people')).map((p) => p.id))
  const recs = []
  let rec = null
  let since = -1
  try {
    for (const [i, [kind, a, b]] of steps.entries()) {
      const where = `step ${i + 1} ${kind} ${typeof a === 'string' ? a : ''}`
      if (kind === 'goto') {
        const h = `#/${a.replace('{rec}', rec)}`
        if (page.url() === 'about:blank') await page.goto(`${BASE}/${h}`); else await page.evaluate((x) => { location.hash = x }, h)
        await sleep(500)
      } else if (kind === 'demo') {
        rec = (await api('/api/recordings/demo', { method: 'POST', body: JSON.stringify({ id: 'clinic' }) })).id
        recs.push(rec)
        if (!(await waitFor(async () => (await api(`/api/recordings/${rec}`)).status === 'ready', 90000, 500))) throw new Error('demo not ready')
      } else if (kind === 'tap') {
        await waitFor(async () => ['idle', 'speaking'].includes(await state(page)), 8000)
        await page.evaluate((u) => { window.__clipQueue = [u] }, `/__corpus/${steps[i + 1][1]}`)
        await tap(page)
      } else if (kind === 'clip') {
        const url = `/__corpus/${a}`
        const tapped = steps[i - 1]?.[0] === 'tap'
        if (!tapped) await page.evaluate((u) => { window.__clipQueue = [u] }, url)
        if (!(await waitListening(page, 12000, since))) throw new Error(`${where}: not listening`)
        await sleep(300)
        // Not played yet (the microphone was already open when it was queued): play it into that one.
        const played = await page.evaluate((u) => window.__events.some((e) => e.ev === 'clip' && e.url === u && !e.counted), url)
        if (!played) await page.evaluate((u) => window.__playNow(u), url)
        await page.evaluate(() => window.__events.forEach((e) => { if (e.ev === 'clip') e.counted = true }))
        since = await page.evaluate(() => Math.round(performance.now()))
        audioSeconds += DUR[a] || 2
      } else if (kind === 'expect') {
        let why = ''
        const ok = await waitFor(async () => {
          why = ''
          if (a.hash && !a.hash.test(await hash(page))) why = `hash ${await hash(page)}`
          else if (a.bar && !a.bar.test(await bar(page))) why = `bar "${await bar(page)}"`
          else if ('ask' in a && st.calls.ask.length !== a.ask) why = `${st.calls.ask.length} questions here`
          else if ('askAll' in a && st.calls.askAll.length !== a.askAll) why = `${st.calls.askAll.length} questions to all`
          else if (a.noPerson && (await api('/api/people')).some((p) => !people.has(p.id) && p.voice_saved && !p.is_demo)) why = 'a voice was saved'
          return !why
        }, 20000, 150)
        if (!ok) throw new Error(`${where}: ${why}`)
      }
    }
    const heard = await page.evaluate(() => [...document.querySelectorAll('.voicebar .heard')].map((e) => e.innerText).join(' '))
    return { ok: true, heard }
  } catch (e) {
    return { ok: false, why: e.message, log: st.heardLog.join(' | '), heard: await page.evaluate(() => document.querySelector('.voicebar .heard')?.innerText || '').catch(() => ''), last: await last(page) }
  } finally {
    await page.unrouteAll({ behavior: 'ignoreErrors' }).catch(() => {})
    await t.browser.close().catch(() => {})
    for (const r of recs) await fetch(`${BASE}/api/recordings/${r}`, { method: 'DELETE' }).catch(() => {})
    for (const p of await api('/api/people').catch(() => [])) if (!people.has(p.id)) await fetch(`${BASE}/api/people/${p.id}`, { method: 'DELETE' }).catch(() => {})
  }
}

const status = await api('/api/status')
console.log(`End-to-end against ${BASE}: sarvam ${status.sarvam} (${status.sarvam_state || '?'}), llm ${status.llm}, on-computer speech ${status.offline_stt}`)
let failed = 0
for (const s of E2E) {
  if (ONLY && !s[0].startsWith(ONLY)) continue
  const r = await runOne(s)
  if (!r.ok) failed += 1
  console.log(`${r.ok ? 'PASS' : 'FAIL'}  ${s[0]}${r.ok ? '' : `\n      ${r.why}\n      heard: "${r.heard}" understood: ${JSON.stringify(r.last)}\n      server: ${r.log}`}`)
}
console.log(`\n${failed ? `${failed} failed` : 'all passed'}; about ${Math.round(audioSeconds)} s of audio sent to speech-to-text`)
process.exit(failed ? 1 : 0)
