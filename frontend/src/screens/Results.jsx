import { useEffect, useState } from 'react'
import { api, playUrl, stopAudio } from '../api.js'
import { go } from '../App.jsx'
import { fillTags, speakerColor, fmtTime, isYes, norm, shareIntent } from '../lang.js'
import { Avatar, Icon } from '../ui.jsx'
import { downloadText, toSrt } from '../subtitles.js'
import { MicIcon, useVoice, useVoiceHandler } from '../voice.jsx'

const LOW_CONFIDENCE = 0.55

export default function Results({ id, status }) {
  const v = useVoice()
  const [rec, setRec] = useState(null)
  const [view, setView] = useState('original') // original | english
  const [answer, setAnswer] = useState(null)
  const [question, setQuestion] = useState('')
  const [asking, setAsking] = useState(false)
  const [highlight, setHighlight] = useState([])
  const [editing, setEditing] = useState(null) // segment id whose speaker is being changed
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')

  const load = () => api.recording(id).then(setRec).catch((e) => setError(e.message))
  useEffect(() => { load(); return () => stopAudio() }, [id]) // eslint-disable-line
  useEffect(() => { if (rec?.status === 'processing') go(`processing/${id}`) }, [rec, id])

  const speakers = rec?.speakers || []
  const byId = Object.fromEntries(speakers.map((s) => [s.id, s]))
  const color = (sid) => speakerColor(byId[sid]?.color)
  const ins = rec?.insights

  const ask = async (q) => {
    q = (q || '').trim()
    if (!q) return
    setQuestion(q)
    setAsking(true)
    setError('')
    try {
      const res = await api.ask(id, q)
      const text = fillTags(res.answer, speakers)
      setAnswer({ ...res, text })
      setHighlight(res.line_ids || [])
      if (res.line_ids?.length) document.getElementById(`seg-${res.line_ids[0]}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
      await v.say(res.found ? text : (p) => p.notFound)
      if (res.clip) await playUrl(api.clipUrl(id, res.clip.start, res.clip.end))
    } catch (e) {
      setError(e.message)
    } finally {
      setAsking(false)
    }
  }

  const summaryText = () => {
    const lines = [`WhoSaid · ${rec.title}`]
    if (ins?.overview) lines.push(fillTags(ins.overview, speakers))
    if (ins?.decisions?.length) lines.push('', 'Decisions:', ...ins.decisions.map((d) => `• ${fillTags(d, speakers)}`))
    if (ins?.tasks?.length) {
      lines.push('', 'Tasks:', ...ins.tasks.map((t) => `• ${fillTags(t.owner, speakers)}: ${fillTags(t.task, speakers)}${t.due ? ` (${t.due})` : ''}`))
    }
    if (!ins) lines.push(...rec.segments.slice(0, 12).map((s) => `${byId[s.speaker_id]?.label || '?'}: ${s.text}`))
    return lines.join('\n')
  }

  const share = async (to = '') => {
    const ok = await v.ask((p) => p.shareConfirm(to))
    if (!isYes(ok)) return
    await v.say((p) => p.sent)
    window.open(`https://wa.me/?text=${encodeURIComponent(summaryText())}`, '_blank', 'noopener')
  }

  // Anything said on this screen: share, translate, summarise, or a question.
  useVoiceHandler(async (text) => {
    const t = norm(text)
    const sh = shareIntent(text)
    if (sh) { await share(sh.to); return true }
    if (/ (english|translate|translation|anuvad|अनुवाद|అనువాదం) /.test(t)) { setView('english'); return true }
    if (/ (original|asli|मूल) /.test(t)) { setView('original'); return true }
    if (/^ (home|back|people|settings|demo|start|record|add a person) $/.test(t)) return false
    await ask(text)
    return true
  })

  const listenQuestion = async () => {
    const q = await v.listen()
    if (q) await ask(q)
  }

  const makeSummary = async () => {
    setBusy('summary')
    setError('')
    try { await api.insights(id); await load() } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  const translate = async () => {
    if (view === 'english') { setView('original'); return }
    const missing = rec.segments.some((s) => s.text && !s.translation)
    if (missing) {
      setBusy('translate')
      try { await api.translate(id); await load() } catch (e) { setError(e.message); setBusy(''); return }
      setBusy('')
    }
    setView('english')
  }

  const reassign = async (segId, speakerId) => {
    await api.reassign(segId, Number(speakerId))
    setEditing(null)
    load()
  }

  if (error && !rec) return <div className="error">{error}</div>
  if (!rec) return <div className="spinner" />
  if (rec.status === 'processing') return <div className="spinner" />

  const unnamed = speakers.filter((s) => s.status === 'unknown' || s.status === 'maybe').length
  const noText = rec.segments.every((s) => !s.text)

  const talk = speakers.map((s) => ({
    s, secs: rec.segments.filter((g) => g.speaker_id === s.id).reduce((a, g) => a + (g.end - g.start), 0),
  }))
  const talkTotal = talk.reduce((a, t) => a + t.secs, 0) || 1

  // Timed subtitles for this conversation, in the language currently shown.
  const subtitles = () => {
    const name = (seg) => (byId[seg.speaker_id]?.label || '').replace(/\?$/, '')
    const pick = (seg) => (view === 'english' && seg.translation ? seg.translation : seg.text)
    const file = `${rec.title.replace(/[^\p{L}\p{N} _-]+/gu, '').trim() || 'whosaid'}${view === 'english' ? ' (English)' : ''}.srt`
    downloadText(file, toSrt(rec.segments, name, pick))
  }

  return (
    <div className="split">
      <div className="split-head page-head">
        <div className="grow">
          <h1>{rec.title}</h1>
          <div className="muted small">{new Date(rec.created_at * 1000).toLocaleString(undefined, { weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })} · {fmtTime(rec.duration)}
            {rec.is_demo ? ' · demo' : ''}</div>
        </div>
        <div className="row">
          <a className={`btn ${unnamed ? 'primary' : ''}`} href={`#/name/${id}`}>
            {unnamed ? `Name ${unnamed} new voice${unnamed > 1 ? 's' : ''}` : 'Edit names'}</a>
          <button className="btn" onClick={() => share('')}><Icon name="share" /> Share</button>
          <button className="btn" onClick={subtitles} disabled={!rec.segments.some((s) => s.text)}
            title="Download the transcript as timed subtitles, in the language shown (Original or English)">
            <Icon name="list" /> Subtitles (.srt)</button>
        </div>
      </div>

      <section className="split-main pane">
        <div className="toolbar">
          <div className="chips grow">
            {speakers.map((s) => (
              <span key={s.id} className="chip" style={{ '--c': color(s.id) }}>
                <Avatar name={s.label} color={s.color} size={20} /> {s.label}</span>
            ))}
          </div>
          <div className="seg" role="group" aria-label="Transcript language">
            <button className={view === 'original' ? 'on' : ''} onClick={() => setView('original')}>Original</button>
            <button className={view === 'english' ? 'on' : ''} onClick={translate}
              disabled={busy === 'translate' || noText || (!status.llm && !rec.segments.some((s) => s.translation))}>
              {busy === 'translate' ? 'Translating…' : 'English'}</button>
          </div>
        </div>
        {noText && (
          <p className="note">
            {status.sarvam ? 'No words were recognised in this recording.' :
              'Transcription: key not set. The voices below were separated and named on this device; add SARVAM_API_KEY to also get the words.'}
          </p>
        )}
        <ol className="transcript">
          {rec.segments.map((seg) => {
            const sp = byId[seg.speaker_id]
            const unsure = seg.confidence < LOW_CONFIDENCE
            const text = view === 'english' && seg.translation ? seg.translation : seg.text
            return (
              <li key={seg.id} id={`seg-${seg.id}`} className={`line ${highlight.includes(seg.id) ? 'hl' : ''} ${unsure ? 'unsure' : ''}`}
                style={{ '--c': color(seg.speaker_id) }}>
                <Avatar name={sp?.label || '?'} color={sp?.color} size={30} unsure={unsure} />
                <div className="line-body">
                  <div className="line-head">
                    <button className="who" onClick={() => setEditing(editing === seg.id ? null : seg.id)}
                      title="Wrong person? Click to change">{sp?.label || 'Unknown'}{unsure ? '?' : ''}</button>
                    <span className="muted small mono">{fmtTime(seg.start)}</span>
                  </div>
                  {editing === seg.id && (
                    <div className="row reassign">
                      <span className="small">Who said this?</span>
                      {speakers.filter((s) => s.id !== seg.speaker_id).map((s) => (
                        <button key={s.id} className="chip" style={{ '--c': color(s.id) }} onClick={() => reassign(seg.id, s.id)}>{s.label}</button>
                      ))}
                    </div>
                  )}
                  <p className={text ? '' : 'muted'}>{text || (noText ? '…' : '[unclear]')}</p>
                </div>
                <button className="play small" onClick={() => playUrl(api.clipUrl(id, seg.start, seg.end))}
                  aria-label="Play this line"><Icon name="play" size={14} /></button>
              </li>
            )
          })}
        </ol>
      </section>

      <aside className="split-side">
        <section className="ask">
          <h5>Ask about this conversation</h5>
          <form className="row" onSubmit={(e) => { e.preventDefault(); ask(question) }}>
            <button type="button" className="mic-small" onClick={listenQuestion} aria-label="Ask by voice"><MicIcon size={20} /></button>
            <input value={question} onChange={(e) => setQuestion(e.target.value)}
              placeholder="When is the next test?" />
            <button className="btn primary" type="submit" disabled={asking}>{asking ? '…' : 'Ask'}</button>
          </form>
          {answer && (
            <div className={`answer ${answer.found ? '' : 'none'}`}>
              <p>{answer.found ? answer.text : 'I couldn\'t find that in this conversation.'}</p>
              {answer.clip && (
                <button className="btn small" onClick={() => playUrl(api.clipUrl(id, answer.clip.start, answer.clip.end))}>
                  <Icon name="play" size={14} /> Play the original ({fmtTime(answer.clip.start)})</button>
              )}
              {answer.source === 'keywords' && <div className="small muted">Matched by keywords (add a Claude or Sarvam key for full answers).</div>}
            </div>
          )}
        </section>

        {error && <div className="error">{error}</div>}

        <section>
          <h5>Who spoke</h5>
          <div className="talk">
            {talk.map(({ s, secs }) => (
              <div key={s.id} style={{ '--c': color(s.id) }}>
                <span className="ellipsis">{s.label}</span>
                <span className="bar"><i style={{ width: `${Math.round((secs / talkTotal) * 100)}%` }} /></span>
                <span className="mono muted small">{Math.round((secs / talkTotal) * 100)}%</span>
              </div>
            ))}
          </div>
        </section>

        <section className="summary">
          <h5>Summary</h5>
          {ins && !ins.error ? (
            <>
              {ins.overview && <p>{fillTags(ins.overview, speakers)}</p>}
              {ins.people?.map((p, i) => {
                const sid = Number((p.speaker || '').replace(/\D/g, ''))
                return (
                  <div key={i} className="person-points" style={{ '--c': color(sid) }}>
                    <b>{fillTags(p.speaker, speakers)}</b>
                    <ul>{p.points.map((pt, j) => <li key={j}>{fillTags(pt, speakers)}</li>)}</ul>
                  </div>
                )
              })}
            </>
          ) : status.llm ? (
            <button className="btn" onClick={makeSummary} disabled={busy === 'summary' || noText}>
              {busy === 'summary' ? 'Summarising…' : 'Summarise: who said what, decisions and tasks'}</button>
          ) : (
            <p className="muted">Summary: key not set. Add <code>ANTHROPIC_API_KEY</code> or <code>SARVAM_API_KEY</code> to create summaries, decisions and tasks.</p>
          )}
        </section>

        {ins?.decisions?.length > 0 && (
          <section>
            <h5>Decisions</h5>
            <ul>{ins.decisions.map((d, i) => <li key={i}>{fillTags(d, speakers)}</li>)}</ul>
          </section>
        )}
        {ins?.tasks?.length > 0 && (
          <section>
            <h5>Tasks</h5>
            <ul className="tasks">
              {ins.tasks.map((t, i) => (
                <li key={i}><b>{fillTags(t.owner, speakers)}</b> — {fillTags(t.task, speakers)}
                  {t.due && <span className="due">{t.due}</span>}</li>
              ))}
            </ul>
          </section>
        )}

        <button className="btn danger" onClick={async () => { await api.deleteRecording(id); go('home') }}>
          <Icon name="trash" /> Delete this conversation</button>
      </aside>
    </div>
  )
}
