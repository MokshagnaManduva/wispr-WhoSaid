// One person across every conversation: how much they talked, where, what they said, what they promised.
import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { fmtDay, fmtLong, speakerColor } from '../lang.js'
import { AskAll, LineCard, TaskList, personColor } from '../memory.jsx'
import { Icon, Voiceprint, initials } from '../ui.jsx'

const LANG_NAMES = { hi: 'Hindi', te: 'Telugu', en: 'English', ta: 'Tamil', kn: 'Kannada', ml: 'Malayalam', mr: 'Marathi', bn: 'Bengali', gu: 'Gujarati', pa: 'Punjabi', od: 'Odia', ur: 'Urdu' }

// "today, 5:36 pm" / "yesterday, 9:02 am" / "on 3 Dec"
function savedWhen(ts) {
  const d = fmtDay(ts)
  return /^(Today|Yesterday)/.test(d) ? d[0].toLowerCase() + d.slice(1) : `on ${d}`
}

export default function Person({ id }) {
  const [p, setP] = useState(null)
  const [error, setError] = useState('')
  const [renaming, setRenaming] = useState(null) // the name being corrected ("Fix spelling")
  const [renameError, setRenameError] = useState('')
  useEffect(() => { setP(null); api.person(id).then(setP).catch((e) => setError(e.message)) }, [id])
  // "This is me": the main user (one at a time). Their promises, and promises made to them, are marked "You".
  const setOwner = async (pid) => {
    try { await api.setMe(pid); setP(await api.person(id)) } catch (e) { setError(e.message) }
  }

  // Fixes the name in every conversation; summaries follow because they store speaker tags, not names.
  const saveName = async () => {
    const name = (renaming || '').trim()
    if (!name || name === p.name) { setRenaming(null); return }
    try { await api.renamePerson(p.id, name); setRenaming(null); setRenameError(''); setP(await api.person(id)) } catch (e) { setRenameError(e.message) }
  }

  if (error) return <div className="error">{error}</div>
  if (!p) return <div className="spinner" />

  const langs = p.languages.map((l) => LANG_NAMES[l.slice(0, 2)] || l)
  const open = p.tasks.filter((t) => !t.done)
  // Recent lines, grouped by conversation (newest conversation first).
  const groups = []
  for (const ln of p.lines) {
    let g = groups.find((x) => x.recording_id === ln.recording_id)
    if (!g) groups.push(g = { recording_id: ln.recording_id, title: ln.title, created_at: ln.created_at, lines: [] })
    if (g.lines.length < 4) g.lines.push(ln)
  }

  return (
    <div className="person">
      <a className="back" href="#/people"><Icon name="back" size={16} /> People</a>
      <header className="p-head" style={{ '--c': personColor(p.id) }}>
        <Voiceprint name={p.name} color={p.id % 12} size={132} ticks={64} draw>{initials(p.name)}</Voiceprint>
        <div className="grow">
          {renaming !== null ? (
            <form className="rename" onSubmit={(e) => { e.preventDefault(); saveName() }}>
              <input value={renaming} onChange={(e) => { setRenaming(e.target.value); setRenameError('') }} autoFocus maxLength={60}
                aria-label="Correct spelling of the name" onKeyDown={(e) => e.key === 'Escape' && setRenaming(null)} />
              <button className="btn primary" type="submit">Save</button>
              <button className="btn" type="button" onClick={() => { setRenaming(null); setRenameError('') }}>Cancel</button>
            </form>
          ) : (
            <h1>
              <button className="title-btn" onClick={() => setRenaming(p.name)} title="Fix spelling (changes it in every conversation)">
                {p.name}<Icon name="pencil" size={16} /></button>
              {p.is_owner && <span className="you-tag">you</span>}
            </h1>
          )}
          {renameError && <div className="error">{renameError}</div>}
          <p className="muted">
            {p.voice_saved
              ? `Voice saved${p.consent_at ? ` ${savedWhen(p.consent_at)}` : ''} (${p.samples} sample${p.samples === 1 ? '' : 's'}). Named automatically in new conversations.`
              : 'Named by you. Their voice isn\'t saved, so name them again in new conversations (or save their voice when naming).'}
            {langs.length ? ` Speaks ${langs.join(' and ')}.` : ''}
          </p>
          <p className="row small">
            {p.is_owner
              ? <>This is you: your promises can go into your calendar. <button className="btn small" onClick={() => setOwner(null)}>Not me</button></>
              : <button className="btn small" onClick={() => setOwner(p.id)}>This is me</button>}
          </p>
        </div>
        <dl className="p-stats">
          <div><dt>Conversations</dt><dd>{p.conversations}</dd></div>
          <div><dt>Talking</dt><dd>{fmtLong(p.talk_seconds)}</dd></div>
          <div><dt>Open promises</dt><dd>{open.length}</dd></div>
        </dl>
      </header>

      <div className="p-grid">
        <AskAll personId={p.id} voice title={`Ask about ${p.name}`} placeholder={`What did ${p.name} say about…`}
          hint={`Searches everything ${p.name} said, in every conversation.`} />
        <section className="card">
          <h2>Promises</h2>
          <TaskList tasks={p.tasks} showConversation empty={`${p.name} hasn't promised anything yet.`} />
        </section>
      </div>

      <section className="card">
        <h2>Conversations</h2>
        {p.conversation_list.length === 0 && <p className="muted small">Not in any conversation yet.</p>}
        <ul className="p-convs">
          {p.conversation_list.map((c) => {
            const share = Math.round((c.seconds / Math.max(1, c.duration)) * 100)
            return (
              <li key={c.id}>
                <a href={`#/results/${c.id}`} style={{ '--c': speakerColor(c.color) }}>
                  <span className="grow ellipsis"><b>{c.title}</b><span className="muted small"> {fmtDay(c.created_at)}</span></span>
                  <span className="bar" title={`${p.name} talked for ${share}% of it`}><i style={{ width: `${Math.min(100, share)}%` }} /></span>
                  <span className="muted small nowrap">{fmtLong(c.seconds)}, {c.lines} line{c.lines === 1 ? '' : 's'}</span>
                </a>
              </li>
            )
          })}
        </ul>
      </section>

      {groups.length > 0 && (
        <section className="said">
          <h2>What {p.name} said lately</h2>
          {groups.map((g) => (
            <div key={g.recording_id} className="said-group">
              <h3><a href={`#/results/${g.recording_id}`}>{g.title}</a> <span className="muted small">{fmtDay(g.created_at)}</span></h3>
              <ul className="mlines">{g.lines.map((ln) => <LineCard key={ln.id} line={ln} />)}</ul>
            </div>
          ))}
        </section>
      )}
    </div>
  )
}
