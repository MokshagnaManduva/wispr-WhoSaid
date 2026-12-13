import { useEffect, useState } from 'react'
import { api, pickVoice, pickedVoice, setSpeakSpeed, speakSpeed } from '../api.js'
import { LANGUAGES, prompts } from '../lang.js'
import { YouSettings } from '../me.jsx'
import { canRecognize } from '../speech.js'
import { useVoice } from '../voice.jsx'
import { useWhisper } from '../whisper.js'

const standalone = () => window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone

function Install() {
  const [offer, setOffer] = useState(() => window.__whosaidInstall || null)
  const [installed, setInstalled] = useState(standalone)
  useEffect(() => {
    const update = () => { setOffer(window.__whosaidInstall || null); setInstalled(standalone()) }
    window.addEventListener('whosaid-installable', update)
    return () => window.removeEventListener('whosaid-installable', update)
  }, [])
  const install = async () => {
    offer.prompt()
    await offer.userChoice.catch(() => null)
    window.__whosaidInstall = null
    setOffer(null)
    setInstalled(standalone())
  }
  return (
    <section>
      <h2>Install the app</h2>
      {installed ? <p className="muted">You're using the installed app.</p> : (
        <>
          <p className="muted">Put WhoSaid on your home screen or dock, in its own window, with shortcuts to Record,
            Search and Promises. Its screens open even without a connection; conversations stay on this server.</p>
          {offer ? <button className="btn primary" onClick={install}>Install WhoSaid</button> : (
            <p className="small muted">In Chrome or Edge, use the install button in the address bar. On an iPhone, open
              it in Safari and choose Share, then Add to Home Screen. A phone needs the app on an https address
              (see the README).</p>
          )}
        </>
      )}
    </section>
  )
}

export default function Settings({ status }) {
  // Sarvam set but not answering (no credit, or no internet): what it powers runs on this computer instead.
  const down = !!status.sarvam && (status.sarvam_state === 'refused' || status.sarvam_state === 'unreachable')
  const sarvamOnlyDown = down && !status.claude
  const v = useVoice()
  const speakMode = v.canSpeak ? v.speakMode : 'off'
  const [whisperOn, setWhisperOn] = useWhisper()
  const [voices, setVoices] = useState([])
  const [voice, setVoice] = useState(pickedVoice())
  const [speed, setSpeed] = useState(speakSpeed() ?? 1)
  useEffect(() => { api.voices().then((r) => setVoices(r['en-IN'] || [])).catch(() => {}) }, [])
  return (
    <div className="stack">
      <h1>Settings</h1>

      <section>
        <h2>Your language</h2>
        <p className="muted">WhoSaid listens to your commands and answers in this language. Conversations themselves
          can mix any languages.</p>
        <div className="lang-grid">
          {LANGUAGES.map((l) => (
            <button key={l.code} className={`btn ${v.lang === l.code ? 'primary' : ''}`}
              onClick={() => { v.setLang(l.code); v.say(prompts(l.code).askHint) }}>{l.name}</button>
          ))}
        </div>
      </section>

      <YouSettings />

      <section>
        <h2>Spoken replies</h2>
        <p className="muted">Off by default: WhoSaid shows its questions, confirmations and answers on screen. It can
          also say them out loud in your language ("I found 3 voices. Let's name them."), with Sarvam's Indian
          voices, and it waits until it has finished speaking before it listens or records.</p>
        {!v.canSpeak && <p className="muted">Needs a Sarvam key; until then replies are shown on screen.</p>}
        <div className="seg" role="group" aria-label="Spoken replies">
          {[['off', 'Off'], ['reply', 'When I speak to it'], ['on', 'Always']].map(([mode, label]) => (
            <button key={mode} className={speakMode === mode ? 'on' : ''} aria-pressed={speakMode === mode}
              disabled={!v.canSpeak} onClick={() => v.setSpeakMode(mode)}>{label}</button>
          ))}
        </div>
        <p className="muted small">{{
          off: 'Replies are shown on screen only.',
          reply: 'It answers a voice with a voice: aloud for two minutes after you say something to it, silent while you only tap.',
          on: 'Every reply is spoken.',
        }[speakMode]}</p>
        {v.canSpeak && <p><button className="btn small"
          onClick={() => v.say((p) => p.speakTest, { force: true })}>Hear a sample</button></p>}
        {/* How fast it speaks, 1 to 2 times the usual pace (13 Dec: asked for). Let go of the slider to hear it. */}
        {v.canSpeak && (
          <p>
            <label className="small" htmlFor="speed-pick">Speaking speed: <b>{speed.toFixed(2)}×</b> </label>
            <input id="speed-pick" type="range" min="1" max="2" step="0.05" value={speed} style={{ verticalAlign: 'middle', width: 220 }}
              onChange={(e) => { const x = Number(e.target.value); setSpeed(x); setSpeakSpeed(x) }}
              onMouseUp={() => v.say((p) => p.speakTest, { force: true })}
              onTouchEnd={() => v.say((p) => p.speakTest, { force: true })}
              onKeyUp={() => v.say((p) => p.speakTest, { force: true })} />
            <span className="small muted"> 1× is the usual pace. It applies to everything the app says.</span>
          </p>
        )}
        {/* The voice, for English (13 Dec: asked for). The other languages have one voice each for now. */}
        {v.canSpeak && voices.length > 0 && (
          <p>
            <label className="small" htmlFor="voice-pick">Voice (for English) </label>
            <select id="voice-pick" value={voice} onChange={(e) => {
              setVoice(e.target.value); pickVoice(e.target.value)
              v.say(prompts('en-IN').speakTest, { force: true }) // hear it at once
            }}>
              {voices.map((x, i) => <option key={x.id} value={i === 0 ? '' : x.id}>{x.name} ({x.style}){i === 0 ? ', the usual one' : ''}</option>)}
            </select>
          </p>
        )}
      </section>

      <section>
        <h2>Always-on microphone</h2>
        <p className="muted">The ear button at the top, beside the light and dark switch, keeps the microphone on
          on every screen, so you can say “go to promises”, “start” or a question without tapping. It is paused
          while a conversation is being recorded. Ordinary talk that is not a command or a question is ignored.</p>
        <label className="toggle">
          <input type="checkbox" checked={v.handsFree || v.eyesFree} disabled={!v.canRecognize || v.eyesFree}
            onChange={(e) => v.setHandsFree(e.target.checked)} />
          {v.canRecognize ? 'Keep the microphone on' : 'Keep the microphone on (needs Chrome, Edge or Safari)'}
        </label>
        <label className="toggle">
          <input type="checkbox" checked={v.wakeWord} onChange={(e) => v.setWakeWord(e.target.checked)} />
          <span>Only act when I say <b>“Note”</b> first (“Note, go to promises”). Off: just say it.</span>
        </label>
      </section>

      {/* Its own section (13 Dec): under "Always-on microphone" it was not found. */}
      <section>
        <h2>Tell me who this is</h2>
        <p className="muted">While you record, when someone says their name and you have spoken with them before,
          WhoSaid shows and says who they are and what you talked about. Best with earphones, so the room does not
          hear it. The same switch is on the recording screen.</p>
        <label className="toggle">
          <input type="checkbox" checked={whisperOn} onChange={(e) => setWhisperOn(e.target.checked)} />
          Tell me who people are while I record
        </label>
      </section>

      <section>
        <h2>Eyes-free</h2>
        <p className="muted">For anyone who would rather not read the screen. Say “Note, start”, talk, and say
          “Note, stop”. WhoSaid then tells you how many voices it found, asks who each new voice is, reads out the
          summary and the promises, and answers your questions aloud until you say “stop”.</p>
        <label className="toggle">
          <input type="checkbox" checked={v.eyesFree} disabled={!v.canSpeak}
            onChange={(e) => v.setEyesFree(e.target.checked)} />
          {v.canSpeak ? 'Carry on by voice after every recording' : 'Carry on by voice after every recording (needs a Sarvam key for the voice)'}
        </label>
      </section>

      <section>
        <h2>What your keys turn on</h2>
        <p className="muted">Keys go in the <code>.env</code> file next to <code>docker-compose.yml</code>
          (copy <code>.env.example</code>), then restart with <code>docker compose up -d</code>.</p>
        {down && status.sarvam_note && <div className="note">{status.sarvam_note}</div>}
        <table className="keys">
          <thead><tr><th scope="col">Feature</th><th scope="col">Needs</th><th scope="col">Here</th></tr></thead>
          <tbody>
            {[
              ['Telling voices apart, naming them, saved voices', 'Nothing: runs on this computer', true, 'On'],
              ['Demos, search, promises, minutes, person pages', 'Nothing', true, 'On'],
              ...(down ? [['Sarvam right now', 'Credit on the Sarvam key, and the internet', false,
                status.sarvam_state === 'refused' ? 'No credit: running on this computer' : 'Not reachable: running on this computer']] : []),
              ['Voice commands', 'Chrome, Edge or Safari (other browsers: a Sarvam key)', canRecognize || status.sarvam,
                canRecognize ? 'On (browser)' : status.sarvam ? 'On (Sarvam)' : 'Off'],
              ['Turning new recordings into text', 'Sarvam key; without one, or with no internet, a rougher model on this computer (Hindi, Telugu and English)',
                status.sarvam || status.offline_stt, status.sarvam && !down ? 'On (Sarvam)' : status.offline_stt ? 'On (this computer)' : 'Off'],
              ['Spoken replies and voice notes', 'Sarvam key', status.sarvam && !down, status.sarvam ? (down ? 'Paused' : 'On') : 'Off'],
              ['Summaries, promises, answers', 'Claude key or Sarvam key', status.llm && !sarvamOnlyDown,
                status.claude ? 'On (Claude)' : status.sarvam ? (down ? 'Built from the words; full answers paused' : 'On (Sarvam)') : 'Keyword answers only'],
              ['Translation into English', 'Claude key or Sarvam key; without one, or with no internet, a rougher model on this computer',
                status.llm || status.offline_translate,
                status.claude ? 'On (Claude)' : status.sarvam && !down ? 'On (Sarvam)' : status.offline_translate ? 'On (this computer)' : 'Off'],
              ['Understanding freely worded commands and names', 'Claude key or Sarvam key (otherwise built-in phrases)', status.llm && !sarvamOnlyDown,
                status.claude ? 'On (Claude)' : status.sarvam && !down ? 'On (Sarvam)' : 'Built-in phrases'],
            ].map(([what, needs, on, label]) => (
              <tr key={what}><td>{what}</td><td className="muted">{needs}</td>
                <td><span className={`status ${on ? 'ok' : 'warn'}`}>{label}</span></td></tr>
            ))}
          </tbody>
        </table>
      </section>

      <Install />

      <section>
        <h2>Privacy</h2>
        <ul>
          <li>Recording is shown clearly on screen while it runs.</li>
          <li>Only a voiceprint (a list of numbers) is kept for each saved voice, never the recording.</li>
          <li>A voice is saved only after that person says “I agree”. Naming someone without it keeps just the name.</li>
          <li>Delete any person or conversation at any time. Deleting a person erases their voice from every conversation.</li>
          <li>Promises reach your calendar only when you tap Add to calendar: it opens Google Calendar with the event filled in,
            or an .ics file for your phone's Calendar. WhoSaid has no access to your calendar.</li>
          <li>Voice separation runs on this server. Audio goes to Sarvam AI only for transcription, and only when a key is set.
            Spoken replies send the reply text (not your audio) to Sarvam.</li>
          <li>Voice commands, and the live captions while recording, are recognised by your browser. Chrome does
            this on Google's servers.</li>
          <li>With a Claude key, transcript text (never audio) goes to Anthropic for summaries, answers and translation, and short voice commands are sent there to be understood.</li>
        </ul>
      </section>
    </div>
  )
}
