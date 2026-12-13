// Which conversations this person opened, and when: kept in this browser, newest first, for the "Recent
// conversations" cards on Home. Only ids and times; nothing leaves the browser.
const KEY = 'whosaid.visited'
const KEEP = 24

function read() {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) || '[]')
    return Array.isArray(v) ? v.filter((x) => x && Number.isFinite(x.id) && Number.isFinite(x.at)) : []
  } catch { return [] }
}

// A conversation's page was opened.
export function noteVisit(id) {
  id = Number(id)
  if (!Number.isFinite(id) || id <= 0) return
  try {
    localStorage.setItem(KEY, JSON.stringify([{ id, at: Date.now() }, ...read().filter((x) => x.id !== id)].slice(0, KEEP)))
  } catch { /* private mode: the cards fall back to the newest conversations */ }
}

// Ids of the conversations opened here, most recently opened first.
export function visitedIds() {
  return read().sort((a, b) => b.at - a.at).map((x) => x.id)
}

// The `n` conversations to show as "recent": the ones opened most recently, and when there are not enough of
// those, the newest ones after them. `recs` is every conversation, newest first.
export function recentFirst(recs, n = 4) {
  const byId = new Map(recs.map((r) => [r.id, r]))
  const opened = visitedIds().map((id) => byId.get(id)).filter(Boolean).slice(0, n)
  const taken = new Set(opened.map((r) => r.id))
  return [...opened, ...recs.filter((r) => !taken.has(r.id)).slice(0, n - opened.length)]
}
