// The visit report for a conversation at a clinic or hospital (backend/app/report.py, POST /api/recordings/:id/report).
// Separate from the summary on purpose: it is written only when someone asks, and nothing else reads it.
//   rec.report        the report, once written
//   rec.report_offer  'suggest' (the words read like a clinic visit: offered in a card), 'quiet' (one small line),
//                     or null (it can't be written: no words, or no model and not the clinic demo)
// Every item shown was checked against a transcript line on the server. The page shows it as a plain report:
// headings and lists, with no links into the recording (13 Dec: asked for; the first version had a play button
// on every item).
import { useState } from 'react'
import { api } from './api.js'
import { fillTags } from './lang.js'
import { Icon } from './ui.jsx'

const SECTIONS = [
  ['reason', 'Why they came'],
  ['doctor_said', 'What the doctor said'],
  ['medicines', 'Medicines'],
  ['tests', 'Tests'],
  ['advice', 'Advice'],
  ['follow_up', 'Follow-up'],
  ['warning_signs', 'Call or come at once if'],
  ['unclear', 'To ask the doctor'],
]

const medicineLine = (m) => [m.name || 'Name not said', m.dose, m.when, m.how_long && `for ${m.how_long.replace(/^for /i, '')}`]
  .filter(Boolean).join(' · ')

const whoWasThere = (rep, speakers) => (rep.people || [])
  .map((p) => `${fillTags(p.speaker, speakers)}${p.role && p.role !== 'other' ? ` (${p.role})` : ''}`).join(', ')

// The report as plain text, for copying or WhatsApp.
export function reportText(rec, speakers) {
  const rep = rec.report
  const day = new Date(rec.created_at * 1000).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
  const out = [`Visit report: ${rec.title} (${day})`]
  if (rep.visit) out.push(fillTags(rep.visit, speakers))
  const who = whoWasThere(rep, speakers)
  if (who) out.push(`Who was there: ${who}`)
  for (const [key, title] of SECTIONS) {
    const items = rep[key] || []
    if (!items.length) continue
    out.push('', `${title}:`, ...items.map((it) => `• ${key === 'medicines' ? medicineLine(it) : fillTags(it.text, speakers)}`))
  }
  if (rep.not_confirmed?.length) {
    out.push('', 'Said, but not confirmed (listen to the recording):', ...rep.not_confirmed.map((n) => `• “${n.quote}”`))
  }
  out.push('', 'From WhoSaid: a record of what was said in the conversation, not a medical record or medical advice.')
  return out.join('\n')
}

export default function VisitReport({ rec, speakers, status, onChange }) {
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [copied, setCopied] = useState(false)
  const rep = rec.report
  const offer = rec.report_offer

  const write = async (ai = false) => {
    setBusy(true)
    setMessage('')
    try {
      const res = await api.report(rec.id, ai)
      if (res.error) setMessage(res.error)
      else await onChange()
    } catch (e) { setMessage(e.message) } finally { setBusy(false) }
  }

  const copy = async () => {
    try { await navigator.clipboard.writeText(reportText(rec, speakers)); setCopied(true); setTimeout(() => setCopied(false), 2000) }
    catch { setMessage('Copying isn’t allowed in this browser.') }
  }

  if (!rep) {
    if (busy) return <section className="card report busy" aria-live="polite"><h2>Visit report</h2><p className="small shimmer thinking">Writing the report and checking each item against its line…</p></section>
    if (!offer) return null
    if (offer === 'quiet') {
      return (
        <p className="report-offer muted small">
          Was this a clinic or hospital visit? <button className="link" onClick={() => write()}>Write a visit report</button>
          {message && <span role="status"> {message}</span>}
        </p>
      )
    }
    return (
      <section className="card report">
        <h2>Visit report</h2>
        <p>This reads like a visit to a doctor. A visit report sets out why they came, what the doctor said, medicines, tests, advice and when to call.</p>
        <button className="btn" onClick={() => write()}><Icon name="doc" size={16} />Write a visit report</button>
        {message && <p className="muted small report-msg" role="status">{message}</p>}
      </section>
    )
  }

  const who = whoWasThere(rep, speakers)
  const shown = SECTIONS.filter(([key]) => rep[key]?.length)
  return (
    <section className={`card report ${busy ? 'busy' : ''}`}>
      <div className="row spread report-head">
        <h2>Visit report</h2>
        <div className="row">
          <button className="btn small" onClick={copy}><Icon name="copy" size={14} />{copied ? 'Copied' : 'Copy'}</button>
          <a className="btn small" href={`https://wa.me/?text=${encodeURIComponent(reportText(rec, speakers))}`} target="_blank" rel="noopener noreferrer">
            <Icon name="whatsapp" size={14} />WhatsApp</a>
        </div>
      </div>
      {rep.visit && <p className="report-visit">{fillTags(rep.visit, speakers)}</p>}
      {who && <p className="muted small">Who was there: {who}</p>}

      <div className="report-grid">
        {shown.map(([key, title]) => (
          <div key={key} className={`report-sec ${key}`}>
            <h3>{title}</h3>
            <ul>
              {rep[key].map((it, i) => (
                <li key={i}>{key === 'medicines' ? medicineLine(it) : fillTags(it.text, speakers)}
                  {it.numbers_unchecked && <small className="muted"> (the numbers could not be checked against the words: listen to the recording)</small>}</li>
              ))}
            </ul>
          </div>
        ))}
        {rep.not_confirmed?.length > 0 && (
          <div className="report-sec not-confirmed">
            <h3>Said, but not confirmed</h3>
            <p className="muted small">What was read from these words could not be checked against them, so only the words are shown. Listen to the recording to be sure.</p>
            <ul>
              {rep.not_confirmed.map((n, i) => <li key={i}>“{n.quote}”</li>)}
            </ul>
          </div>
        )}
      </div>

      <div className="row spread local-note">
        <span className="muted small">
          A record of what was said in this conversation, not a medical record or medical advice.{' '}
          {rep.source === 'demo' ? 'This demo’s report came with it.' : 'Each item was checked against the words of the conversation.'}
        </span>
        {status.llm && <button className="btn small" onClick={() => write(true)} disabled={busy}>
          {busy ? 'Writing…' : rep.source === 'demo' ? 'Write it again with AI' : 'Write it again'}</button>}
      </div>
      {message && <p className="muted small report-msg" role="status">{message}</p>}
    </section>
  )
}
