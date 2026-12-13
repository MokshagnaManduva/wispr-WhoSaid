import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { go } from '../App.jsx'
import { fmtTime } from '../lang.js'
import { listPending, loadPending, recordingFileName, removePending, saveBlob } from '../pending.js'
import { FirstRunWhoAreYou } from '../me.jsx'
import { DropVeil, useUpload } from '../upload.jsx'
import { AvatarStack, Icon, WaveStrip } from '../ui.jsx'
import { recentFirst } from '../visited.js'
import { MicIcon, useVoice } from '../voice.jsx'

// "Today, 8:25 am", "Yesterday, 6:10 pm", "11 Dec": when a conversation was recorded, in plain words.
function whenSaid(ts) {
  const d = new Date(ts * 1000)
  const day = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime()
  const days = Math.round((day(new Date()) - day(d)) / 86400000)
  const time = d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })
  if (days === 0) return `Today, ${time}`
  if (days === 1) return `Yesterday, ${time}`
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', ...(d.getFullYear() !== new Date().getFullYear() ? { year: 'numeric' } : {}) })
}
// "52 sec", "3 min", "1 h 5 min"
function howLong(sec) {
  sec = Math.round(sec || 0)
  if (sec < 60) return `${sec} sec`
  const m = Math.round(sec / 60)
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`
}

// The orders the list can be put in. Ties fall back to newest first.
const newest = (a, b) => String(b.created_at).localeCompare(String(a.created_at)) || b.id - a.id
const SORTS = {
  newest: { label: 'Newest first', by: newest },
  oldest: { label: 'Oldest first', by: (a, b) => newest(b, a) },
  title: { label: 'Title, A to Z', by: (a, b) => a.title.localeCompare(b.title, undefined, { sensitivity: 'base', numeric: true }) || newest(a, b) },
  longest: { label: 'Longest first', by: (a, b) => (b.duration || 0) - (a.duration || 0) || newest(a, b) },
  shortest: { label: 'Shortest first', by: (a, b) => (a.duration || 0) - (b.duration || 0) || newest(a, b) },
  people: { label: 'Most people first', by: (a, b) => b.speakers.length - a.speakers.length || newest(a, b) },
}

export default function Home({ status, onDemo }) {
  const v = useVoice()
  const [recs, setRecs] = useState([])
  // Recording and uploading live on their own screen (New conversation). A file dragged over this page is still
  // taken: the same upload code, here with nothing to see until a file is over the page.
  const { busy, setBusy, error, setError, dragging, fileName } = useUpload(status)
  const [query, setQuery] = useState('')
  // How the list is ordered: kept in this browser, so it is the same on the next visit (13 Dec, asked for).
  const [sort, setSortState] = useState(() => { try { return localStorage.getItem('whosaid.sort') || 'newest' } catch { return 'newest' } })
  const setSort = (x) => { setSortState(x); try { localStorage.setItem('whosaid.sort', x) } catch { /* private window */ } }
  const [demos, setDemos] = useState([])
  const [unsent, setUnsent] = useState([]) // recordings kept on this phone because the upload failed
  const [sure, setSure] = useState('') // id of the unsent recording whose Delete asks once more

  useEffect(() => {
    api.recordings().then(setRecs).catch(() => {})
    api.demos().then(setDemos).catch(() => {})
    listPending().then(setUnsent)
  }, [])

  const sendUnsent = async (u) => {
    setBusy(`send:${u.id}`)
    setError('')
    try {
      const { id } = await api.upload(await loadPending(u.id), u.title)
      await removePending(u.id)
      go(`processing/${id}`)
    } catch (e) { setError(e.message); setBusy('') }
  }
  const saveUnsent = async (u) => {
    try { saveBlob(await loadPending(u.id), recordingFileName(u.title, u.mime)) } catch (e) { setError(e.message) }
  }
  const deleteUnsent = async (u) => {
    if (sure !== u.id) return setSure(u.id)
    await removePending(u.id)
    setSure('')
    setUnsent((list) => list.filter((x) => x.id !== u.id))
  }

  // Spoken commands here ("start", "demo", "add a person", "go to promises", a question about every conversation)
  // are the ones every screen knows: App.jsx handles them. Hands-free (the switch below, or eyes-free) is kept by
  // the voice layer and works on every screen.

  const demo = async (demoId = 'clinic') => {
    setBusy(`demo:${demoId}`)
    try { await onDemo(demoId) } catch (e) { setError(e.message); setBusy('') }
  }

  const q = query.trim().toLowerCase()
  const shown = q ? recs.filter((r) => [r.title, ...r.speakers].join(' ').toLowerCase().includes(q)) : recs
  // The cards: the conversations opened most recently in this browser; when fewer than four have been opened,
  // the newest ones fill the rest. The list under them holds every conversation (the four on the cards too),
  // in the order chosen with "Sort by".
  const recent = recentFirst(recs, 4)
  const order = SORTS[sort] ? sort : 'newest'
  const listed = [...shown].sort(SORTS[order].by)
  const state = (r) => r.status === 'processing' ? ['Processing', 'warn'] : r.status === 'error' ? ['Failed', 'err'] : ['Ready', 'ok']

  return (
    <div className="stack home">
      <DropVeil show={dragging} />
      <header className="home-head">
        <div>
          <h1 className="display">Conversations</h1>
        </div>
        <a className="record-btn" href="#/new">
          <span className="orb"><MicIcon size={26} /></span>
          <span className="record-txt"><b>Record a new conversation</b><small>or upload audio or video</small></span>
        </a>
      </header>

      {status.sarvam && status.sarvam_note && (status.sarvam_state === 'refused' || status.sarvam_state === 'unreachable') && (
        <div className="note"><b>{status.sarvam_state === 'refused' ? 'Sarvam is not answering this key.' : 'Sarvam cannot be reached.'}</b> {status.sarvam_note}</div>
      )}
      {!status.sarvam && (
        <div className="note">
          <b>No Sarvam key is set.</b> Telling voices apart, naming them and the demos work without it.
          {status.offline_stt
            ? <> New recordings get their words from a model on this computer ({(status.offline_stt_languages || []).map((l) => ({ hi: 'Hindi', te: 'Telugu', en: 'English' }[l] || l)).join(', ')}; rougher, and only in a quiet room). Add a Sarvam key in <code>.env</code> for better words and other languages.</>
            : <> Add a Sarvam key in <code>.env</code> to turn new recordings into text.</>}
        </div>
      )}
      {error && <div className="error">{error}</div>}
      {/^upload/.test(busy) && (
        <div className="uploading" role="status"><span className="spinner" aria-hidden="true" />
          <span>Uploading <b>{fileName}</b>…{busy === 'upload-video' && <span className="muted"> The sound is taken out of the video on the WhoSaid computer; the video is not kept.</span>}</span></div>
      )}
      <FirstRunWhoAreYou />

      {unsent.length > 0 && (
        <section className="pane unsent-pane" aria-label="Recordings not sent yet">
          <h2>Not sent yet</h2>
          <p className="muted small">These are kept only on this device until WhoSaid has them.</p>
          {unsent.map((u) => (
            <div key={u.id} className="row spread unsent-row">
              <span className="grow"><b>{u.title}</b>{' '}
                <span className="muted small">{fmtTime(u.seconds)} · {new Date(u.createdAt).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })}</span></span>
              <span className="row">
                <button className="btn small primary" onClick={() => sendUnsent(u)} disabled={!!busy}>
                  {busy === `send:${u.id}` ? 'Sending…' : 'Send now'}</button>
                <button className="btn small" onClick={() => saveUnsent(u)}>Save as file</button>
                <button className={`btn small danger ${sure === u.id ? 'sure' : ''}`} onBlur={() => setSure('')}
                  onClick={() => deleteUnsent(u)}>{sure === u.id ? 'Delete for good?' : 'Delete'}</button>
              </span>
            </div>
          ))}
        </section>
      )}

      {/* The four most recent conversations, as cards. With nothing recorded yet, the samples stand in. */}
      {recent.length > 0 && !q && (
        <section className="pane demos-pane">
          <h2>Recent conversations</h2>
          <div className="demo-grid recent-grid">
            {recent.map((r) => {
              const [label, tone] = state(r)
              return (
                <a key={r.id} className="demo-card recent-card" href={r.status === 'processing' ? `#/processing/${r.id}` : `#/results/${r.id}`}>
                  <WaveStrip seed={`${r.id}${r.title}`} colors={r.colors?.length ? r.colors : [0]} />
                  <span className="row spread"><b className="ellipsis">{r.title}</b>
                    {r.status !== 'ready' && <span className={`status ${tone}`}>{label}</span>}</span>
                  <span className="recent-people">
                    {r.speakers.length > 0 && <AvatarStack names={r.speakers} colors={r.colors} size={24} />}
                    <span className="muted small ellipsis">{r.speakers.length ? r.speakers.join(', ') : 'No voices yet'}</span>
                  </span>
                  <span className="muted small">{whenSaid(r.created_at)} · {howLong(r.duration)}</span>
                </a>
              )
            })}
          </div>
        </section>
      )}
      {recs.length === 0 && demos.length > 0 && (
        <section className="pane demos-pane">
          <h2>Nothing recorded yet: start with a sample</h2>
          <div className="demo-grid">
            {demos.map((d) => (
              <button key={d.id} className="demo-card" onClick={() => demo(d.id)} disabled={!!busy}>
                <WaveStrip seed={d.id} colors={Array.from({ length: d.people }, (_, k) => k)} />
                <span className="row spread"><b>{busy === `demo:${d.id}` ? 'Loading…' : d.title}</b>
                  <span className="badge">real voices</span></span>
                <span className="muted small">{d.subtitle}</span>
                <span className="muted small">{d.people} people, {({ 'hi-IN': 'Hindi', 'te-IN': 'Telugu', 'en-IN': 'English' })[d.language] || d.language}
                  {d.duration ? `, ${fmtTime(d.duration)}` : ''}</span>
              </button>
            ))}
          </div>
        </section>
      )}

      <section className="pane">
        <div className="toolbar">
          <label className="search">
            <Icon name="search" />
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search titles or people"
              aria-label="Search conversations" />
          </label>
          {recs.length > 1 && (
            <label className="sort-by" title="Sort the list">
              <span className="sort-bars" aria-hidden="true"><i /><i /><i /></span>
              <span className="sort-label">Sort</span>
              <select value={order} onChange={(e) => setSort(e.target.value)} aria-label="Sort conversations by">
                {Object.entries(SORTS).map(([k, o]) => <option key={k} value={k}>{o.label}</option>)}
              </select>
            </label>
          )}
        </div>

        {recs.length === 0 && <p className="muted empty">Nothing yet. Record a conversation, or open a sample above.</p>}
        {recs.length > 0 && shown.length === 0 && <p className="muted empty">No conversation matches “{query}”.</p>}
        {listed.length > 0 && (
          <>
            {!q && <h2 className="conv-head">All conversations</h2>}
            {/* Every conversation as a card, left to right and on to the next row, in the chosen order (13 Dec,
                asked for; it was a list of rows). */}
            <div className="conv-grid" role="list" aria-label={q ? 'Conversations found' : 'All conversations'} data-sort={order} key={order}>
              {listed.map((r) => {
                const [label, tone] = state(r)
                return (
                  <a key={r.id} role="listitem" className="demo-card recent-card conv-card"
                    href={r.status === 'processing' ? `#/processing/${r.id}` : `#/results/${r.id}`}>
                    <WaveStrip seed={`${r.id}${r.title}`} colors={r.colors?.length ? r.colors : [0]} />
                    <span className="row spread"><b className="ellipsis">{r.title}</b>
                      {r.status !== 'ready' ? <span className={`status ${tone}`}>{label}</span>
                        : r.is_demo ? <span className="badge">demo</span> : null}</span>
                    <span className="recent-people">
                      {r.speakers.length > 0 && <AvatarStack names={r.speakers} colors={r.colors} size={24} />}
                      <span className="muted small ellipsis">{r.speakers.length ? r.speakers.join(', ') : 'No voices yet'}</span>
                    </span>
                    <span className="muted small">{whenSaid(r.created_at)} · {howLong(r.duration)}</span>
                  </a>
                )
              })}
            </div>
          </>
        )}
      </section>
    </div>
  )
}
