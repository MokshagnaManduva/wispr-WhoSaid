#!/usr/bin/env node
// Voice scenario suite, logic layer: the real app in a real (headless) Chromium, with a fake microphone, a fake
// browser recogniser and stubbed speech-to-text; understanding is stubbed (key, old, down) or the real server's
// rules (offline, nokey, bare). See README.md.
//
//   node scripts/voice/run.mjs [--base http://127.0.0.1:3104] [--only home.] [--mode key,offline] [--lang en]
//                              [--jobs 4] [--headed] [--json out.json]
import { SCENARIOS } from './scenarios.mjs'
import { U, resolve } from './utterances.mjs'
import { openPage, tap, utter, state, bar, hash, last, sleep, waitFor, waitListening } from './lib.mjs'
import fs from 'node:fs'

const arg = (n, d) => { const i = process.argv.indexOf(`--${n}`); return i > 0 ? process.argv[i + 1] : d }
const BASE = arg('base', 'http://127.0.0.1:3104')
const ONLY = arg('only', '')
const MODES = arg('mode', '') ? arg('mode').split(',') : null
const LANGS = arg('lang', '') ? arg('lang').split(',') : null
const JOBS = Number(arg('jobs', 4))
const HEADED = process.argv.includes('--headed')
const JSON_OUT = arg('json', '')
const UI = { en: 'en-IN', hi: 'hi-IN', te: 'te-IN' }

const api = async (path, opts = {}) => {
  const r = await fetch(BASE + path, { headers: { 'content-type': 'application/json' }, ...opts })
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`)
  return r.status === 204 ? null : r.json()
}

// Runs one scenario × language × mode. Returns { ok, why }.
async function runOne(sc, lang, mode) {
  const ui = typeof sc.ui === 'function' ? sc.ui(lang) : sc.ui || UI[lang]
  const t = await openPage({ base: BASE, mode, ui, noRecognizer: sc.noRecognizer, micBlocked: sc.micBlocked, speak: sc.speak || 'off',
    handsFree: sc.handsFree, wakeWord: sc.wakeWord !== false, firstRun: sc.firstRun, slowTts: sc.slowTts, headless: !HEADED })
  const { page, st } = t
  const made = { recs: [], people: new Set((await api('/api/people')).map((p) => p.id)) }
  let rec = null
  const fail = (why) => { throw new Error(why) }
  try {
    for (const [i, step] of sc.steps.entries()) {
      const [kind, a, b] = step
      const where = `step ${i + 1} ${kind}${typeof a === 'string' ? ' ' + a : ''}`
      if (kind === 'goto') {
        const path = `/${a.replace('{rec}', rec)}`
        if (page.url() === 'about:blank') await page.goto(`${BASE}${path}`)
        else await page.evaluate((x) => { history.pushState(null, '', x); dispatchEvent(new PopStateEvent('popstate')) }, path)
        await sleep(500)
      } else if (kind === 'demo') {
        const r = await api('/api/recordings/demo', { method: 'POST', body: JSON.stringify({ id: a || 'clinic' }) })
        rec = r.id
        made.recs.push(rec)
        const ready = await waitFor(async () => (await api(`/api/recordings/${rec}`)).status === 'ready', 60000, 500)
        if (!ready) fail('demo did not become ready')
      } else if (kind === 'nameSpeaker') {
        const r = await api(`/api/recordings/${rec}`)
        const sp = r.speakers.find((s) => s.label === a)
        await api(`/api/speakers/${sp.id}/name`, { method: 'POST', body: JSON.stringify({ name: b, save_voice: false }) })
      } else if (kind === 'tap') {
        if (!(await waitFor(async () => ['idle', 'speaking'].includes(await state(page)), 8000))) fail(`${where}: app busy (${await state(page)})`)
        await tap(page)
      } else if (kind === 'tapRaw') {
        await tap(page)
      } else if (kind === 'say') {
        const spec = U[a]?.[b?.lang || lang] || U[a]?.en
        if (!spec) fail(`${where}: no utterance ${a}/${lang}`)
        const u = resolve(spec, { mode, ui })
        if (b && 'server' in b) u.server = typeof b.server === 'string' ? { text: b.server, language: '' } : b.server
        if (b && 'browser' in b) u.browser = b.browser
        if (b && b.nlu) u.nlu = b.nlu
        if (!(await utter(t, u))) fail(`${where}: the app was not listening (state ${await state(page)}, bar "${await bar(page)}")`)
      } else if (kind === 'silence') {
        if (!(await waitListening(page, 9000, st.lastUtter ?? -1))) fail(`${where}: the app was not listening`)
        st.lastUtter = await page.evaluate(() => Math.round(performance.now()))
        await waitFor(async () => (await state(page)) !== 'listening', 15000)
      } else if (kind === 'wake') {
        const ok = await waitFor(() => page.evaluate(() => window.__live().length > 0), 8000)
        if (!ok) fail(`${where}: no recogniser live to hear "${a}"`)
        await sleep(150)
        // what the server hears when the always-on microphone sends it the same sound (nothing, unless given)
        st.next.stt = b && b.server ? b.server : { text: '' }
        await page.evaluate((x) => window.__sayText(x), a)
      } else if (kind === 'click') {
        const loc = page.locator(a).first()
        if (!(await loc.count())) fail(`${where}: nothing matches ${a}`)
        await loc.click()
        await sleep(200)
      } else if (kind === 'noise') { // sound in the room for `a` ms (so a recording is not empty)
        await page.evaluate((ms) => window.__burst(ms), a)
        await sleep(a)
      } else if (kind === 'wait') {
        await sleep(a)
      } else if (kind === 'back') {
        await page.goBack()
      } else if (kind === 'cleanupLatest') {
        await sleep(500)
        const all = await api('/api/recordings')
        for (const r of all) if (!made.recs.includes(r.id) && Date.now() / 1000 - (r.created_at || r.date || 0) < 120) made.recs.push(r.id)
      } else if (kind === 'expect') {
        const want = a
        const timeout = b || 9000
        let lastWhy = ''
        const ok = await waitFor(async () => {
          lastWhy = await check(want, { page, st, rec })
          return !lastWhy
        }, timeout, 100)
        if (!ok) fail(`${where}: ${lastWhy}`)
      }
    }
    // Always: one recogniser at a time, no page errors, never listening while speaking aloud.
    const v = await page.evaluate(() => window.__srViolations)
    if (v.length) fail(`two recognisers live at once: ${JSON.stringify(v[0])}`)
    if (st.errors.length) fail(`page error: ${st.errors[0].slice(0, 160)}`)
    const ev = await page.evaluate(() => window.__events)
    let playing = 0
    for (const e of ev) {
      if (e.ev === 'play' && /^blob:/.test(e.src)) playing += 1
      if (e.ev === 'ended' && /^blob:/.test(e.src)) playing = Math.max(0, playing - 1)
      if (playing > 0 && (e.ev === 'sr-start' || (e.ev === 'gum' && e.short))) {
        // A tap during a reply stops it first (pause, not 'ended'), so only flag when no tap was the cause.
        if (!sc.slowTts) fail('listened while speaking aloud')
      }
    }
    return { ok: true }
  } catch (e) {
    return { ok: false, why: e.message, bar: await bar(page), hash: await hash(page), last: await last(page) }
  } finally {
    await page.unrouteAll({ behavior: 'ignoreErrors' }).catch(() => {})
    await t.browser.close().catch(() => {})
    for (const id of made.recs) await api(`/api/recordings/${id}`, { method: 'DELETE' }).catch(() => {})
    for (const p of await api('/api/people').catch(() => [])) if (!made.people.has(p.id)) await api(`/api/people/${p.id}`, { method: 'DELETE' }).catch(() => {})
  }
}

// '' when every condition holds, else why not.
async function check(w, { page, st, rec }) {
  const re = (x) => (x instanceof RegExp ? x : new RegExp(`^${String(x).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`))
  if (w.hash) { const h = await hash(page); if (!re(w.hash).test(h)) return `hash is ${h}, wanted ${w.hash}` }
  if (w.micLight) { const m = await page.evaluate(() => document.querySelector('.mic-dot')?.dataset.mic || '?').catch(() => '?'); if (m !== w.micLight) return `the microphone light is ${m}, wanted ${w.micLight}` }
  if (w.ambient !== undefined) { const m = await page.evaluate(() => document.querySelector('.voicebar')?.dataset.ambient ?? '?').catch(() => '?'); if (m !== w.ambient) return `the always-on mic shows "${m}", wanted "${w.ambient}"` }
  if (w.state) { const s = await state(page); if (!re(w.state).test(s)) return `state is ${s}, wanted ${w.state}` }
  if (w.bar) { const t = await bar(page); if (!w.bar.test(t)) return `bar says "${t}", wanted ${w.bar}` }
  if (w.notBar) { const t = await bar(page); if (w.notBar.test(t)) return `bar says "${t}", must not match ${w.notBar}` }
  if (w.dom || w.notDom) {
    const t = await page.evaluate(() => document.body.innerText).catch(() => '')
    if (w.dom && !w.dom.test(t)) return `page does not show ${w.dom}`
    if (w.notDom && w.notDom.test(t)) return `page shows ${w.notDom}`
  }
  if (w.intent) { const l = await last(page); if (!l || !re(w.intent).test(l.intent)) return `understood ${JSON.stringify(l)}, wanted intent ${w.intent}` }
  if ('askAll' in w && st.calls.askAll.length !== w.askAll) return `${st.calls.askAll.length} questions to all conversations, wanted ${w.askAll}`
  if ('ask' in w && st.calls.ask.length !== w.ask) return `${st.calls.ask.length} questions to this conversation, wanted ${w.ask}`
  if (w.speaker || w.speakerCount) {
    const r = await api(`/api/recordings/${rec}`)
    if (w.speakerCount && r.speakers.length !== w.speakerCount) return `${r.speakers.length} voices, wanted ${w.speakerCount}`
    if (w.speaker && !r.speakers.some((s) => re(w.speaker.label).test(s.label) && re(w.speaker.status).test(s.status)))
      return `voices are ${r.speakers.map((s) => `${s.label}:${s.status}`).join(', ')}, wanted ${w.speaker.label}:${w.speaker.status}`
  }
  if (w.person || w.noPerson) {
    // A name alone makes a person on the People page; what consent decides is whether their VOICE is kept.
    const ps = (await api('/api/people')).filter((p) => p.voice_saved && !p.is_demo)
    if (w.person && !ps.some((p) => w.person.test(p.name))) return `no saved voice matches ${w.person}`
    if (w.noPerson && ps.some((p) => w.noPerson.test(p.name))) return `a voice was saved (${ps.map((p) => p.name).join(', ')}), wanted none matching ${w.noPerson}`
  }
  return ''
}

// ---- main ----
const jobs = []
for (const sc of SCENARIOS) {
  if (ONLY && !ONLY.split(',').some((o) => sc.id.startsWith(o))) continue
  for (const lang of sc.langs) {
    if (LANGS && !LANGS.includes(lang)) continue
    for (const mode of sc.modes) {
      if (MODES && !MODES.includes(mode)) continue
      jobs.push({ sc, lang, mode, id: `${sc.id} [${lang}/${mode}]` })
    }
  }
}
// The server keeps one copy of each demo (a second "open the demo" returns the same conversation), so runs that
// use the demo, or save and rename voices, go one at a time after the rest.
const isSerial = (j) => j.sc.serial || j.sc.steps.some((st) => st[0] === 'demo')
const parallel = jobs.filter((j) => !isSerial(j))
const serial = jobs.filter(isSerial)
const results = []
const t0 = Date.now()
const report = (j, r) => {
  results.push({ id: j.id, scenario: j.sc.id, lang: j.lang, mode: j.mode, ...r })
  console.log(`${r.ok ? 'PASS' : 'FAIL'}  ${j.id}${r.ok ? '' : `\n      ${r.why}\n      bar: "${(r.bar || '').slice(0, 160)}"  at ${r.hash}  understood: ${JSON.stringify(r.last)}`}`)
}
async function pool(list, n) {
  let i = 0
  await Promise.all(Array.from({ length: Math.min(n, list.length) }, async () => {
    while (i < list.length) { const j = list[i++]; report(j, await runOne(j.sc, j.lang, j.mode)) }
  }))
}
console.log(`${jobs.length} runs against ${BASE} (${parallel.length} in parallel x${JOBS}, ${serial.length} one at a time)`)
await pool(parallel, JOBS)
await pool(serial, 1)
const failed = results.filter((r) => !r.ok)
console.log(`\n${results.length - failed.length}/${results.length} passed in ${Math.round((Date.now() - t0) / 1000)} s`)
if (failed.length) console.log(`Failed:\n${failed.map((r) => `  ${r.id}: ${r.why}`).join('\n')}`)
if (JSON_OUT) fs.writeFileSync(JSON_OUT, JSON.stringify(results, null, 1))
process.exit(failed.length ? 1 : 0)
