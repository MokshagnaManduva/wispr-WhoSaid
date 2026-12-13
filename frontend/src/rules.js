// The built-in understanding: keyword rules in the app's languages, instant and free. They give the same
// structured result as the language model behind /api/understand ({intent, name, a, b, to, question, scope}),
// so the rest of the app doesn't care which one understood. They decide on their own (quickRule) only what
// is short and unambiguous: a yes, a no, "skip", "stop", "go to promises". Everything else goes to the model
// when there is one, and comes back here (ruleUnderstand) when there isn't, or when it fails.
import {
  aboutOtherConversations, extractName, fixIntent, globalIntent, isAgree, isAsking, isNo, isSkip, isStartCommand,
  isStop, isStopLoose, isYes, looksLikeNaming, mergeIntent, norm, notThisIntent, shareIntent, speakerNameIntent,
} from './lang.js'
import { hasIndic, isDevanagari, isTelugu, nameToLatin, skeleton, toLatin } from './translit.js'

const words = (t) => norm(t).trim().split(' ').filter(Boolean)
const has = (t, list) => { const n = norm(t); return list.some((w) => n.includes(` ${w} `)) }

const CANCEL = ['cancel', 'never mind', 'nevermind', 'forget it', 'leave it', 'rehne do', 'rahne do', 'jaane do', 'jane do',
  'रहने दो', 'जाने दो', 'रद्द', 'vaddu', 'vaddhu', 'వద్దు', 'రద్దు', 'వదిలేయండి']
const REPEAT = ['repeat', 'say again', 'say that again', 'again please', 'pardon', 'what did you say', 'phir se', 'fir se', 'dobara',
  'फिर से', 'दोबारा', 'malli', 'malli cheppu', 'మళ్ళీ', 'మళ్లీ', 'మళ్ళీ చెప్పు', 'kya bola', 'क्या बोला']
const HELP = ['help', 'madad', 'मदद', 'సహాయం', 'sahayam', 'what can i say', 'what can you do', 'what can i ask', 'what do i say']
const BACK = ['back', 'go back', 'wapas', 'vapas', 'वापस', 'peeche', 'पीछे', 'venakki', 'వెనక్కి', 'వెనక్కు']
const NEGATIVE = ['not', "don't", 'dont', 'do not', 'disagree', 'never', "won't", 'wont']
const MURMUR = /^ (hmm+|hm+|mm+|mhm|uh+|um+|ah+|er+) $/

// Question words said anywhere in the sentence (Hindi and Telugu put them in the middle: "deadline kab boli?").
const Q_ANY = ['kya', 'kab', 'kaun', 'kaunsa', 'kaunsi', 'kyun', 'kyon', 'kaise', 'kahan', 'kitna', 'kitne', 'kitni', 'kisne', 'kisko', 'kiske', 'kiska',
  'क्या', 'कब', 'कौन', 'कौनसा', 'क्यों', 'कैसे', 'कहाँ', 'कहां', 'कितना', 'कितने', 'कितनी', 'किसने', 'किसको', 'किसके', 'किसका',
  'evaru', 'emi', 'emiti', 'enti', 'eppudu', 'enduku', 'ela', 'ekkada', 'entha', 'enni', 'edi', 'evari',
  'ఎవరు', 'ఏమి', 'ఏమిటి', 'ఏం', 'ఎప్పుడు', 'ఎందుకు', 'ఎలా', 'ఎక్కడ', 'ఎంత', 'ఎన్ని', 'ఏది', 'ఎవరి', 'ఎవరికి', 'ఏంటి']
const EN_Q = ['who', 'what', 'when', 'where', 'which', 'why', 'how', 'whose', 'whom']
const ASKING = ['tell me', 'batao', 'bataiye', 'bataao', 'bataye', 'बताओ', 'बताइए', 'बताइये', 'cheppu', 'cheppandi', 'చెప్పు', 'చెప్పండి',
  'search for', 'look for', 'find out', 'remind me', 'did anyone', 'was there', 'is there', 'are there', 'any promises']

const isCancel = (t) => has(t, CANCEL)
const isRepeat = (t) => has(t, REPEAT)
const isHelp = (t) => has(t, HELP)
export const isNegative = (t) => isNo(t) || has(t, NEGATIVE)
const isYesClean = (t) => isYes(t) && !has(t, NEGATIVE)
const isNoish = (t) => isNo(t) || (has(t, NEGATIVE) && isYes(t)) // "not right", "that's not correct"

// Is this asked rather than told? A question mark (Sarvam punctuates), a question word first, a Hindi or
// Telugu question word anywhere, or "tell me …".
export function isQuestionLike(t) {
  if (/[?？]/.test(t || '')) return true
  if (isAsking(t)) return true
  const n = words(t).length
  if (n >= 2 && has(t, Q_ANY)) return true
  if (n >= 3 && (has(t, EN_Q) || has(t, ASKING))) return true
  return false
}

// Asked, when the app is waiting for "I agree": "is that okay?", "should I say I agree", "okay, what does that
// do?". Wider than isQuestionLike on purpose: a voice is never kept on a question.
const CONSENT_Q = ['what', 'why', 'how', 'should', 'wait', 'which', 'who', 'kya', 'kyun', 'kyon', 'kaise', 'enti', 'enduku', 'ela',
  'ఏంటి', 'ఎందుకు', 'ఎలా', 'क्या', 'क्यों', 'कैसे']
export function consentAsking(t) {
  return /[?？]/.test(t || '') || isQuestionLike(t) || has(t, CONSENT_Q)
    || /^ (is|are|am|do|does|did|can|could|shall|will|would|may) /.test(norm(t))
}

// ---- words written in the wrong script -----------------------------------
// Command words as speech-to-text writes them in Telugu or Devanagari letters ("స్టార్ట్", "हेल्प"), matched by
// their consonants. Only short utterances, only these words.
const CMD_WORDS = ['start', 'stop', 'record', 'recording', 'home', 'people', 'promises', 'promise', 'search', 'settings', 'demo',
  'help', 'skip', 'english', 'original', 'play', 'pause', 'summary', 'agree', 'cancel', 'repeat', 'person', 'add', 'open',
  'show', 'name', 'names', 'voices', 'okay', 'correct', 'right', 'wrong', 'next', 'done', 'sample', 'language']
const SMALL = { tu: 'to', d: 'the', da: 'the', di: 'the', dha: 'the', go: 'go', gō: 'go', e: 'a', ad: 'add', aid: 'add' }
const sk = (w) => skeleton(w).replace(/f/g, 'p') // "ph" and "f" alike
const BY_SKELETON = new Map()
for (const w of CMD_WORDS) { const s = sk(w); if (s.length >= 2 && !BY_SKELETON.has(s)) BY_SKELETON.set(s, w) }

function latinCommands(text) {
  if (!hasIndic(text) || words(text).length > 5) return ''
  return toLatin(text).split(/\s+/).filter(Boolean).map((w) => {
    const low = w.toLowerCase().replace(/[^a-z]/g, '')
    if (SMALL[low]) return SMALL[low]
    const s = sk(low)
    return (s.length >= 2 && BY_SKELETON.get(s)) || low
  }).join(' ')
}

// What was heard, in every form worth matching: the words; the server's English; other hearings; the
// browser's own hearing; the words in Latin letters when they came in an Indian script.
// `strict`: only readings of the sentence itself (no letters converted), for consent: a murmur written as the
// Telugu letter హ must not become "ha", which is a yes.
export function variants(h, { strict = false } = {}) {
  const out = []
  const add = (t) => { t = (t || '').trim(); if (t && !out.includes(t)) out.push(t) }
  add(h.text)
  add(h.english)
  ;(h.alternatives || []).slice(0, 3).forEach((a) => add(typeof a === 'string' ? a : a?.text))
  add(h.browser)
  if (hasIndic(h.text) && !strict) { add(latinCommands(h.text)); add(toLatin(h.text)) }
  // "I agree" written in Telugu or Hindi letters (ఐ అగ్రీ, आई एग्री) is still that phrase; nothing shorter is.
  if (hasIndic(h.text) && strict && /^(ai|aai|aaee|i) (agree|egree|agri|egri|agrii)$/.test(toLatin(h.text).replace(/[^a-z ]/g, '').trim())) add('I agree')
  return out
}

// ---- names -----------------------------------------------------------------
// A name in the script the app is shown in: a Telugu or Hindi name heard while the app is in English is given
// in Latin letters (and then spelt back), and the other way round it is kept as said.
function inUiScript(name, lang = 'en-IN') {
  if (!hasIndic(name)) return name
  const keep = (isDevanagari(name) && /^(hi|mr)/.test(lang)) || (isTelugu(name) && /^te/.test(lang))
  return keep ? name : nameToLatin(name)
}

const NOT_A_NAME = /^ (yes|no|okay|ok|haan|nahi|skip|stop|start|cancel|help|repeat|correct|right|wrong|sorry|hello|hi|thanks|thank you|what|who|speaker) $/
function cleanName(n, ctx) {
  n = (n || '').replace(/[.,!?।;:"“”]+/g, ' ').replace(/\s+/g, ' ').trim()
  if (!n || !/\p{L}/u.test(n) || n.split(' ').length > 3) return ''
  if (NOT_A_NAME.test(norm(n)) || isYes(n) || isNo(n) || isSkip(n)) return ''
  n = n.split(' ').map((w) => (/^[a-z]/.test(w) ? w[0].toUpperCase() + w.slice(1) : w)).join(' ')
  return inUiScript(n, ctx.lang)
}

// "This is Ramesh", "that would be Mokshagna", "ये रमेश है", "ఇది లక్ష్మి", "Ramesh" -> the name.
// "Speaker 2" counts as a name too (for "Who said it?").
export function nameFrom(h, ctx = {}) {
  const vs = variants(h)
  for (const t of vs) {
    const d = norm(t).match(/ speaker (\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve) /)
    if (d) {
      const num = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12 }[d[1]] || d[1]
      return `Speaker ${num}`
    }
  }
  // Prefer the forms in Latin letters when the words came in the wrong script (the server's English first).
  const order = hasIndic(h.text) && !/^(hi|mr|te)/.test(ctx.lang || '') ? [h.english, h.browser, h.text, ...vs] : [h.text, h.english, h.browser, ...vs]
  for (const t of order) {
    if (!t) continue
    const n = cleanName(extractName(t, { loose: true }), ctx)
    if (n) return n
  }
  return ''
}

// "No, that's Priya" / "nahi, ye Priya hai" / "కాదు, ఇది ప్రియ": the right name given with the no.
function nameAfterNo(h, ctx) {
  for (const t of [h.text, h.english, h.browser]) {
    if (!t || !isNo(t)) continue
    const n = cleanName(extractName(t), ctx)
    if (n && !isNo(n)) return n
  }
  return ''
}

// ---- commands ----------------------------------------------------------------
const NAV = { people: 'people', promises: 'promises', settings: 'settings', search: 'search', demo: 'demo', addPerson: 'addPerson', help: 'help', start: 'start' }

function commandFrom(vs, ctx, n) {
  const screen = ctx.screen || ''
  const conv = screen === 'results' || screen === 'name'
  for (const t of vs) {
    const w = words(t).length
    if (screen === 'record') {
      if (w <= 3 && isHelp(t)) return { intent: 'help' }
      if (isStopLoose(t) && (w <= 5 || /who ?said|whosaid/.test(norm(t)))) return { intent: 'stop' }
      continue // while recording, nothing else is a command
    }
    if (conv) {
      const mg = mergeIntent(t)
      if (mg) return { intent: 'merge', a: mg.a, b: mg.b }
      const sn = speakerNameIntent(t)
      if (sn) return { intent: 'speakerIs', a: sn.label, name: cleanName(sn.name, ctx) || sn.name }
      if (notThisIntent(t)) {
        const m = norm(t).match(/^ (?:this|that|it) (?:is not|isn't|isnt|was not|wasn't) (\S+(?: \S+)?) $/)
        return { intent: 'notThis', name: m && !/^(him|her|them|right|correct)$/.test(m[1]) ? cleanName(m[1], ctx) : '' }
      }
      const fx = fixIntent(t)
      if (fx) return { intent: 'fixName', a: fx.from, b: fx.to }
      if (w <= 6 && / (name|naming|naam|नाम|పేర్లు|పేరు) /.test(norm(t)) && / (voices|voice|speakers|them|people|sabka|sab|नाम|సబ్|అందరి|పేర్లు|naming) /.test(norm(t))
        && !/ (is|hai|है) /.test(norm(t))) return { intent: 'nameVoices' }
      if (w <= 3 && / (name them|start naming|naam batao) /.test(norm(t))) return { intent: 'nameVoices' }
    }
    if (screen === 'results') {
      const sh = shareIntent(t)
      if (sh) return { intent: 'share', to: sh.to }
      if (w <= 6 && / (english|translate|translation|anuvad|anuvaad|angrezi|अनुवाद|अंग्रेज़ी|अंग्रेजी|అనువాదం|ఇంగ్లీష్|ఇంగ్లిష్) /.test(norm(t))) return { intent: 'english' }
      if (w <= 5 && / (original|asli|मूल|असली|అసలు|ఒరిజినల్) /.test(norm(t))) return { intent: 'original' }
      if (/^ (play|play it|play the recording|chalao|चलाओ|चलाइए|ప్లే చేయి|ప్లే|వినిపించు) $/.test(norm(t))) return { intent: 'play' }
      if (/^ (pause|pause it|stop|ruko|रुको|stop playing|stop it|ఆపు|ఆపండి) $/.test(norm(t))) return { intent: 'pause' }
      if (w <= 6 && / (summary|summarise|summarize|recap|saransh|saaransh|सारांश|సారాంశం|సారాంశము) /.test(norm(t))) return { intent: 'summary' }
    }
    if (w <= 3 && has(t, BACK)) return { intent: 'back' }
    if (w <= 4 && isCancel(t)) return { intent: 'cancel' }
    if (w <= 3 && isRepeat(t)) return { intent: 'repeat' }
    if (w <= 2 && isStop(t)) return { intent: screen === 'results' ? 'pause' : 'cancel' }
    if (w <= 6 && / (demo|sample|example|डेमो|డెమో) /.test(norm(t)) && !isQuestionLike(t)) return { intent: 'demo' } // "start the demo" is not a recording
    if (isStartCommand(t)) return { intent: 'start' }
    const g = globalIntent(t, { strict: w > 6 })
    if (g === 'home') return { intent: 'home' }
    if (g && NAV[g]) return { intent: NAV[g] }
  }
  return null
}

// ---- the two entry points ---------------------------------------------------

// Decided at once, without asking the model: short and unambiguous, or a parser for a fixed phrasing matched.
export function quickRule(h, ctx = {}) {
  const vs = variants(h)
  if (!vs.length) return null
  const n = words(h.text || vs[0]).length
  const expect = ctx.expect || 'any'
  const any = (fn) => vs.some(fn)
  if (expect === 'consent') {
    const sv = variants(h, { strict: true })
    if (n > 4 || MURMUR.test(norm(h.text))) return null
    if (sv.some(isNegative)) return { intent: 'no' }
    if (sv.some(consentAsking)) return null // "is that okay?" is a question, not an agreement
    if (sv.some(isAgree)) return { intent: 'agree' }
    return null
  }
  if (expect === 'yesno' || expect === 'name') {
    if (n <= 4 && any(isCancel)) return { intent: 'cancel' }
    if (n <= 3 && any(isSkip)) return { intent: 'skip' }
    if (n <= 3 && any(isRepeat)) return { intent: 'repeat' }
  }
  if (expect === 'yesno' && n <= 4) {
    if (any(isNoish)) { const name = nameAfterNo(h, ctx); return name ? { intent: 'no', denied: true, name } : { intent: 'no' } }
    if (n <= 3 && any(isYesClean)) return { intent: 'yes' }
  }
  if (expect === 'command') {
    if (n <= 5 && any(isStopLoose)) return { intent: 'stop' }
    return null
  }
  if (expect === 'name' || expect === 'yesno' || expect === 'consent') {
    // A navigation command said instead of an answer ("go to promises") is sure when it is short.
    const c = n <= 4 ? commandFrom(vs, ctx, n) : null
    return c && ['home', 'back', 'people', 'promises', 'search', 'settings', 'help'].includes(c.intent) ? c : null
  }
  if (any(isQuestionLike)) return null // questions are for the model to read
  const c = commandFrom(vs, ctx, n)
  if (!c) return null
  if (n <= 4) return c
  // Longer, but a fixed phrasing: "let's add a new person", "go to the promises page", "Speaker 2 and 5 are the same".
  return ['addPerson', 'merge', 'speakerIs', 'share'].includes(c.intent) || /^ (?:\S+ )?(go to|open|show me|take me to|switch to) /.test(norm(h.text)) ? c : null
}

// Everything, by rules alone: the fallback when there is no language model or it didn't answer.
export function ruleUnderstand(h, ctx = {}) {
  const vs = variants(h)
  if (!vs.length) return { intent: 'unknown' }
  const n = words(h.text || vs[0]).length
  const expect = ctx.expect || 'any'
  const any = (fn) => vs.some(fn)
  if (MURMUR.test(norm(h.text))) return { intent: expect === 'yesno' ? 'yes' : 'unknown' } // "hmm": yes to a name, nothing else
  if (expect === 'consent') {
    // Consent needs a clear word. Anything else, a murmur included, is not consent.
    const sv = variants(h, { strict: true })
    if (sv.some(isNegative)) return { intent: 'no' }
    if (sv.some(consentAsking)) return { intent: 'unknown' } // "should I say I agree?"
    if (sv.some(isAgree)) return { intent: 'agree' }
    if (sv.some(isCancel)) return { intent: 'cancel' }
    return { intent: 'unknown' }
  }
  const quick = quickRule(h, ctx)
  if (quick) return quick
  if (expect === 'yesno' && any(isYesClean) && !any(isNo)) return { intent: 'yes' }
  if (expect === 'yesno' && any(isNoish)) { const name = nameAfterNo(h, ctx); return name ? { intent: 'no', denied: true, name } : { intent: 'no' } }
  if (expect === 'name' && n <= 2 && any(isNo)) return { intent: 'no' }
  const cmd = commandFrom(vs, ctx, n)
  if (cmd) return cmd
  if (expect === 'command') return { intent: 'unknown' } // while recording only "stop" means anything
  if (expect === 'name' || expect === 'yesno') {
    // To "Who is this?" any name; to "Ramesh. Correct?" a different name is the correction.
    if (any(isQuestionLike)) return { intent: 'unknown' }
    const name = nameFrom(h, ctx)
    return name ? { intent: 'name', name } : { intent: 'unknown' }
  }
  // Said on the naming screen while voices still need names: "Ye Ravi hai", "Ravi".
  if (ctx.screen === 'name' && ctx.naming && !any(isQuestionLike) && any(looksLikeNaming)) {
    const name = nameFrom(h, ctx)
    if (name) return { intent: 'name', name }
  }
  if (expect === 'question' || any(isQuestionLike)) {
    return { intent: 'ask', question: h.text, scope: any(aboutOtherConversations) ? 'all' : 'this' }
  }
  return { intent: 'unknown' }
}
