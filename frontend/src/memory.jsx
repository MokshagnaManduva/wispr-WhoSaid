// Pieces shared by the memory screens (Person, Search, Promises) and the conversation page.
import { useState } from 'react'
import { api, playUrl } from './api.js'
import { aboutPromises, fmtDay, fmtTime, speakerColor } from './lang.js'
import { CalendarLink, fmtDue } from './me.jsx'
import { Icon } from './ui.jsx'
import { MicIcon, useVoice, useVoiceHandler } from './voice.jsx'

// People have no fixed colour of their own (a voice's colour is per conversation); use a steady one.
export const personColor = (id) => speakerColor((id || 0) % 12)

// Search snippets mark matches with \x01 … \x02.
export function Hl({ text }) {
  if (!text) return null
  return text.split('\x01').map((part, i) => {
    if (i === 0) return part
    const [hit, rest] = part.split('\x02')
    return <span key={i}><mark>{hit}</mark>{rest}</span>
  })
}

export function PersonLink({ id, children, className = '' }) {
  return id ? <a className={`person-link ${className}`} href={`#/person/${id}`}>{children}</a> : <span className={className}>{children}</span>
}

// Promises with a round checkbox. Ticking is saved at once; the list keeps its order so nothing jumps.
export function TaskList({ tasks, showConversation = false, empty = 'No promises.', onProof }) {
  const [done, setDone] = useState({})
  const [just, setJust] = useState(null) // the task ticked a moment ago gets the tick animation
  const [error, setError] = useState('')
  if (!tasks?.length) return <p className="muted small">{empty}</p>
  const toggle = async (t) => {
    const next = !(done[t.id] ?? t.done)
    setDone((d) => ({ ...d, [t.id]: next }))
    setJust(next ? t.id : null)
    try { await api.setTask(t.id, next); setError('') } catch (e) { setDone((d) => ({ ...d, [t.id]: !next })); setError(e.message) }
  }
  return (
    <>
      <ul className="tasks">
        {tasks.map((t) => {
          const isDone = !!(done[t.id] ?? t.done)
          const owner = t.by_me ? 'You' : t.owner_label ? t.owner_label.replace(/\?$/, '') : 'Someone'
          const to = t.to_me ? 'to you' : t.to_label ? `to ${t.to_label.replace(/\?$/, '')}` : ''
          return (
            <li key={t.id} className={`task ${isDone ? 'done' : ''} ${just === t.id && isDone ? 'just' : ''}`} style={{ '--c': t.owner_label ? speakerColor(t.owner_color) : 'var(--muted)' }}>
              <button className="box" role="checkbox" aria-checked={isDone} onClick={() => toggle(t)}
                aria-label={`${isDone ? 'Done' : 'Not done'}: ${t.text}`}>{isDone && <Icon name="check" size={12} />}</button>
              <div className="t-body">
                <div className="t-text"><span>{t.text}</span></div>
                <div className="t-meta">
                  <PersonLink id={t.owner_person_id} className="owner">{owner}</PersonLink>
                  {to && <span className={t.to_me ? 'to-you' : ''}>{to}</span>}
                  {t.due && <span>{t.due}</span>}
                  {t.due_date && <span className="due-date" title="Worked out from the day of the conversation">{fmtDue(t)}</span>}
                  {!isDone && <CalendarLink task={t} />}
                  {onProof && t.line_id && <button className="link proof-link" onClick={() => onProof(t)}>Send proof</button>}
                  {showConversation && <a href={`#/results/${t.recording_id}`}>{t.title}, {fmtDay(t.recorded_at)}</a>}
                </div>
              </div>
            </li>
          )
        })}
      </ul>
      {error && <p className="error small">{error}</p>}
    </>
  )
}

// One line from some conversation: who, when, the words, play, open. `source` adds which conversation it is from.
export function LineCard({ line, hl = false, source = false }) {
  const who = (line.label || 'Someone').replace(/\?$/, '')
  return (
    <li className="mline" style={{ '--c': speakerColor(line.color) }}>
      <div className="line-head">
        <PersonLink id={line.person_id} className="who">{who}</PersonLink>
        <span className="when">{fmtTime(line.start)}</span>
        {source && line.title && <a className="when" href={`#/results/${line.recording_id}/${line.id}`}>{line.title}, {fmtDay(line.created_at)}</a>}
      </div>
      <p className="orig">{hl ? <Hl text={line.text_hl} /> : line.text}</p>
      {(hl ? line.translation_hl : line.translation) && (
        <p className="tr">{hl ? <Hl text={line.translation_hl} /> : line.translation}</p>
      )}
      <div className="mline-btns">
        <button className="pbtn" onClick={() => playUrl(api.clipUrl(line.recording_id, line.start, line.end))}
          aria-label={`Play what ${who} said at ${fmtTime(line.start)}`}><Icon name="play" size={12} /></button>
        <a className="pbtn" href={`#/results/${line.recording_id}/${line.id}`} aria-label="Open this line in its conversation"
          title="Open in the conversation"><Icon name="chev" size={14} /></a>
      </div>
    </li>
  )
}

// The answer to a question asked by voice on any screen (App.jsx): the answer, then the lines it comes from,
// each with ▶ and a link into its conversation. Floats above the voice bar; closes on navigation.
export function AskPanel({ asked, onClose }) {
  if (!asked) return null
  const { question, busy, res, error } = asked
  return (
    <section className={`card ask ask-panel ${busy ? 'busy' : ''}`} role="region" aria-label="Answer from your conversations" aria-live="polite">
      <div className="ask-panel-head">
        <h2>“{question}”</h2>
        <button className="pbtn" onClick={onClose} aria-label="Close the answer"><Icon name="close" size={14} /></button>
      </div>
      {busy && <p className="small shimmer thinking">Looking through your conversations…</p>}
      {error && <p className="error small">{error}</p>}
      {res && (
        <div className={`answer ${res.found ? '' : 'none'}`}>
          <p>{res.found ? res.answer : 'I couldn\'t find that in your conversations.'}</p>
          {res.source === 'keywords' && <div className="small muted">{res.fallback
            ? 'The answering service couldn’t be reached, so these are the lines that match your words best.'
            : 'Matched by keywords. Add a Claude or Sarvam key for full answers.'}</div>}
        </div>
      )}
      {res?.found && res.lines?.length > 0 && (
        <ul className="mlines">{res.lines.map((l) => <LineCard key={l.id} line={l} source />)}</ul>
      )}
    </section>
  )
}

// Ask a question about every conversation, or one person's. Answers cite the lines they come from.
export function AskAll({ personId, title, placeholder, voice = false, hint }) {
  const v = useVoice()
  const [question, setQuestion] = useState('')
  const [asking, setAsking] = useState(false)
  const [answer, setAnswer] = useState(null)
  const [error, setError] = useState('')

  const ask = async (q) => {
    q = (q || '').trim()
    if (!q) return
    setQuestion(q)
    setAsking(true)
    setError('')
    try {
      const res = await api.askAll(q, personId)
      setAnswer(res)
      setAsking(false) // the answer is in; reading it out and playing the clip shouldn't block the next question
      v.clearHeard()
      await v.say(res.found ? res.answer : (p) => p.notFoundAll, { bar: false }) // the card shows it
      const first = res.lines?.[0]
      // The clip plays when its ▶ is pressed, not by itself (eyes-free excepted: nobody is looking at the screen).
      if (first && v.eyesFree) await playUrl(api.clipUrl(first.recording_id, first.start, first.end))
    } catch (e) {
      setError(e.message)
    } finally {
      setAsking(false)
    }
  }

  // On screens that are about asking (Search, a person's page), a question goes to this box. Commands every
  // screen knows, and questions about the list of promises, go on to the app-wide handler.
  useVoiceHandler(async (r) => {
    const q = r.question || r.text
    if (!voice || r.intent !== 'ask' || aboutPromises(q)) return false
    await ask(q)
    return true
  })

  return (
    <section className={`card ask ${asking ? 'busy' : ''}`}>
      <h2>{title}</h2>
      <form className="ask-row" onSubmit={(e) => { e.preventDefault(); ask(question) }}>
        <button type="button" className="mic-small" onClick={async () => { const q = await v.listen(); if (q) await ask(q) }}
          aria-label="Ask by voice"><MicIcon size={18} /></button>
        <input value={question} onChange={(e) => setQuestion(e.target.value)} placeholder={placeholder} aria-label="Question" />
        <button className="btn primary" type="submit" disabled={asking || !question.trim()}>{asking ? '…' : 'Ask'}</button>
      </form>
      {error && <p className="error small">{error}</p>}
      {asking && <p className="small shimmer thinking">Looking through your conversations…</p>}
      {answer && !asking && (
        <div className={`answer ${answer.found ? '' : 'none'}`}>
          <p>{answer.found ? answer.answer : 'I couldn\'t find that in your conversations.'}</p>
          {answer.lines?.length > 0 && (
            <ul className="cites">
              {answer.lines.map((l) => (
                <li key={l.id}>
                  <button className="btn small" onClick={() => playUrl(api.clipUrl(l.recording_id, l.start, l.end))}>
                    <Icon name="play" size={12} />{(l.label || 'Someone').replace(/\?$/, '')}, {fmtTime(l.start)}</button>
                  <a href={`#/results/${l.recording_id}/${l.id}`}>{l.title}, {fmtDay(l.created_at)}</a>
                </li>
              ))}
            </ul>
          )}
          {answer.source === 'keywords' && <div className="small muted">{answer.fallback
            ? 'The answering service couldn’t be reached, so these are the lines that match your words best.'
            : 'Matched by keywords. Add a Claude or Sarvam key for full answers.'}</div>}
        </div>
      )}
      {!answer && hint && <p className="small muted hint">{hint}</p>}
    </section>
  )
}
