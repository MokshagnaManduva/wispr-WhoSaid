import { useEffect, useRef, useState } from 'react'
import { api, playUrl, stopAudio } from './api.js'
import { aboutPromises, languageNamed, prompts } from './lang.js'
import { Icon, Mark, ThemeToggle } from './ui.jsx'
import { MicIcon, VoiceBar, useVoice } from './voice.jsx'
import { AskPanel } from './memory.jsx'
import { onMic, stopSpeaking } from './speech.js'
import { noteVisit } from './visited.js'
import Home from './screens/Home.jsx'
import NewConversation from './screens/NewConversation.jsx'
import Recording from './screens/Recording.jsx'
import Processing from './screens/Processing.jsx'
import NameSpeakers from './screens/NameSpeakers.jsx'
import Results from './screens/Results.jsx'
import People from './screens/People.jsx'
import Settings from './screens/Settings.jsx'
import Minutes from './screens/Minutes.jsx'
import Person from './screens/Person.jsx'
import Search from './screens/Search.jsx'
import Tasks from './screens/Tasks.jsx'
import Landing from './landing/Landing.jsx'

// Addresses are plain paths: /home, /results/12, /people/0/add; "/" is the front door (the landing page).
// The screens still write their links as href="#/results/12": the click handler below turns those into paths.
function parseHash() {
  const [name = '', id, extra] = window.location.pathname.replace(/^\/+/, '').split('/')
  return { name: name || 'welcome', id: id ? Number(id) : null, extra }
}

// An address in the old form (/#/results/12 from a bookmark, a calendar event or a shared text, or
// /results/3#/minutes/3 from a link opened in a new tab) becomes /results/12 without a reload.
function fromOldAddress() {
  const h = window.location.hash
  if (h.startsWith('#/')) window.history.replaceState(window.history.state, '', h.slice(1) + window.location.search)
}
fromOldAddress()

// Every change of screen inside the app: go() below, a link, Back and Forward. App() listens.
const ROUTE = 'whosaid-route'

// `replace` swaps the current history entry instead of adding one. The automatic hops (recording -> processing ->
// naming or the conversation) use it, so the browser's Back button goes to where the user was before, never to
// a screen that forwards again or, worse, starts a new recording by itself.
export function go(path, { replace = false } = {}) {
  if (path === 'record') recordWanted = Date.now()
  const to = `/${path}`
  if (to === window.location.pathname && !window.location.hash) return // already there (as an unchanged #/ address was)
  window.history[replace ? 'replaceState' : 'pushState'](null, '', to)
  window.dispatchEvent(new Event(ROUTE))
}

// When somebody last asked for a recording (a button, a link, "WhoSaid, start"). The address /record reached any
// other way inside the app (the browser's Forward or Back) goes Home instead of recording by itself.
let recordWanted = 0
document.addEventListener('click', (e) => {
  if (e.target.closest?.('a[href="#/record"]')) recordWanted = Date.now()
}, true)

// A plain click on an in-app link (href="#/...") moves to its path. Cmd/Ctrl/Shift-click, a middle click and
// target="_blank" are left to the browser: the new tab opens .../#/x, which fromOldAddress() turns into /x.
document.addEventListener('click', (e) => {
  if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
  const a = e.target.closest?.('a[href^="#/"]')
  if (!a || (a.target && a.target !== '_self') || a.hasAttribute('download')) return
  e.preventDefault()
  go(a.getAttribute('href').slice(2))
})

// The recording screen starts recording as soon as it opens. A page reload or a Back/Forward that lands on it
// must not start one behind the user's back: go Home instead (anything recorded is kept there, "Not sent yet").
try {
  const how = performance.getEntriesByType('navigation')[0]?.type
  if (/^\/record/.test(window.location.pathname) && (how === 'reload' || how === 'back_forward')) window.history.replaceState(null, '', '/home')
} catch { /* older browsers: keep the address */ }

// A rebuilt app is served under new file names, but a tab that is already open keeps running the files it
// loaded: the app moves between screens without loading the page again. So on a move to another screen (at most
// once a minute, and never into recording, processing or naming, where something is in progress) the page is
// asked for again, and if it names a different script the tab reloads itself.
const BUILD_FILE = /assets\/index-[\w-]+\.js/
let buildCheckedAt = 0
async function reloadIfRebuilt(screen) {
  if (['record', 'processing', 'name'].includes(screen) || Date.now() - buildCheckedAt < 60000) return
  buildCheckedAt = Date.now()
  try {
    const served = (await (await fetch('/', { cache: 'no-store' })).text()).match(BUILD_FILE)?.[0]
    const running = [...document.scripts].map((s) => s.src.match(BUILD_FILE)?.[0]).find(Boolean)
    if (!served || !running || served === running) return
    // Once per build: if a reload didn't bring the new script (a cache in between), don't loop.
    if (sessionStorage.getItem('whosaid.reloadedFor') === served) return
    sessionStorage.setItem('whosaid.reloadedFor', served)
    window.location.reload()
  } catch { /* no connection: carry on with what is loaded */ }
}

// What the voice bar suggests when idle (English, like the rest of the interface). "help" says the full list for
// the screen in the user's language (lang.js `help`).
const HINTS = {
  home: 'Say "start" to record, "demo" for a sample, "add a person" or "go to promises".',
  new: 'Say "start" to record now, or "go home" to go back.',
  record: 'Say "Note, stop" or tap Stop when you\'re done.',
  name: 'Answer "This is Ramesh", "Ye Ramesh hai" or "Idi Ramesh". Say "skip" if unsure.',
  results: 'Ask a question, like "Who said the demo was ready?", or say "help" for what else works here.',
  people: 'Say "add a person" to register a voice.',
  settings: 'Say "go home", "people" or "promises".',
  person: 'Ask about this person, like "What did they say about the test?"',
  search: 'Ask anything about your conversations, like "Who promised to send the report?"',
  tasks: 'Ask about your conversations, or say "go home".',
  processing: 'Working on it. I will tell you what I found.',
}
const helpFor = (p, name) => (p.help || {})[name] || p.help?.home || HINTS.home
// The first sentence of the help: what to offer when something wasn't understood.
const firstSentence = (s) => (String(s).match(/^.+?[.?।](?=\s|$)/u) || [s])[0]
// A reply said as the screen changes must come after the new screen has cleared the bar.
const afterNav = () => new Promise((r) => setTimeout(r, 80))

export default function App() {
  const [route, setRoute] = useState(parseHash)
  const [status, setStatus] = useState({ sarvam: false, demo: false })
  const voice = useVoice()
  const [asked, setAsked] = useState(null) // a question asked by voice outside the asking screens
  const askTicket = useRef(0)
  const navs = useRef(0)
  // The light in the top bar: on exactly while the microphone is open (a recording, a spoken command being
  // heard, hands-free listening), off the rest of the time.
  const [micOn, setMicOn] = useState(false)
  useEffect(() => onMic(setMicOn), [])
  const askOpen = useRef(false)

  useEffect(() => {
    let shown = window.location.pathname
    const onHash = (e) => {
      fromOldAddress() // somebody set location.hash = '#/x' (an old habit): the address becomes /x
      // Back/Forward between two places on one screen's address changes nothing; a hash already made a path is done.
      if (e.type !== ROUTE && window.location.pathname === shown) return
      if (parseHash().name === 'record' && Date.now() - recordWanted > 3000) window.history.replaceState(null, '', '/home')
      shown = window.location.pathname
      // A new screen starts clean: nothing heard or replied on the last one, no question left waiting. Done here,
      // before the new screen renders, so a question the new screen asks at once ("What's their name?") stays.
      voice.setReply(''); voice.clearHeard(); voice.clearExpect()
      navs.current += 1 // screens opened inside the app: "go back" never goes further back than these
      setRoute(parseHash())
    }
    const events = [ROUTE, 'popstate', 'hashchange']
    events.forEach((ev) => window.addEventListener(ev, onHash))
    return () => events.forEach((ev) => window.removeEventListener(ev, onHash))
  }, [])
  // What the server can do changes while the app is open (Sarvam out of credit, Wi-Fi gone): asked again on
  // coming back to Home, New conversation or Settings.
  useEffect(() => {
    if (!['home', 'new', 'settings', ''].includes(route.name) && status.limits) return
    api.status().then((st) => { setStatus(st); voice.noteStatus(st) }).catch(() => {})
  }, [route.name]) // eslint-disable-line react-hooks/exhaustive-deps

  // (The voice bar is cleared in onHash above.)
  useEffect(() => { closeAsk(); window.scrollTo(0, 0); reloadIfRebuilt(route.name) }, [route.name, route.id]) // eslint-disable-line
  // Opening a conversation's page counts as a visit: Home's "Recent conversations" shows the last ones opened.
  useEffect(() => { if (route.name === 'results' && route.id) noteVisit(route.id) }, [route.name, route.id])
  // The recording screen listens all the time itself (captions and "WhoSaid, stop"): one recogniser at a time.
  useEffect(() => { voice.setWakePaused(route.name === 'record' || route.name === 'welcome') }, [route.name]) // eslint-disable-line

  // ⌘K / Ctrl+K (or "/" when not typing) opens Search, like a command bar.
  useEffect(() => {
    const onKey = (e) => {
      const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable
      if (((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') || (e.key === '/' && !typing)) {
        e.preventDefault()
        if (parseHash().name === 'search') document.querySelector('.find input')?.focus()
        else go('search')
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const startDemo = async (demoId = 'clinic') => {
    const { id } = await api.loadDemo(demoId)
    go(`processing/${id}`)
  }

  // Navigating away closes the answer and stops its clip; the close button also stops the spoken answer.
  // (Not voice.cancelFlow: on navigation the new screen may already have started its own guided flow.)
  function closeAsk(byHand = false) {
    askTicket.current += 1 // a late answer to a closed question is dropped
    if (askOpen.current) { stopAudio(); if (byHand) stopSpeaking() }
    askOpen.current = false
    setAsked(null)
  }

  // "Sharma-ji ne deadline kab ki boli?" on any screen: answered across all conversations, shown with its lines in
  // the answer panel (the voice bar doesn't repeat it), spoken when replies are spoken, and the best clip played.
  const askEverything = async (question) => {
    const ticket = ++askTicket.current
    askOpen.current = true
    voice.setReply('')
    voice.clearHeard() // the panel shows the question as its title
    setAsked({ question, busy: true })
    try {
      const res = await api.askAll(question)
      if (askTicket.current !== ticket) return
      setAsked({ question, res })
      await voice.say(res.found ? res.answer : (p) => p.notFoundAll, { bar: false })
      const first = res.found && res.lines?.[0]
      // The clip plays when its ▶ is pressed, not by itself (eyes-free excepted).
      if (first && askTicket.current === ticket && voice.eyesFree) await playUrl(api.clipUrl(first.recording_id, first.start, first.end))
    } catch (e) {
      if (askTicket.current === ticket) setAsked({ question, error: e.message })
    }
  }

  const go2 = (where) => {
    if (where === 'addPerson') {
      // Already on the add screen (a second try): the address wouldn't change, so nothing would start.
      if (window.location.pathname === '/people/0/add') { go('people'); setTimeout(() => go('people/0/add'), 60) } else go('people/0/add')
      return
    }
    go({ people: 'people', promises: 'tasks', search: 'search', settings: 'settings', home: 'home' }[where])
  }

  // The commands every screen knows, questions about all conversations, and what nobody understood. The screen's
  // own handler has already had its turn (a question about the open conversation is answered there).
  voice.setGlobal(async (r, opts = {}) => {
    const p = prompts(voice.lang)
    const here = parseHash().name
    // While recording, only "stop" means anything (the recording screen handles it). Nothing else may navigate
    // away mid-recording or be answered aloud into the recording.
    if (here === 'record') { voice.setReply(helpFor(p, 'record')); return }
    switch (r.intent) {
      case 'help': await voice.say(helpFor(p, here)); return
      case 'start': if (here !== 'processing') go('record'); return
      case 'stop': await voice.say((q) => q.notRecording); return
      case 'demo': await startDemo(); return
      case 'back':
        // Back to where the user was; the first screen opened has nowhere to go back to but Home.
        // (A tab opened straight on this screen has another site, or nothing, behind it.)
        if (navs.current > 0 && here !== 'home') { navs.current -= 2; window.history.back() } else go('home')
        return
      case 'settings': {
        // "Switch to Telugu", "Hindi mein baat karo": the language is changed, and said so in that language.
        const code = languageNamed(r.text)
        go2('settings')
        if (code && code !== voice.lang) { voice.setLang(code); await afterNav(); await voice.say(['en-IN', 'hi-IN', 'te-IN'].includes(code) ? prompts(code).langSet : 'Okay.') }
        return
      }
      case 'addPerson': case 'people': case 'search': case 'home': go2(r.intent); return
      case 'promises':
        go('tasks')
        if (aboutPromises(r.text) && /\?|^\W*(are|is|any|what|which|kya|ఏ)/i.test(r.text)) { await afterNav(); await voice.say((q) => q.promisesHere) }
        return
      case 'cancel': stopSpeaking(); stopAudio(); voice.setReply(''); return
      case 'repeat': if (voice.reply) await voice.say(voice.reply); return
      case 'ask': {
        const question = r.question || r.text
        // "Are there any promises in the other conversations?": the list of promises answers that best.
        if (aboutPromises(question)) {
          go('tasks')
          await afterNav()
          await voice.say((q) => q.promisesHere)
          return
        }
        await askEverything(question)
        return
      }
      default:
        // Not understood (or an answer with no question waiting). Through the wake word: let it go quietly.
        if (opts.wake) return
        await voice.say(`${p.notUnderstood} ${firstSentence(helpFor(p, here))} ${p.moreHelp}`)
    }
  })

  let screen
  switch (route.name) {
    case 'new': screen = <NewConversation status={status} />; break
    case 'record': screen = <Recording />; break
    case 'processing': screen = <Processing id={route.id} />; break
    case 'name': screen = <NameSpeakers id={route.id} auto={route.extra === 'auto'} />; break
    case 'results': screen = <Results id={route.id} focus={Number(route.extra) || null} status={status} />; break
    case 'person': screen = <Person id={route.id} />; break
    case 'minutes': screen = <Minutes id={route.id} />; break
    case 'search': screen = <Search />; break
    case 'tasks': screen = <Tasks status={status} />; break
    case 'people': screen = <People startAdding={route.extra === 'add' || route.extra === 'me'} asMe={route.extra === 'me'} />; break
    case 'settings': screen = <Settings status={status} />; break
    default: screen = <Home status={status} onDemo={startDemo} />
  }

  if (route.name === 'welcome') return <Landing onDemo={startDemo} />

  // Record is a tab of its own (13 Dec): it opens New conversation, and stays lit while a recording runs.
  const section = route.name === 'person' ? 'people' : ['new', 'record'].includes(route.name) ? 'new'
    : ['people', 'settings', 'search', 'tasks'].includes(route.name) ? route.name : 'home'
  const nav = [
    ['home', 'Conversations', 'list'],
    ['new', 'Record', 'mic'],
    ['people', 'People', 'people'],
    ['tasks', 'Promises', 'tasks'],
    ['search', 'Search', 'search'],
  ]
  const recording = route.name === 'record'

  return (
    <div className={`shell ${recording ? 'is-recording' : ''}`}>
      <header className="topbar">
        <a href="#/" className="brand" aria-label="WhoSaid, back to the front page"><Mark size={28} /><span className="brand-name">WhoSaid</span></a>

        {/* One nav, two places: along the top bar on wide screens, a tab bar at the bottom on phones. */}
        <nav className="mainnav" aria-label="Sections">
          {nav.map(([name, label, icon]) => (
            <a key={name} href={name === 'new' && recording ? '#/record' : `#/${name}`} className={`nav-${name} ${section === name ? 'on' : ''}`} aria-current={section === name ? 'page' : undefined}>
              <Icon name={icon} size={19} /><span>{label}</span>
              {name === 'search' && <kbd aria-hidden="true">⌘K</kbd>}
            </a>
          ))}
        </nav>

        <div className="top-actions">
          {/* Only while a recording runs: the red "Recording" pill, back to it. (Starting one is the Record tab.) */}
          {recording && (
            <a href="#/record" className="rec-link live"><span className="rec-dot" aria-hidden="true" />Recording</a>
          )}
          {/* The green microphone light was taken out of the bar (13 Dec, asked for): the ear button and the voice
              bar already show when the app is listening. The state stays in the page, unseen, for the tests. */}
          <span className="mic-dot" hidden data-mic={micOn ? 'on' : 'off'} />
          {/* The always-on microphone: with it on, WhoSaid listens on every screen (Settings decides whether a
              sentence must start with "Note"; "WhoSaid" works too). Eyes-free includes it. */}
          <button type="button" className={`theme-btn alwayson ${voice.handsFree || voice.eyesFree ? 'on' : ''}`}
            aria-pressed={voice.handsFree || voice.eyesFree} disabled={!voice.canRecognize || voice.eyesFree}
            onClick={() => voice.setHandsFree(!voice.handsFree)}
            aria-label={voice.handsFree || voice.eyesFree ? 'Always-on microphone: on. Turn it off' : 'Always-on microphone: off. Turn it on'}
            title={!voice.canRecognize ? 'The always-on microphone needs Chrome, Edge or Safari'
              : voice.handsFree || voice.eyesFree ? `Always-on microphone is on${voice.wakeWord ? ': say “Note, …”' : ': just say it'}. Click to turn it off.`
                : 'Turn the always-on microphone on: say commands and questions without tapping'}>
            <Icon name="ear" size={18} />
          </button>
          <ThemeToggle />
          <a href="#/settings" className={`theme-btn ${section === 'settings' ? 'on' : ''}`} aria-label="Settings"
            aria-current={section === 'settings' ? 'page' : undefined}><Icon name="settings" size={18} /></a>
        </div>
      </header>

      <main className={`content screen-${route.name}`}>{screen}</main>
      <AskPanel asked={asked} onClose={() => closeAsk(true)} />
      <VoiceBar hint={HINTS[route.name]} />
    </div>
  )
}
