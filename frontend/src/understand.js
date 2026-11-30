// Understanding what was said. The built-in keyword rules in lang.js always work; when a Claude key is
// set, Claude also understands freely worded commands and pulls names out of replies in any language.
import { api } from './api.js'
import { extractName, globalIntent } from './lang.js'

let ai = false
export const setAi = (on) => { ai = !!on }

// Commands: rules first (instant and free); Claude only when the rules don't recognise the words.
export async function smartIntent(text) {
  const rule = globalIntent(text)
  if (rule || !ai) return rule
  try {
    const r = await api.understand(text, 'command')
    return ['unknown', 'name', 'stop'].includes(r.intent) ? null : r.intent
  } catch { return null }
}

// Names ("This is Ramesh", "uska naam Priya hai", "ఈమె లక్ష్మి"): Claude first, rules as the fallback.
export async function smartName(text) {
  if (ai) {
    try {
      const r = await api.understand(text, 'name')
      if (r.intent === 'name' && r.name) return r.name
    } catch { /* fall back to the rules */ }
  }
  return extractName(text)
}
