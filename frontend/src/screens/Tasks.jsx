// Every promise from every conversation, grouped by who made it: the ones you made first, under "Promised by
// you", then a line, then everyone else's under "Promised by others" (13 Dec).
import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { TaskList, PersonLink } from '../memory.jsx'
import { WhoAreYou, useMe } from '../me.jsx'

export default function Tasks({ status }) {
  const [show, setShow] = useState('open') // open | done | all
  const [tasks, setTasks] = useState(null)
  const [error, setError] = useState('')
  const [meState, reloadMe] = useMe()

  const reloadTasks = () => api.tasks(show === 'all' ? undefined : show === 'done').then(setTasks).catch((e) => setError(e.message))
  useEffect(() => {
    setTasks(null)
    reloadTasks()
  }, [show]) // eslint-disable-line react-hooks/exhaustive-deps

  const groups = []
  for (const t of tasks || []) {
    // A named person is one group across all conversations; an unnamed voice ("Speaker 2") only means
    // someone within its own conversation, so it gets a group per conversation.
    const key = t.owner_person_id ? `p${t.owner_person_id}` : t.owner_speaker_id ? `s${t.owner_speaker_id}` : 'none'
    let g = groups.find((x) => x.key === key)
    const name = t.by_me ? `You (${t.owner_label.replace(/\?$/, '')})` : t.owner_person_id ? t.owner_label.replace(/\?$/, '')
      : t.owner_speaker_id ? `${t.owner_label.replace(/\?$/, '')} in ${t.title}` : 'Not sure who'
    if (!g) groups.push(g = { key, personId: t.owner_person_id, name, tasks: [] })
    g.tasks.push(t)
  }
  // Your own promises first, then the most promises; "Not sure who" last.
  const yours = (g) => g.tasks.some((t) => t.by_me)
  groups.sort((a, b) => yours(b) - yours(a) || (a.key === 'none') - (b.key === 'none') || b.tasks.length - a.tasks.length)
  // Two parts, each under its own heading. The headings need to know who "you" are (the main user): until that
  // is set there is one list with no headings, as before.
  const mine = groups.filter(yours)
  const others = groups.filter((g) => !yours(g))
  const count = (gs) => gs.reduce((n, g) => n + g.tasks.length, 0)
  const split = !!meState?.me && groups.length > 0
  const cards = (gs) => (
    <div className="task-groups">
      {gs.map((g) => (
        <section key={g.key} className="card">
          <h2><PersonLink id={g.personId}>{g.name}</PersonLink> <span className="muted small">{g.tasks.length}</span></h2>
          <TaskList tasks={g.tasks} showConversation />
        </section>
      ))}
    </div>
  )
  const none = show === 'done' ? 'None ticked off yet.' : show === 'open' ? 'Nothing to do.' : 'None yet.'

  return (
    <div className="tasks-page">
      <header className="row spread">
        <div>
          <h1>Promises</h1>
          <p className="muted">Who agreed to do what, from every conversation. Tick them off when they're done.</p>
        </div>
        <div className="seg" role="group" aria-label="Which promises">
          {[['open', 'To do'], ['done', 'Done'], ['all', 'All']].map(([k, label]) => (
            <button key={k} className={show === k ? 'on' : ''} aria-pressed={show === k} onClick={() => setShow(k)}>{label}</button>
          ))}
        </div>
      </header>
      {meState && (meState.me ? (
        <section className="card mine-bar">
          <p className="grow">
            <b>You are {meState.me.name}.</b>{' '}
            {meState.me.dated_promises
              ? `${meState.me.dated_promises} open promise${meState.me.dated_promises === 1 ? '' : 's'} made by you or to you ${meState.me.dated_promises === 1 ? 'has' : 'have'} a clear date. Each event keeps the words it came from and a link back to the clip.`
              : 'None of the promises made by you or to you has a clear date yet. Promises without one stay here, never guessed into your calendar.'}
          </p>
          {meState.me.dated_promises > 0 && (
            <a className="btn small primary" href={api.myTasksIcsUrl} download>Add all my promises to calendar</a>
          )}
        </section>
      ) : <WhoAreYou state={meState} onChange={() => { reloadMe(); reloadTasks() }} />)}
      {error && <div className="error">{error}</div>}
      {!tasks && !error && <div className="spinner" />}
      {tasks?.length === 0 && (
        <p className="muted empty">
          {show === 'open' ? 'Nothing to do. ' : show === 'done' ? 'Nothing ticked off yet. ' : ''}
          Promises come from conversation summaries{status.llm ? '' : ' (add a Claude or Sarvam key to make summaries; the doctor visit demo has one ready)'}.
        </p>
      )}
      {split ? (
        <>
          <div className="task-part" role="group" aria-labelledby="by-you">
            <h2 id="by-you" className="part-h">Promised by you <span className="muted small">{count(mine)}</span></h2>
            {mine.length > 0 ? cards(mine) : <p className="muted">{none}</p>}
          </div>
          <hr className="part-rule" />
          <div className="task-part" role="group" aria-labelledby="by-others">
            <h2 id="by-others" className="part-h">Promised by others <span className="muted small">{count(others)}</span></h2>
            {others.length > 0 ? cards(others) : <p className="muted">{none}</p>}
          </div>
        </>
      ) : cards(groups)}
    </div>
  )
}
