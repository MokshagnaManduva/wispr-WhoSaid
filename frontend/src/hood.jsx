// "How this was worked out": what WhoSaid's own code decided for this conversation, step by step, with the
// numbers it decided on. Counts and timings come from rec.diag (saved by the pipeline); recordings made before
// that was kept show what can still be worked out from their voices and lines.
import { fmtLong } from './lang.js'

const LOW_CONFIDENCE = 0.55
const two = (n) => (Math.round(n * 100) / 100).toFixed(2)
const secs = (n) => (n >= 10 ? `${Math.round(n)} s` : n >= 1 ? `${Math.round(n * 10) / 10} s` : n >= 0.01 ? `${two(n)} s` : 'under 0.01 s')
// Synthetic or studio audio has almost no background, which reads as an absurd number: cap what is shown.
const db = (n) => (n > 40 ? 'over 40 dB' : `${n} dB`)
const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

const WHERE = { local: 'This computer', internet: 'Internet', bundled: 'Demo text', none: 'Not done' }

// A thin scale with tick marks at the thresholds and a marker at the measured value.
function Meter({ value, max, ticks = [], color }) {
  const at = (x) => `${Math.max(0, Math.min(100, (x / max) * 100))}%`
  return (
    <span className="hood-meter" aria-hidden="true">
      <i style={{ width: at(value), background: color }} />
      {ticks.map((t) => <b key={t} style={{ left: at(t) }} />)}
    </span>
  )
}

function Step({ n, title, where, children }) {
  return (
    <div className="hood-step">
      <div className="hood-step-head">
        <span className="mono muted">{n}</span>
        <h3>{title}</h3>
        <span className={`hood-where ${where}`}>{WHERE[where]}</span>
      </div>
      {children}
    </div>
  )
}

function verdict(s, maybe) {
  const score = s.match_score > 0 ? two(s.match_score) : null
  if (s.status === 'known') return `${score} · saved voice, named automatically`
  if (s.status === 'maybe') return `${score} · not sure, so it asks first`
  if (s.status === 'named') return score ? `${score} to the closest saved voice · new voice, named by you` : 'new voice, named by you'
  if (s.status === 'skipped') return 'left unnamed'
  return score ? `${score} to the closest saved voice · below ${two(maybe)}, so a new voice` : 'no saved voice to compare with · a new voice'
}

// Why Sarvam did not write the words (diag.stt_down, set by pipeline._transcribe_all).
export function whyNotSarvam(d) {
  if (d?.stt_down === 'refused') return 'Sarvam turned the key down (a wrong key, or no credit left)'
  if (d?.stt_down === 'failing') return 'Sarvam wasn’t answering (a very slow connection, or too many requests)'
  if (d?.stt_unreachable) return 'the internet couldn’t be reached'
  return 'no speech-to-text key is set'
}

export default function UnderTheHood({ rec, speakers, segments, status, color }) {
  const d = rec.diag || {}
  const th = status?.thresholds || {}
  const auto = th.auto ?? 0.75
  const maybe = th.maybe ?? 0.65
  const noisyAt = th.noisy_snr_db ?? 14
  const lines = segments.filter((s) => s.text)
  const failed = segments.filter((s) => s.stt_failed).length
  const unsure = segments.filter((s) => s.confidence != null && s.confidence < LOW_CONFIDENCE).length
  const overlapMoments = d.overlap_moments ?? segments.reduce((n, s) => n + (s.overlaps?.length || 0), 0)
  const words = d.words || (rec.is_demo ? 'demo' : lines.length ? 'sarvam' : 'none')
  const localWords = segments.filter((s) => s.text && s.stt_offline).length // written on this computer
  const offline = segments.filter((s) => s.translation && s.translation_offline).length
  const translated = segments.filter((s) => s.translation).length
  const byService = translated - offline
  const ins = rec.insights && !rec.insights.error ? rec.insights : null
  const promises = rec.tasks?.length ?? ins?.tasks?.length ?? 0
  const langs = [...new Set(lines.map((s) => (s.language || '').split('-')[0]).filter(Boolean))]
  const t = d.seconds
  const speed = t && d.audio_seconds ? d.audio_seconds / Math.max(t.voices + t.names, 0.01) : null

  const brief = [
    `${plural(speakers.length, 'voice')}${d.windows ? ` from ${d.windows} voiceprints` : ''}`,
    rec.snr_db != null ? `${rec.noisy ? 'noisy' : 'quiet'} room, ${db(rec.snr_db)}` : null,
    t ? `voices and names in ${secs(t.voices + t.names)}` : null,
  ].filter(Boolean)

  const local = ['hearing', 'telling voices apart', 'naming', localWords ? 'words' : null, offline ? 'translation' : null, ins?.source === 'local' ? 'summary' : null].filter(Boolean)
  const net = [words === 'sarvam' && lines.length > localWords ? 'words' : null, byService && !rec.is_demo ? 'translation' : null, ins && ins.source !== 'local' && ins.source !== 'demo' ? 'summary' : null].filter(Boolean)

  return (
    <details className="hood">
      <summary>
        <span className="hood-title">How this was worked out</span>
        <span className="hood-brief mono">{brief.join(' · ')}</span>
      </summary>

      <div className="hood-steps">
        <Step n="1" title="Hear" where="local">
          {d.speech_seconds != null && (
            <p><b>{fmtLong(d.speech_seconds)}</b> of speech found in {fmtLong(rec.duration)} of audio{d.speech_regions ? `, in ${plural(d.speech_regions, 'stretch', 'stretches')}` : ''}.</p>
          )}
          {rec.snr_db != null ? (
            <>
              <p>Room: speech is <b>{db(rec.snr_db)}</b> above the background, so <b>{rec.noisy ? 'noisy' : 'quiet'}</b>.</p>
              <Meter value={rec.snr_db} max={40} ticks={[noisyAt]} />
              <p className="muted small">Below {noisyAt} dB the room counts as noisy and voices are grouped a different way.</p>
            </>
          ) : <p className="muted small">The room was not measured for this recording.</p>}
        </Step>

        <Step n="2" title="Tell voices apart" where="local">
          {d.windows != null && (
            <p><b className="mono">{d.windows}</b> voiceprints, each from {d.window_seconds || 1.5} s of speech (overlapping), grouped into <b>{plural(speakers.length, 'voice')}</b>.</p>
          )}
          {d.windows == null && <p><b>{plural(speakers.length, 'voice')}</b> found.</p>}
          {d.method && (
            <p className="muted small">{d.method === 'ward'
              ? `Noisy room: grouped by merge cost, stopping at ${d.threshold}.`
              : `Prints more alike than ${two(d.threshold)} count as one voice.`}
              {d.runs > 1 ? ` ${d.runs} passes.` : ''}</p>
          )}
          {d.split === 'one_to_two' && <p className="small">One voice was found at first. A stricter pass split it in two, and each has a real share of the speech, so the split was kept.</p>}
          {d.split === 'extra_voice' && <p className="small">A stricter pass found one more voice. Each voice still has at least 15% of the speech, so it was kept.</p>}
          {d.dropped_background > 0 && <p className="small">{plural(d.dropped_background, 'background voice')} with under 5% of the speech left out.</p>}
          {overlapMoments > 0 && <p className="small"><b className="mono">{overlapMoments}</b> {overlapMoments === 1 ? 'moment' : 'moments'} marked where two people talk at once.</p>}
          {d.overlap === 'on' && overlapMoments === 0 && <p className="muted small">Checked for two people talking at once: none found.</p>}
          {d.overlap === 'off_noisy' && <p className="muted small">Talking-at-once check skipped: in a noisy room it mistakes the background for a second speaker.</p>}
        </Step>

        <Step n="3" title="Put names on them" where="local">
          <ul className="hood-names">
            {speakers.map((s) => (
              <li key={s.id}>
                <span className="hood-name"><i style={{ background: color(s.id) }} />{s.label}</span>
                {s.match_score > 0 && <Meter value={s.match_score} max={1} ticks={[maybe, auto]} color={color(s.id)} />}
                <span className="muted small">{verdict(s, maybe)}</span>
              </li>
            ))}
          </ul>
          <p className="muted small">
            {d.saved_voices === 0 ? 'Nobody\'s voice was saved yet, so every voice is new. Once a voice is saved, a match of '
              : d.saved_voices != null ? `Compared with ${plural(d.saved_voices, 'saved voice')}. A match of ` : 'A match of '}
            {two(auto)} or more names the voice, {two(maybe)} or more asks first, anything lower is a new voice.</p>
        </Step>

        <Step n="4" title="Write the words" where={localWords && localWords >= lines.length ? 'local' : words === 'sarvam' ? 'internet' : words === 'demo' ? 'bundled' : 'none'}>
          <p><b className="mono">{lines.length}</b> of {plural(segments.length, 'turn')} have words{langs.length ? ` (${langs.join(', ')})` : ''}.</p>
          {localWords > 0 && (
            <p className="small"><b className="mono">{localWords}</b> {localWords === 1 ? 'turn' : 'turns'} written on this computer{d.local_model ? ` by ${d.local_model}` : ''}{d.local_language ? ` (${d.local_language})` : ''},
              because {whyNotSarvam(d)}.
              {d.local_unsure > 0 ? ` ${plural(d.local_unsure, 'turn')} it wasn’t sure of ${d.local_unsure === 1 ? 'was' : 'were'} left without words, not guessed.` : ''}</p>
          )}
          {d.local_skipped === 'noisy' && lines.length === 0 && (
            <p className="small">The room was too noisy to write the words on this computer without getting them wrong, so none were written.</p>
          )}
          {d.local_skipped === 'language' && lines.length === 0 && (
            <p className="small">The words on this computer work for Hindi, Telugu and English. This sounded like another language, so nothing was written rather than guessed.</p>
          )}
          {d.local_english > 0 && d.local_language !== 'en-IN' && (
            <p className="small"><b className="mono">{d.local_english}</b> {d.local_english === 1 ? 'turn sounded' : 'turns sounded'} English, so {d.local_english === 1 ? 'it was' : 'they were'} written by the English model.</p>
          )}
          {d.local_unsure_language > 0 && (
            <p className="small">{plural(d.local_unsure_language, 'turn')} sounded partly English but not clearly, so {d.local_unsure_language === 1 ? 'it was' : 'they were'} left without words, not written in the wrong letters.</p>
          )}
          <p className="muted small">{localWords > 0 && localWords >= lines.length ? 'Sarvam writes them again when it can be reached.'
            : words === 'sarvam' ? `Speech-to-text by Sarvam${d.stt_model ? ` (${d.stt_model})` : ''}, one turn at a time.`
            : words === 'demo' ? 'A demo: the words are its human transcript, fitted to the turns found above.'
              : 'No speech-to-text key, so this recording has voices and names but no words.'}</p>
          {failed > 0 && !localWords && <p className="small">{d.stt_unreachable
            ? `It stopped asking Sarvam after the first tries, because ${whyNotSarvam(d)}: ${plural(failed, 'turn')} can be tried again.`
            : `${plural(failed, 'turn')} failed after 3 tries and can be tried again.`}</p>}
          {unsure > 0 && <p className="small">{plural(unsure, 'turn')} shown faded: the voice match was under {LOW_CONFIDENCE}.</p>}
        </Step>

        <Step n="5" title="English" where={offline ? 'local' : translated && !rec.is_demo ? 'internet' : translated ? 'bundled' : 'none'}>
          {translated === 0 && <p className="muted small">{lines.length ? 'Not translated yet. Press English above the transcript.' : 'Nothing to translate: this recording has no words yet.'}</p>}
          {offline > 0 && <p><b className="mono">{offline}</b> {offline === 1 ? 'line' : 'lines'} translated on this computer, with no internet. A service does them again when one can be reached.</p>}
          {byService > 0 && <p><b className="mono">{byService}</b> {byService === 1 ? 'line' : 'lines'} {rec.is_demo ? 'came translated with the demo.' : 'translated by a service.'}</p>}
        </Step>

        <Step n="6" title="Summary and promises" where={!ins ? 'none' : ins.source === 'local' ? 'local' : ins.source === 'demo' ? 'bundled' : 'internet'}>
          {!ins && <p className="muted small">{lines.length ? 'Not made yet. Press Summarise above.' : 'Nothing to summarise: this recording has no words yet.'}</p>}
          {ins?.source === 'local' && (
            <>
              <p><b className="mono">{promises}</b> {promises === 1 ? 'promise' : 'promises'} and <b className="mono">{ins.decisions?.length || 0}</b> {ins.decisions?.length === 1 ? 'agreement' : 'agreements'} picked out by rules on this computer, with no language model.</p>
              <p className="muted small">A promise is a line where someone says they will do something (“I will…”, “…karunga”, “…చేస్తాను”). It gets a date only when the line names one clear day. An agreement is a line with a number, a day or money in it that another voice says yes to straight after. Everything shown is a count or a quote.</p>
            </>
          )}
          {ins && ins.source !== 'local' && ins.source !== 'demo' && (
            <p><b className="mono">{promises}</b> {promises === 1 ? 'promise' : 'promises'}. Written by {ins.source === 'claude' ? 'Claude' : 'Sarvam’s language model'} from the named transcript. Dates are checked again before they can reach a calendar.</p>
          )}
          {ins?.source === 'demo' && <p className="muted small">A demo: its summary came with it.</p>}
        </Step>
      </div>

      <p className="hood-foot small">
        {t && <span className="mono">Voices {secs(t.voices)} · names {secs(t.names)}{t.words > 0.05 ? ` · words ${secs(t.words)}` : ''} · {secs(t.total)} in all for {fmtLong(d.audio_seconds)} of audio{speed >= 1.5 ? ` · voices and names ${Math.round(speed)}× faster than real time` : ''}</span>}
        <span>On this computer: {local.join(', ')}. Over the internet: {net.length ? net.join(', ') : 'nothing'}.</span>
        {!rec.diag && <span className="muted">Recorded before these details were kept, so counts and timings are missing.</span>}
      </p>
    </details>
  )
}
