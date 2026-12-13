// Understanding what was said: one step for every utterance, wherever it was heard. It returns a structured
// result, the same shape from either source:
//   { intent, name, a, b, to, question, scope, denied, text, heard, source }
// 1. POST /api/understand decides (backend nlu.py): its rules answer at once what is short and clear, its
//    language model (when a key works) the freely worded rest, with the context: which screen, what the app just
//    asked, which voices and people there are. It answers with rules even with no key or no internet.
// 2. Only when the WhoSaid server can't be reached (or is an old one that needs a key) do the browser's own
//    rules (rules.js) decide.
// The answer is checked here either way: consent only on a clear word, nothing but "stop" while recording.
import { api } from './api.js'
import { isAgree } from './lang.js'
import { consentAsking, isNegative, quickRule, ruleUnderstand, variants } from './rules.js'

// Whether the server has a language model (status.llm): only changes how long its answer may take.
let ai = false
export const setAi = (on) => { ai = !!on }
let serverRules = true // false: an old server that answers 503 without a key; the browser's rules from then on

export const INTENTS = new Set(['start', 'stop', 'home', 'people', 'promises', 'search', 'settings', 'demo', 'back', 'addPerson',
  'name', 'skip', 'nameVoices', 'speakerIs', 'merge', 'notThis', 'fixName', 'yes', 'no', 'agree', 'cancel', 'repeat', 'help',
  'english', 'original', 'play', 'pause', 'summary', 'share', 'ask', 'wake', 'unknown'])
// What the endpoint knew before the 12 Dec rebuild. A reply from it has only { intent, name }.
const OLD_COMMANDS = new Set(['start', 'stop', 'demo', 'addPerson', 'people', 'settings', 'home'])

// Saved people's names, for the model to match names against (refreshed every minute, or after a change).
let people = { at: 0, names: [] }
export function forgetPeople() { people = { at: 0, names: [] } }
async function peopleNames() {
  if (Date.now() - people.at < 60000) return people.names
  try { people = { at: Date.now(), names: (await api.people()).map((p) => p.name).slice(0, 60) } } catch { people.at = Date.now() }
  return people.names
}

const withTimeout = (p, ms) => Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), ms))])

// h: what was heard ({ text, english, alternatives, browser } from speech.hear, or a plain string).
// ctx: { screen, expect, asked, lang, speakers }.
export async function understand(h, ctx = {}) {
  if (typeof h === 'string') h = { text: h }
  const text = (h.text || '').trim()
  // `where`: 'browser' when the browser's own rules decided (the server couldn't be reached, or wasn't sure).
  const out = (r, source, where = 'server') => ({ name: '', ...r, text, heard: h, source, where })
  if (!text) return out({ intent: 'unknown' }, 'empty')
  if (serverRules) {
    try {
      // The browser's own words are one more reading of the same sentence (often right when the server's model
      // picked the wrong language for a short clip).
      const alternatives = [...(h.alternatives || [])]
      if (h.browser && h.browser.trim() && h.browser.trim() !== text && !alternatives.includes(h.browser.trim())) alternatives.push(h.browser.trim())
      const body = {
        text, english: h.english || '', alternatives: alternatives.slice(0, 4),
        screen: ctx.screen || 'home', expect: ctx.expect || 'any', asked: (ctx.asked || '').slice(0, 300), lang: ctx.lang || 'en-IN',
        speakers: ctx.speakers || [], people: await withTimeout(peopleNames(), 1500).catch(() => []),
        ...(ctx.ambient ? { model: false } : {}), // overheard by the always-on microphone: rules only
      }
      const raw = await withTimeout(api.understand(body), ai ? 9000 : 4000)
      const r = fromModel(raw, h, ctx)
      // The server's rules didn't get it (unknown, or a guess that it is a question), but the browser's rules are
      // sure of a command (a command word written in the wrong letters, "स्पीकर 2 रमेश है"): theirs.
      // Never for consent: when the server isn't sure it is a clear "I agree", no voice is saved.
      // Nor for a name or a yes/no: there the server's "unknown" means "ask again" ("play it again" is not a
      // person called Again).
      const unsure = !['consent', 'name', 'yesno'].includes(ctx.expect) && (r?.intent === 'unknown' || (r?.intent === 'ask' && raw.source === 'rules'))
      const sure = unsure ? quickRule(h, ctx) : null
      if (sure) return out(sure, 'rules', 'browser')
      if (r) return out(r, raw.source || 'server')
    } catch (e) {
      if (e.keyNotSet) serverRules = false // an old server: it understands nothing without a key
    }
  }
  return out(ruleUnderstand(h, ctx), 'rules', 'browser')
}

// The model's answer, checked. null: let the rules decide.
function fromModel(r, h, ctx) {
  if (!r || typeof r.intent !== 'string') return null
  const expect = ctx.expect || 'any'
  const current = ['a', 'b', 'to', 'question', 'scope', 'said', 'source', 'denied'].some((k) => k in r)
  if (!current) {
    // The older endpoint: names, and a few navigation commands when the rules found nothing.
    if (r.intent === 'name' && r.name && (expect === 'name' || expect === 'yesno')) return { intent: 'name', name: r.name.trim() }
    const rules = ruleUnderstand(h, ctx)
    if (rules.intent !== 'unknown') return rules
    return OLD_COMMANDS.has(r.intent) && expect !== 'command' ? { intent: r.intent } : null
  }
  let intent = INTENTS.has(r.intent) ? r.intent : 'unknown'
  const vs = variants(h, { strict: true })
  // Consent has to be a clear word: never from a murmur, never when the words also say no.
  // Nor from a question ("should I say I agree?", "is that okay?").
  const asking = vs.some(consentAsking)
  // Nor when any reading of the clip refuses ("I don't agree" by one model, "I agree" by another).
  if (intent === 'agree' && (expect !== 'consent' || asking || vs.some(isNegative) || !vs.some((t) => isAgree(t) || t.trim().split(/\s+/).length >= 2))) intent = expect === 'consent' ? 'unknown' : 'yes'
  if (expect === 'consent' && intent === 'yes') intent = vs.some(isAgree) && !asking && !vs.some(isNegative) ? 'agree' : 'unknown'
  // While recording only "stop" means anything: the model must not navigate away or answer into the recording.
  if (expect === 'command' && intent !== 'stop' && intent !== 'help') intent = 'unknown'
  // When the app is waiting for a name or a yes, a model that didn't get it leaves it to the rules.
  // (A murmur under consent stays unknown: no voice is ever saved on a guess.)
  // The server's own rules saying "unknown" is an answer: the app asks again.
  if (intent === 'unknown' && ['name', 'yesno'].includes(expect) && r.source !== 'rules') return null
  const clip = (s, n = 60) => (typeof s === 'string' ? s.trim().slice(0, n) : '')
  const res = { intent, name: clip(r.name), a: clip(r.a), b: clip(r.b), to: clip(r.to), said: clip(r.said, 300) }
  if (r.denied) res.denied = true
  if (r.wake) res.wake = true
  // "No, it's Rakesh" after a spell-back: a correction, not a yes.
  if (intent === 'name' && r.denied && expect === 'yesno') res.intent = 'no'
  if (intent === 'ask') {
    res.question = clip(r.question, 500) || h.text
    res.scope = r.scope === 'all' ? 'all' : 'this'
  }
  if (intent === 'name' && !res.name) return null
  return res
}
