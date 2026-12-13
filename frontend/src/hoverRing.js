// One ring for everything that can be pressed inside the app (13 Dec, asked for): on hover, a thin line starts at
// one point of the element's outer edge, grows all the way round and closes on itself, so the frame draws itself
// and stays while the pointer is there. (The tabs of the top bar keep the first version: a short arc, one lap.) It is one element that is moved over
// whatever the pointer is on, so buttons, cards and rows need no styles of their own for it (many of them already
// use their ::before and ::after for other things), and the effect is the same everywhere.
// Not on touch screens (hover would stick), not on the front page, and with "reduce motion" the ring appears
// without the lap.
const TARGETS = 'a[href], button, select, [role="button"], label.search, label.sort-by, summary'
const SKIP = '.landing, .l-root, .hover-ring-off, .voicebar .mic, .toggle'

export function installHoverRing() {
  if (typeof window === 'undefined' || !window.matchMedia?.('(hover: hover) and (pointer: fine)').matches) return
  const ring = document.createElement('div')
  ring.className = 'hover-ring'
  ring.setAttribute('aria-hidden', 'true')
  document.body.appendChild(ring)
  let on = null
  let settle = 0

  const place = () => {
    if (!on || !on.isConnected) { hide(); return }
    const r = on.getBoundingClientRect()
    if (!r.width || !r.height) { hide(); return }
    const cs = getComputedStyle(on)
    const gap = 3
    const radius = parseFloat(cs.borderTopLeftRadius) || 0
    ring.style.transform = `translate(${Math.round(r.left - gap)}px, ${Math.round(r.top - gap)}px)`
    ring.style.width = `${Math.round(r.width + gap * 2)}px`
    ring.style.height = `${Math.round(r.height + gap * 2)}px`
    ring.style.borderRadius = `${Math.min(radius + gap, (Math.min(r.width, r.height) + gap * 2) / 2)}px`
  }
  const show = (el) => {
    if (el === on) return
    on = el
    place()
    // Everywhere but the tabs of the top bar, the line starts at one point, grows all the way round and closes
    // on itself: the frame draws itself and stays. The tabs keep the short arc that runs one lap.
    ring.classList.toggle('draw', !el.closest('.mainnav'))
    ring.classList.remove('on')
    void ring.offsetWidth // start the lap again for the new element
    ring.classList.add('on')
    clearTimeout(settle)
    settle = setTimeout(place, 220) // a card that lifts on hover has finished moving by now
  }
  function hide() {
    on = null
    clearTimeout(settle)
    ring.classList.remove('on')
  }

  document.addEventListener('pointerover', (e) => {
    if (e.pointerType && e.pointerType !== 'mouse') return
    const hit = e.target.closest?.(TARGETS)
    if (!hit || hit.disabled || hit.closest(SKIP)) { hide(); return }
    show(hit.closest('label.sort-by, label.search') || hit) // the whole pill, not the box inside it
  }, { passive: true })
  document.addEventListener('pointerdown', hide, { passive: true })
  document.addEventListener('scroll', () => { if (on) place() }, { passive: true, capture: true })
  window.addEventListener('resize', hide, { passive: true })
  window.addEventListener('blur', hide)
  document.documentElement.addEventListener('pointerleave', hide)
}
