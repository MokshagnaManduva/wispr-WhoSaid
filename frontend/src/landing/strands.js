// The landing page's picture: a conversation drawn as a braid of threads, one strand per voice.
// At sep = 0 the strands are woven into one sound; as sep goes to 1 they part into lanes, each
// vibrating only while its person talks. The pointer plucks them; a microphone can drive them.

export const TURNS = [
  // [start, end, who] as fractions of the clip
  [0.17, 0.28, 0], [0.3, 0.44, 1], [0.46, 0.55, 2], [0.57, 0.71, 1], [0.73, 0.84, 0], [0.86, 0.98, 2],
]
const THREADS = 5
const PITCH = [150, 215, 180] // how tightly each voice's wave is wound
const NOTES = [196, 293.66, 246.94] // G3, D4, B3: one note per voice when sound is on

const smooth = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t) }

function envelope(who, u) {
  let e = 0
  for (const [a, b, w] of TURNS) if (w === who) e = Math.max(e, smooth(a - 0.012, a + 0.02, u) * (1 - smooth(b - 0.02, b + 0.012, u)))
  return e
}

export function laneY(k, sep, h, compact) {
  const mid = h * (compact ? 0.7 : 0.66) - sep * h * (compact ? 0.17 : 0.13)
  return mid + (k - 1) * sep * h * (compact ? 0.15 : 0.17)
}

export function createStrands(canvas, { getSep, getColors, onPluck }) {
  const ctx = canvas.getContext('2d')
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
  let w = 0, h = 0, dpr = 1, raf = 0, running = false, level = 0, analyser = null, buf = null
  const pointer = { x: -1, y: -1, px: -1, py: -1 }
  const plucks = [0, 1, 2].map(() => ({ x: 0.5, amp: 0 }))
  const N = 420
  const env = [0, 1, 2].map((k) => Float32Array.from({ length: N + 1 }, (_, i) => envelope(k, i / N)))

  const resize = () => {
    const r = canvas.getBoundingClientRect()
    dpr = Math.min(2, window.devicePixelRatio || 1)
    w = r.width; h = r.height
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr)
    if (!running) draw(performance.now())
  }

  const move = (e) => {
    const r = canvas.getBoundingClientRect()
    pointer.px = pointer.x; pointer.py = pointer.y
    pointer.x = e.clientX - r.left; pointer.y = e.clientY - r.top
    if (pointer.px < 0) return
    const sep = getSep(), compact = w < 700
    for (let k = 0; k < 3; k++) {
      const y = laneY(k, sep, h, compact)
      // crossing a strand plucks it, harder the faster you cross
      if ((pointer.py - y) * (pointer.y - y) <= 0 && pointer.py !== pointer.y) {
        const speed = Math.min(1, Math.abs(pointer.y - pointer.py) / 26 + 0.25)
        plucks[k] = { x: pointer.x / w, amp: Math.max(plucks[k].amp, speed) }
        onPluck?.(k, speed)
      }
    }
  }
  const leave = () => { pointer.x = pointer.px = -1 }

  function draw(now) {
    const t = reduced ? 0 : now / 1000
    const sep = getSep(), compact = w < 700
    const { ink, voices } = getColors()
    if (analyser) {
      analyser.getByteTimeDomainData(buf)
      let sum = 0
      for (let i = 0; i < buf.length; i++) { const v = (buf[i] - 128) / 128; sum += v * v }
      level += (Math.min(1, Math.sqrt(sum / buf.length) * 5) - level) * 0.25
    } else level *= 0.9
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    ctx.clearRect(0, 0, w, h)
    ctx.lineCap = 'round'; ctx.lineJoin = 'round'
    const amp = Math.min(h * 0.11, compact ? 46 : 82) * (1 - sep * 0.42) * (1 + level * 1.6)
    const fq = Math.min(1, Math.max(0.42, w / 1300)) // fewer cycles on a narrow screen, so it stays a wave
    const braid = (1 - sep) * Math.min(h * 0.035, 22)
    for (let k = 0; k < 3; k++) {
      const base = laneY(k, sep, h, compact)
      const pl = plucks[k]
      pl.amp *= 0.955
      for (let j = THREADS - 1; j >= 0; j--) {
        ctx.beginPath()
        for (let i = 0; i <= N; i++) {
          const u = i / N
          // while woven, every strand carries the whole sound; apart, only its own turns
          const mixed = Math.max(env[0][i], env[1][i], env[2][i])
          const e = 0.05 + 0.95 * (env[k][i] * sep + mixed * (1 - sep) * 0.8) + level * 0.5
          const syll = 0.45 + 0.55 * Math.abs(Math.sin(u * 96 * fq + k * 1.9 + t * 0.9))
          const wave = Math.sin(u * PITCH[k] * fq + t * (2.2 + k * 0.5) + j * 0.55) * syll
            + 0.35 * Math.sin(u * PITCH[k] * fq * 2.3 - t * 3.1 + j)
          const weave = braid * Math.sin(u * 15 + k * 2.094 + t * 0.35) + (1 - sep) * (j - 2) * 2.2
          const pluck = pl.amp > 0.01 ? pl.amp * 34 * Math.exp(-(((u - pl.x) / 0.07) ** 2)) * Math.sin(t * 32 + j * 0.4) : 0
          const y = base + weave + e * amp * wave * (1 - j * 0.13) + pluck
          if (i === 0) ctx.moveTo(0, y); else ctx.lineTo(u * w, y)
        }
        ctx.lineWidth = j === 0 ? 2 : 1.1
        const alpha = j === 0 ? 1 : 0.55 - j * 0.09
        if (sep < 1) { ctx.strokeStyle = ink; ctx.globalAlpha = alpha * (1 - sep) * (0.55 + k * 0.2); ctx.stroke() }
        if (sep > 0) { ctx.strokeStyle = voices[k]; ctx.globalAlpha = alpha * sep; ctx.stroke() }
      }
    }
    ctx.globalAlpha = 1
  }

  const loop = (now) => { draw(now); if (running) raf = requestAnimationFrame(loop) }
  const start = () => { if (running || reduced) { draw(performance.now()); return } running = true; raf = requestAnimationFrame(loop) }
  const stop = () => { running = false; cancelAnimationFrame(raf) }

  const ro = new ResizeObserver(resize)
  ro.observe(canvas)
  canvas.addEventListener('pointermove', move)
  canvas.addEventListener('pointerleave', leave)
  resize()

  return {
    start, stop, redraw: () => { if (!running) draw(performance.now()) },
    level: () => level,
    setAnalyser: (a) => { analyser = a; buf = a ? new Uint8Array(a.fftSize) : null },
    destroy: () => { stop(); ro.disconnect(); canvas.removeEventListener('pointermove', move); canvas.removeEventListener('pointerleave', leave) },
  }
}

// A soft plucked note for a strand (only when the visitor has turned sound on).
export function createPlucker() {
  let ac = null
  return {
    resume: () => { ac = ac || new (window.AudioContext || window.webkitAudioContext)(); ac.resume() },
    close: () => { ac?.close(); ac = null },
    pluck: (k, strength = 0.6) => {
      if (!ac) return
      const now = ac.currentTime
      const osc = ac.createOscillator(), gain = ac.createGain(), lp = ac.createBiquadFilter()
      osc.type = 'triangle'; osc.frequency.value = NOTES[k]
      lp.type = 'lowpass'; lp.frequency.setValueAtTime(2400, now); lp.frequency.exponentialRampToValueAtTime(500, now + 0.6)
      gain.gain.setValueAtTime(0.0001, now)
      gain.gain.exponentialRampToValueAtTime(0.12 * strength, now + 0.012)
      gain.gain.exponentialRampToValueAtTime(0.0001, now + 1.1)
      osc.connect(lp).connect(gain).connect(ac.destination)
      osc.start(now); osc.stop(now + 1.15)
    },
  }
}
