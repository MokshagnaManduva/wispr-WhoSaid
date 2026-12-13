// Send a slice of the conversation as proof: the original audio of one line (or a run of lines) with its
// words, names and times. Opened from a line's share button or a promise's "Send proof".
import { useEffect, useRef, useState } from 'react'
import { api } from './api.js'
import { fmtDay, fmtTime } from './lang.js'
import { Icon } from './ui.jsx'

const MAX_SECONDS = 120 // the server refuses longer clips

// slice = { a, b }: first and last index into `segments` (in time order).
export default function ClipBar({ rec, segments, speakers, slice, setSlice, player }) {
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const made = useRef(null) // { key, file, url } so a second tap sends at once
  const first = segments[slice.a]
  const last = segments[slice.b]
  const start = first.start
  const end = last.end
  const key = `${rec.id}:${start.toFixed(2)}-${end.toFixed(2)}`
  const byId = Object.fromEntries(speakers.map((s) => [s.id, s]))
  const lines = segments.slice(slice.a, slice.b + 1)
  const names = [...new Set(lines.map((s) => byId[s.speaker_id]?.label || 'Unknown'))]

  useEffect(() => { setMsg('') }, [key])
  useEffect(() => () => { if (made.current) URL.revokeObjectURL(made.current.url) }, [])
  useEffect(() => {
    const esc = (e) => { if (e.key === 'Escape') setSlice(null) }
    document.addEventListener('keydown', esc)
    return () => document.removeEventListener('keydown', esc)
  }, [setSlice])

  const move = (edge, by) => {
    const next = { ...slice, [edge]: slice[edge] + by }
    if (next.a < 0 || next.b >= segments.length || next.a > next.b) return
    if (segments[next.b].end - segments[next.a].start > MAX_SECONDS) { setMsg('A clip can be 2 minutes at most.'); return }
    setSlice(next)
  }

  // What travels with the audio: who said what, when, and where it came from. Unsure names keep their "?".
  const caption = () => [
    ...lines.map((s) => {
      const sp = byId[s.speaker_id]
      const unsure = s.confidence != null && s.confidence < 0.55
      return `${sp?.label || 'Unknown'}${unsure && !/\?$/.test(sp?.label || '') ? '?' : ''} (${fmtTime(s.start)}): “${s.text || '[unclear]'}”`
    }),
    `From “${rec.title}”, ${fmtDay(rec.created_at)}. Original audio attached. Sent with WhoSaid.`,
  ].join('\n')

  const make = async () => {
    if (made.current?.key === key) return made.current
    if (made.current) URL.revokeObjectURL(made.current.url)
    const blob = await api.clipBlob(rec.id, start, end)
    const ext = blob.type.includes('mpeg') ? 'mp3' : 'wav'
    const who = names[0].replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '').toLowerCase() || 'clip'
    const file = new File([blob], `whosaid-${who}-${fmtTime(start).replace(':', '')}.${ext}`, { type: blob.type })
    made.current = { key, file, url: URL.createObjectURL(blob) }
    return made.current
  }

  const send = async () => {
    setBusy(true)
    setMsg('')
    try {
      const clip = await make()
      const text = caption()
      if (navigator.canShare?.({ files: [clip.file] })) {
        try {
          await navigator.share({ files: [clip.file], text, title: rec.title })
          setSlice(null)
          return
        } catch (e) {
          if (e.name === 'AbortError') return
          // Making the clip took longer than the browser lets a tap last: the clip is kept, the next tap sends it.
          if (e.name === 'NotAllowedError') { setMsg('The clip is ready. Tap Send again.'); return }
        }
      }
      const a = document.createElement('a')
      a.href = clip.url
      a.download = clip.file.name
      a.click()
      let copied = false
      try { await navigator.clipboard.writeText(text); copied = true } catch { /* blocked */ }
      setMsg(`Downloaded ${clip.file.name}.${copied ? ' The words are copied: paste them with the audio.' : ''}`)
    } catch (e) {
      setMsg(e.message)
    } finally {
      setBusy(false)
    }
  }

  const secs = Math.max(1, Math.round(end - start))
  return (
    <div className="clipbar" role="region" aria-label="Send a clip">
      <div className="clip-what">
        <b>Clip {fmtTime(start)} to {fmtTime(end)}</b>
        <span className="muted small">{secs} s, {lines.length} line{lines.length === 1 ? '' : 's'}, {names.join(', ')}</span>
      </div>
      <div className="clip-step" role="group" aria-label="Where the clip starts">
        <span className="small muted">Start</span>
        <button className="pbtn" onClick={() => move('a', -1)} disabled={slice.a === 0} aria-label="Start one line earlier"><Icon name="back" size={14} /></button>
        <button className="pbtn" onClick={() => move('a', 1)} disabled={slice.a === slice.b} aria-label="Start one line later"><Icon name="chev" size={14} /></button>
      </div>
      <div className="clip-step" role="group" aria-label="Where the clip ends">
        <span className="small muted">End</span>
        <button className="pbtn" onClick={() => move('b', -1)} disabled={slice.a === slice.b} aria-label="End one line earlier"><Icon name="back" size={14} /></button>
        <button className="pbtn" onClick={() => move('b', 1)} disabled={slice.b === segments.length - 1} aria-label="End one line later"><Icon name="chev" size={14} /></button>
      </div>
      <div className="clip-acts">
        <button className="btn small" onClick={() => player.playRange(start, end)}><Icon name="play" size={12} />Listen</button>
        <button className="btn small primary" onClick={send} disabled={busy}><Icon name="share" size={14} />{busy ? 'Making the clip…' : 'Send'}</button>
        <button className="pbtn" onClick={() => setSlice(null)} aria-label="Close"><Icon name="close" size={14} /></button>
      </div>
      {msg && <p className="clip-msg small" role="status">{msg}</p>}
    </div>
  )
}
