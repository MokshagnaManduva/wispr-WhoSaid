// The front door. One long page: a braid of three voices that comes apart as you scroll, then how
// names get onto voices, the four things you say, and what happens when WhoSaid isn't sure. (The Demos link
// and section were taken out on 13 Dec; the hero's "Hear a sample conversation" still opens the doctor visit.)
import { useEffect, useRef, useState } from 'react'
import { Icon, Mark, ThemeToggle, Voiceprint } from '../ui.jsx'
import { MicIcon } from '../voice.jsx'
import { TURNS, createPlucker, createStrands, laneY } from './strands.js'
import './landing.css'

const VOICES = [
  { name: 'Ananya', how: 'Named after: “Ye Ananya hai”' },
  { name: 'Meera', how: 'Registered voice, named on her own' },
  { name: 'Ravi', how: 'Named after: “Ye Ravi hai”' },
]
const SAID = [
  'Login screen ho gaya hai, ma’am.',
  'अच्छा। What’s your name?',
  'Ravi. Main demo bana raha hoon.',
  'डेमो कब तक तैयार होगा?',
  'Saturday tak testing kar lungi.',
  'Demo Friday tak ready hai.',
]
const STAGES = [
  'One phone on the table hears one sound.',
  'WhoSaid pulls the voices apart.',
  'Then it puts a name on each one.',
]
// The name of the app is the question it answers: "Who said?" in the nine languages the app speaks.
const PHRASES = ['Who said?', 'किसने कहा?', 'ఎవరు అన్నారు?', 'யார் சொன்னது?', 'ಯಾರು ಹೇಳಿದರು?', 'कोण म्हणाले?', 'কে বলল?', 'કોણે કહ્યું?', 'ആര് പറഞ്ഞു?']
const STEPS = [
  { say: '“Note, start.”', does: 'Recording begins, announced aloud and shown on screen, so nobody is recorded without knowing.' },
  { say: '“Note, stop.”', does: 'It answers: “I found 3 voices. I know Meera. 2 are new. Let’s name them.”' },
  { say: '“Ye Ravi hai.”', does: 'You hear a short clip of each new voice and say who it is. Their voice is saved only if they agree.' },
  { say: '“Demo ready kisne bola?”', does: 'Ask anything out loud. You hear the answer, and the original clip as proof: Ravi did, in his own voice.' },
]

const clamp = (x) => Math.min(1, Math.max(0, x))
const cssVar = (el, name) => getComputedStyle(el).getPropertyValue(name).trim()

// Adds .in the first time an element scrolls into view; bump `again` to replay.
function useInView(threshold = 0.45) {
  const ref = useRef(null)
  const [seen, setSeen] = useState(false)
  useEffect(() => {
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setSeen(true); io.disconnect() } }, { threshold })
    io.observe(ref.current)
    return () => io.disconnect()
  }, [threshold])
  return [ref, seen]
}

// Headline letters that swell like a sound passing through them (the Anybody face has a width axis).
function LiveType({ lines, engine }) {
  const ref = useRef(null)
  useEffect(() => {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const letters = [...ref.current.querySelectorAll('i')]
    let raf, mx = -1, on = true
    const move = (e) => { mx = e.clientX }
    const io = new IntersectionObserver(([e]) => { on = e.isIntersecting })
    io.observe(ref.current)
    window.addEventListener('pointermove', move, { passive: true })
    const xs = () => letters.map((l) => { const r = l.getBoundingClientRect(); return r.left + r.width / 2 })
    let centres = xs(), n = 0
    const tick = (now) => {
      raf = requestAnimationFrame(tick)
      if (!on) return
      if (n++ % 30 === 0) centres = xs()
      const t = now / 1000, lvl = engine.current?.level() || 0
      letters.forEach((l, i) => {
        const near = mx < 0 ? 0 : Math.exp(-(((centres[i] - mx) / 150) ** 2))
        const wave = Math.sin(t * 1.5 - i * 0.62)
        const wght = 560 + wave * (55 + lvl * 160) + near * 260 + lvl * 120
        l.style.fontVariationSettings = `"wght" ${Math.max(300, Math.min(900, wght)).toFixed(0)}`
      })
    }
    raf = requestAnimationFrame(tick)
    return () => { cancelAnimationFrame(raf); io.disconnect(); window.removeEventListener('pointermove', move) }
  }, [engine])
  let k = 0
  return (
    <h1 className="l-title" ref={ref} aria-label={lines.join(' ')}>
      {lines.map((line) => (
        <span key={line} className="l-line" aria-hidden="true">
          {[...line].map((ch) => (ch === ' ' ? <span key={k++} className="sp"> </span> : <i key={k++} style={{ '--i': k }}>{ch}</i>))}
        </span>
      ))}
    </h1>
  )
}

function Hero({ onDemo, busy }) {
  const wrap = useRef(null), stage = useRef(null), canvas = useRef(null), engine = useRef(null)
  const sep = useRef(0)
  const plucker = useRef(null)
  const mic = useRef(null)
  const [sound, setSound] = useState(false)
  const [listening, setListening] = useState(false)
  const [micError, setMicError] = useState('')
  const [phase, setPhase] = useState(0)
  const readout = useRef(null)

  // The crosshair: the time under the pointer and, once the voices are apart, who is talking then.
  const cross = (e) => {
    const st = stage.current, r = st.getBoundingClientRect(), u = clamp((e.clientX - r.left) / r.width)
    const sec = Math.round(u * 48)
    const turn = TURNS.find(([a, b]) => u >= a && u <= b)
    const who = turn && sep.current > 0.6 ? (st.dataset.phase === '2' ? VOICES[turn[2]].name : `Speaker ${turn[2] + 1}`) : ''
    st.style.setProperty('--cx', `${(u * r.width).toFixed(1)}px`)
    st.classList.add('hovering')
    readout.current.textContent = `0:${String(sec).padStart(2, '0')}${who ? ` ${who}` : ''}`
  }

  useEffect(() => {
    const st = stage.current
    const colors = () => ({ ink: cssVar(st, '--text'), voices: [0, 1, 2].map((k) => cssVar(st, `--spk-${k}`)) })
    let cached = colors()
    const recolor = () => { cached = colors(); engine.current?.redraw() }
    window.addEventListener('whosaid-theme', recolor)
    engine.current = createStrands(canvas.current, {
      getSep: () => sep.current, getColors: () => cached,
      onPluck: (k, s) => plucker.current?.pluck(k, s),
    })

    const place = () => {
      const h = st.clientHeight, compact = st.clientWidth < 700
      for (let k = 0; k < 3; k++) st.style.setProperty(`--y${k}`, `${laneY(k, sep.current, h, compact).toFixed(1)}px`)
    }
    const onScroll = () => {
      const r = wrap.current.getBoundingClientRect()
      const p = clamp(-r.top / Math.max(1, r.height - innerHeight))
      sep.current = clamp((p - 0.12) / 0.4)
      const named = clamp((p - 0.6) / 0.22)
      st.style.setProperty('--sep', sep.current.toFixed(3))
      st.style.setProperty('--named', named.toFixed(3))
      st.style.setProperty('--p', p.toFixed(3))
      place()
      setPhase(p < 0.14 ? 0 : p < 0.6 ? 1 : 2)
      engine.current.redraw()
    }
    const io = new IntersectionObserver(([e]) => { e.isIntersecting ? engine.current.start() : engine.current.stop() })
    io.observe(wrap.current)
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onScroll)
    onScroll()
    return () => {
      io.disconnect(); engine.current.destroy(); plucker.current?.close()
      mic.current?.stream.getTracks().forEach((t) => t.stop()); mic.current?.ac.close()
      window.removeEventListener('scroll', onScroll); window.removeEventListener('resize', onScroll)
      window.removeEventListener('whosaid-theme', recolor)
    }
  }, [])

  const toggleSound = () => {
    if (!plucker.current) plucker.current = createPlucker()
    if (!sound) { plucker.current.resume(); plucker.current.pluck(1, 0.7) } else { plucker.current.close(); plucker.current = null }
    setSound(!sound)
  }

  // "Speak to it": the visitor's own voice drives the threads and the headline. Nothing is recorded or sent.
  const toggleMic = async () => {
    setMicError('')
    if (mic.current) {
      mic.current.stream.getTracks().forEach((t) => t.stop()); mic.current.ac.close(); mic.current = null
      engine.current.setAnalyser(null); setListening(false)
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const ac = new (window.AudioContext || window.webkitAudioContext)()
      const analyser = ac.createAnalyser(); analyser.fftSize = 1024
      ac.createMediaStreamSource(stream).connect(analyser)
      mic.current = { stream, ac }
      engine.current.setAnalyser(analyser); setListening(true)
    } catch { setMicError('The microphone is blocked. Allow it in the address bar to try this.') }
  }

  return (
    <section className="l-hero" ref={wrap} id="top">
      <div className="l-stage" ref={stage} data-phase={phase} onPointerMove={cross}
        onPointerLeave={() => stage.current.classList.remove('hovering')}>
        <canvas ref={canvas} className="l-canvas" aria-hidden="true" />

        <div className="l-head">
          <LiveType lines={['Know who', 'said what.']} engine={engine} />
          <p className="l-lede">Put one phone on the table and talk the way you always do. WhoSaid tells up to 12 voices
            apart, puts a name on every line, and keeps Hindi, Telugu and English exactly as they were spoken.</p>
          <div className="l-cta">
            <a className="l-btn rec" href="#/record"><MicIcon size={20} />Start recording</a>
            <button className="l-btn" onClick={() => onDemo('clinic')} disabled={!!busy}>
              <Icon name="play" size={16} />{busy === 'clinic' ? 'Opening…' : 'Hear a sample conversation'}</button>
          </div>
        </div>

        {/* the three lanes: a tag at the left of each strand, and what was said along it */}
        <div className="l-lanes" aria-hidden="true">
          {VOICES.map((v, k) => (
            <div key={v.name} className="l-lane" style={{ '--c': `var(--spk-${k})`, top: `var(--y${k})` }}>
              <span className="l-tag">
                <span className="was">Speaker {k + 1}</span>
                <span className="now">{v.name}</span>
              </span>
              <span className="l-how">{v.how}</span>
            </div>
          ))}
          {TURNS.map(([a, b, who], i) => (
            <span key={i} className={`l-said ${i > 2 ? 'second' : ''}`}
              style={{ '--c': `var(--spk-${who})`, left: `${((a + b) / 2) * 100}%`, top: `var(--y${who})` }}>{SAID[i]}</span>
          ))}
        </div>

        <div className="l-ruler" aria-hidden="true">
          {['0:00', '0:12', '0:24', '0:36'].map((t, i) => <span key={t} style={{ left: `${i * 25}%` }}>{t}</span>)}
        </div>
        <div className="l-cross" aria-hidden="true"><b ref={readout}>0:00</b></div>

        <div className="l-foot">
          <p className="l-stage-line" role="status">
            {STAGES.map((s, i) => <span key={s} className={phase === i ? 'on' : ''}>{s}</span>)}
          </p>
          <div className="l-toys">
            <button className={`l-toy ${listening ? 'on' : ''}`} onClick={toggleMic} aria-pressed={listening}>
              <MicIcon size={16} />{listening ? 'Listening to you' : 'Speak to it'}</button>
            <button className={`l-toy ${sound ? 'on' : ''}`} onClick={toggleSound} aria-pressed={sound}>
              <Icon name="ear" size={16} />{sound ? 'Sound on' : 'Sound off'}</button>
          </div>
        </div>
        {micError && <p className="l-micerr" role="alert">{micError}</p>}
        <p className="l-scrollcue" aria-hidden="true"><span />Scroll to separate the voices</p>
      </div>
    </section>
  )
}

function Marquee() {
  const row = (rev) => (
    <div className={`l-mq ${rev ? 'rev' : ''}`}>
      {[...PHRASES, ...PHRASES].map((t, i) => <span key={i}>{t}<Mark size={22} /></span>)}
    </div>
  )
  return <div className="l-marquee" aria-label="“Who said?” in nine languages">{row(false)}</div>
}

// Who it is for, what goes wrong today, and why the answer has to be voice (the three questions a first-time
// visitor, or a judge, asks before caring how it works).
const WHO = [
  { who: 'A mentor meeting ten teams', when: 'Every review', text: 'A dozen new names before lunch. By evening nobody can say which student promised the demo, or for which day.' },
  { who: 'A team or housing society', when: 'Every meeting', text: 'The meeting ends with “someone” responsible for the repair. Nobody knows who.' },
  { who: 'A contractor and five workers', when: 'Every day', text: 'They agree a daily wage out loud. A week later everyone remembers a different rate.' },
]
const WHY = [
  ['The problem is spoken.', 'These conversations already happen out loud, in person, switching between Hindi, Telugu and English mid-sentence. Nobody stops to type.'],
  ['Not everyone reads.', 'People who don’t read or write comfortably can’t take their own notes. Here they say a name to name someone, ask out loud, and listen to the answer.'],
  ['The proof is a voice.', 'A note can be argued with. Here the answer comes with the person’s own words, in their own voice.'],
]

function Who() {
  return (
    <section className="l-sec l-who">
      <div className="l-who-top">
        <div>
          <h2 className="l-h2">“Maine aisa kab bola?”</h2>
          <p className="l-body">“When did I ever say that?” In India the important things are decided out loud, with
            several people in the room, and nothing records who said what. When it matters later, there is only
            memory and argument.</p>
        </div>
        <ul>
          {WHO.map((r, i) => (
            <li key={r.who} style={{ '--c': `var(--spk-${i})` }}>
              <span className="who"><b>{r.who}</b><small>{r.when}</small></span>
              <span className="txt">{r.text}</span>
            </li>
          ))}
        </ul>
      </div>
      <div className="l-why">
        <h3>Why it has to be voice</h3>
        <div className="l-why-grid">
          {WHY.map(([head, body]) => <div key={head}><b>{head}</b><p>{body}</p></div>)}
        </div>
      </div>
    </section>
  )
}

function Ways() {
  const [refA, seenA] = useInView()
  const [refB, seenB] = useInView()
  const [runA, setRunA] = useState(0)
  const [runB, setRunB] = useState(0)
  return (
    <section className="l-sec l-ways invert">
      <h2 className="l-h2">Two ways to put a name on a voice.</h2>
      <div className="l-two">
        <article ref={refA} className={`l-way ${seenA ? 'in' : ''}`} key={`a${runA}`}>
          <div className="l-way-art">
            <Voiceprint name="Meera" color={1} size={270} ticks={84} draw><b>Meera</b></Voiceprint>
          </div>
          <h3>Registered voices</h3>
          <p>Read three short sentences aloud, once, and say “I agree”. From then on you are named in every recording
            automatically.</p>
          <p className="l-quote">“Saved. I’ll recognise Meera from now on.”</p>
          <button className="l-link" onClick={() => setRunA(runA + 1)}><Icon name="undo" size={15} />Draw the voiceprint again</button>
        </article>

        <article ref={refB} className={`l-way ${seenB ? 'in' : ''}`} key={`b${runB}`}>
          <div className="l-way-art l-talk" style={{ '--c': 'var(--spk-2)' }}>
            <span className="l-tag big"><span className="was">Speaker 2</span><span className="now">Ravi</span></span>
            <p className="t1"><small>WhoSaid</small>“Who is this?”</p>
            <p className="t2"><small>You</small>“Ye Ravi hai.”</p>
            <p className="t3"><small>WhoSaid</small>“Ravi, R‑A‑V‑I. Correct?”</p>
          </div>
          <h3>Name them after</h3>
          <p>New voices become Speaker 1, Speaker 2. WhoSaid plays a five-second clip of each and you say who it is, in
            any language. Every line from that voice is relabelled.</p>
          <button className="l-link" onClick={() => setRunB(runB + 1)}><Icon name="undo" size={15} />Play it again</button>
        </article>
      </div>
    </section>
  )
}

function Steps() {
  const [open, setOpen] = useState(0)
  return (
    <section className="l-sec l-steps">
      <h2 className="l-h2">Nothing to type.</h2>
      <ol>
        {STEPS.map((s, i) => (
          <li key={s.say} className={open === i ? 'open' : ''}>
            <button onClick={() => setOpen(i)} onMouseEnter={() => setOpen(i)} aria-expanded={open === i}>
              <span className="n">{i + 1}</span>
              <span className="say">{s.say}</span>
              <span className="eq" aria-hidden="true">{[0, 1, 2, 3, 4, 5, 6].map((b) => <i key={b} style={{ '--b': b }} />)}</span>
            </button>
            <div className="does"><p>{s.does}</p></div>
          </li>
        ))}
      </ol>
    </section>
  )
}

function Trust() {
  const rows = [
    { tag: 'Meera', kind: 'known', c: 1, text: 'डेमो शुक्रवार तक चाहिए, और रिपोर्ट सोमवार को।', note: 'Her voice was registered, so she is named on her own.' },
    { tag: 'Ananya?', kind: 'maybe', c: 0, text: 'Haan, main Saturday tak testing kar lungi.', note: 'A close match. You confirm it while naming.' },
    { tag: 'Speaker 3', kind: 'unclear', c: 2, text: '[unclear]', note: 'Too noisy to be sure, so no words are guessed.' },
  ]
  return (
    <section className="l-sec l-trust">
      <div>
        <h2 className="l-h2">A wrong name is worse than no name.</h2>
        <p className="l-body">When WhoSaid isn’t sure, it says so. Every line keeps its original audio one tap away. Voices
          are told apart on this computer, and a voice is saved only after the person says “I agree”. It can be
          deleted at any time.</p>
      </div>
      <ul>
        {rows.map((r) => (
          <li key={r.tag} className={r.kind} style={{ '--c': `var(--spk-${r.c})` }}>
            <span className="l-tag static">{r.tag}</span>
            <span className="txt">{r.text}<small>{r.note}</small></span>
            <span className="pl" aria-hidden="true"><Icon name="play" size={14} /></span>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function Landing({ onDemo }) {
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  useEffect(() => { document.body.classList.add('on-landing'); return () => document.body.classList.remove('on-landing') }, [])

  const demo = async (id) => {
    setBusy(id); setError('')
    try { await onDemo(id) } catch (e) { setError(`The demo didn’t open: ${e.message}`); setBusy('') }
  }

  return (
    <div className="landing">
      <header className="l-nav">
        <a href="#/" className="l-brand" aria-label="WhoSaid"><Mark size={30} /><span>WhoSaid</span></a>
        <nav>
          <ThemeToggle />
          <a className="l-btn small solid" href="#/home">Open the app</a>
        </nav>
      </header>

      <main>
        <Hero onDemo={demo} busy={busy} />
        {error && <p className="l-error" role="alert">{error}</p>}
        <Marquee />
        <Who />
        <Ways />
        <Steps />
        <Trust />
      </main>

      <footer className="l-end invert">
        <div className="l-end-grid">
          <h2 className="l-h2">Start with your next conversation.</h2>
          <div>
            <p className="l-body">Say “Note, start” and talk the way you always do. When you stop, every line comes
              back with a name on it and its original audio one tap away.</p>
            <div className="l-cta">
              <a className="l-btn rec" href="#/record"><MicIcon size={20} />Start recording</a>
              <a className="l-btn" href="#/home">Open the app</a>
            </div>
          </div>
        </div>
        <p className="l-end-note">Made for Build for Bharat, Scaler × Wispr Flow, 2026.</p>
      </footer>
    </div>
  )
}
