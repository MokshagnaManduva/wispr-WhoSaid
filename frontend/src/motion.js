// Pointer-driven motion that CSS can't do alone. Two document-level listeners, no per-component wiring:
// - a soft light that follows the cursor across clickable cards (--mx/--my, drawn in styles.css)
// - a ripple from the exact point a button is pressed (--rx/--ry + the .rippling class)
const SPOT = '.demo-card, .card-btn, .list-item, .mline, .speaker-card, .p-convs a, a.conv-row'
const RIPPLE = '.btn, .mic, .mic-small, .rail-rec, .demo-card, .card-btn, .record-btn'

const reduced = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

export function installMotion() {
  document.addEventListener('pointermove', (e) => {
    if (e.pointerType !== 'mouse') return
    const el = e.target.closest?.(SPOT)
    if (!el) return
    const r = el.getBoundingClientRect()
    el.style.setProperty('--mx', `${e.clientX - r.left}px`)
    el.style.setProperty('--my', `${e.clientY - r.top}px`)
  }, { passive: true })

  document.addEventListener('pointerdown', (e) => {
    if (reduced() || e.button !== 0) return
    const el = e.target.closest?.(RIPPLE)
    if (!el || el.disabled) return
    const r = el.getBoundingClientRect()
    el.style.setProperty('--rx', `${e.clientX - r.left}px`)
    el.style.setProperty('--ry', `${e.clientY - r.top}px`)
    el.style.setProperty('--rs', `${Math.hypot(r.width, r.height) * 2}px`)
    el.classList.remove('rippling')
    void el.offsetWidth // restart the animation on quick repeat presses
    el.classList.add('rippling')
  }, { passive: true })

  document.addEventListener('animationend', (e) => {
    if (e.animationName === 'ripple') e.target.classList.remove('rippling')
  })
}

// Run a DOM change as a circle growing out of (x, y), e.g. the theme switch. Falls back to an instant change.
export function revealFrom(x, y, change) {
  if (!document.startViewTransition || reduced()) { change(); return }
  const r = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y))
  const t = document.startViewTransition(change)
  t.ready.then(() => document.documentElement.animate(
    { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${r}px at ${x}px ${y}px)`] },
    { duration: 560, easing: 'cubic-bezier(.22, 1, .36, 1)', pseudoElement: '::view-transition-new(root)' },
  )).catch(() => {})
}
