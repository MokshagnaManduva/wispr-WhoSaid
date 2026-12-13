// Test doubles and helpers for the voice scenario suite (see README.md).
//
// In the page (addInitScript, before the app loads):
//  - a fake Web Speech API: __say(text) gives `text` to the newest live recogniser; __srViolations records every
//    moment two recognisers were live at once (the app must never run two).
//  - a fake microphone: getUserMedia returns a WebAudio stream that is silent until __say() plays a burst of
//    sound into it (so the app's own level-based end-of-speech works), or, for end-to-end runs, plays a real clip.
// In Node: page.route stubs for /api/stt, /api/understand, /api/status, /api/tts and audio clips, driven by
// what the scenario says the server hears and understands.
import { chromium } from 'playwright'
import fs from 'node:fs'

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
// A route handler that never crashes the run when the page closed while a request was in flight.
const safe = (fn) => async (route) => { try { await fn(route) } catch { /* page closed, or already handled */ } }

const INIT = ({ noRecognizer, micBlocked }) => `(() => {
  window.__srLog = []; window.__srViolations = []; window.__events = [];
  const now = () => Math.round(performance.now());
  const live = new Set();
  ${noRecognizer ? 'delete window.SpeechRecognition; delete window.webkitSpeechRecognition;' : `
  class FakeSR {
    constructor() { this.lang = 'en-US'; this.continuous = false; this.interimResults = false; this.maxAlternatives = 1; this.onresult = null; this.onerror = null; this.onend = null; this.onstart = null; this._on = false; this._results = []; this._ls = {} }
    // like the real one: listeners added this way run as well as the on… handlers
    addEventListener(n, f) { (this._ls[n] = this._ls[n] || []).push(f) }
    _fire(n, e = {}) { (this._ls[n] || []).forEach((f) => f(e)); const h = this['on' + n]; h && h(e) }
    start() {
      if (this._on) throw new DOMException('already started', 'InvalidStateError');
      this._on = true; live.add(this);
      window.__srLog.push({ ev: 'start', lang: this.lang, cont: this.continuous, at: location.pathname, t: now() });
      window.__events.push({ ev: 'sr-start', t: now() });
      if (live.size > 1) window.__srViolations.push({ n: live.size, at: location.pathname, t: now(), who: [...live].map((r) => r.continuous ? 'cont' : 'one') });
      setTimeout(() => this._fire('start'), 0);
    }
    stop() { this._end() } abort() { this._end() }
    _end() { if (!this._on) return; this._on = false; live.delete(this); setTimeout(() => this._fire('end'), 0) }
    _emit(txt, final = true) {
      if (!this._on) return;
      const res = [{ transcript: txt, confidence: 0.9 }]; res.isFinal = final;
      if (this.continuous) { this._results = this._results.filter((r) => r.isFinal); this._results.push(res) } else this._results = [res];
      const results = this._results.slice();
      this.onresult && this.onresult({ resultIndex: results.length - 1, results });
      if (final && !this.continuous) this._end();
    }
    _err(e) { if (!this._on) return; this.onerror && this.onerror({ error: e }); this._end() }
  }
  window.SpeechRecognition = FakeSR; window.webkitSpeechRecognition = FakeSR;`}
  window.__live = () => [...live].map((r) => ({ lang: r.lang, cont: r.continuous }));
  window.__sayText = (txt) => {
    const arr = [...live]; const r = arr[arr.length - 1];
    if (!r) return 'nobody';
    if (txt) { r._emit(txt.split(' ').slice(0, 2).join(' '), false); setTimeout(() => r._emit(txt, true), 150) }
    return r.continuous ? 'cont' : 'one';
  };
  window.__srError = (e) => { const r = [...live].pop(); if (r) { r._err(e); return true } return false };

  // ---- microphone ----
  window.__mics = [];
  const ROOM = 0.01; // a quiet room is never digital silence
  const AC = window.AudioContext || window.webkitAudioContext;
  const md = navigator.mediaDevices || (navigator.mediaDevices = {});
  md.getUserMedia = async (c) => {
    window.__events.push({ ev: 'gum', t: now(), short: !!(c && c.audio && c.audio.noiseSuppression) });
    if (window.__micBlocked ?? ${micBlocked ? 'true' : 'false'}) throw new DOMException('Permission denied', 'NotAllowedError');
    const ctx = new AC(); const dest = ctx.createMediaStreamDestination();
    const gain = ctx.createGain(); gain.gain.value = ROOM; gain.connect(dest);
    const buf = ctx.createBuffer(1, ctx.sampleRate * 2, ctx.sampleRate); const d = buf.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * 0.7;
    const src = ctx.createBufferSource(); src.buffer = buf; src.loop = true; src.connect(gain); src.start();
    const mic = { ctx, gain, dest, short: !!(c && c.audio && c.audio.noiseSuppression), alive: true, t: now() };
    for (const tr of dest.stream.getTracks()) { const stop = tr.stop.bind(tr); tr.stop = () => { mic.alive = false; stop() } }
    window.__mics.push(mic);
    if (mic.short && window.__clipQueue && window.__clipQueue.length) playInto(mic, window.__clipQueue.shift());
    return dest.stream;
  };
  const playInto = (mic, url) => {
    fetch(url).then((r) => r.arrayBuffer()).then((ab) => mic.ctx.decodeAudioData(ab)).then((b) => {
      const s = mic.ctx.createBufferSource(); s.buffer = b; s.connect(mic.dest); s.start(mic.ctx.currentTime + 0.25);
      window.__events.push({ ev: 'clip', url, secs: b.duration, t: now() });
    }).catch((e) => window.__events.push({ ev: 'clip-error', url, e: String(e) }));
  };
  // Play a clip into the microphone that is open now (the app opened it before the clip was queued).
  window.__playNow = (url) => {
    const m = [...window.__mics].reverse().find((x) => x.alive && x.short);
    if (!m) return false;
    window.__clipQueue = (window.__clipQueue || []).filter((u) => u !== url);
    playInto(m, url); return true;
  };
  window.__micOpen = () => window.__mics.some((m) => m.alive && m.short);
  window.__burst = (ms = 600) => {
    const m = [...window.__mics].reverse().find((x) => x.alive);
    if (!m) return false;
    const t = m.ctx.currentTime; m.gain.gain.setValueAtTime(1, t + 0.02); m.gain.gain.setValueAtTime(ROOM, t + ms / 1000);
    return true;
  };
  // Spoken replies: when they play and end, so a test can check the app never listens to itself.
  const play = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function () {
    const a = this; window.__events.push({ ev: 'play', src: String(a.src).slice(0, 40), t: now() });
    a.addEventListener('ended', () => window.__events.push({ ev: 'ended', src: String(a.src).slice(0, 40), t: now() }), { once: true });
    return play.call(this);
  };
})()`

// A short silent WAV (for clips and spoken replies in the logic layer).
export function silentWav(secs = 0.3, rate = 16000) {
  const n = Math.floor(secs * rate)
  const b = Buffer.alloc(44 + n * 2)
  b.write('RIFF', 0); b.writeUInt32LE(36 + n * 2, 4); b.write('WAVE', 8); b.write('fmt ', 12)
  b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22); b.writeUInt32LE(rate, 24)
  b.writeUInt32LE(rate * 2, 28); b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34); b.write('data', 36); b.writeUInt32LE(n * 2, 40)
  return b
}

// One browser page with the doubles. `mode` decides what the server can do:
//   key    Sarvam key + language model: /api/stt answers with the scenario's server words, /api/understand
//          with its `nlu` (the contract), status says sarvam and llm are on.
//   old    as key, but /api/understand answers the way it did before the rebuild ({intent, name} only).
//   offline  a key is set but Sarvam refuses it (no credit) or can't be reached (no Wi-Fi): status says
//          sarvam_state "refused"; /api/stt answers with the local models' words; /api/understand is the REAL
//          server (its rules); spoken replies 502. The mode the finale falls back to.
//   nokey  no key: /api/stt answers with the local models' words (the scenario's `local`, else its server
//          words); /api/understand is the real server (its rules).
//   bare   no key and no speech models on the server: /api/stt 503, the browser's words only; real rules.
//   down   key set, but /api/understand fails (500) and /api/stt fails (502): the browser's words + rules.
//   live   nothing stubbed: the real server (end-to-end layer).
export async function openPage({ base, mode = 'key', ui = 'en-IN', noRecognizer = false, micBlocked = false, speak = 'off', handsFree = false, wakeWord = true, eyesFree = false, firstRun = false, slowTts = false, corpus, headless = true }) {
  const browser = await chromium.launch({ headless, args: ['--autoplay-policy=no-user-gesture-required'] })
  const context = await browser.newContext({ viewport: { width: 1200, height: 860 }, permissions: ['microphone'] })
  await context.addInitScript(INIT({ noRecognizer, micBlocked }))
  await context.addInitScript(({ ui, speak, handsFree, wakeWord, eyesFree, firstRun }) => {
    try {
      if (!sessionStorage.getItem('__seeded')) {
        localStorage.setItem('whosaid.lang', ui); localStorage.setItem('whosaid.speak', speak)
        localStorage.setItem('whosaid.handsfree', handsFree ? 'on' : 'off'); localStorage.setItem('whosaid.wakeword', wakeWord ? 'on' : 'off'); localStorage.setItem('whosaid.eyesfree', eyesFree ? 'on' : 'off')
        if (!firstRun) localStorage.setItem('whosaid.meAsked', '1')
        sessionStorage.setItem('__seeded', '1')
      }
    } catch { /* ignore */ }
  }, { ui, speak, handsFree, wakeWord, eyesFree, firstRun })
  const page = await context.newPage()
  const st = { mode, next: { stt: null, nlu: null }, calls: { stt: [], understand: [], understandReplies: [], ask: [], askAll: [], tts: 0 }, errors: [] }
  page.on('pageerror', (e) => st.errors.push(String(e)))
  page.on('console', (m) => { if (m.type() === 'error' && !/Failed to load resource|status of 50[0-9]|status of 4\d\d/.test(m.text())) st.errors.push(m.text()) })
  page.on('request', (r) => {
    const u = r.url()
    if (r.method() === 'POST' && /\/api\/ask$/.test(u)) st.calls.askAll.push(r.postData())
    if (r.method() === 'POST' && /\/api\/recordings\/\d+\/ask$/.test(u)) st.calls.ask.push(r.postData())
  })
  st.heardLog = []
  page.on('response', async (r) => {
    if (!/\/api\/(stt|understand)$/.test(r.url())) return
    try { const j = await r.json(); st.heardLog.push(r.url().endsWith('stt') ? `stt:${j.text}` : `nlu:${j.intent}${j.name ? `(${j.name})` : ''}`) } catch { /* ignore */ }
  })
  if (corpus) await page.route('**/__corpus/**', safe((route) => {
    const f = decodeURIComponent(new URL(route.request().url()).pathname.replace('/__corpus/', ''))
    return route.fulfill({ status: 200, contentType: 'audio/wav', body: fs.readFileSync(`${corpus}/${f}`) })
  }))
  if (mode !== 'live') {
    await page.route('**/api/status', safe(async (route) => {
      const res = await route.fetch().catch(() => null)
      if (!res) return route.abort().catch(() => {})
      const s = await res.json()
      const on = mode === 'key' || mode === 'old' || mode === 'down' || mode === 'offline'
      Object.assign(s, { sarvam: on, llm: on, claude: false, sarvam_state: mode === 'offline' ? 'refused' : on ? 'ok' : 'unknown',
        sarvam_note: mode === 'offline' ? 'Sarvam says this key has no credit left, so WhoSaid is running on this computer.' : '' })
      if (mode === 'bare') s.offline_stt = false
      if (mode === 'nokey') s.offline_stt = true
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(s) })
    }))
    await page.route('**/api/stt', safe(async (route) => {
      const body = route.request().postData() || ''
      const field = (n) => (body.match(new RegExp(`name="${n}"\\r\\n\\r\\n([^\\r]*)`)) || [])[1] || ''
      st.calls.stt.push({ language: field('language'), hint: field('hint') })
      if (mode === 'bare') return route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ detail: 'SARVAM_API_KEY is not set', key_not_set: true }) })
      if (mode === 'down') return route.fulfill({ status: 502, contentType: 'application/json', body: '{"detail":"Bad gateway"}' })
      const n = st.next.stt || { text: '' }
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ language: '', offline: mode === 'nokey' || mode === 'offline', ...n }) })
    }))
    await page.route('**/api/understand', safe(async (route) => {
      const req = JSON.parse(route.request().postData() || '{}')
      st.calls.understand.push(req)
      if (mode === 'nokey' || mode === 'bare' || mode === 'offline') { // the real server's rules
        const res = await route.fetch().catch(() => null)
        if (!res) return route.abort().catch(() => {})
        const body = await res.text()
        try { st.calls.understandReplies.push(JSON.parse(body)) } catch { /* ignore */ }
        return route.fulfill({ response: res, body })
      }
      if (mode === 'down') return route.fulfill({ status: 500, contentType: 'application/json', body: '{"detail":"boom"}' })
      const n = st.next.nlu || { intent: 'unknown' }
      if (mode === 'old') {
        const old = ['start', 'stop', 'demo', 'addPerson', 'people', 'settings', 'home', 'name'].includes(n.intent) ? n.intent : 'unknown'
        return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ intent: old, name: old === 'name' ? n.name || '' : '' }) })
      }
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ name: '', a: '', b: '', to: '', question: '', scope: 'this', said: req.text, source: 'test', ...n }) })
    }))
    await page.route('**/api/tts', safe((route) => {
      st.calls.tts += 1
      if (mode === 'offline') return route.fulfill({ status: 502, contentType: 'application/json', body: '{"detail":"Sarvam refused the key"}' })
      if (speak === 'off') return route.fulfill({ status: 503, contentType: 'application/json', body: '{"detail":"off","key_not_set":true}' })
      return route.fulfill({ status: 200, contentType: 'audio/wav', body: silentWav(slowTts ? 4 : 0.6) })
    }))
    await page.route(/\/api\/recordings\/\d+\/clip\?/, safe((route) => route.fulfill({ status: 200, contentType: 'audio/wav', body: silentWav(0.2) })))
  }
  return { browser, context, page, st }
}

export const state = (page) => page.evaluate(() => document.querySelector('.voicebar')?.dataset.state || '?').catch(() => '?')
// What the voice bar says (its replies and questions; not the words it heard).
export const bar = (page) => page.evaluate(() => [...document.querySelectorAll('.voicebar-text > :not(.heard)')].map((e) => e.innerText).join(' ').replace(/\s+/g, ' ').trim()).catch(() => '')
export const heardText = (page) => page.evaluate(() => (document.querySelector('.voicebar .heard')?.innerText || '')).catch(() => '')
// The screen's address as the scenarios write it ('#/results/12'): the app's addresses are paths now (/results/12).
export const hash = (page) => page.evaluate(() => '#' + location.pathname).catch(() => '')
export const last = (page) => page.evaluate(() => window.__whosaidLast ? { intent: window.__whosaidLast.intent, name: window.__whosaidLast.name, scope: window.__whosaidLast.scope, source: window.__whosaidLast.source } : null).catch(() => null)

export async function waitFor(fn, ms = 8000, step = 60) {
  const end = Date.now() + ms
  while (Date.now() < end) { const v = await fn(); if (v) return v; await sleep(step) }
  return null
}

// Wait until the app is listening (mic open, or a recogniser live for the browser-only and recording paths),
// in a listening turn that started after `since` (page time, ms): never answer into the previous question.
export async function waitListening(page, ms = 9000, since = -1) {
  return waitFor(async () => (await state(page)) === 'listening'
    && page.evaluate((since) => (window.__micOpen() || window.__live().length > 0)
      && window.__events.some((e) => (e.ev === 'gum' || e.ev === 'sr-start') && e.t > since), since).catch(() => false), ms)
}

// The user says something. `server`: what /api/stt returns ({text, language, english} or a string); `browser`:
// what the browser's recogniser writes (null: it hears nothing); `nlu`: what /api/understand returns.
export async function utter(t, { server, browser, nlu, sound = true, clip } = {}) {
  const { page, st } = t
  st.next.stt = typeof server === 'string' ? { text: server } : server || { text: '' }
  st.next.nlu = nlu || null
  if (clip) await page.evaluate((u) => { window.__clipQueue = [u] }, clip)
  const ok = await waitListening(page, 9000, st.lastUtter ?? -1)
  if (!ok) return false
  st.lastUtter = await page.evaluate(() => Math.round(performance.now()))
  await sleep(120)
  if (sound && !clip) await page.evaluate(() => window.__burst(650))
  if (browser) await page.evaluate((x) => window.__sayText(x), browser)
  return true
}

export async function tap(page) { await page.locator('.voicebar .mic').click(); await sleep(80) }
export const settle = (page, ms = 12000) => waitFor(async () => (await state(page)) === 'idle', ms, 100)
