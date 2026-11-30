import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { go } from '../App.jsx'
import { fmtTime, isStart } from '../lang.js'
import { listenContinuously } from '../speech.js'
import { AvatarStack, Icon } from '../ui.jsx'
import { MicIcon, useVoice, useVoiceHandler } from '../voice.jsx'

export default function Home({ status, onDemo }) {
  const v = useVoice()
  const [recs, setRecs] = useState([])
  const [handsFree, setHandsFree] = useState(false)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const fileRef = useRef()

  useEffect(() => { api.recordings().then(setRecs).catch(() => {}) }, [])

  useVoiceHandler(async (text) => {
    if (isStart(text)) { go('record'); return true }
    return false
  })

  // Hands-free: keep listening for "WhoSaid, start" without touching the phone.
  useEffect(() => {
    if (!handsFree || v.state === 'listening') return
    return listenContinuously({
      lang: v.lang,
      onText: (text, isFinal) => { if (isFinal && isStart(text)) go('record') },
    })
  }, [handsFree, v.lang, v.state])

  const demo = async () => {
    setBusy('demo')
    try { await onDemo() } catch (e) { setError(e.message); setBusy('') }
  }

  const upload = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    setBusy('upload')
    setError('')
    try {
      const { id } = await api.upload(file, file.name.replace(/\.[^.]+$/, ''))
      go(`processing/${id}`)
    } catch (err) { setError(err.message); setBusy('') }
  }

  const q = query.trim().toLowerCase()
  const shown = q ? recs.filter((r) => [r.title, ...r.speakers].join(' ').toLowerCase().includes(q)) : recs
  const state = (r) => r.status === 'processing' ? ['Processing', 'warn'] : r.status === 'error' ? ['Failed', 'err'] : ['Ready', 'ok']

  return (
    <div className="stack">
      {/* On phones the sidebar (and its record tile) is hidden, so the big button lives here. */}
      <section className="hero narrow-only">
        <h1>Know who said what.</h1>
        <p>Put the phone in the middle and talk normally, in any language.</p>
        <button className="record-btn" onClick={() => go('record')}>
          <MicIcon size={44} />
          <span>Start recording</span>
        </button>
      </section>

      <div className="page-head">
        <div>
          <h1>Conversations</h1>
          <p className="muted">Every line has a name on it and the original audio one tap away.</p>
        </div>
        <div className="row">
          <button className="btn" onClick={demo} disabled={!!busy || !status.demo}>
            <Icon name="sparkle" /> {busy === 'demo' ? 'Loading…' : 'Try the demo'}</button>
          <button className="btn" onClick={() => fileRef.current.click()} disabled={!!busy}>
            <Icon name="upload" /> {busy === 'upload' ? 'Uploading…' : 'Upload audio'}</button>
          <input ref={fileRef} type="file" accept="audio/*,video/*" hidden onChange={upload} />
        </div>
      </div>

      {!status.sarvam && (
        <div className="note">
          <b>Transcription key not set.</b> Telling voices apart, naming them and the demo all work without it. Add a
          Sarvam key in <code>.env</code> to turn new recordings into text.
        </div>
      )}
      {error && <div className="error">{error}</div>}

      <section className="pane">
        <div className="toolbar">
          <label className="search">
            <Icon name="search" />
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search titles or people"
              aria-label="Search conversations" />
          </label>
          <label className="toggle" title={v.canRecognize ? '' : 'Needs Chrome, Edge or Safari'}>
            <input type="checkbox" checked={handsFree} onChange={(e) => setHandsFree(e.target.checked)}
              disabled={!v.canRecognize} />
            <span>Hands-free: say <b>“WhoSaid, start”</b></span>
          </label>
        </div>

        {recs.length === 0 && <p className="muted empty">Nothing yet. Record one or try the demo.</p>}
        {recs.length > 0 && shown.length === 0 && <p className="muted empty">No conversation matches “{query}”.</p>}
        {shown.length > 0 && (
          <div className="conv-table" role="table" aria-label="Conversations">
            <div className="conv-row head" role="row">
              <span role="columnheader">Title</span><span role="columnheader">People</span>
              <span role="columnheader">Length</span><span role="columnheader">Recorded</span>
              <span role="columnheader">Status</span><span />
            </div>
            {shown.map((r) => {
              const [label, tone] = state(r)
              return (
                <a key={r.id} role="row" className="conv-row"
                  href={r.status === 'processing' ? `#/processing/${r.id}` : `#/results/${r.id}`}>
                  <span className="c-title"><b>{r.title}</b>{r.is_demo ? <span className="badge">demo</span> : null}</span>
                  <span className="c-people">
                    {r.speakers.length > 0 && <AvatarStack names={r.speakers} colors={r.colors} size={24} />}
                    <span className="muted small ellipsis">{r.speakers.join(', ')}</span>
                  </span>
                  <span className="c-len mono">{fmtTime(r.duration)}</span>
                  <span className="c-date muted">{new Date(r.created_at * 1000).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })}</span>
                  <span className="c-status"><span className={`status ${tone}`}>{label}</span></span>
                  <span className="c-go muted"><Icon name="chev" size={16} /></span>
                </a>
              )
            })}
          </div>
        )}
      </section>
    </div>
  )
}
