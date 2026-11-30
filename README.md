# WhoSaid — know who said what, in any conversation

**Theme: Everyday access for all** · Scaler × Wispr Flow *Build for Bharat*

Put one phone on the table and talk normally, in any mix of Indian languages. WhoSaid separates the voices,
puts a **real name** on every line, and lets anyone ask questions about the conversation **by voice**, with the
original audio as proof. Nobody needs to read, type or take notes.

## Run it

```bash
docker compose up --build
```

Open **http://localhost:3000**. No `.env` and no keys are needed: the main screen, voice separation, voice
registration, naming by voice, and the bundled demo all work offline. Use Chrome, Edge or Safari for voice
commands (they use the browser's built-in speech recognition). If port 3000 is busy: `PORT=3080 docker compose up`.

To turn **new** recordings into text, copy `.env.example` to `.env` and set `SARVAM_API_KEY`. For summaries,
answers, translation and smarter voice commands, set `ANTHROPIC_API_KEY` (Claude Haiku by default) or rely on
Sarvam's LLM. Without keys those features show "key not set".

## The core flow (try it in 2 minutes)

1. **People → Add a person** (or say *"add a person"*). Say the name, then the person reads
   three sentences (about 10 s). WhoSaid saves a voiceprint, not the audio.
2. **Home → Start recording** (or say *"start"*, or turn on hands-free and say *"WhoSaid, start"*). Talk.
   Say *"WhoSaid, stop"* or tap Stop.
3. WhoSaid opens the transcript and shows *"I found 3 voices. I know 1: Priya. 2 are new."* Tap
   **Name 2 new voices**: for each one it plays a clip and asks *"Who is this?"* Answer in any language: *"This is Ramesh"*, *"Ye Ramesh hai"*,
   *"Idi Ramesh"*. It confirms the name, relabels every line, and remembers Ramesh's voice for next time.
4. **Results**: a named transcript with a ▶ on every line, a per-person summary, decisions, and tasks with owners.
   Ask by voice: *"Who will book the test?"* / *"Doctor ne kitni tablets boli?"* WhoSaid answers on screen, highlights
   the lines, and plays the original clip.

**No microphone handy?** Tap **Try the demo**: a 3-person Hindi/English clinic visit. Dr Rao is pre-registered
and gets named automatically; the other two you name by voice.

## How it works

```
Browser (React)                       Server (FastAPI, Python, one container)
───────────────                       ───────────────────────────────────────
Mic → MediaRecorder ── upload ──▶     ffmpeg → 16 kHz mono WAV
Voice commands: Web Speech API          Silero VAD: where is anyone speaking?
Spoken replies: speechSynthesis         3D-Speaker ERes2Net: a voiceprint per 1.5 s window
                                        Agglomerative clustering: which windows are the same voice
                                        Match each voice against saved voiceprints (cosine similarity)
                                          ≥ 0.60 → named automatically · 0.45–0.60 → "Priya?" (confirm) · else "Speaker N"
                                        Sarvam saaras:v4 (optional): speech-to-text per turn, 22 Indian languages, code-mixed
                                        Sarvam LLM (optional): summary, decisions, tasks, answers
                                        No key: keyword search answers questions from the transcript
```

* **Voice separation and matching run locally** (ONNX models bundled in `backend/models`, CPU only,
  no API, no internet). This is the part that has to be trusted, so it doesn't depend on any vendor.
* Speaker labels from a diarizer only hold within one recording; **registered voices** need a persistent
  voiceprint store, which WhoSaid keeps per person (up to 5 voiceprints, refined each time you confirm a match).

### Trust rules (a wrong name is worse than no name)

* Weak matches are shown as **"Priya?"** and must be confirmed; rejected ones become a new speaker.
* Voices with less than 1 second of speech never become a new speaker.
* Lines whose voice doesn't clearly match their speaker are shown faded with a "?".
* Tap any name on a line to move the line to someone else. Naming a voice with a name already used in that
  conversation merges the two ("Speaker 2 and Speaker 5 are the same person").
* Misheard names are repeated and spelled back (*"Ramesh, R-A-M-E-S-H. Correct?"*); after two misses, a keyboard.
* Recording is shown clearly on screen while it runs. People and conversations can be deleted at any time.
  (Spoken consent before saving a voice is planned for a later version.)

## Project layout

| Path | What |
|---|---|
| `backend/app/voice.py` | VAD, voiceprints, clustering, matching |
| `backend/app/pipeline.py` | recording → speakers + segments (+ Sarvam STT) |
| `backend/app/insights.py` | summaries, tasks, Q&A (Claude or Sarvam LLM, keyword fallback) |
| `backend/app/llm.py` | Claude (optional) or Sarvam for all text understanding |
| `backend/app/main.py` | REST API + serves the web app |
| `frontend/src/voice.jsx`, `speech.js`, `lang.js` | voice layer: listen, speak, understand commands and names (English, Hindi, Telugu prompts) |
| `frontend/src/screens/` | Home, Recording, Processing, Name Speakers, Results, People, Settings |
| `scripts/make_demo.py` | rebuilds the bundled demo conversation |

## Configuration (`.env`, all optional)

| Variable | Default | Purpose |
|---|---|---|
| `SARVAM_API_KEY` | – | Speech-to-text for recordings (and summaries, answers, translation when no Claude key is set) |
| `ANTHROPIC_API_KEY` | – | Claude for summaries, answers, translation and understanding voice commands |
| `ANTHROPIC_MODEL` | `claude-haiku-5-5` | Which Claude model to use |
| `MAX_UPLOAD_MB` | `50` | Largest audio file people can upload |
| `MAX_RECORDING_MINUTES` | `30` | Longest recording accepted |
| `RATE_LIMIT_SCALE` | `1` | Scales the per-visitor rate limits (0 turns them off) |
| `TRUST_PROXY_HEADERS` | `0` | Set to `1` behind a proxy so limits apply per visitor |
| `AUTO_MATCH` | 0.60 | Similarity to auto-name a registered voice |
| `MAYBE_MATCH` | 0.45 | Similarity to suggest "Name?" |
| `CLUSTER_THRESHOLD` | 0.50 | Similarity for two windows to count as the same voice |
| `PORT` | 3000 | Host port in docker-compose |

## Credits

Silero VAD (MIT), 3D-Speaker ERes2Net (Apache-2.0), run with sherpa-onnx (Apache-2.0). Speech-to-text,
translation and LLM by Sarvam AI. The demo conversation is synthesised with text-to-speech voices.

## Online demo (no server)

**Live:** https://mokshagnamanduva-whosaid.static.hf.space

A browser-only build of the same app, hosted free as a static Hugging Face Space. The four demo conversations
were processed ahead of time by the real pipeline (`scripts/export_static_demo.py`, output in
`frontend/static-demo/`). In the browser you can open them, name voices by speaking, merge speakers, move
lines, switch to English, ask questions (keyword search) and play every line. Recording, uploads and adding
new voices need the full app above. Build it with:

```
cd frontend && npm run build:static   # writes frontend/dist-static/
```

## Demo conversations

- **Clinic visit**: scripted, synthesised voices (`scripts/make_demo.py`), with Dr Rao pre-registered.
- **Friends on AI tools** (Hindi, 2 people), **Talking about Premchand** (Hindi, 3 people) and **Group
  discussion** (Telugu, 4 people): real recordings with their human transcripts from
  [Indic DiarBench](https://huggingface.co/datasets/sarvamai/indic-diarbench) by Sarvam AI and AI4Bharat,
  licensed CC BY 4.0. Transcripts were lightly cleaned (annotation tags and English glosses removed).

## Uploads and keys on a public server

- Keys are read from environment variables only; no endpoint returns them and errors never include them.
- Uploads: allowed audio/video extensions only, size limit while streaming, saved under random names, and
  decoded by ffmpeg restricted to plain audio containers and local-file input (blocks playlist/concat tricks
  that could read files such as `/proc/self/environ`). Decoding stops just past the length limit.
- Rate limits per visitor and overall on uploads, demos, voice registration and every endpoint that spends
  Sarvam or Claude credit; at most 2 recordings are processed at once, with a queue of 10.
- No interactive API docs; `nosniff`, frame-ancestors limited to this site and Hugging Face, and a
  microphone-only permissions policy on every response.
- Not covered yet: accounts. Everyone who opens the app sees the same conversations and saved voices, so a
  public link should be used for demos, not private recordings.

