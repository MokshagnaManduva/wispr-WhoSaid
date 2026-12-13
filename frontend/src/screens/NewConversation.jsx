import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { go } from '../App.jsx'
import { ACCEPT, DropVeil, useUpload } from '../upload.jsx'
import { AvatarStack, Icon } from '../ui.jsx'
import { MicIcon } from '../voice.jsx'

// "Priya", "Priya and Arjun", "Priya, Arjun and Dr Rao", "Priya, Arjun, Dr Rao and 2 more"
function namesList(names, max = 3) {
  const shown = names.slice(0, max)
  const more = names.length - shown.length
  if (more > 0) return `${shown.join(', ')} and ${more} more`
  return shown.length > 1 ? `${shown.slice(0, -1).join(', ')} and ${shown[shown.length - 1]}` : shown[0] || ''
}

// The two ways a conversation gets into WhoSaid: record it now on this phone, or upload a file recorded earlier.
// (By voice, "WhoSaid, start" records at once from any screen and never passes through here.)
export default function NewConversation({ status }) {
  const { busy, error, limits, upload, dragging } = useUpload(status)
  const fileRef = useRef()
  const [voices, setVoices] = useState(null) // people whose voice is saved: named by themselves in what comes next
  const [mic, setMic] = useState('') // the browser's microphone permission, where it can be asked: granted | prompt | denied

  useEffect(() => {
    api.people().then((all) => setVoices(all.filter((p) => p.voice_saved))).catch(() => {})
    let perm
    try {
      navigator.permissions?.query({ name: 'microphone' }).then((p) => {
        perm = p
        setMic(p.state)
        p.onchange = () => setMic(p.state)
      }).catch(() => {})
    } catch { /* a browser that can't say: no advice about it */ }
    return () => { if (perm) perm.onchange = null }
  }, [])

  const pick = () => { if (!busy) fileRef.current.click() }
  const languages = (status.offline_stt_languages || []).map((l) => ({ hi: 'Hindi', te: 'Telugu', en: 'English' }[l] || l)).join(', ')

  return (
    <div className="stack newconv">
      <DropVeil show={dragging} />
      <header className="newconv-head">
        <a className="back" href="#/home"><Icon name="back" size={16} /> Conversations</a>
        <h1 className="display">New conversation</h1>
      </header>

      {error && <div className="error">{error}</div>}

      <div className="ways">
        <section className="way" aria-labelledby="way-record">
          <h2 id="way-record">Record now</h2>
          <button className="record-btn" onClick={() => go('record')}>
            <span className="orb"><MicIcon size={26} /></span>
            <span className="record-txt"><b>Start recording</b><small>or say “Note, start”</small></span>
          </button>
          {mic === 'denied' && (
            <div className="note">The microphone is blocked for this site. Allow it in the browser’s site settings, then start.</div>
          )}
          <ul className="way-tips">
            <li>It starts at once. To finish, tap Stop or say “Note, stop”.</li>
            <li>One conversation can be up to {limits.minutes} minutes long.</li>
            {mic === 'prompt' && <li>The browser will ask to use the microphone: choose Allow.</li>}
            {status.limits && !status.sarvam && (
              <li>{status.offline_stt
                ? <>No Sarvam key is set: the words are written on this computer{languages && ` (${languages})`}, best in a quiet room.</>
                : <>No Sarvam key is set: voices are told apart and named, but the words are not written.</>}</li>
            )}
          </ul>
        </section>

        <section className="way" aria-labelledby="way-upload">
          <h2 id="way-upload">Upload a recording</h2>
          {/* The box is the drop zone and, clicked anywhere, the file chooser. A file dropped anywhere else on
              the page is taken too (upload.jsx). */}
          <div className={`drop-zone ${busy ? 'busy' : ''}`} onClick={pick}>
            <Icon name="upload" size={28} />
            <b className="drop-words">Drop an audio or video file here</b>
            <button className="btn" disabled={!!busy}>
              {busy === 'upload' ? 'Uploading…' : busy === 'upload-video' ? 'Uploading the video…' : 'Upload audio or video'}</button>
          </div>
          <input ref={fileRef} type="file" hidden onChange={upload} accept={ACCEPT} />
          <p className="muted small way-limits">{busy === 'upload-video' ? 'The sound is taken out of the video on the WhoSaid computer; the video is not kept.'
            : <>Audio (MP3, M4A, WAV, a WhatsApp voice note) up to {limits.upload_mb} MB,
              video (MP4, MOV) up to {limits.video_mb} MB; {limits.minutes} minutes at most. From a video, only the sound is used.</>}</p>
        </section>
      </div>

      {/* 13 Dec (asked for): one plain invitation in place of the list of who is already saved */}
      <p className="known-voices add-voice">
        <span>
          <a className="add-voice-link" href="#/people/0/add">Add a person</a>
          <span className="muted small add-voice-note">Save someone's voice once and WhoSaid names them automatically from then on.</span>
        </span>
      </p>
    </div>
  )
}
