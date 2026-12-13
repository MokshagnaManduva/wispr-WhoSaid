import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { go } from '../App.jsx'
import { useVoice } from '../voice.jsx'

export default function Processing({ id }) {
  const v = useVoice()
  const [rec, setRec] = useState(null)
  const [error, setError] = useState('')
  const announced = useRef(false)

  useEffect(() => {
    let stop = false
    let timer
    if (!announced.current) v.say((p) => p.processing)
    const poll = async () => {
      try {
        const r = await api.recording(id)
        if (stop) return
        setRec(r)
        if (r.status === 'ready') return finish(r)
        if (r.status === 'error') return
      } catch (e) { setError(e.message); return }
      timer = setTimeout(poll, 1000)
    }
    const finish = async (r) => {
      if (announced.current) return
      announced.current = true
      // Known: recognised by voice, or named from their own words in the conversation ("My name is Ravi").
      const isKnown = (s) => s.status === 'known' || (s.status === 'named' && s.intro_line_id)
      const known = r.speakers.filter(isKnown).map((s) => s.label)
      const unknown = r.speakers.filter((s) => !isKnown(s)).length
      // A demo opens its transcript, so it doesn't say "Let's name them" and then not do it.
      await v.say((p) => (r.is_demo && unknown && !v.eyesFree
        ? `${p.found(r.speakers.length, known, 0)} ${p.demoNew(unknown)}`
        : p.found(r.speakers.length, known, unknown)))
      if (stop) return
      // Eyes-free: name the new voices by voice straight away, then the conversation page reads the summary.
      if (v.eyesFree) {
        try { sessionStorage.setItem('whosaid.readout', String(id)) } catch { /* private mode */ }
        go(unknown ? `name/${id}/auto` : `results/${id}`, { replace: true })
        return
      }
      // "…2 are new. Let's name them." is followed by naming them, by voice (12 Dec; before, it opened the
      // transcript and waited for a tap). If nobody answers, the naming screen waits instead of skipping.
      // Demos open their transcript: the people in them are strangers to whoever is looking.
      go(unknown && !r.is_demo ? `name/${id}/auto` : `results/${id}`, { replace: true })
    }
    poll()
    return () => { stop = true; clearTimeout(timer) }
  }, [id]) // eslint-disable-line react-hooks/exhaustive-deps

  const failed = rec?.status === 'error' || error
  return (
    <div className="stack center proc-screen">
      {!failed && (
        <svg className="unbraid" viewBox="0 0 240 90" aria-hidden="true">
          {[0, 1, 2].map((k) => (
            <path key={k} style={{ '--k': k, '--c': `var(--spk-${k})` }}
              d="M4 45 C 24 15, 44 75, 64 45 S 104 15, 124 45 S 164 75, 184 45 S 224 15, 236 45" />
          ))}
        </svg>
      )}
      <h2>{failed ? 'Something went wrong' : rec?.stage || 'Working…'}</h2>
      {failed && <div className="error">{rec?.error || error}</div>}
      {!failed && <p className="muted">Separating voices and matching the people you've registered, on the
        WhoSaid server. The recording goes to Sarvam only for the words, and only if a key is set.</p>}
      {failed && <button className="btn" onClick={() => go('home')}>Back home</button>}
    </div>
  )
}
