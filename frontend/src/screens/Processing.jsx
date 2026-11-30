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
      const known = r.speakers.filter((s) => s.status === 'known').map((s) => s.label)
      const unknown = r.speakers.filter((s) => s.status !== 'known').length
      await v.say((p) => p.found(r.speakers.length, known, unknown))
      if (stop) return
      // Open the transcript; naming starts only when the user taps "Name N new voices".
      go(`results/${id}`)
    }
    poll()
    return () => { stop = true; clearTimeout(timer) }
  }, [id]) // eslint-disable-line react-hooks/exhaustive-deps

  const failed = rec?.status === 'error' || error
  return (
    <div className="stack center">
      {!failed && <div className="spinner" aria-hidden="true" />}
      <h2>{failed ? 'Something went wrong' : rec?.stage || 'Working…'}</h2>
      {failed && <div className="error">{rec?.error || error}</div>}
      {!failed && <p className="muted">Separating voices and matching the people you've registered.
        This runs on this computer; no audio leaves it unless a Sarvam key is set.</p>}
      {failed && <button className="btn" onClick={() => go('home')}>Back home</button>}
    </div>
  )
}
