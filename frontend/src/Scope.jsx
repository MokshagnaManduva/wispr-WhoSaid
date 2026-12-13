// The recording screen's picture: the room's sound scrolling past as mirrored bars, newest at the right.
import { useEffect, useRef } from 'react'

export default function Scope({ level = 0, live = false, height = 180 }) {
  const canvas = useRef(null)
  const lvl = useRef(0)
  lvl.current = level
  useEffect(() => {
    const el = canvas.current, ctx = el.getContext('2d')
    const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
    const BAR = 7, hist = []
    let raf, last = 0, smooth = 0
    const draw = (now) => {
      raf = requestAnimationFrame(draw)
      if (now - last < (reduced ? 250 : 45)) return
      last = now
      const dpr = Math.min(2, devicePixelRatio || 1), w = el.clientWidth, h = el.clientHeight
      if (el.width !== Math.round(w * dpr)) { el.width = Math.round(w * dpr); el.height = Math.round(h * dpr) }
      smooth += (lvl.current - smooth) * 0.5
      const n = Math.ceil(w / BAR) + 1
      // a little texture, so steady speech still looks like speech
      hist.push(live ? Math.min(1, smooth * (0.75 + Math.random() * 0.5)) : 0.02)
      while (hist.length > n) hist.shift()
      const css = getComputedStyle(el)
      const accent = css.getPropertyValue('--rec').trim(), ink = css.getPropertyValue('--text').trim()
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.clearRect(0, 0, w, h)
      for (let i = 0; i < hist.length; i++) {
        const x = w - (hist.length - i) * BAR, v = hist[i]
        const bh = Math.max(3, Math.pow(v, 0.7) * h * 0.95)
        const age = (hist.length - i) / n
        ctx.globalAlpha = 1 - age * 0.85
        ctx.fillStyle = age < 0.04 && live ? accent : ink
        ctx.beginPath()
        ctx.roundRect(x, (h - bh) / 2, BAR - 3, bh, 2)
        ctx.fill()
      }
    }
    raf = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(raf)
  }, [live])
  return <canvas ref={canvas} className="scope" style={{ height }} aria-hidden="true" />
}
