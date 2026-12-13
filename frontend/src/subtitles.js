// Turn a WhoSaid transcript into subtitles (.srt): one cue per line, "Name: words", with long turns split into
// short cues (at most ~84 characters, two lines). Timing inside a split turn is shared out by length of text,
// so it follows the speech closely but not word-exactly.

const MAX_CHARS = 84
const LINE = 42

function srtTime(t) {
  const ms = Math.max(0, Math.round(t * 1000))
  const p = (n, w = 2) => String(n).padStart(w, '0')
  return `${p(Math.floor(ms / 3600000))}:${p(Math.floor(ms / 60000) % 60)}:${p(Math.floor(ms / 1000) % 60)},${p(ms % 1000, 3)}`
}

// Long turns are cut into cues of about the same size, so the last one is never a stray word ("thi."). `lead`
// is the room the speaker's name takes in the first cue.
function chunks(text, lead = 0) {
  const words = text.split(/\s+/).filter(Boolean)
  const total = lead + text.length
  const n = Math.max(1, Math.ceil(total / MAX_CHARS))
  const target = Math.min(MAX_CHARS, Math.ceil(total / n) + 4)
  const out = []
  let cur = ''
  for (const w of words) {
    const room = (out.length === 0 ? target - lead : target)
    if (cur && (cur + ' ' + w).length > room && out.length < n - 1) { out.push(cur); cur = w } else cur = cur ? `${cur} ${w}` : w
  }
  if (cur) out.push(cur)
  return out
}

function twoLines(text) {
  if (text.length <= LINE) return text
  const mid = text.lastIndexOf(' ', Math.ceil(text.length / 2) + 6)
  return mid > 0 ? `${text.slice(0, mid)}\n${text.slice(mid + 1)}` : text
}

export function toSrt(segments, nameOf, pickText) {
  const cues = []
  for (const seg of segments) {
    const text = (pickText(seg) || '').replace(/\s+/g, ' ').trim()
    if (!text) continue
    const name = nameOf(seg)
    const parts = chunks(text, name ? name.length + 2 : 0)
    const total = parts.reduce((a, p) => a + p.length, 0)
    let t = seg.start
    parts.forEach((p, i) => {
      const end = i === parts.length - 1 ? seg.end : t + (seg.end - seg.start) * (p.length / total)
      cues.push({ start: t, end, text: twoLines(i === 0 && name ? `${name}: ${p}` : p) })
      t = end
    })
  }
  return cues.map((c, i) => `${i + 1}\n${srtTime(c.start)} --> ${srtTime(c.end)}\n${c.text}\n`).join('\n')
}

export function downloadText(filename, text) {
  const url = URL.createObjectURL(new Blob([text], { type: 'application/x-subrip;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
