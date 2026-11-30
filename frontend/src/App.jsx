import { useEffect, useState } from 'react'
import { api } from './api.js'
import { setAi, smartIntent } from './understand.js'
import { FullAppOnly, Icon, ThemeToggle } from './ui.jsx'
import { MicIcon, VoiceBar, useVoice } from './voice.jsx'
import Home from './screens/Home.jsx'
import Recording from './screens/Recording.jsx'
import Processing from './screens/Processing.jsx'
import NameSpeakers from './screens/NameSpeakers.jsx'
import Results from './screens/Results.jsx'
import People from './screens/People.jsx'
import Settings from './screens/Settings.jsx'

function parseHash() {
  const [name = 'home', id, extra] = window.location.hash.replace(/^#\/?/, '').split('/')
  return { name: name || 'home', id: id ? Number(id) : null, extra }
}

export function go(path) {
  window.location.hash = `#/${path}`
}

const HINTS = {
  home: 'Say "start" to record, "demo" for a sample, or "add a person".',
  record: 'Say "WhoSaid, stop" or tap Stop when you\'re done.',
  name: 'Answer "This is Ramesh", "Ye Ramesh hai" or "Idi Ramesh". Say "skip" if unsure.',
  results: 'Ask a question, like "Who will book the test?" or say "send this to Ramesh".',
  people: 'Say "add a person" to register a voice.',
  settings: 'Pick the language you speak.',
}

export default function App() {
  const [route, setRoute] = useState(parseHash)
  const [status, setStatus] = useState({ sarvam: false, demo: false })
  const [recs, setRecs] = useState([])
  const [people, setPeople] = useState([])
  const voice = useVoice()

  // The sidebar's recent list and counts refresh whenever the screen changes.
  useEffect(() => {
    api.recordings().then(setRecs).catch(() => {})
    api.people().then(setPeople).catch(() => {})
  }, [route.name, route.id])

  useEffect(() => {
    const onHash = () => setRoute(parseHash())
    window.addEventListener('hashchange', onHash)
    api.status().then((s) => { setStatus(s); setAi(s.claude) }).catch(() => {})
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  useEffect(() => { voice.setReply(''); window.scrollTo(0, 0) }, [route.name, route.id]) // eslint-disable-line

  const startDemo = async (demoId = 'clinic') => {
    const { id } = await api.loadDemo(demoId)
    go(`processing/${id}`)
  }

  // Commands that work on every screen.
  voice.setGlobal(async (text) => {
    const intent = await smartIntent(text)
    if (intent === 'start') go('record')
    else if (intent === 'addPerson') go('people/0/add')
    else if (intent === 'demo') await startDemo()
    else if (intent === 'people') go('people')
    else if (intent === 'settings') go('settings')
    else if (intent === 'home') go('home')
    else await voice.say('Sorry, I can do: start, demo, add a person, people or settings.')
  })

  let screen
  switch (route.name) {
    case 'record': screen = api.static ? <FullAppOnly what="Recording" /> : <Recording />; break
    case 'processing': screen = <Processing id={route.id} />; break
    case 'name': screen = <NameSpeakers id={route.id} auto={route.extra === 'auto'} />; break
    case 'results': screen = <Results id={route.id} status={status} />; break
    case 'people': screen = <People startAdding={route.extra === 'add'} />; break
    case 'settings': screen = <Settings status={status} />; break
    default: screen = <Home status={status} onDemo={startDemo} />
  }

  const section = ['people', 'settings'].includes(route.name) ? route.name : 'home'
  const nav = [
    ['home', 'Conversations', 'list', recs.length],
    ['people', 'People', 'people', people.length],
    ['settings', 'Settings', 'settings'],
  ]

  return (
    <div className="shell">
      <aside className="rail" aria-label="WhoSaid">
        <div className="rail-brand">
          <a href="#/home" aria-label="WhoSaid home"><span className="logo" aria-hidden="true">◐</span> WhoSaid</a>
          <ThemeToggle />
        </div>

        <a href="#/record" className={`btn primary rail-record ${route.name === 'record' ? 'live' : ''}`}>
          <MicIcon size={18} /> {route.name === 'record' ? 'Recording…' : api.static ? 'Record (full app)' : 'Record'}
        </a>

        <nav className="rail-nav">
          {nav.filter(([name]) => name !== 'settings').map(([name, label, icon, count]) => (
            <a key={name} href={`#/${name}`} className={section === name ? 'on' : ''}
              aria-current={section === name ? 'page' : undefined}>
              <Icon name={icon} /> {label}
              {count > 0 && <span className="count">{count}</span>}
            </a>
          ))}
        </nav>

        <div className="rail-sec">Recent</div>
        <div className="rail-recent">
          {recs.length === 0 && <p className="muted small" style={{ padding: '0 10px' }}>Nothing yet.</p>}
          {recs.slice(0, 6).map((r) => (
            <a key={r.id} href={r.status === 'processing' ? `#/processing/${r.id}` : `#/results/${r.id}`}
              className={route.id === r.id ? 'on' : ''}>
              <span className="dots">{(r.colors || []).slice(0, 3).map((c, i) => <i key={i} style={{ '--c': `var(--spk-${c % 12})` }} />)}
                {!(r.colors || []).length && <i style={{ '--c': 'var(--border)' }} />}</span>
              <span>{r.title}</span>
            </a>
          ))}
        </div>

        <div className="rail-foot">
          <a href="#/settings" className={section === 'settings' ? 'on' : ''}><Icon name="settings" /> Settings</a>
          <span className={`key-pill ${status.sarvam || status.claude ? 'on' : ''}`}
            title="Sarvam: speech-to-text. Claude: summaries, answers, translation, voice commands.">
            {[status.sarvam && 'Sarvam', status.claude && 'Claude'].filter(Boolean).join(' + ') || (status.static ? 'Online demo' : 'Keys not set')}</span>
        </div>
      </aside>

      <div className="workspace">
        <header className="mtop">
          <a href="#/home" className="brand" aria-label="WhoSaid home"><span className="logo" aria-hidden="true">◐</span> WhoSaid</a>
          <div className="row">
            <nav className="pills">
              {nav.map(([name, label]) => (
                <a key={name} href={`#/${name}`} className={section === name ? 'on' : ''}>{name === 'home' ? 'Home' : label}</a>
              ))}
            </nav>
            <ThemeToggle />
          </div>
        </header>
        <main className={`content screen-${route.name}`}>{screen}</main>
      </div>
      <VoiceBar hint={HINTS[route.name]} />
    </div>
  )
}
