// WhoSaid's service worker: makes the app installable and lets its screens open without a connection.
// It caches only the app itself (the page, scripts, styles, fonts, icons), never /api: conversations,
// voices and audio always come from the server.
// A new name drops everything cached under the old one (v3: the icons were redrawn as the top bar's logo).
const CACHE = 'whosaid-app-v3'
const SHELL = ['/', '/manifest.webmanifest', '/icons/icon-192.png?v=2', '/icons/favicon.svg?v=2', '/icons/favicon-32.png?v=2']
// The server answers an unknown address with the page itself (200, HTML): never keep that as an icon or script.
const isHtml = (res) => (res.headers.get('content-type') || '').includes('text/html')

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()))
})

self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()))
})

// After a rebuild the page names new hashed files: drop the old ones so the cache doesn't grow.
async function pruneAssets(html) {
  const keep = new Set([...html.matchAll(/\/assets\/[^"')\s]+/g)].map((m) => m[0]))
  const cache = await caches.open(CACHE)
  for (const req of await cache.keys()) {
    const path = new URL(req.url).pathname
    if (path.startsWith('/assets/') && !keep.has(path) && !/\.(woff2?|ttf)$/.test(path)) await cache.delete(req)
  }
}

self.addEventListener('fetch', (e) => {
  const req = e.request
  const url = new URL(req.url)
  if (req.method !== 'GET' || url.origin !== location.origin || url.pathname.startsWith('/api/')) return

  // The page: network first (so a rebuild shows at once), the cached copy when offline. Every address (/home,
  // /results/12) is the same page, kept once as '/'; a file opened in the tab (an icon, a download) is not kept.
  if (req.mode === 'navigate') {
    e.respondWith(fetch(req).then((res) => {
      if (res.ok && isHtml(res)) {
        const forCache = res.clone()
        const forPrune = res.clone()
        e.waitUntil(caches.open(CACHE).then((c) => c.put('/', forCache)).then(() => forPrune.text()).then(pruneAssets))
      }
      return res
    }).catch(() => caches.match('/')))
    return
  }

  // Hashed assets, fonts and icons never change under the same name: cache first.
  if (url.pathname.startsWith('/assets/') || url.pathname.startsWith('/icons/')) {
    e.respondWith(caches.match(req).then((hit) => hit || fetch(req).then((res) => {
      if (res.ok && !isHtml(res)) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(req, copy)) }
      return res
    })))
  }
})
