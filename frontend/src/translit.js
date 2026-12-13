// Rough Latin spelling of Devanagari and Telugu text. Speech-to-text sometimes writes English in an Indian
// script ("That would be Mokshagna" came back as "దస్ వుడ్ బీ మోక్షగ్న"), and a name said in Hindi or Telugu
// arrives in that script while the app is in English. The built-in rules use this to match command words
// written in the wrong script and to give such a name in Latin letters. It is a phonetic guess, not a
// transliteration standard: every name it produces is spelt back for the user to confirm.

const DEV = {
  cons: {
    'क': 'k', 'ख': 'kh', 'ग': 'g', 'घ': 'gh', 'ङ': 'n', 'च': 'ch', 'छ': 'chh', 'ज': 'j', 'झ': 'jh', 'ञ': 'n',
    'ट': 't', 'ठ': 'th', 'ड': 'd', 'ढ': 'dh', 'ण': 'n', 'त': 't', 'थ': 'th', 'द': 'd', 'ध': 'dh', 'न': 'n',
    'प': 'p', 'फ': 'ph', 'ब': 'b', 'भ': 'bh', 'म': 'm', 'य': 'y', 'र': 'r', 'ल': 'l', 'व': 'v', 'श': 'sh',
    'ष': 'sh', 'स': 's', 'ह': 'h', 'ळ': 'l', 'क़': 'q', 'ख़': 'kh', 'ग़': 'g', 'ज़': 'z', 'ड़': 'r', 'ढ़': 'rh',
    'फ़': 'f', 'य़': 'y',
  },
  vowels: { 'अ': 'a', 'आ': 'aa', 'इ': 'i', 'ई': 'ee', 'उ': 'u', 'ऊ': 'oo', 'ऋ': 'ri', 'ए': 'e', 'ऐ': 'ai', 'ओ': 'o', 'औ': 'au', 'ऑ': 'o', 'ऍ': 'e' },
  signs: { 'ा': 'aa', 'ि': 'i', 'ी': 'ee', 'ु': 'u', 'ू': 'oo', 'ृ': 'ri', 'े': 'e', 'ै': 'ai', 'ो': 'o', 'ौ': 'au', 'ॉ': 'o', 'ॅ': 'e' },
  virama: '्', nukta: '़', marks: { 'ं': 'n', 'ँ': 'n', 'ः': 'h' },
  finalSchwa: false, // Hindi drops the last inherent "a": राम is "Ram", not "Rama"
}

const TEL = {
  cons: {
    'క': 'k', 'ఖ': 'kh', 'గ': 'g', 'ఘ': 'gh', 'ఙ': 'n', 'చ': 'ch', 'ఛ': 'chh', 'జ': 'j', 'ఝ': 'jh', 'ఞ': 'n',
    'ట': 't', 'ఠ': 'th', 'డ': 'd', 'ఢ': 'dh', 'ణ': 'n', 'త': 't', 'థ': 'th', 'ద': 'd', 'ధ': 'dh', 'న': 'n',
    'ప': 'p', 'ఫ': 'ph', 'బ': 'b', 'భ': 'bh', 'మ': 'm', 'య': 'y', 'ర': 'r', 'ఱ': 'r', 'ల': 'l', 'ళ': 'l',
    'వ': 'v', 'శ': 'sh', 'ష': 'sh', 'స': 's', 'హ': 'h', 'ఴ': 'zh',
  },
  vowels: { 'అ': 'a', 'ఆ': 'aa', 'ఇ': 'i', 'ఈ': 'ee', 'ఉ': 'u', 'ఊ': 'oo', 'ఋ': 'ri', 'ఎ': 'e', 'ఏ': 'e', 'ఐ': 'ai', 'ఒ': 'o', 'ఓ': 'o', 'ఔ': 'au' },
  signs: { 'ా': 'aa', 'ి': 'i', 'ీ': 'ee', 'ు': 'u', 'ూ': 'oo', 'ృ': 'ri', 'ె': 'e', 'ే': 'e', 'ై': 'ai', 'ొ': 'o', 'ో': 'o', 'ౌ': 'au' },
  virama: '్', nukta: '', marks: { 'ం': 'm', 'ఁ': 'n', 'ః': 'h' },
  finalSchwa: true, // Telugu words keep it: మోక్షగ్న is "Mokshagna"
}

const scriptOf = (ch) => {
  const c = ch.codePointAt(0)
  if (c >= 0x0900 && c <= 0x097f) return DEV
  if (c >= 0x0c00 && c <= 0x0c7f) return TEL
  return null
}

export const hasIndic = (text) => /[ऀ-ॿఀ-౿]/.test(text || '')
export const isDevanagari = (text) => /[ऀ-ॿ]/.test(text || '')
export const isTelugu = (text) => /[ఀ-౿]/.test(text || '')

function word(w) {
  const chars = [...w.normalize('NFC')]
  let out = ''
  for (let i = 0; i < chars.length; i++) {
    let ch = chars[i]
    const s = scriptOf(ch)
    if (!s) { out += ch; continue }
    if (s.nukta && chars[i + 1] === s.nukta) { ch += s.nukta; i++ }
    if (s.cons[ch] !== undefined) {
      out += s.cons[ch]
      const next = chars[i + 1]
      if (next === s.virama) { i++; continue }
      if (s.signs[next] !== undefined) { out += s.signs[next]; i++; continue }
      // The inherent vowel, unless this is the last letter of a Hindi word.
      const last = i === chars.length - 1 || (s.marks[next] === undefined && !scriptOf(next || ''))
      if (!(last && !s.finalSchwa)) out += 'a'
      continue
    }
    if (s.vowels[ch] !== undefined) { out += s.vowels[ch]; continue }
    if (s.marks[ch] !== undefined) { out += s.marks[ch]; continue }
    if (s.signs[ch] !== undefined) { out += s.signs[ch]; continue }
    // virama on its own, digits, danda: dropped (digits map to themselves)
    const c = ch.codePointAt(0)
    if (c >= 0x0966 && c <= 0x096f) out += String(c - 0x0966)
    else if (c >= 0x0c66 && c <= 0x0c6f) out += String(c - 0x0c66)
  }
  return out
}

// "దస్ వుడ్ బీ మోక్షగ్న" -> "das vud bee mokshagna"; Latin words pass through.
export function toLatin(text) {
  return (text || '').split(/(\s+)/).map((w) => (hasIndic(w) ? word(w) : w)).join('')
}

// A name in Latin letters, as people usually write it: long vowels shortened ("Suneeta" -> "Sunita" is not
// always right, but "Priyaa" -> "Priya" and "Lakshmee" -> "Lakshmi" are the common case), each word capitalised.
export function nameToLatin(name) {
  return toLatin(name).split(/\s+/).filter(Boolean).map((w) => {
    let x = w.toLowerCase().replace(/aa/g, 'a').replace(/ee/g, 'i').replace(/oo/g, 'u')
    x = x.replace(/[^a-z'-]/g, '')
    return x ? x[0].toUpperCase() + x.slice(1) : ''
  }).filter(Boolean).join(' ')
}

// Consonants only: how a command word written in the wrong script is compared ("స్టాప్" -> "stap" -> "stp",
// the same as "stop"). Only used for short utterances and words with at least two consonants.
export const skeleton = (w) => toLatin(w).toLowerCase().replace(/[^a-z]/g, '').replace(/[aeiouy]/g, '').replace(/(.)\1+/g, '$1')
