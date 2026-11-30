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
  const [demos, setDemos] = useState([])
  const [dragging, setDragging] = useState(false)
  const fileRef = useRef()

  useEffect(() => {
    api.recordings().then(setRecs).catch(() => {})
    api.demos().then(setDemos).catch(() => {})
  }, [])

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

  const demo = async (demoId = 'clinic') => {
    setBusy(`demo:${demoId}`)
    try { await onDemo(demoId) } catch (e) { setError(e.message); setBusy('') }
  }

  const limits = status.limits || { upload_mb: 50, minutes: 30 }
  const upload = async (e) => {
    const file = e.target.files?.[0] || e.dataTransfer?.files?.[0]
    if (e.target.value) e.target.value = ''
    if (!file || busy) return
    if (!/^(audio|video)\//.test(file.type) && !/\.(webm|ogg|oga|opus|mp3|m4a|mp4|aac|wav|flac|3gp|amr|mov|mkv|caf)$/i.test(file.name)) {
      setError('That isn\'t an audio file. Try an MP3, M4A, WAV, OGG or a WhatsApp voice note.')
      return
    }
    if (file.size > limits.upload_mb * 1024 * 1024) {
      setError(`That file is too big. The limit is ${limits.upload_mb} MB.`)
      return
    }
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
          <span>{api.static ? 'Record (full app)' : 'Start recording'}</span>
        </button>
      </section>

      <div className="page-head">
        <div>
          <h1>Conversations</h1>
          <p className="muted">Every line has a name on it and the original audio one tap away.</p>
        </div>
        <div className="row">

          {!status.static && <button className="btn" onClick={() => fileRef.current.click()} disabled={!!busy}>
            <Icon name="upload" /> {busy === 'upload' ? 'Uploading…' : 'Upload audio'}</button>}
          <input ref={fileRef} type="file" hidden onChange={upload}
            accept="audio/*,video/*,.webm,.ogg,.opus,.mp3,.m4a,.mp4,.aac,.wav,.flac,.3gp,.amr,.mov,.mkv,.caf" />
        </div>
      </div>

      {status.static && (
        <div className="note">
          <b>Online demo.</b> This version runs the four demos in your browser: name the voices by speaking, ask
          questions, play every line. To record or upload your own audio, run the full app from{' '}
          <a href="https://github.com/MokshagnaManduva/wispr-WhoSaid" target="_blank" rel="noreferrer">GitHub</a>{' '}
          with one command: <code>docker compose up</code>.
        </div>
      )}
      {!status.sarvam && !status.static && (
        <div className="note">
          <b>Transcription key not set.</b> Telling voices apart, naming them and the demo all work without it. Add a
          Sarvam key in <code>.env</code> to turn new recordings into text.
        </div>
      )}
      {error && <div className="error">{error}</div>}

      {demos.length > 0 && (
        <section className="pane demos-pane">
          <h5>Try a demo <span className="muted">· no keys needed</span></h5>
          <div className="demo-grid">
            {demos.map((d) => (
              <button key={d.id} className="demo-card" onClick={() => demo(d.id)} disabled={!!busy}>
                <span className="row spread"><b>{busy === `demo:${d.id}` ? 'Loading…' : d.title}</b>
                  <span className="badge">{d.real ? 'real recording' : 'scripted'}</span></span>
                <span className="muted small">{d.subtitle}</span>
                <span className="muted small">{d.people} people · {({ 'hi-IN': 'Hindi', 'te-IN': 'Telugu' })[d.language] || d.language}
                  {d.duration ? ` · ${fmtTime(d.duration)}` : ''}</span>
              </button>
            ))}
          </div>
          {demos.some((d) => d.real) && (
            <p className="muted small credit">Real recordings: Indic DiarBench by Sarvam AI and AI4Bharat, CC BY 4.0.</p>
          )}
        </section>
      )}

      <section className={`pane ${dragging ? 'dropping' : ''}`}
        onDragOver={(e) => { e.preventDefault(); if (!status.static) setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => { e.preventDefault(); setDragging(false); if (!status.static) upload(e) }}>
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

        {!status.static && <p className="muted small drop-hint">Drop an audio file here or use <b>Upload audio</b>: MP3, M4A, WAV, OGG or a
          WhatsApp voice note, up to {limits.upload_mb} MB and {limits.minutes} minutes.</p>}
        {recs.length === 0 && <p className="muted empty">Nothing yet. Record one or try a demo.</p>}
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
