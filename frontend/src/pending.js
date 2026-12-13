// Recordings that aren't on the server yet. While recording, every MediaRecorder chunk (one a second) is
// appended to IndexedDB under a session id, so a failed upload, a closed tab or a crash doesn't lose the
// conversation. The session is deleted once the server has answered 200. If the browser refuses storage
// (some private windows), the recording stays in memory only and `stored` is false.

const DB_NAME = 'whosaid-pending'
let opening = null

function openDb() {
  if (!opening) {
    opening = new Promise((resolve, reject) => {
      if (!window.indexedDB) return reject(new Error('No storage in this browser'))
      let req
      try { req = indexedDB.open(DB_NAME, 1) } catch (e) { return reject(e) }
      req.onupgradeneeded = () => {
        const db = req.result
        db.createObjectStore('sessions', { keyPath: 'id' })
        db.createObjectStore('chunks', { autoIncrement: true }).createIndex('session', 'session')
      }
      req.onsuccess = () => resolve(req.result)
      req.onerror = () => reject(req.error)
    })
    opening.catch(() => { opening = null })
  }
  return opening
}

const done = (req) => new Promise((resolve, reject) => { req.onsuccess = () => resolve(req.result); req.onerror = () => reject(req.error) })
const committed = (t) => new Promise((resolve, reject) => { t.oncomplete = () => resolve(); t.onerror = t.onabort = () => reject(t.error) })

// Start keeping a new recording. Returns at once; writes are queued in order behind the scenes.
export function startSession(title) {
  const meta = { id: `rec-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`, title, mime: '', createdAt: Date.now(), seconds: 0, bytes: 0 }
  let chain = openDb().then(() => true, () => false)
  let closed = false
  const session = {
    id: meta.id,
    stored: true, // becomes false if a write fails
    add(blob) {
      if (closed) return chain // already sent or thrown away: a late last chunk mustn't bring it back
      chain = chain.then(async (ok) => {
        if (!ok) return false
        try {
          const buf = await blob.arrayBuffer() // ArrayBuffers, not Blobs: older Safari can't keep Blobs in IndexedDB
          meta.mime = meta.mime || blob.type
          meta.seconds += 1
          meta.bytes += buf.byteLength
          const t = (await openDb()).transaction(['sessions', 'chunks'], 'readwrite')
          t.objectStore('chunks').add({ session: meta.id, buf })
          t.objectStore('sessions').put(meta)
          await committed(t)
          return true
        } catch {
          return false
        }
      }).then((ok) => { if (!ok) session.stored = false; return ok })
      return chain
    },
    flush: () => chain.then((ok) => { session.stored = ok && session.stored; return session.stored }),
    remove: () => { closed = true; return chain.then(() => removePending(meta.id)) },
  }
  chain.then((ok) => { if (!ok) session.stored = false })
  return session
}

// Recordings still waiting to be sent, newest first.
export async function listPending() {
  try {
    const db = await openDb()
    const all = await done(db.transaction('sessions').objectStore('sessions').getAll())
    return all.filter((s) => s.bytes > 0).sort((a, b) => b.createdAt - a.createdAt)
  } catch {
    return []
  }
}

export async function loadPending(id) {
  const db = await openDb()
  const t = db.transaction(['sessions', 'chunks'])
  const meta = await done(t.objectStore('sessions').get(id))
  const chunks = await done(t.objectStore('chunks').index('session').getAll(id)) // in the order they were added
  if (!meta || !chunks.length) throw new Error('That recording is no longer on this device.')
  return new Blob(chunks.map((c) => c.buf), { type: meta.mime || 'audio/webm' })
}

export async function removePending(id) {
  try {
    const db = await openDb()
    const t = db.transaction(['sessions', 'chunks'], 'readwrite')
    t.objectStore('sessions').delete(id)
    const idx = t.objectStore('chunks').index('session')
    const keys = await done(idx.getAllKeys(id))
    keys.forEach((k) => t.objectStore('chunks').delete(k))
    await committed(t)
  } catch { /* nothing stored */ }
}

export function recordingFileName(title, mime) {
  const ext = /mp4/.test(mime) ? 'm4a' : /ogg/.test(mime) ? 'ogg' : 'webm'
  return `${(title || 'WhoSaid recording').replace(/[^\p{L}\p{N} ,_-]+/gu, '').trim() || 'WhoSaid recording'}.${ext}`
}

export function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10000)
}
