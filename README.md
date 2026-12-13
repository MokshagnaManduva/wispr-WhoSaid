# WhoSaid — know who said what, in any conversation

**Theme: Everyday access for all** · Scaler × Wispr Flow *Build for Bharat*

Start recording and talk normally, for one conversation or a whole day of them, in any mix of Indian languages. WhoSaid separates the voices,
puts a **real name** on every line, and lets anyone ask questions about the conversation **by voice**, with the
original audio as proof. Nobody needs to read, type or take notes.

## Run it on your own computer

You need **Docker** (Docker Desktop on Mac or Windows, or Docker Engine on Linux) and about 2 GB of disk.
Nothing else: Python, Node, ffmpeg and the voice models are all inside the image.

```bash
git clone <this repository's URL> whosaid
cd whosaid
docker compose up --build      # the first build takes a few minutes
```

Open **http://localhost:3000** in Chrome, Edge or Safari (they understand voice commands). That address is
the landing page; **Open the app** (or `/home`) is the app itself. Port 3000 busy?
`PORT=3080 docker compose up --build` and open http://localhost:3080.

**No keys needed to try it.** Telling voices apart, registering and naming voices, the four demo
conversations, search, promises, person pages and minutes all work without keys, and voice separation never
leaves your machine. New recordings in Hindi or Telugu also get their words without a key or the internet, from a
model on your computer (rougher than Sarvam, marked as such, left empty where it isn't sure, and not attempted in
a noisy room). So does the English view of a transcript: without a key, or with no internet, the lines are
translated by a model on your computer (rougher than the services; the page says so, and a service redoes
them once it can be reached). The summary works without a key too: it is put together on your computer from
what can be counted and people's own words, with the promises it can pick out. Voice commands (and live captions) use the browser's speech recognition, which in Chrome
runs on Google's servers; type or tap instead to stay fully offline. Your conversations and voiceprints
are kept in a Docker volume (`whosaid-data`), so they survive restarts; `docker compose down -v` deletes them.
A recording whose upload fails stays in the browser (IndexedDB) and waits on Home under *Not sent yet*; one
cut short by a server restart starts processing again by itself.

**Add keys for the rest** (copy `.env.example` to `.env`, fill in, then `docker compose up -d`):

| Key | Turns on |
|---|---|
| `SARVAM_API_KEY` ([Sarvam AI](https://dashboard.sarvam.ai)) | Text for new recordings in 22 Indian languages, spoken replies and voice-note summaries, and (without a Claude key) summaries, answers, translation and understanding freely worded voice commands |
| `ANTHROPIC_API_KEY` | Summaries, promises, answers, translation and freely worded voice commands with Claude instead of Sarvam |

Settings → *What your keys turn on* shows what is on right now.

**Install it as an app:** Settings → *Install WhoSaid* (or the install button in Chrome's address bar). It gets
its own window and icon with shortcuts to Record, Search and Promises, and its screens open without a connection.

**From another device:** browsers only allow the microphone (and installing) on `https` addresses or on localhost. To use
WhoSaid from another device, give your computer an https address, for example with a tunnel such as
`cloudflared tunnel --url http://localhost:3000`, open that address on the other device, and set
`TRUST_PROXY_HEADERS=1` so rate limits apply per visitor. Anyone with the address can reach the app.

**If something's wrong**
- *"Microphone blocked"*: allow the microphone for the site in the browser's address bar, and use localhost or https.
- *Voice commands don't react*: use Chrome, Edge or Safari, or set a Sarvam key (other browsers use Sarvam to listen).
- *A new recording has no text*: transcription needs `SARVAM_API_KEY`; the names and voices still work without it.
  Once the key is set, *Transcribe now* on the conversation fills in the words. Lines that still failed after
  3 tries show *Try again*.
- *Port already in use*: start with `PORT=3080`.

## The core flow (try it in 2 minutes)

1. **People → Add a person** (or say *"add a person"*). Say the name, then the person reads
   three sentences (about 10 s). WhoSaid saves a voiceprint, not the audio.
2. **Home → Start recording** (or say *"start"*, or turn on hands-free and say *"WhoSaid, start"*). Talk.
   Say *"WhoSaid, stop"* or tap Stop.
3. WhoSaid opens the transcript and shows *"I found 3 voices. I know 1: Priya. 2 are new."* Tap
   **Name 2 new voices**: for each one it plays a clip and asks *"Who is this?"* Answer in any language: *"This is Ramesh"*, *"Ye Ramesh hai"*,
   *"Idi Ramesh"*. It confirms the name and relabels every line, then asks *"Save Ramesh's voice for next time?
   Ramesh, please say 'I agree'."* Only a yes saves his voice; silence or anything else keeps just the name.
4. **The conversation page**: a player whose waveform is coloured by who is speaking (1–2× speed, tap a person to
   show only their lines), then Ask, Summary, Promises and Who spoke, then the transcript with one lane per person.
   Every line has ▶ and can be fixed (with undo). Ask by voice: *"Who will book the test?"* / *"Doctor ne kitni
   tablets boli?"* WhoSaid answers on screen, highlights the lines, and plays the original clip.
5. **Memory across conversations**: every name becomes a person with their own page (conversations, talk time,
   what they said, their promises, "Ask about Priya"). **Search** (⌘K) finds any line in any language;
   ask a question about all your conversations at once; **Promises** lists who agreed to do what, to tick off.
   **Promises in your calendar**: tell WhoSaid who you are (Settings, "This is me" on your page, or register with
   "This is me" ticked). Promises made by you or to you are marked "You", and each one with a clear date gets
   **+ Add to calendar** (a prefilled Google Calendar page, or an .ics file that Apple's Calendar opens) with the
   original words and a link back to the clip; **Add all my promises** downloads one .ics. No account, and nothing
   is added without a tap. Promises without a clear day ("soon", "every day") stay in the list, never guessed.
   (In the doctor visit demo, open **The doctor** in People and tap **This is me**: "You: write the prescription"
   is due today.)
6. **Share and hear it**: with a Sarvam key, and **Speak replies aloud** turned on in Settings (off by default), WhoSaid speaks its prompts and answers in your language. **Share** sends
   the summary on WhatsApp, makes a spoken **voice note** of who said and promised what (in your language), opens
   printable **minutes** (save as PDF) or downloads them as Markdown.

**No microphone handy?** Tap **Try the demo**: two minutes of a real doctor and a patient (role-played) talking
through a headache. The doctor's voice is registered beforehand and gets named automatically; the patient you
name by voice.

## How it works

```
Browser (React)                       Server (FastAPI, Python, one container)
───────────────                       ───────────────────────────────────────
Mic → MediaRecorder ── upload ──▶     ffmpeg → 16 kHz mono WAV
Voice commands: Web Speech API          Silero VAD: where is anyone speaking?
Spoken replies: Sarvam Bulbul (key)     3D-Speaker ERes2NetV2: a voiceprint per 1.5 s window
                                        Agglomerative clustering: which windows are the same voice
                                          (adapts to noisy rooms; drops background talkers)
                                        pyannote segmentation-3.0: who is talking over whom (quiet rooms)
                                        Match each voice against saved voiceprints (cosine similarity)
                                          ≥ 0.75 → named automatically · 0.65–0.75 → "Priya?" (confirm) · else "Speaker N"
                                        Sarvam saaras:v4 (optional): speech-to-text per turn, 22 Indian languages, code-mixed
                                        Sarvam LLM (optional): summary, decisions, tasks, answers
                                        No key: keyword search answers questions from the transcript, and the summary
                                          is put together by rules: counts, people's own words, promises by their wording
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
* Misspelt name? Tap it on the person's page (or **Fix spelling** when naming voices), or say *"It's Ramesh, not
  Rames"*: after a yes it changes in every conversation, summaries included. A name already used by someone else
  is refused rather than silently joining two people.
* Recording is shown clearly on screen while it runs. People and conversations can be deleted at any time.

### Privacy: a voice is saved only with consent

* **Registering** a voice asks the person to say *"I agree"* (or tap "Priya agrees") before anything is recorded;
  the server refuses a voice profile without that consent. Only a voiceprint (192 numbers) is kept, never the audio.
* **Naming** a voice never saves it on its own: by voice, WhoSaid asks once and listens for 5 seconds (silence = no);
  typed names have a *"Remember this voice"* box, off by default.
* Confirming a **"Priya?"** match adds that sample to Priya's prints only because she already agreed when her voice
  was saved; a person with no consent on record never gets a print.
* **Deleting a person** erases their saved prints and the voiceprint of their voice in every old conversation. It
  asks *"Also remove Ramesh's name from 4 conversations?"*: yes turns those voices back into "Speaker N"; "keep the
  name" leaves it as plain text, linked to nobody.

## Project layout

| Path | What |
|---|---|
| `backend/app/voice.py` | VAD, voiceprints, clustering, matching |
| `backend/app/overlap.py` | overlapped speech (pyannote segmentation-3.0) |
| `backend/app/pipeline.py` | recording → speakers + segments (+ Sarvam STT) |
| `backend/app/insights.py` | summaries, tasks, Q&A (Claude or Sarvam LLM, keyword fallback) |
| `backend/app/localinsights.py` | the summary without a language model (no key, or the service failed): who spoke, each person's key lines quoted, promises and agreements found by rules |
| `backend/app/memory.py` | across conversations: search (SQLite FTS5), person pages, promises, asking about everything |
| `backend/app/llm.py` | Claude (optional) or Sarvam for all text understanding |
| `backend/app/calendar.py`, `frontend/src/me.jsx` | the main user ("you") and promises into your calendar: Google links and .ics files |
| `backend/app/main.py` | REST API + serves the web app |
| `frontend/src/voice.jsx`, `speech.js`, `lang.js` | voice layer: listen, speak, understand commands and names (English, Hindi, Telugu prompts) |
| `frontend/src/screens/` | Home, Recording, Processing, Name Speakers, Results (conversation page), People, Person, Search, Tasks (promises), Settings |
| `backend/app/share.py` | spoken replies (Sarvam Bulbul, cached), minutes, the voice-note recap |
| `frontend/src/share.jsx`, `screens/Minutes.jsx` | the Share menu and the printable minutes page |
| `frontend/src/memory.jsx` | shared promise list, search highlights, line cards, the ask-everything box |
| `scripts/make_demo.py` | rebuilds the bundled demo conversation |
| `scripts/make_icons.py` | draws the app icons into `frontend/public/icons` |
| `frontend/public/` | app manifest, service worker (`sw.js`), icons |
| `scripts/smoke.py` | smoke test before every commit, no keys, ~30 s: `docker compose run --rm -v ./scripts:/app/scripts whosaid python /app/scripts/smoke.py` (PASS/FAIL per demo, naming, ask, minutes, upload; it tests the built image, so `docker compose build` first) |
| `scripts/sarvam_failures.py` | what a recording does when Sarvam fails in each way event Wi-Fi or an empty balance can cause (a fake Sarvam plays no credit, wrong key, a Wi-Fi sign-in page, rate limits, server errors, timeouts, dead Wi-Fi, dying mid-recording), ~90 s: `docker compose run --rm -v ./scripts:/app/scripts whosaid python /app/scripts/sarvam_failures.py` |
| `scripts/nlu_test.py` | what an utterance means, 550 sentences × context (`scripts/nlu_corpus.json`): `docker run --rm -v "$PWD/scripts:/app/scripts:ro" whosaid python /app/scripts/nlu_test.py --rules-only` (98.9% by rules alone); `--self-check` plays the language model with a fake |
| `scripts/stt_short_test.py` | how short spoken commands are heard: `--offline` the models on this computer over a clip corpus, `--selftest` Sarvam's choices against a fake Sarvam |
| `scripts/voice_e2e_test.py` | clip → `/api/stt` → `/api/understand` → the right action, over a clip corpus, with no key |
| `scripts/voice/` | the voice agent in the real app: every voice workflow in headless Chromium with a fake microphone and recogniser, English / Hindi / Telugu, six server modes (`cd scripts/voice && npm install && npx playwright install chromium && node run.mjs --base http://127.0.0.1:3000`; point it at a test server started with `RATE_LIMIT_SCALE=1000`, not one holding real conversations) |
| `scripts/bench/` | diarization benchmark: noise, overlap, model comparison (`docs/benchmark.md`) |

## Configuration (`.env`, all optional)

| Variable | Default | Purpose |
|---|---|---|
| `SARVAM_API_KEY` | – | Speech-to-text for recordings, spoken replies and voice notes (and summaries, answers, translation when no Claude key is set) |
| `SARVAM_TTS_MODEL` / `SARVAM_TTS_SPEAKER` / `SARVAM_TTS_PACE` | `bulbul:v4-flash` / empty / `1.2` | The voice WhoSaid speaks with. Empty speaker: a conversational voice for each language (`roopa` for English, Hindi and Bengali, `kavitha` for Telugu, and so on; Tamil, Malayalam and Odia use `bulbul:v3` `priya`). Pace 1.0 is the voice's own speed |
| `ANTHROPIC_API_KEY` | – | Claude for summaries, answers, translation and understanding voice commands |
| `ANTHROPIC_MODEL` | `claude-haiku-5-5` | Which Claude model to use |
| `LOCAL_STT` | `on` | Words for new Hindi, Telugu or English recordings written on this computer when no Sarvam key is set or Sarvam can't write them (no internet, a Wi-Fi sign-in page, no credit left, a wrong key, nothing but timeouts); `off` disables it |
| `LOCAL_TRANSLATE` | `on` | Translation into English on this computer when no key is set or the services can't be reached; `off` disables it |
| `MAX_UPLOAD_MB` | `50` | Largest audio file people can upload |
| `MAX_VIDEO_MB` | `500` | Largest video people can upload (only its sound is kept) |
| `MAX_RECORDING_MINUTES` | `30` | Longest recording accepted |
| `RATE_LIMIT_SCALE` | `1` | Scales the per-visitor rate limits (0 turns them off) |
| `TRUST_PROXY_HEADERS` | `0` | Set to `1` behind a proxy so limits apply per visitor |
| `AUTO_MATCH` | 0.75 | Similarity to auto-name a registered voice |
| `MAYBE_MATCH` | 0.65 | Similarity to suggest "Name?" |
| `CLUSTER_THRESHOLD` | 0.35 | Similarity for two windows to count as the same voice |
| `NOISY_SNR_DB` | 14 | Below this estimated signal-to-noise ratio the room counts as noisy |
| `NOISY_CLUSTER_THRESHOLD` | 0.30 | Clustering threshold in noisy rooms |
| `OVERLAP` | on | Mark where two people talk at the same time (quiet rooms only) |
| `TIMEZONE` | `Asia/Kolkata` | Time zone for promise dates ("Saturday" is worked out from the recording day) |
| `PUBLIC_URL` | – | The address calendar events link back to (default: the address the app was opened on) |
| `PORT` | 3000 | Host port in docker-compose |

## Credits

Silero VAD (MIT), 3D-Speaker ERes2NetV2 (Apache-2.0), pyannote segmentation-3.0 (MIT, CNRS), run with
sherpa-onnx (Apache-2.0) and onnxruntime (MIT). Offline translation: AI4Bharat IndicTrans2, Indic-to-English,
distilled (MIT), in the CTranslate2 build by Adalat AI, run with CTranslate2 (MIT) and SentencePiece (Apache-2.0).
Offline words: AI4Bharat IndicConformer for Hindi and Telugu (MIT), ONNX
export by OpenVoiceOS, 138 MB per language; NVIDIA parakeet-tdt_ctc-110m for English (CC-BY-4.0), int8 ONNX export
by sherpa-onnx, 132 MB; run with onnx-asr (MIT), fetched by `backend/get_stt_models.py`.
The translation model's 847 MB file is not in the repository either: the Docker build downloads it (checksum-verified), or run
`python3 backend/get_translate_model.py` once to keep it in `backend/models/translate`. Speech-to-text,
translation and LLM by Sarvam AI. Every voice in the demo conversations is a real person's; none is synthesised.

## Demo conversations

- **Doctor visit** (English, 2 people, 125 s): real voices, a GP and a role-playing patient talking through a
  headache and its medicine. An excerpt (7:35 to 9:40, the doctor's and the patient's channels mixed into one) of
  consultation `day1_consultation13` from [PriMock57](https://github.com/babylonhealth/primock57) by Babylon
  Health (Korfiatis et al., 2022), licensed CC BY 4.0, with its human transcript. The doctor's voice is registered
  beforehand from another part of the same consultation, so the demo shows a saved voice being named on its own.
  Built by `scripts/make_demo.py`. (Until 13 Dec 2026 this was a scripted clinic visit with text-to-speech voices.)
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

