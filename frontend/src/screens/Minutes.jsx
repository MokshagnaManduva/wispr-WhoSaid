// Meeting minutes: a plain page made for printing or saving as PDF (the browser's Print).
import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { fillTags, fmtLong, fmtTime } from '../lang.js'
import { Icon } from '../ui.jsx'

// "Every day" reads better in brackets as "every day"; days and dates keep their capitals.
const SOFT = /^(every|each|today|tomorrow|tonight|next|this|in|by|within|after|before|daily|weekly|once|twice|soon|later|at|on)\b/i
const due = (d) => (SOFT.test(d) ? d[0].toLowerCase() + d.slice(1) : d)

export default function Minutes({ id }) {
  const [rec, setRec] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => { api.recording(id).then(setRec).catch((e) => setError(e.message)) }, [id])
  useEffect(() => { if (rec) document.title = `${rec.title}: minutes` ; return () => { document.title = 'WhoSaid' } }, [rec])

  if (error) return <div className="error">{error}</div>
  if (!rec) return <div className="spinner" />

  const sp = rec.speakers
  const name = (sid) => (sp.find((s) => s.id === sid)?.label || 'Someone').replace(/\?$/, '')
  const fill = (t) => fillTags(t, sp)
  const talk = {}
  for (const s of rec.segments) if (s.speaker_id) talk[s.speaker_id] = (talk[s.speaker_id] || 0) + s.end - s.start
  const total = Object.values(talk).reduce((a, b) => a + b, 0) || 1
  const people = Object.entries(talk).sort((a, b) => b[1] - a[1]).map(([sid, secs]) => ({ name: name(Number(sid)), secs, pct: Math.round((secs / total) * 100) }))
  const ins = rec.insights
  const when = new Date(rec.created_at * 1000).toLocaleString(undefined, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', hour: 'numeric', minute: '2-digit' })

  return (
    <article className="minutes">
      <div className="minutes-bar no-print">
        <a className="back" href={`#/results/${rec.id}`}><Icon name="back" size={16} /> Back to the conversation</a>
        <span className="grow" />
        <a className="btn" href={api.minutesUrl(rec.id)} download><Icon name="download" size={16} />Markdown</a>
        <button className="btn primary" onClick={() => window.print()}><Icon name="print" size={16} />Print or save as PDF</button>
      </div>

      <header>
        <p className="m-kicker">Minutes</p>
        <h1>{rec.title}</h1>
        <p className="muted">{when}. {fmtLong(rec.duration)}.</p>
      </header>

      <section>
        <h2>People</h2>
        <table className="m-people">
          <tbody>
            {people.map((p) => (
              <tr key={p.name}><th scope="row">{p.name}</th><td>{p.pct}% of the talking</td><td className="muted">{fmtLong(p.secs)}</td></tr>
            ))}
          </tbody>
        </table>
      </section>

      {ins && (
        <section>
          <h2>Summary</h2>
          <p>{fill(ins.overview)}</p>
          {ins.decisions?.length > 0 && (<><h3>Decisions</h3><ul>{ins.decisions.map((d, i) => <li key={i}>{fill(d)}</li>)}</ul></>)}
        </section>
      )}

      {rec.tasks.length > 0 && (
        <section>
          <h2>Promises</h2>
          <ul className="m-tasks">
            {rec.tasks.map((t) => (
              <li key={t.id} className={t.done ? 'done' : ''}>
                <span className="m-box" aria-label={t.done ? 'Done' : 'Not done'}>{t.done ? '✓' : ''}</span>
                <span><b>{(t.owner_label || 'Someone').replace(/\?$/, '')}</b>: {t.text}{t.due ? ` (${due(t.due)})` : ''}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {ins?.people?.length > 0 && (
        <section>
          <h2>What each person said</h2>
          {ins.people.map((p, i) => (
            <div key={i} className="m-said"><h3>{fill(p.speaker)}</h3><ul>{p.points.map((pt, j) => <li key={j}>{fill(pt)}</li>)}</ul></div>
          ))}
        </section>
      )}

      <section>
        <h2>Transcript</h2>
        <ol className="m-lines">
          {rec.segments.map((s) => (
            <li key={s.id}>
              <span className="m-time">{fmtTime(s.start)}</span>
              <div><b>{name(s.speaker_id)}</b> {s.text || <i className="muted">[unclear]</i>}
                {s.translation && s.translation !== s.text && <p className="m-tr">{s.translation}</p>}</div>
            </li>
          ))}
        </ol>
      </section>
      <p className="muted small m-foot">Made with WhoSaid. Every line has a name on it, and the original audio is in the app.</p>
    </article>
  )
}
