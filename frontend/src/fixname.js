// "It's Ramesh, not Rames": fix a misheard name by voice, on any screen that shows speakers.
import { api } from './api.js'
import { closestName, spell } from './lang.js'

// r: the understood utterance, intent 'fixName' with a = the wrong name, b = the right one. Returns true when it
// was dealt with (fixed, refused, or no such name here, said plainly). Always confirms first: a wrong rename
// would put a wrong name on every line.
export async function fixNameByVoice(v, speakers, r, onDone) {
  const from = (r.a || '').trim()
  const to = (r.b || '').trim()
  if (!from || !to) return false
  const sp = closestName(speakers.filter((s) => s.status === 'known' || s.status === 'named'), (s) => s.label, { from, to })
  if (!sp) { await v.say((p) => p.noSuchVoice(from)); return true }
  const ok = await v.ask((p) => p.fixConfirm(sp.label, to, spell(to)), { expect: 'yesno' })
  if (ok.intent !== 'yes') { if (ok.intent !== 'cancel') await v.say((p) => p.skipped(sp.label)); return true }
  try {
    await api.fixName(sp, to)
    await onDone?.()
    await v.say((p) => p.renamed(to))
  } catch (e) {
    await v.say(e.message)
  }
  return true
}
