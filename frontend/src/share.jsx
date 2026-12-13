// The "Share & export" menu on a conversation. Send: a WhatsApp message, a spoken summary as a voice note, the
// summary copied. Save: the named transcript as a text file (or copied), timed subtitles, printable minutes
// (save as PDF), and the minutes as Markdown. Transcript and subtitles follow the language shown on the page
// (the words as spoken, or English); "with English under each line" has both.
import { useEffect, useRef, useState } from 'react'
import { api } from './api.js'
import { Icon } from './ui.jsx'

export default function ShareMenu({ rec, text, lang, canVoice, view = 'original', hasEnglish = false, noText = false, onSubtitles }) {
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState(null) // { file, url, text } once the voice note is made
  const [msg, setMsg] = useState('')
  const wrap = useRef(null)

  useEffect(() => {
    if (!open) return
    const away = (e) => { if (!wrap.current?.contains(e.target)) setOpen(false) }
    const esc = (e) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('pointerdown', away)
    document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('pointerdown', away); document.removeEventListener('keydown', esc) }
  }, [open])
  useEffect(() => () => { if (note) URL.revokeObjectURL(note.url) }, [note])
  useEffect(() => { setNote(null) }, [rec.id, lang])

  const whatsapp = () => window.open(`https://wa.me/?text=${encodeURIComponent(text())}`, '_blank', 'noopener')
  const copy = async () => {
    try { await navigator.clipboard.writeText(text()); setMsg('Summary copied.') } catch { setMsg('Copying was blocked by the browser.') }
  }
  // The transcript follows the language the page is showing.
  const shownAs = view === 'english' ? 'english' : 'original'
  const inWords = shownAs === 'english' ? 'in English' : 'as spoken'
  const copyTranscript = async () => {
    setMsg('')
    try {
      const t = await api.transcriptText(rec.id, shownAs)
      await navigator.clipboard.writeText(t)
      setMsg(`Transcript copied (${t.split('\n').filter((l) => l.startsWith('[')).length} lines, ${inWords}).`)
    } catch (e) { setMsg(e.name === 'NotAllowedError' ? 'Copying was blocked by the browser.' : e.message) }
  }
  const saved = (what) => () => setMsg(`${what} saved to your downloads.`)

  // Phones (and Chrome on laptops) can hand the MP3 to WhatsApp through the share sheet; elsewhere it downloads.
  const sendNote = async (n) => {
    if (navigator.canShare?.({ files: [n.file] })) {
      try {
        await navigator.share({ files: [n.file], title: rec.title })
        setMsg('')
        return
      } catch (e) {
        if (e.name === 'AbortError') return
        if (e.name === 'NotAllowedError') { setMsg('The voice note is ready. Tap "Send voice note" to share it.'); return }
      }
    }
    const a = document.createElement('a')
    a.href = n.url
    a.download = n.file.name
    a.click()
    setMsg(`Downloaded ${n.file.name}. Attach it in WhatsApp as audio.`)
  }

  const voiceNote = async () => {
    if (note) { await sendNote(note); return }
    setBusy(true)
    setMsg('')
    try {
      const { blob, name, text: said } = await api.audioSummary(rec.id, lang)
      const n = { file: new File([blob], name, { type: 'audio/mpeg' }), url: URL.createObjectURL(blob), text: said }
      setNote(n)
      setBusy(false) // made; the share sheet may stay open a while
      await sendNote(n)
    } catch (e) {
      setMsg(e.keyNotSet ? 'Voice notes need a Sarvam key.' : e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="share-wrap" ref={wrap}>
      <button className="btn primary" aria-expanded={open} aria-haspopup="menu" onClick={() => setOpen((o) => !o)}>
        <Icon name="share" size={16} />Share &amp; export</button>
      {open && (
        <div className="menu export-menu" role="menu" aria-label="Share or export this conversation">
          <div className="menu-head" role="presentation">Send</div>
          <button role="menuitem" onClick={whatsapp}><Icon name="whatsapp" size={18} />
            <span><b>WhatsApp message</b><small>Summary and promises as text</small></span></button>
          <button role="menuitem" onClick={voiceNote} disabled={!canVoice || busy}><Icon name="wave" size={18} />
            <span><b>{busy ? 'Making the voice note…' : note ? 'Send voice note' : 'Voice note'}</b>
              <small className={busy ? 'shimmer' : ''}>{canVoice ? 'A spoken summary, for people who\'d rather listen' : 'Needs a Sarvam key'}</small></span></button>
          {note && <audio className="note-player" controls src={note.url} aria-label="Listen to the voice note" />}
          <button role="menuitem" onClick={copy}><Icon name="copy" size={18} />
            <span><b>Copy summary</b><small>Paste it anywhere</small></span></button>

          <div className="menu-head" role="presentation">Save the transcript</div>
          <a role="menuitem" className={noText ? 'off' : ''} aria-disabled={noText || undefined} href={noText ? undefined : api.transcriptUrl(rec.id, shownAs)} download onClick={noText ? undefined : saved('Transcript')}>
            <Icon name="download" size={18} />
            <span><b>Transcript (.txt)</b><small>{noText ? 'No words were written for this conversation' : `Every line with its name and time, ${inWords}`}</small></span></a>
          {hasEnglish && !noText && (
            <a role="menuitem" href={api.transcriptUrl(rec.id, 'both')} download onClick={saved('Transcript')}><Icon name="download" size={18} />
              <span><b>Transcript with English</b><small>The words as spoken, English under each line</small></span></a>
          )}
          <button role="menuitem" onClick={copyTranscript} disabled={noText}><Icon name="copy" size={18} />
            <span><b>Copy transcript</b><small>To paste into a message or a document</small></span></button>
          <button role="menuitem" onClick={() => { onSubtitles?.(); setMsg('Subtitles saved to your downloads.') }} disabled={noText || !onSubtitles}><Icon name="subtitles" size={18} />
            <span><b>Subtitles (.srt)</b><small>Timed lines for a video, {inWords}</small></span></button>

          <div className="menu-head" role="presentation">Save the minutes</div>
          <a role="menuitem" href={`#/minutes/${rec.id}`} target="_blank" rel="noopener"><Icon name="print" size={18} />
            <span><b>Print or save as PDF</b><small>Summary, promises and the transcript on a clean page</small></span></a>
          <a role="menuitem" href={api.minutesUrl(rec.id)} download onClick={saved('Minutes')}><Icon name="download" size={18} />
            <span><b>Markdown (.md)</b><small>The same minutes as a text file</small></span></a>
          {msg && <p className="menu-msg small" role="status">{msg}</p>}
        </div>
      )}
    </div>
  )
}
