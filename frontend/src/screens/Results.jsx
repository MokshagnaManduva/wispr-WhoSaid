// The conversation page (Lanes design): title → audio player with a speaker timeline →
// a row with Ask, Summary, Promises and Who spoke → the transcript, one lane per speaker.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, stopAudio } from '../api.js'
import { go } from '../App.jsx'
import { fixNameByVoice } from '../fixname.js'
import ShareMenu from '../share.jsx'
import ClipBar from '../clip.jsx'
import UnderTheHood, { whyNotSarvam } from '../hood.jsx'
import VisitReport from '../report.jsx'
import { aboutOtherConversations, aboutPromises, fillTags, speakerColor, fmtLong, fmtTime, isNo, isStop, norm, prompts, spell } from '../lang.js'
import { playSpeech } from '../speech.js'
import { Avatar, Icon } from '../ui.jsx'
import { downloadText, toSrt } from '../subtitles.js'
import { MicIcon, useVoice, useVoiceHandler } from '../voice.jsx'
import { understand } from '../understand.js'
import { PersonLink, TaskList } from '../memory.jsx'

const LOW_CONFIDENCE = 0.55
const MAX_LANES = 5 // more speakers than this and the lanes get too narrow: show a list instead
const BARS = 180
const SPEEDS = [1, 1.25, 1.5, 2]

const speakerIdOf = (tag) => Number((String(tag || '').match(/S(\d+)/) || [])[1]) || null

export default function Results({ id, focus, status }) {
  const v = useVoice()
  const [rec, setRec] = useState(null)
  const [peaks, setPeaks] = useState(null)
  const [view, setView] = useState('original') // original | english
  const [layout, setLayout] = useState(null) // lanes | list (null = automatic)
  const [hidden, setHidden] = useState([]) // speaker ids filtered out
  const [answer, setAnswer] = useState(null)
  const [question, setQuestion] = useState('')
  const [asking, setAsking] = useState(false)
  const [highlight, setHighlight] = useState([])
  const [tools, setTools] = useState(null) // segment id whose tools (edit, change speaker) are open
  const [draft, setDraft] = useState(null) // { id, text } while editing a line's words
  const [renaming, setRenaming] = useState(null)
  const [slice, setSlice] = useState(null) // { a, b }: the run of lines being sent as a clip
  const [sure, setSure] = useState(false) // Delete asks once before it removes the conversation
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [waLink, setWaLink] = useState(null) // { url, to }: WhatsApp is ready, one tap opens it

  const load = useCallback(() => api.recording(id).then(setRec).catch((e) => setError(e.message)), [id])
  // The voices on this page, for understanding "Speaker 2 is Ramesh" and "this isn't Ramesh".
  useEffect(() => { if (rec?.speakers) v.setContext({ speakers: rec.speakers.map((s) => s.label) }) }, [rec]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => v.setContext(null), []) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    setRec(null) // never show the previous conversation under a new address
    setError('')
    load()
    setPeaks(null)
    api.peaks(id).then((p) => setPeaks(p.peaks)).catch(() => setPeaks([]))
    return () => stopAudio()
  }, [id, load])
  useEffect(() => { if (rec?.status === 'processing') go(`processing/${id}`, { replace: true }) }, [rec, id])
  // Missing lines being written down (POST /transcribe sets `stage` on a ready recording): refresh until done,
  // so the lines fill in as they arrive.
  useEffect(() => {
    if (rec?.status !== 'ready' || !rec.stage) return
    const t = setTimeout(load, 1500)
    return () => clearTimeout(t)
  }, [rec, load])
  // Opened from search or a person page (#/results/:id/:line): highlight that line and bring it into view.
  const focused = useRef(null)
  useEffect(() => {
    if (!rec || !focus || focused.current === `${id}/${focus}`) return
    focused.current = `${id}/${focus}`
    setHighlight([focus])
    setTimeout(() => document.getElementById(`seg-${focus}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' }), 50)
  }, [rec, focus, id])

  const speakers = rec?.speakers || []
  const segments = rec?.segments || []
  const byId = Object.fromEntries(speakers.map((s) => [s.id, s]))
  const color = (sid) => speakerColor(byId[sid]?.color)
  const ins = rec?.insights
  const duration = rec?.duration || 1

  // ---- player ------------------------------------------------------------
  const player = usePlayer(id, segments, duration)

  // ---- asking --------------------------------------------------------------
  const ask = async (q) => {
    q = (q || '').trim()
    if (!q) return
    setQuestion(q)
    setAsking(true)
    setError('')
    try {
      const res = await api.ask(id, q)
      const text = fillTags(res.answer, speakers)
      setAnswer({ ...res, text })
      setAsking(false) // the answer is in; reading it out and playing the clip shouldn't block the next question
      setHighlight(res.line_ids || [])
      // The page stays on the answer (13 Dec: it used to jump down to the line and play it). The lines it rests on
      // are marked in the transcript; "Play the original" goes there and plays them.
      // The answer card shows it; the voice bar doesn't repeat it (it only speaks it, when replies are spoken).
      v.clearHeard()
      setTimeout(() => document.querySelector('.answer')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }), 50)
      await v.say(res.found ? text : (p) => p.notFound, { bar: false })
      // Eyes-free (nobody is looking at the screen) still hears the proof straight away.
      if (res.clip && v.eyesFree) await player.playRange(res.clip.start, res.clip.end)
    } catch (e) {
      setError(e.message)
    } finally {
      setAsking(false)
    }
  }

  // ---- a clip as proof: one line, widened line by line in the bar ---------------
  const startSlice = (segId) => {
    const i = segments.findIndex((s) => s.id === segId)
    if (i < 0) return
    setSlice({ a: i, b: i })
    setTools(null)
    document.getElementById(`seg-${segId}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }

  // ---- eyes-free: read the recap aloud, then take questions until "stop" or silence ----
  const readout = async () => {
    const flow = v.startFlow()
    const { alive } = flow
    try {
      try {
        const { blob, text } = await api.audioSummary(id, v.lang)
        if (!alive()) return
        v.setReply(text)
        await playSpeech(blob)
      } catch { /* no voice for the recap: go straight to questions */ }
      for (let turn = 0; turn < 6 && alive(); turn++) {
        await v.say((p) => (turn === 0 ? p.askHint : p.anythingElse))
        if (!alive()) return
        const q = await v.listen({ timeoutMs: 8000 })
        if (!alive()) return
        if (!q || isStop(q) || isNo(q) || /^ (bas|enough|that's all|thats all|nothing|kuch nahi|ఏమీ లేదు|అంతే) $/.test(norm(q))) break
        // A command ("go home", "English") is done as usual and ends the questions; anything else is asked.
        const r = await understand(q, { screen: 'results', expect: 'question', lang: v.lang, speakers: speakers.map((s) => s.label) })
        if (!alive()) return
        if (!['ask', 'unknown', 'name', 'yes', 'no', 'repeat'].includes(r.intent)) { flow.end(); await v.act(r); return }
        await ask(q)
      }
      if (alive()) await v.say((p) => p.eyesDone)
    } finally { flow.end() }
  }
  const readoutDone = useRef(false)
  useEffect(() => {
    if (!rec || rec.status !== 'ready' || readoutDone.current) return
    let wanted = false
    try { wanted = sessionStorage.getItem('whosaid.readout') === String(id) } catch { /* private mode */ }
    if (!wanted) return
    readoutDone.current = true
    try { sessionStorage.removeItem('whosaid.readout') } catch { /* private mode */ }
    readout()
    return () => v.cancelFlow()
  }, [rec?.status, id]) // eslint-disable-line react-hooks/exhaustive-deps

  const segIndex = Object.fromEntries(segments.map((s, n) => [s.id, n]))

  const summaryText = () => {
    const lines = [`WhoSaid: ${rec.title}`]
    if (ins?.overview) lines.push(fillTags(ins.overview, speakers))
    if (ins?.decisions?.length) lines.push('', 'Decisions:', ...ins.decisions.map((d) => `• ${fillTags(d, speakers)}`))
    if (ins?.tasks?.length) {
      lines.push('', 'Tasks:', ...ins.tasks.map((t) => `• ${fillTags(t.owner, speakers)}: ${fillTags(t.task, speakers)}${t.due ? ` (${t.due})` : ''}`))
    }
    if (!ins) lines.push(...segments.slice(0, 12).map((s) => `${byId[s.speaker_id]?.label || '?'}: ${s.text}`))
    return lines.join('\n')
  }

  // "Send this to Ramesh". A browser only lets a page open a new window right after a tap, and by the time the
  // spoken "yes" has come back that moment has passed: so the window is tried, and if the browser refuses,
  // an "Open WhatsApp" button is shown instead of pretending it opened.
  const share = async (to = '') => {
    const ok = await v.ask((p) => p.shareConfirm(to), { expect: 'yesno' })
    if (ok.intent !== 'yes') { if (ok.intent === 'no') await v.say((p) => p.okWont || prompts('en-IN').okWont); else v.setReply(''); return }
    const url = `https://wa.me/?text=${encodeURIComponent(summaryText())}`
    const win = window.open(url, '_blank')
    if (win) { win.opener = null; await v.say((p) => p.sent); return }
    setWaLink({ url, to })
    await v.say((p) => p.tapToSend(to))
  }

  // ---- corrections by voice ---------------------------------------------------
  const voiceOf = (name) => {
    const key = String(name || '').toLowerCase().trim()
    return speakers.find((s) => s.label.replace(/\?$/, '').toLowerCase() === key)
  }

  // "Speaker 2 and Speaker 5 are the same person": the unnamed one joins the named one.
  const mergeByVoice = async ({ a, b }) => {
    const A = voiceOf(a)
    const B = voiceOf(b)
    if (!A || !B || A.id === B.id) { await v.say((p) => p.noSuchVoice(!A ? a : b)); return }
    const ok = await v.ask((p) => p.sameConfirm(A.label, B.label), { expect: 'yesno' })
    if (ok.intent !== 'yes') { if (ok.intent === 'no') await v.say((p) => p.okWont || prompts('en-IN').okWont); else v.setReply(''); return }
    const unnamed = (s) => /^speaker \d+$/i.test(s.label)
    const [from, into] = unnamed(B) && !unnamed(A) ? [B, A] : [A, B]
    await api.mergeSpeaker(from.id, into.id)
    await load()
    await v.say((p) => p.merged(into.label))
  }

  // "Speaker 2 is Ramesh": the same as naming on the Name voices screen, without the voice being saved.
  const nameByVoice = async ({ label, name }) => {
    const sp = voiceOf(label)
    if (!sp) { await v.say((p) => p.noSuchVoice(label)); return }
    if (!name) return
    const ok = await v.ask((p) => p.confirmName(name, spell(name)), { expect: 'yesno' })
    // "No, Rajesh": the right name came with the no; it is confirmed once more.
    if (ok.intent !== 'yes') {
      if (ok.name && ok.name !== name) await nameByVoice({ label, name: ok.name })
      else if (ok.intent === 'no') await v.say((p) => p.okWont || prompts('en-IN').okWont)
      else v.setReply('')
      return
    }
    const same = voiceOf(name)
    if (same && same.id !== sp.id) { await api.mergeSpeaker(sp.id, same.id); await load(); await v.say((p) => p.merged(name)); return }
    await api.nameSpeaker(sp.id, name, false)
    await load()
    await v.say((p) => p.renamed(name))
  }

  // "This isn't Ramesh" about the line that is playing (or the one an answer pointed at): ask who said it.
  const moveLineByVoice = async () => {
    const segId = player.active || highlight[0] || tools
    const seg = segments.find((s) => s.id === segId)
    if (!seg) { await v.say((p) => p.noLine); return }
    const ans = await v.ask((p) => p.whoSaidIt, { expect: 'name' })
    if (ans.intent !== 'name' || !ans.name) return
    const sp = voiceOf(ans.name)
    if (!sp) { await v.say((p) => p.noSuchVoice(ans.name)); return }
    if (sp.id !== seg.speaker_id) { await api.reassign(seg.id, sp.id); await load() }
    await v.say((p) => p.moved(sp.label))
  }

  // "Read the summary": the spoken recap, then questions, when there is a voice to read with; else show it.
  const readSummary = async () => {
    if (v.canSpeak) return readout()
    if (!ins && segments.some((s) => s.text)) await makeSummary()
    document.querySelector('.card.summary')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }

  // Anything said on this screen, understood: share, translate, play/pause, name or fix voices, or a question
  // about this conversation. Commands every screen knows, and questions about the other conversations, go on
  // to the app-wide handler.
  useVoiceHandler(async (r) => {
    switch (r.intent) {
      case 'share': await share(r.to || ''); return true
      case 'english': await translate(true); return true
      case 'original': setView('original'); return true
      case 'play': if (!player.playing) player.toggle(); return true
      case 'pause': if (player.playing) player.toggle(); return true
      case 'cancel': if (player.playing) player.toggle(); return false
      case 'nameVoices': go(`name/${id}/auto`); return true
      case 'summary': await readSummary(); return true
      case 'merge': await mergeByVoice(r); return true
      case 'speakerIs': await nameByVoice({ label: r.a, name: r.name }); return true
      case 'notThis': await moveLineByVoice(); return true
      case 'fixName': return fixNameByVoice(v, speakers, r, load)
      case 'ask': {
        // The question as understood: English written in Telugu or Devanagari letters comes back in English.
        const q = r.question || r.text
        // About the other conversations, or the list of promises: not this page's to answer.
        if (r.scope === 'all' || aboutOtherConversations(q) || (aboutPromises(q) && !/ (this|is|yeh|ye|ee|इस|ఈ) /.test(norm(q)))) return false
        await ask(q)
        return true
      }
      default: return false
    }
  })

  const listenQuestion = async () => {
    const q = await v.listen()
    if (q) await ask(q)
  }

  const transcribe = async () => {
    setBusy('transcribe')
    setError('')
    try { await api.transcribe(id); await load() } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  // The summary usually comes back in a second or two. The "voices turning into lines" animation stays up for at
  // least SUMMING_MS, so it reads as something happening and not as a flicker.
  const makeSummary = async () => {
    setBusy('summary')
    setError('')
    const shown = new Promise((r) => setTimeout(r, SUMMING_MS))
    try { await api.insights(id); await shown; await load() } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  const translate = async (on) => {
    if (!on) { setView('original'); return }
    // Lines translated on this computer are sent again: a service redoes them when one can be reached.
    if (segments.some((s) => s.text && (!s.translation || s.translation_offline))) {
      setBusy('translate')
      try { await api.translate(id); await load() } catch (e) { setError(e.message); setBusy(''); return }
      setBusy('')
    }
    setView('english')
  }

  const reassign = async (segId, speakerId) => {
    try { await api.reassign(segId, Number(speakerId)); setTools(null); await load() } catch (e) { setError(e.message) }
  }

  // A demo keeps the names and edits of whoever tried it last. This starts it again as it first opened.
  const startAgain = async () => {
    setBusy('fresh')
    try { const { id: fresh } = await api.freshDemo(id); go(`processing/${fresh}`, { replace: true }) } catch (e) { setError(e.message); setBusy('') }
  }

  const saveEdit = async () => {
    if (!draft) return
    try { await api.editLine(draft.id, draft.text); setDraft(null); setTools(null); await load() } catch (e) { setError(e.message) }
  }
  const undoEdit = async (segId) => {
    try { await api.undoEdit(segId); await load() } catch (e) { setError(e.message) }
  }

  const saveTitle = async () => {
    const title = (renaming || '').trim()
    if (!title || title === rec.title) { setRenaming(null); return }
    try { await api.renameRecording(id, title); setRenaming(null); await load() } catch (e) { setError(e.message) }
  }

  // ---- derived numbers -----------------------------------------------------
  const stats = useMemo(() => talkStats(speakers, segments), [speakers, segments])

  if (error && !rec) return <div className="error">{error}</div>
  if (!rec) return <div className="spinner" />
  if (rec.status === 'processing') return <div className="spinner" />

  const unnamed = speakers.filter((s) => s.status === 'unknown' || s.status === 'maybe').length
  const noText = segments.every((s) => !s.text)
  const failedLines = segments.filter((s) => s.stt_failed).length
  const writing = !!rec.stage // missing lines are being written down right now
  const hasTranslation = segments.some((s) => s.translation)
  // Lanes run left to right in the order people first speak.
  const firstAt = (sid) => segments.find((g) => g.speaker_id === sid)?.start ?? Infinity
  const shownSpeakers = stats.people.filter((p) => p.secs > 0 && !hidden.includes(p.s.id)).map((p) => p.s)
    .sort((a, b) => firstAt(a.id) - firstAt(b.id))
  const lanes = (layout || (shownSpeakers.length <= MAX_LANES ? 'lanes' : 'list')) === 'lanes' && shownSpeakers.length > 1
  const laneOf = Object.fromEntries(shownSpeakers.map((s, i) => [s.id, i]))
  const shown = segments.filter((s) => !hidden.includes(s.speaker_id))

  const toggleSpeaker = (sid) => setHidden((h) => {
    const next = h.includes(sid) ? h.filter((x) => x !== sid) : [...h, sid]
    // Never hide everyone: hiding the last visible person shows only them instead.
    return stats.people.every((p) => p.secs === 0 || next.includes(p.s.id)) ? stats.people.filter((p) => p.s.id !== sid).map((p) => p.s.id) : next
  })

  const subtitles = () => {
    const name = (seg) => (byId[seg.speaker_id]?.label || '').replace(/\?$/, '')
    const pick = (seg) => (view === 'english' && seg.translation ? seg.translation : seg.text)
    const file = `${rec.title.replace(/[^\p{L}\p{N} _-]+/gu, '').trim() || 'whosaid'}${view === 'english' ? ' (English)' : ''}.srt`
    downloadText(file, toSrt(segments, name, pick))
  }

  const when = new Date(rec.created_at * 1000).toLocaleString(undefined, { weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })
  const langs = [...new Set(segments.map((s) => s.language).filter(Boolean))]
  const known = speakers.filter((s) => s.status === 'known').map((s) => s.label)

  return (
    <div className="conv">
      <header className="conv-head">
        <div className="grow">
          {renaming !== null ? (
            <form className="rename" onSubmit={(e) => { e.preventDefault(); saveTitle() }}>
              <input value={renaming} onChange={(e) => setRenaming(e.target.value)} autoFocus maxLength={120}
                aria-label="Conversation title" onKeyDown={(e) => e.key === 'Escape' && setRenaming(null)} />
              <button className="btn primary" type="submit">Save</button>
              <button className="btn" type="button" onClick={() => setRenaming(null)}>Cancel</button>
            </form>
          ) : (
            <h1>
              <button className="title-btn" onClick={() => setRenaming(rec.title)} title="Rename this conversation">
                {rec.title}<Icon name="pencil" size={16} /></button>
            </h1>
          )}
          <p className="muted">
            {when}. {fmtLong(rec.duration)}{langs.length ? `, ${langs.map(langName).join(' and ')}` : ''}.
            {' '}{speakers.length} {speakers.length === 1 ? 'voice' : 'voices'}
            {known.length ? `, ${listNames(known)} recognised by voice` : ''}.{rec.is_demo ? ' Demo.' : ''}
            {/* the title was suggested after processing (backend/app/titles.py); a rename makes it the person's own */}
            {rec.diag?.title_by && renaming === null && <>{' '}Title suggested by {({ claude: 'Claude', sarvam: 'Sarvam', local: 'this computer' })[rec.diag.title_by] || 'WhoSaid'}: tap it to change it.</>}
          </p>
        </div>
        <div className="conv-actions">
          <a className={`btn ${unnamed ? 'primary' : ''}`} href={unnamed ? `#/name/${id}/auto` : `#/name/${id}`}>
            <Icon name="people" size={16} />{unnamed ? `Name ${unnamed} new voice${unnamed > 1 ? 's' : ''}` : 'Edit names'}</a>
          <button className={`btn danger ${sure ? 'sure' : ''}`} onBlur={() => setSure(false)}
            onClick={async () => {
              if (!sure) return setSure(true)
              try { await api.deleteRecording(id) } catch { /* already deleted somewhere else: Home is still the place to go */ }
              go('home')
            }}>
            <Icon name="trash" size={16} />{sure ? 'Delete for good?' : 'Delete'}</button>
          {!!rec.is_demo && (
            <button className="btn" onClick={startAgain} disabled={busy === 'fresh'}
              title="Open this demo as new: names, merges and edits made here are dropped">
              <Icon name="undo" size={16} />{busy === 'fresh' ? 'Starting…' : 'Start demo again'}</button>
          )}
          <ShareMenu rec={rec} text={summaryText} lang={v.lang} canVoice={rec.sarvam} view={view} noText={noText}
            hasEnglish={segments.some((s) => s.translation && s.translation !== s.text)} onSubtitles={subtitles} />
        </div>
      </header>

      {rec.noisy && (
        <div className="note" role="note" title={rec.snr_db != null ? `Estimated signal-to-noise: ${rec.snr_db} dB` : undefined}>
          {prompts(v.lang).noisyRoom}</div>
      )}

      <Player player={player} peaks={peaks} segments={segments} duration={duration} color={color}
        stats={stats} hidden={hidden} onToggle={toggleSpeaker} />

      {error && <div className="error">{error}</div>}
      {waLink && (
        <div className="note row spread" role="status">
          <span>{prompts(v.lang).tapToSend(waLink.to)}</span>
          <a className="btn small primary" href={waLink.url} target="_blank" rel="noopener noreferrer" onClick={() => setWaLink(null)}>Open WhatsApp</a>
        </div>
      )}

      <div className="insights">
        <section className={`card ask ${asking ? 'busy' : ''}`}>
          <h2>Ask about this conversation</h2>
          <form className="ask-row" onSubmit={(e) => { e.preventDefault(); ask(question) }}>
            <button type="button" className="mic-small" onClick={listenQuestion} aria-label="Ask by voice"><MicIcon size={18} /></button>
            <input value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Who said the demo was ready?" aria-label="Question" />
            <button className="btn primary" type="submit" disabled={asking || !question.trim()}>{asking ? '…' : 'Ask'}</button>
          </form>
          {asking && <p className="small shimmer thinking">Listening back through the conversation…</p>}
          {answer && !asking && (
            <div className={`answer ${answer.found ? '' : 'none'}`}>
              <p>{answer.found ? answer.text : prompts(v.lang).notFound}</p>
              {answer.clip && (
                <button className="btn small" onClick={() => {
                  // Only now: go to the line the answer rests on, and play it.
                  const first = answer.line_ids?.[0] ?? highlight[0]
                  if (first) document.getElementById(`seg-${first}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
                  player.playRange(answer.clip.start, answer.clip.end)
                }}>
                  <Icon name="play" size={12} /> Play the original at {fmtTime(answer.clip.start)}</button>
              )}
              {answer.source === 'keywords' && <div className="small muted">{answer.fallback
                ? 'The answering service couldn’t be reached, so these are the lines that match your words best.'
                : 'Matched by keywords. Add a Claude or Sarvam key for full answers.'}</div>}
            </div>
          )}
        </section>

        <section className={`card summary ${busy === 'summary' ? 'busy' : ''}`}>
          <h2>Summary</h2>
          {busy === 'summary' ? (
            <Summarising speakers={stats.people.filter((p) => p.secs > 0).map((p) => p.s)} color={color} />
          ) : ins && !ins.error ? (
            <div className="summary-in">
              {ins.overview && <p>{fillTags(ins.overview, speakers)}</p>}
              {ins.decisions?.length > 0 && <ul>{ins.decisions.map((d, i) => <li key={i}>{fillTags(d, speakers)}</li>)}</ul>}
              {ins.people?.length > 0 && (
                <details open={ins.source === 'local' || undefined}>
                  <summary>What each person said</summary>
                  {ins.people.map((p, i) => (
                    <div key={i} className="person-points" style={{ '--c': color(speakerIdOf(p.speaker)) }}>
                      <b>{fillTags(p.speaker, speakers)}</b>
                      <ul>{p.points.map((pt, j) => <li key={j}>{fillTags(pt, speakers)}</li>)}</ul>
                    </div>
                  ))}
                </details>
              )}
              {ins.source === 'local' && (
                <div className="row spread local-note">
                  <span className="muted small">Put together on this computer from what was counted and people’s own words, without a language model.</span>
                  {status.llm && <button className="btn small" onClick={makeSummary}>Write it again with AI</button>}
                </div>
              )}
            </div>
          ) : (
            <>
              <button className="btn" onClick={makeSummary} disabled={noText}>
                <Icon name="sparkle" size={16} />Summarise this conversation</button>
              {!status.llm && !noText && <p className="muted small">No key is set, so the summary is put together on this computer: who spoke, each person’s key lines in their own words, and the promises it can pick out.</p>}
            </>
          )}
        </section>

        <section className="card promises">
          <h2>Promises</h2>
          {rec.tasks?.length > 0 ? (
            <TaskList tasks={rec.tasks} onProof={(t) => startSlice(t.line_id)} />
          ) : (
            <p className="muted small">{ins && !ins.error ? 'Nobody promised to do anything in this conversation.' : 'Promises (who will do what, and by when) appear here with the summary.'}</p>
          )}
        </section>

        <section className="card talk-card">
          <h2>Who spoke</h2>
          <div className="talk">
            {stats.people.map(({ s, secs, share: pct }) => (
              <div key={s.id} style={{ '--c': color(s.id) }}>
                <PersonLink id={s.person_id} className="ellipsis">{s.label}</PersonLink>
                <span className="bar"><i style={{ width: `${pct}%` }} /></span>
                <span className="muted small">{pct}%</span>
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* Clinic and hospital conversations: a fuller report, written only when asked for (report.jsx). */}
      <VisitReport rec={rec} speakers={speakers} status={status} onChange={load} />

      <UnderTheHood rec={rec} speakers={speakers} segments={segments} status={status} color={color} />

      <section className="transcript-wrap">
        <div className="toolbar">
          <h2 className="grow">Transcript</h2>
          {hidden.length > 0 && <button className="btn small" onClick={() => setHidden([])}>Show everyone</button>}
          {shownSpeakers.length > 1 && (
            <div className="seg layout-seg" role="group" aria-label="Transcript layout">
              <button className={lanes ? 'on' : ''} aria-pressed={lanes} onClick={() => setLayout('lanes')}>Lanes</button>
              <button className={!lanes ? 'on' : ''} aria-pressed={!lanes} onClick={() => setLayout('list')}>List</button>
            </div>
          )}
          <div className="seg" role="group" aria-label="Transcript language">
            <button className={view === 'original' ? 'on' : ''} aria-pressed={view === 'original'} onClick={() => translate(false)}>Original</button>
            <button className={view === 'english' ? 'on' : ''} aria-pressed={view === 'english'} onClick={() => translate(true)}
              disabled={busy === 'translate' || noText || (!status.llm && !status.offline_translate && !hasTranslation)}>
              {busy === 'translate' ? 'Translating…' : 'English'}</button>
          </div>
        </div>
        {view === 'english' && segments.some((s) => s.translation_offline) && (
          <p className="note" role="note">{prompts(v.lang).offlineTranslation}</p>
        )}
        {writing && <p className="note shimmer">{rec.stage}…</p>}
        {!writing && failedLines > 0 && (
          <div className="note row spread">
            <span>{segments.some((s) => s.stt_offline)
              ? `${failedLines} ${failedLines === 1 ? 'line was' : 'lines were'} too unclear to write down on this computer, so ${failedLines === 1 ? 'it was' : 'they were'} left empty, not guessed.`
              : rec.diag?.stt_unreachable
                ? `${whyNotSarvam(rec.diag).replace(/^./, (c) => c.toUpperCase())}, so ${failedLines} ${failedLines === 1 ? 'line has' : 'lines have'} no words yet. Voices and names are ready.`
                : `${failedLines} ${failedLines === 1 ? "line wasn't" : "lines weren't"} transcribed.`}
              {!status.sarvam && ' Add SARVAM_API_KEY to try again.'}</span>
            {status.sarvam && <button className="btn small" onClick={transcribe} disabled={busy === 'transcribe'}>Try again</button>}
          </div>
        )}
        {!writing && segments.some((s) => s.stt_offline) && (
          <div className="note row spread" role="note">
            <span>{prompts(v.lang).offlineWords}</span>
            {status.sarvam && <button className="btn small" onClick={transcribe} disabled={busy === 'transcribe'}>Write them again with Sarvam</button>}
          </div>
        )}
        {noText && !writing && !failedLines && (
          status.sarvam && !rec.is_demo ? (
            <div className="note row spread">
              <span>This recording has no words yet.</span>
              <button className="btn small" onClick={transcribe} disabled={busy === 'transcribe'}>Transcribe now</button>
            </div>
          ) : (
            <p className="note">
              {rec.diag?.local_skipped === 'noisy' ? 'This room was too noisy for the words to be written on this computer without getting them wrong. Voices and names are ready; with a Sarvam key and the internet the words can be added.' :
                rec.diag?.local_skipped === 'language' ? 'The words on this computer work for Hindi, Telugu and English. This sounded like another language, so nothing was written rather than guessed. Voices and names are ready; with a Sarvam key and the internet the words can be added.' :
                status.sarvam || status.offline_stt ? 'No words were recognised in this recording.' :
                'Transcription needs SARVAM_API_KEY. The voices below were separated and named on the WhoSaid server; add the key to also get the words.'}
            </p>
          )
        )}

        <ol className={`transcript ${lanes ? 'lanes' : 'list'}`} style={{ '--n': shownSpeakers.length }}>
          {lanes && shownSpeakers.map((s, i) => {
            const p = stats.people.find((x) => x.s.id === s.id)
            return (
              <li key={`h${s.id}`} className="lane-h" style={{ '--c': color(s.id), '--col': i + 2 }}>
                <Avatar name={s.label} color={s.color} size={24} /><PersonLink id={s.person_id} className="ellipsis">{s.label}</PersonLink><small>{p?.share}%</small>
              </li>
            )
          })}
          {shown.map((seg, k) => {
            const i = segIndex[seg.id]
            const sp = byId[seg.speaker_id]
            const unsure = seg.confidence < LOW_CONFIDENCE
            const english = view === 'english' && seg.translation
            const text = english ? seg.translation : seg.text
            const sub = !english && seg.translation && seg.translation !== seg.text ? seg.translation : ''
            const row = lanes ? { '--row': k + 2, '--col': laneOf[seg.speaker_id] + 2 } : {}
            const cls = ['line', player.active === seg.id && 'active', highlight.includes(seg.id) && 'hl', unsure && 'unsure', slice && i >= slice.a && i <= slice.b && 'in-slice'].filter(Boolean).join(' ')
            return [
              lanes && <li key={`g${seg.id}`} className="gut" aria-hidden="true" style={{ '--row': k + 2 }}>{fmtTime(seg.start)}</li>,
              <li key={seg.id} id={`seg-${seg.id}`} className={cls} style={{ '--c': color(seg.speaker_id), ...row }}>
                <Avatar name={sp?.label || '?'} color={sp?.color} size={30} unsure={unsure} />
                <div className="line-body">
                  <div className="line-head">
                    <span className="who">{sp?.label || 'Unknown'}{unsure ? '?' : ''}</span>
                    <span className="when">{fmtTime(seg.start)}</span>
                    {seg.edited && (
                      <span className="edited">Edited <button className="link" onClick={() => undoEdit(seg.id)}>Undo</button></span>
                    )}
                  </div>
                  {draft?.id === seg.id ? (
                    <form className="edit" onSubmit={(e) => { e.preventDefault(); saveEdit() }}>
                      <textarea value={draft.text} autoFocus rows={3} aria-label="Words of this line"
                        onChange={(e) => setDraft({ ...draft, text: e.target.value })}
                        onKeyDown={(e) => {
                          if (e.key === 'Escape') setDraft(null)
                          if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) saveEdit()
                        }} />
                      <div className="row">
                        <button className="btn small primary" type="submit">Save</button>
                        <button className="btn small" type="button" onClick={() => setDraft(null)}>Cancel</button>
                        <span className="small muted">The words as first heard are kept, so you can undo.</span>
                      </div>
                    </form>
                  ) : (
                    <>
                      <p className={text ? 'orig' : 'orig muted'}>{text || (noText ? '…' : '[unclear]')}</p>
                      {sub && <p className="tr">{sub}</p>}
                    </>
                  )}
                  {(seg.overlaps || []).filter((o) => o[0] !== seg.speaker_id && byId[o[0]]).map((o, i) => (
                    <button key={i} className="ovchip" style={{ '--c': color(o[0]) }} onClick={() => player.playRange(o[1], o[2])}
                      title="Two people were talking here. Play just this part.">
                      <Icon name="play" size={10} /> {byId[o[0]].label} talking at the same time, {fmtTime(o[1])}
                    </button>
                  ))}
                  {tools === seg.id && draft?.id !== seg.id && (
                    <div className="tools">
                      <button className="btn small" onClick={() => setDraft({ id: seg.id, text: seg.text })} disabled={!seg.text && noText}>
                        <Icon name="pencil" size={14} />Fix the words</button>
                      {speakers.length > 1 && <span className="small muted">Said by someone else?</span>}
                      {speakers.filter((s) => s.id !== seg.speaker_id).map((s) => (
                        <button key={s.id} className="chip" style={{ '--c': color(s.id) }} onClick={() => reassign(seg.id, s.id)}>{s.label}</button>
                      ))}
                    </div>
                  )}
                </div>
                <div className="line-btns">
                  <button className="pbtn" onClick={() => player.playFrom(seg.start)} aria-label={`Play from ${fmtTime(seg.start)}`}>
                    <Icon name="play" size={12} /></button>
                  <button className={`pbtn ${tools === seg.id ? 'on' : ''}`} onClick={() => setTools(tools === seg.id ? null : seg.id)}
                    aria-label="Fix this line" aria-expanded={tools === seg.id}><Icon name="pencil" size={12} /></button>
                  <button className={`pbtn ${slice && i >= slice.a && i <= slice.b ? 'on' : ''}`} onClick={() => startSlice(seg.id)}
                    aria-label={`Send this line's audio, from ${fmtTime(seg.start)}`} title="Send this line's audio"><Icon name="share" size={12} /></button>
                </div>
              </li>,
            ]
          })}
        </ol>
      </section>

      {slice && segments[slice.b] && (
        <ClipBar rec={rec} segments={segments} speakers={speakers} slice={slice} setSlice={setSlice} player={player} />
      )}
    </div>
  )
}

// ---- the audio player ------------------------------------------------------

// While the summary is being written: each person's voice (a few moving bars in their colour) runs into
// lines being written, and the line under it says whose words are being gone through.
const SUMMING_MS = 2200
function Summarising({ speakers, color }) {
  const people = speakers.slice(0, 4)
  const steps = [...people.map((s) => `Listening back to ${s.label.replace(/\?$/, '')}`), 'Picking out promises and dates', 'Writing it down']
  const [step, setStep] = useState(0)
  useEffect(() => {
    const t = setInterval(() => setStep((n) => Math.min(n + 1, steps.length - 1)), Math.max(350, (SUMMING_MS - 300) / steps.length))
    return () => clearInterval(t)
  }, [steps.length])
  return (
    <div className="summing" role="status" aria-live="polite">
      <div className="summing-lanes" aria-hidden="true">
        {people.map((s, k) => (
          <div key={s.id} className={`summing-lane ${k <= step ? 'on' : ''}`} style={{ '--c': color(s.id), '--k': k }}>
            <span className="summing-wave">{Array.from({ length: 12 }, (_, j) => <i key={j} style={{ '--j': j }} />)}</span>
            <span className="summing-lines"><b /><b /></span>
          </div>
        ))}
      </div>
      <p className="small shimmer summing-step" key={step}>{steps[step]}…</p>
    </div>
  )
}

function usePlayer(id, segments, duration) {
  const audio = useRef(null)
  const stopAt = useRef(null) // { at, resolve } while playing a range
  const heads = useRef(new Set()) // playhead elements, moved directly (no re-render per frame)
  const timeEl = useRef(null)
  const [playing, setPlaying] = useState(false)
  const [rate, setRateState] = useState(1)
  const [active, setActive] = useState(null)
  const activeRef = useRef(null)
  const segsRef = useRef(segments)
  segsRef.current = segments

  useEffect(() => {
    const a = new Audio(api.audioUrl(id))
    a.preload = 'metadata'
    audio.current = a
    let raf = 0
    const tick = () => {
      const t = a.currentTime
      heads.current.forEach((el) => { el.style.left = `${Math.min(100, (t / duration) * 100)}%` })
      if (timeEl.current) timeEl.current.textContent = fmtTime(t)
      const seg = segsRef.current.find((s) => t >= s.start && t < s.end)
      const next = seg ? seg.id : null
      if (next !== activeRef.current) {
        // Follow along: scroll only if the line that was playing was on screen (the person is reading the transcript).
        const prev = activeRef.current && document.getElementById(`seg-${activeRef.current}`)
        const wasVisible = prev && isOnScreen(prev)
        activeRef.current = next
        setActive(next)
        const el = next && document.getElementById(`seg-${next}`)
        if (el && wasVisible && !a.paused && !isOnScreen(el)) el.scrollIntoView({ behavior: 'smooth', block: 'center' })
      }
      if (stopAt.current && t >= stopAt.current.at) { a.pause(); finish() }
      if (!a.paused) raf = requestAnimationFrame(tick)
    }
    const finish = () => { if (stopAt.current) { const r = stopAt.current.resolve; stopAt.current = null; r() } }
    const onPlay = () => { setPlaying(true); cancelAnimationFrame(raf); raf = requestAnimationFrame(tick) }
    const onPause = () => { setPlaying(false); tick(); finish() }
    a.addEventListener('play', onPlay)
    a.addEventListener('pause', onPause)
    a.addEventListener('ended', onPause)
    a.addEventListener('seeked', tick)
    return () => { cancelAnimationFrame(raf); a.pause(); finish(); a.src = '' }
  }, [id, duration])

  const playFrom = (t) => {
    const a = audio.current
    if (!a) return
    stopAudio()
    if (stopAt.current) { const r = stopAt.current.resolve; stopAt.current = null; r() }
    a.currentTime = Math.max(0, t)
    a.play().catch(() => {})
  }
  return {
    playing, rate, active, timeEl,
    head: (el) => { if (el) heads.current.add(el) },
    toggle: () => { const a = audio.current; if (!a) return; if (a.paused) { stopAudio(); a.play().catch(() => {}) } else a.pause() },
    seek: (t) => { const a = audio.current; if (a) a.currentTime = Math.max(0, Math.min(duration, t)) },
    now: () => audio.current?.currentTime || 0,
    playFrom,
    playRange: (start, end) => new Promise((resolve) => { playFrom(start); stopAt.current = { at: end, resolve } }),
    setRate: (r) => { if (audio.current) audio.current.playbackRate = r; setRateState(r) },
  }
}

function Player({ player, peaks, segments, duration, color, stats, hidden, onToggle }) {
  // Each bar takes the colour of whoever is speaking at that moment (grey in silence).
  const bars = useMemo(() => {
    if (!peaks?.length) return []
    const out = []
    for (let i = 0; i < BARS; i++) {
      const a = Math.floor((i * peaks.length) / BARS)
      const b = Math.max(a + 1, Math.floor(((i + 1) * peaks.length) / BARS))
      const h = Math.max(...peaks.slice(a, b))
      const t = ((i + 0.5) / BARS) * duration
      const seg = segments.find((s) => t >= s.start && t < s.end)
      out.push({ h, sid: seg?.speaker_id ?? null })
    }
    return out
  }, [peaks, segments, duration])

  const seekFromEvent = (e) => {
    const r = e.currentTarget.getBoundingClientRect()
    player.seek(((e.clientX - r.left) / r.width) * duration)
  }
  const onKey = (e) => {
    const step = { ArrowLeft: -5, ArrowRight: 5, PageDown: -30, PageUp: 30 }[e.key]
    if (step) { e.preventDefault(); player.seek(player.now() + step) }
    if (e.key === 'Home') { e.preventDefault(); player.seek(0) }
    if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); player.toggle() }
  }

  return (
    <section className="player" aria-label="Recording player">
      <div className="pl-row">
        <button className="pl-play" onClick={player.toggle} aria-label={player.playing ? 'Pause' : 'Play'}>
          <Icon name={player.playing ? 'pause' : 'play'} size={18} /></button>
        <span className="pl-time"><span ref={player.timeEl}>00:00</span> <small>/ {fmtTime(duration)}</small></span>
        <div className="speed" role="group" aria-label="Playback speed">
          {SPEEDS.map((s) => (
            <button key={s} className={player.rate === s ? 'on' : ''} aria-pressed={player.rate === s} onClick={() => player.setRate(s)}>{s}×</button>
          ))}
        </div>
      </div>
      <div className="timeline" role="slider" tabIndex={0} aria-label="Position in the recording"
        aria-valuemin={0} aria-valuemax={Math.round(duration)} aria-valuetext="Use the arrow keys to move 5 seconds"
        onClick={seekFromEvent} onKeyDown={onKey}>
        <svg className="wave" viewBox={`0 0 ${BARS} 100`} preserveAspectRatio="none" aria-hidden="true">
          {bars.map((b, i) => (
            <rect key={i} x={i + 0.18} width={0.64} y={50 - Math.max(2, b.h * 48)} height={Math.max(4, b.h * 96)} rx={0.3}
              style={{ fill: b.sid != null ? color(b.sid) : 'var(--muted)', opacity: b.sid == null ? 0.35 : hidden.includes(b.sid) ? 0.2 : 0.9 }} />
          ))}
        </svg>
        <div className="turns" aria-hidden="true">
          {segments.map((s) => (
            <i key={s.id} style={{ '--c': color(s.speaker_id), left: `${(s.start / duration) * 100}%`, width: `${((s.end - s.start) / duration) * 100}%`,
              opacity: hidden.includes(s.speaker_id) ? 0.25 : 1 }} />
          ))}
          {segments.flatMap((s) => (s.overlaps || []).filter((o) => o[0] !== s.speaker_id).map((o, i) => (
            <i key={`${s.id}-${i}`} className="ov" style={{ '--c': color(o[0]), left: `${(o[1] / duration) * 100}%`, width: `${((o[2] - o[1]) / duration) * 100}%` }} />
          )))}
        </div>
        <span className="playhead" ref={player.head} />
      </div>
      <div className="legend" role="group" aria-label="Show or hide each person's lines">
        {stats.people.filter((p) => p.secs > 0).map(({ s, share }) => (
          <button key={s.id} className={`chip ${hidden.includes(s.id) ? 'off' : ''}`} style={{ '--c': color(s.id) }}
            aria-pressed={!hidden.includes(s.id)} onClick={() => onToggle(s.id)}
            title={hidden.includes(s.id) ? `Show ${s.label}'s lines` : `Hide ${s.label}'s lines`}>
            <Avatar name={s.label} color={s.color} size={20} />{s.label}<span className="stat">{share}%</span>
          </button>
        ))}
      </div>
    </section>
  )
}

// ---- helpers ---------------------------------------------------------------

function talkStats(speakers, segments) {
  const total = segments.reduce((a, g) => a + (g.end - g.start), 0) || 1
  const people = speakers.map((s) => {
    const secs = segments.filter((g) => g.speaker_id === s.id).reduce((a, g) => a + (g.end - g.start), 0)
    return { s, secs, share: Math.round((secs / total) * 100) }
  }).sort((a, b) => b.secs - a.secs)
  return { people }
}

function isOnScreen(el) {
  const r = el.getBoundingClientRect()
  return r.bottom > 0 && r.top < window.innerHeight - 90
}


const LANG_NAMES = { hi: 'Hindi', te: 'Telugu', en: 'English', ta: 'Tamil', kn: 'Kannada', ml: 'Malayalam', mr: 'Marathi', bn: 'Bengali', gu: 'Gujarati', pa: 'Punjabi', od: 'Odia', or: 'Odia', ur: 'Urdu' }
function langName(code) {
  return LANG_NAMES[String(code).slice(0, 2).toLowerCase()] || code
}

function listNames(names) {
  return names.length <= 1 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
}
