// "Tell me who this is": while recording, when someone says their name and WhoSaid already knows them from
// earlier conversations, it says who they are and what was said before (see Recording.jsx). Off by default.
import { useEffect, useState } from 'react'

const KEY = 'whosaid.whisper'
const EVENT = 'whosaid-whisper'

export function getWhisper() {
  try { return localStorage.getItem(KEY) === 'on' } catch { return false } // private mode
}

export function setWhisper(on) {
  try { localStorage.setItem(KEY, on ? 'on' : 'off') } catch { /* private mode */ }
  window.dispatchEvent(new CustomEvent(EVENT, { detail: !!on }))
}

// [on, setOn], kept in step across every component that uses it.
export function useWhisper() {
  const [on, setOn] = useState(getWhisper)
  useEffect(() => {
    const update = (e) => setOn(typeof e.detail === 'boolean' ? e.detail : getWhisper())
    window.addEventListener(EVENT, update)
    return () => window.removeEventListener(EVENT, update)
  }, [])
  return [on, setWhisper]
}
