import { LANGUAGES, prompts } from '../lang.js'
import { canRecognize, hasVoiceFor } from '../speech.js'
import { useVoice } from '../voice.jsx'

export default function Settings({ status }) {
  const v = useVoice()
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
        {!hasVoiceFor(v.lang) && (
          <p className="small muted">This device has no {v.lang} voice, so spoken replies use English.</p>
        )}
      </section>

      <section>
        <h2>Status</h2>
        <ul className="status">
          <li><b>Voice separation and naming:</b> on (runs locally, no key needed)</li>
          <li><b>Voice commands:</b> {canRecognize ? 'on (browser speech recognition)' : status.sarvam ? 'on (Sarvam)' : 'use Chrome, Edge or Safari, or set a Sarvam key'}</li>
          <li><b>Transcription of recordings:</b> {status.sarvam ? 'on (Sarvam AI)' : 'key not set'}</li>
          <li><b>Summaries, answers, translation:</b> {status.claude ? 'on (Claude)' : status.sarvam ? 'on (Sarvam AI)' : 'key not set'}</li>
          <li><b>Understanding freely worded commands and names:</b> {status.claude ? 'on (Claude)' : 'built-in keyword rules (add a Claude key for smarter understanding)'}</li>
        </ul>
      </section>

      <section>
        <h2>Privacy</h2>
        <ul>
          <li>Recording is announced aloud and shown on screen while it runs.</li>
          <li>A voice is saved only after that person says “I agree”. Only a voiceprint (a list of numbers) is kept.</li>
          <li>Delete any person or conversation at any time.</li>
          <li>Voice separation runs on this server. Audio goes to Sarvam AI only for transcription, and only when a key is set.</li>
          <li>With a Claude key, transcript text (never audio) goes to Anthropic for summaries, answers and translation, and short voice commands are sent there to be understood.</li>
        </ul>
      </section>
    </div>
  )
}
