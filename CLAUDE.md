# WhoSaid — Project Handoff (Scaler × Wispr Flow "Build for Bharat" Hackathon)

> **How to use this file:** Save it as `CLAUDE.md` in the root of your project folder. Claude Code reads that file automatically when you start `claude` in that folder, so it will have all of this context. Then just say: *"Read CLAUDE.md and let's start building WhoSaid."*

---

## 1. The hackathon

| Item | Details |
|---|---|
| Event | Scaler × Wispr Flow — **Build for Bharat** |
| Theme | **"One idea. A voice-first India."** |
| Participant | Mokshagna Manduva — registered, **playing solo** (can switch to a team before the first Round 1 submit) |
| Masterclass | "From idea to prototype", 25 Nov (completed) |

### Timeline
| Date | Milestone |
|---|---|
| 5–29 Nov | **Round 1**: three written activities (Idea → Prompt → Impact). Each unlocks after the previous one. **All three must be done by 29 Nov, 11:59 pm**, or Round 2 is closed to you. |
| 27–30 Nov | **Round 2**: build window (unlocks once Round 1 is complete) |
| 30 Nov | **Submit your build** |
| 2 Dec | R2 results / finale shortlist |
| 13 Dec | Finale on campus |

### Round 1 activity requirements
| Activity | Word limit | What it must cover |
|---|---|---|
| 01 Idea | 50–500 words, text only | (1) One specific problem people in India face; (2) who has it, where, how often; (3) the voice-first product: what people say and what it does, step by step; (4) why voice comes first |
| 02 Prompt | 80–800 words | The prompt you'd give an AI app builder: (1) users + languages/accents; (2) voice flow step by step (what people say, what the product says/shows back); (3) when things go wrong: noise, accents, mixed languages, misheard input; (4) enough detail that two builders would make nearly the same prototype |
| 03 Impact | 50–500 words | (1) Who benefits and roughly how many; (2) what changes vs today; (3) how you'd know it worked (measurable signal + target); (4) the main risk, stated honestly |

A quick AI quality check reads each submission and gives feedback; you can edit and resubmit. The site suggests using Wispr Flow to *voice* your answers.

**Submission status:** Unknown. Check the dashboard to see which activities have been submitted. Activity 1 must use the **WhoSaid** version below; earlier drafts used other names.

---

## 2. How the idea evolved (and why)

1. **Starting point:** Multi-speaker transcription ("detect and tell apart 12 voices in a conversation"), useful "in almost all fields". Technically this is **speaker diarization**, plus **speaker identification** if you want real names.
2. **Narrowing attempt 1, SHG meetings ("Bolti Bahi"):** Voice ledger for women's self-help groups (90+ lakh SHGs, 10–20 fixed members, bookkeeping is a known weak spot). **Rejected by Mokshagna as too niche.**
3. **Rejected verticals (already taken):**
   - Gram Sabha minutes → the government's **SabhaSaar** (launched Aug 2025, 92,000+ gram panchayats by Nov 2025).
   - Court depositions → **Adalat AI** (11 states, 6,000+ judges, about 20–25% of courtrooms).
4. **Everyday options considered:** doctor visits, verbal deals ("Baat Pakki"), classrooms, society/family meetings. Doctor visits was Claude's top pick.
5. **Final decision (Mokshagna):** Keep it **general**: works in any conversation. The key feature is **two ways to name voices**:
   - **Registered voices:** record a voice profile in advance; that person is automatically named in every transcript.
   - **Name them after:** the app finds each unique voice (Speaker 1, 2, 3…) and the user names them after recording; optionally save as a profile.
6. **Naming:** "Kaun Bola" → rejected as too Hindi. Neutral options considered: Nametag, Samvaad, Dhwani, Recall, WhoSaid. **Final name: WhoSaid.** (Avoid Vaani, Swara and Chorus; existing well-known projects or products use them.)

---

## 3. Final submission texts

### Activity 01 — Idea (WhoSaid version, about 455 words)

```
WhoSaid: know who said what, in any conversation

1. The problem
In India, most important decisions are made out loud, often with many people in the room, and nothing records who said what. A family leaves a clinic unsure whether the doctor said two tablets a day or three. A contractor and five workers agree on a daily wage, and a week later everyone remembers a different rate. A society meeting ends with "someone" responsible for the repair. When it matters later, there is only memory and argument: "Maine aisa kab bola?" (When did I ever say that?)

2. Who has it, where and how often
Almost everyone, almost every day: patients and families in clinics, students in classrooms taught in mixed languages, workers, shopkeepers and contractors who agree on prices and deadlines verbally, and teams, housing societies and panchayat committees. These conversations happen in person, around one phone, switching between Hindi, Telugu and English mid-sentence. Most transcription tools are built for English video calls, so this everyday Indian setting is left out. It hurts most for people who don't read or write comfortably, because they can't even take their own notes.

3. The voice-first product
1. Put one phone on the table and say "WhoSaid, start" in any language. Everyone talks normally.
2. WhoSaid separates up to 12 different voices and transcribes each person in the language they speak.
3. It names each voice in one of two ways:
- Registered voices: anyone who has saved a voice profile (ten seconds of speaking, once) is recognised by name automatically.
- Name them after: for new people, the app plays a short clip of each unknown voice (Speaker 1, Speaker 2...). You say "This is Ramesh" (or "Idi Ramesh", or "Ye Ramesh hai") and every line from that voice is relabelled. With Ramesh's consent, his voice is saved for next time.
4. When the conversation ends, WhoSaid gives a named transcript, a summary of what each person said, and the decisions and tasks with their owners, in each listener's language.
5. Anyone can ask by voice, "Sharma-ji ne deadline kab ki boli?", and hear the answer with the original clip.
6. It can be shared as a voice note on WhatsApp with people who weren't there.

4. Why voice comes first
The problem itself is spoken. These conversations already happen out loud, in mixed languages, among people who won't stop to type, and many who can't. Voice isn't a feature added to WhoSaid; it is both the input and the output. People talk as they always do, name others by saying their name, ask questions out loud and listen to the answers. Nobody has to read or write a word for it to work.
```

### Activity 02 — Prompt (791 words; written for a strong model such as Claude Fable 5.2)

If the site's counter shows more than 800, delete step 7 (Share), which saves about 20 words.

```
Build WhoSaid, a voice-first mobile web app for India that records an in-person conversation on one phone, separates up to 12 voices, and produces a transcript where every line carries the speaker's real name. Important conversations in India happen out loud, in mixed languages, and leave no record of who said what. Build the real app, not a mockup: every flow below must work end to end.

Your users and their languages:
People across India recording group conversations: families at clinics, classrooms, work sites, society and office meetings. They speak Hindi, Telugu, Tamil, Kannada, Marathi, Bengali and English, with strong regional accents, and switch languages mid-sentence. Many don't read or type comfortably, so everything must work by voice, with large buttons as backup.

The core idea: two ways to put a name on a voice
1. Registered voices: a person records a profile once, and WhoSaid names them automatically in every future recording.
2. Name them after: WhoSaid labels unknown voices Speaker 1, Speaker 2 and so on, and the user names them afterwards, optionally saving each as a profile.
This is the heart of the product; make both effortless.

The voice flow, step by step:
1. Register a voice. On People, the user says "Add a person". WhoSaid asks "What's their name?", confirms it, then shows three short sentences in that person's language to read aloud (about 10 seconds). The person being registered must say "I agree" to give consent, because a voice profile is personal biometric data. WhoSaid replies "Saved. I'll recognise Priya from now on."
2. Record. On Home, the user says "WhoSaid, start" or taps the large mic button. WhoSaid says "Recording. Talk normally." The screen shows a timer and a live transcript with one colour per speaker.
3. Stop. The user says "WhoSaid, stop". WhoSaid says: "I found 5 voices. I know 3: Priya, Arjun and Dr Rao. 2 are new. Let's name them."
4. Name new voices. For each unknown speaker, WhoSaid plays a 5-second clip of their clearest speech and asks "Who is this?" The user answers in any language: "This is Ramesh", "Idi Ramesh", "Ye Ramesh hai". WhoSaid extracts the name, confirms it, and relabels every line from that voice. It then asks "Save Ramesh's voice for next time?" and saves only if Ramesh says "I agree". "Skip" keeps the Speaker label.
5. Results. A named transcript, a short summary per person, and decisions and tasks with owners and dates. One toggle switches between the original words and the user's language.
6. Ask. The user holds the mic and asks, "When did Sharma-ji say the deadline is?" WhoSaid answers aloud and on screen in the user's language, highlights the source lines, and plays the original clip as proof. If the conversation doesn't contain the answer, it says so plainly.
7. Share. "Send this to Ramesh" creates a short voice and text summary and opens WhatsApp only after the user confirms.

What the product says or shows back:
Everything spoken also appears on screen, and every action is confirmed aloud. Each transcript line shows the speaker's name, a timestamp and a play button, so users can always check the original audio.

Noise, accents, mixed languages and misheard input:
Trust matters more than completeness: a wrong name on a line is worse than an empty one.
- Noise: when audio quality drops, say and show "Too noisy, move the phone to the centre". Mark low-confidence lines grey as "[unclear]" with a replay button. Never guess words.
- Mixed languages: detect language per line and keep words exactly as spoken; translations appear only in the translated view.
- Uncertain match: label weak matches "Priya?" and confirm them during naming; if rejected, treat as a new speaker.
- Wrong grouping: the user can tap a line and say "This isn't Ramesh" to reassign it, or "Speaker 2 and Speaker 5 are the same person" to merge them. Clips under one second never create new speakers.
- Misheard names or commands: repeat back and spell out, "Ramesh, R-A-M-E-S-H. Correct?" After two failed attempts, offer a keyboard.

Build details:
Screens: Home, Recording, Name Speakers, Results, Ask, People, Settings. Data: Person (name, voice embedding, consent date), Recording (date, audio, duration), Segment (start, end, speaker, text, language, translation, confidence). Keep speech-to-text, diarization and voice matching behind one interface so a real Indian-language service can be plugged in. Include a demo mode with a bundled three-person, code-mixed sample conversation so every flow works without API keys.

You're done when someone can register one voice, record or load the demo, see that voice auto-named, name the others by speaking, ask a question and hear an answer with its clip. Don't stop to ask questions; make sensible decisions and list them at the end.
```

### Activity 03 — Impact (452 words)

```
Who benefits, and roughly how many:
Anyone in India who has conversations where several people speak and something important is decided. India has crossed 800 million internet users, and 57% of urban users prefer content in Indian languages, so most of them are poorly served by English-first transcription tools. We start with three groups where "who said what" matters most:
- Families at doctor visits, who need to remember instructions and pass them on to relatives who weren't there.
- Informal workers and the people who hire them. Over 31 crore unorganised workers are registered on e-Shram, and most agree wages and work verbally.
- Students, teams, housing societies and committees, whose decisions usually live in one person's memory.

What changes compared with today:
Today, one person takes notes, if anyone does, in one language and from memory. Later, people argue about what was said. With WhoSaid:
- Every line has a name and the original audio, so "who said what" becomes something you can check, not argue about.
- Decisions and tasks are tied to the person who agreed to them.
- Everyone gets the conversation in their own language, as text or voice. People who can't read or type get their own record for the first time.
- Nobody has to be the note-taker, so everyone can take part.
- Voices registered once are recognised in every future conversation, so the app gets more useful with every use.

How you'd know it worked:
A 4-week pilot with 100 users across three settings: a clinic, a college and a small construction site. Targets:
- Accuracy: at least 90% of transcript lines carry the correct name for registered voices, and at least 80% for voices named afterwards, in groups of up to 12.
- Effort: users name all new speakers in under 60 seconds.
- Recall: a day later, users with WhoSaid answer at least 30% more questions about the conversation correctly than users without it.
- Habit: at least 40% of users record a second conversation within two weeks, with an average of three or more saved voice profiles each.
- Trust: fewer "I never said that" disputes reported in pilot groups compared with the month before.

The main risk:
A wrong name on a line could start an argument instead of settling one. Accuracy drops in noisy rooms, with overlapping speech and with similar-sounding voices. We reduce this by marking uncertain lines as "[unclear]" or "Priya?" rather than guessing, and by keeping the original audio one tap away so anyone can check. A second risk is people recording others secretly. WhoSaid announces when recording starts, shows a visible indicator, and saves anyone's voice profile only after they say "I agree".
```

**Note:** The pilot numbers (90% / 80% accuracy, 30% better recall, 40% repeat use) are **targets Mokshagna chose**, not research findings. If judges ask, call them goals. The statistics (800M internet users, 57% Indic preference, 31 crore e-Shram) are sourced; see Section 7.

---

## 4. Product spec (what to build in Round 2)

### Core concept
One phone records an in-person conversation, separates **up to 12 voices**, and produces a transcript where every line is labelled with a **real name**, using:
- **Registered voices:** a 10-second enrolment; the person is auto-named in future recordings.
- **Name them after:** unknown voices become Speaker 1..N; the user names them by voice ("This is Ramesh" / "Idi Ramesh" / "Ye Ramesh hai") and can save them as profiles. The two paths feed each other.

### Screens
Home · Recording · Name Speakers · Results · Ask · People · Settings

### Voice commands and responses
| User says | WhoSaid does / says |
|---|---|
| "Add a person" | Asks the name, confirms it, shows 3 sentences to read (about 10 s), requires "I agree", says "Saved. I'll recognise Priya from now on." |
| "WhoSaid, start" | "Recording. Talk normally." Shows a timer and a live, colour-coded transcript |
| "WhoSaid, stop" | "I found 5 voices. I know 3: Priya, Arjun and Dr Rao. 2 are new. Let's name them." |
| "This is Ramesh" (any language) | Extracts the name, confirms it, relabels all of that voice's lines, asks "Save Ramesh's voice for next time?" (needs Ramesh's "I agree") |
| "Skip" | Keeps the Speaker N label |
| "When did Sharma-ji say the deadline is?" | Answers aloud and on screen, highlights the source lines, plays the original clip; says plainly if the answer isn't there |
| "Send this to Ramesh" | Creates a voice and text summary; opens WhatsApp only after confirmation |
| "This isn't Ramesh" (on a line) | Reassigns that line |
| "Speaker 2 and Speaker 5 are the same person" | Merges the two speakers |

### Error handling and trust rules
- **Guiding principle:** a wrong name on a line is worse than an empty one.
- Noise → "Too noisy, move the phone to the centre"; low-confidence lines shown grey as `[unclear]` with replay; never guess words.
- Mixed languages → language detected per line; original words kept exactly; translation only in the translated view.
- Weak voice match → labelled "Priya?"; confirmed during naming; if rejected, treated as a new speaker.
- Clips under 1 second never create new speakers.
- Misheard name or command → repeat back and spell out; after 2 failures, offer a keyboard.
- Privacy → voice profiles only with spoken consent, stored encrypted, deletable; recording announced aloud plus a visible indicator.

### Data model
- **Person:** id, name, voice_embedding, consent_date
- **Recording:** id, date, audio, duration
- **Segment:** start, end, speaker (person_id or temp Speaker N), text, language, translation, confidence

### Must-haves for the demo
- **Demo mode** with a bundled 3-person, code-mixed sample conversation, so every flow works without API keys or live audio. This protects the judged demo, since live speaker separation is the most fragile part.
- **Definition of done:** register one voice → record or load the demo → that voice is auto-named → name the others by speaking → ask a question → hear the answer with its clip.

---

## 5. Technical research and recommended stack

### Can Wispr Flow do this?
No. Wispr Flow is a **dictation app** (speak → it types into any app). It can translate dictations (Command Mode on Pro; translation on Android), but it handles one person dictating, not a 12-person recording, and isn't designed as a backend your app calls. **Use it to voice your hackathon answers**, which the organisers encourage.

### APIs and models
| Option | What it gives | Cost | Notes |
|---|---|---|---|
| **Sarvam AI** (recommended main engine) | Speech-to-text + **diarization** + **translation** in one call; 22 Indian languages; code-mixing (Hinglish/Tanglish); word-level timestamps | STT + Translate + Diarization **₹45/hour**; **₹100 free credits** for new accounts (cut from ₹1,000 in June 2026), roughly 2 hours of audio | Python SDK: `pip install sarvamai`. For translation use `/speech-to-text` with `model="saaras:v3"`, `mode="translate"` (the old `/speech-to-text-translate` endpoint is legacy). |
| **Bhashini** (Government of India) | Free ASR, translation and TTS in 22 languages | **Free** (register once for API keys) | Diarization support not confirmed; use for free translation and text-to-speech |
| **pyannote.audio** (open source) | Speaker diarization + speaker embeddings | Free | Model download needs a Hugging Face token |
| **SpeechBrain ECAPA-TDNN** (open source) | Speaker embeddings (voiceprints) | Free | For registered voices |
| **AI4Bharat IndicTrans2** (open source) | Translation between Indian languages | Free | Self-hosted |
| **Whisper** (open source) | Transcription | Free | Translates **only into English** |

### Important architecture point
Diarization labels (Speaker 1, 2, 3) only hold **within one recording**. Sarvam won't know that Speaker 2 today is Priya from last week. **Registered voices need your own voiceprint store:**
1. At enrolment: compute an embedding (SpeechBrain ECAPA or pyannote embedding) from about 10 s of speech → save it on the Person.
2. After each recording: for each diarized speaker, gather their segments (skip clips under 1 s), compute an average embedding, and compare it with every saved profile using cosine similarity.
3. Above a high threshold → auto-name. In a middle band → "Priya?" (confirm). Below → new Speaker N, goes to the naming screen.
4. Threshold values must be tuned on real recordings; starting points to experiment with are roughly 0.70 (auto) and 0.55 (maybe). These are untested guesses.

### Suggested pipeline
```
Phone mic → audio file
  → Sarvam STT + diarization + translate  (segments: start, end, speaker_N, text, lang, translation)
  → Voice matcher (SpeechBrain/pyannote embeddings vs saved Person embeddings)
        → known → name | maybe → "Name?" | unknown → Speaker N → Name Speakers screen
  → LLM pass → per-person summary, decisions, tasks + owners + dates
  → TTS (Sarvam Bulbul or Bhashini) → spoken summaries and answers
  → Ask: retrieve matching segments → answer + clip timestamps
```

### Possible stack (suggestion, not decided)
- Frontend: mobile-first web app or PWA (React/Next.js) using the MediaRecorder API for audio and the Web Speech API or Sarvam streaming for wake phrases and commands.
- Backend: Python (FastAPI), because pyannote, SpeechBrain and the Sarvam SDK are all Python.
- Storage: SQLite or Postgres for Person/Recording/Segment; encrypted embeddings.
- Demo mode: bundled sample audio plus precomputed segments JSON.

---

## 6. Open items and next steps
1. **Confirm Round 1 status** on the dashboard; make sure Activity 1 uses the WhoSaid text, then submit Activities 2 and 3 before **29 Nov, 11:59 pm**.
2. Sign up for **Sarvam** (₹100 free credits) and **Bhashini** (free keys); get a **Hugging Face token** for pyannote.
3. Build the **voice-matching module** first (enrol → embed → match → maybe/unknown). This is the core differentiator and the riskiest part.
4. Record or prepare the **3-speaker code-mixed demo sample** and its precomputed segments.
5. Build the screens in order: People (enrol) → Record → Name Speakers → Results → Ask → Share.
6. Tune match thresholds on real recordings; measure correct-name accuracy.
7. Prepare answers for likely judge questions: privacy/consent (biometric data), noisy rooms, how this differs from Otter/Fireflies (built for in-person, Indian, code-mixed conversations; persistent voice profiles; voice-first for people who don't read).
8. **Build submission due 30 Nov.**

---

## 7. Sources (from research during the chat)
- SabhaSaar adoption (92,034 gram panchayats by 28 Nov 2025): https://www.constructionworld.in/amp/latest-construction-technology/ai-tool-sabhasaar-adopted-by-over-92000-gram-panchayats/82666
- Adalat AI (11 states, 6,000+ judges): https://analyticsindiamag.com/ai-features/yc-backs-indias-legal-tech-nonprofit-adalat-ai-as-it-takes-courtroom-ai-global
- DAY-NRLM SHG numbers: https://kashmirlife.net/jammu-kashmir-has-96637-women-shgs-under-day-nrlm-lok-sabha-told-447478/
- India 800M+ internet users (IAMAI): https://businessworld.in/article/rural-areas-will-be-growth-driver-of-internet-smartphone-penetration-in-india-iamai-530554
- 57% of urban users prefer Indic-language content (IAMAI): https://theprint.in/economy/rural-areas-will-be-growth-driver-of-internet-smartphone-penetration-in-india-iamai/2234947
- e-Shram 31.89 crore registrations (Aug 2026): https://static.pib.gov.in/WriteReadData/specificdocs/documents/2026/aug/doc_9692_20260825_14270901.pdf
- Wispr Flow translation (Command Mode on Pro): https://www.producthunt.com/p/wisprflow/wispr-flow-for-windows?page=4
- Wispr Flow Android translation: https://www.techcrunch.com/2026/02/23/wispr-flow-launches-an-android-app-for-ai-powered-dictation/
- Sarvam pricing: https://docs.sarvam.ai/api/getting-started/pricing
- Sarvam free-credit change (June 2026): https://docs.sarvam.ai/api-reference-docs/changelog.md
- Sarvam STT features: https://www.sarvam.ai/speech-to-text
- Sarvam translate endpoint change: https://docs.sarvam.ai/api/changelog.md
- Bhashini free APIs: https://apolitical.co/en/navigator/case-studies/india-using-ai-to-make-government-services-available-in-22-languages

---

## 8. Build status (Round 2) — updated 27 Nov 2026

**Architecture:** `docs/ARCHITECTURE.md` is the rebuild guide. Update it in the same commit as any change to models, pipeline, thresholds, tables, endpoints, screens or dependencies.

Theme chosen: **Everyday access for all**. Deadline **30 Nov 2026, 11:59 pm** (single submission).

Built and working (see README.md for the full flow):
- Single Docker service, `docker compose up --build` → http://localhost:3000 (host port overridable with `PORT`; port 3000 is busy on Mokshagna's Mac, test with `PORT=3080`). Starts with no `.env`.
- Speaker separation is **our own pipeline** in `backend/app/voice.py` (Silero VAD + 3D-Speaker **ERes2NetV2** voiceprints via sherpa-onnx + average-linkage clustering at 0.40 + nearest-centre reassignment), not pyannote: sherpa's built-in pyannote diarization merged two female voices in tests; ours got all turns right. Models are committed in `backend/models` (no tokens, no downloads at runtime).
- Model + thresholds (AUTO 0.75 / MAYBE 0.65 / CLUSTER 0.35) chosen by benchmarking 6 voiceprint models on 20 real Hindi/Telugu Indic DiarBench recordings — results in `docs/benchmark.md` (use them in the pitch deck). The first version's 0.50 cluster threshold over-split real audio badly (46% confusion); synthetic test voices are misleading.
- 5 Dec 2026: overlap + noise work. Benchmark harness in `scripts/bench/` (data/venvs in `~/projects/wisperflow-bench-data`, fixed dev/test sets, noisy copies incl. a simulated "hall"). Shipped: threshold 0.35 + guarded splits, noise-adaptive mode (SNR < 14 dB → 0.30, drop <5% voices), pyannote seg-3.0 overlap notes in quiet rooms (`backend/app/overlap.py`). Denoisers (GTCRN, DeepFilterNet3, DPDFNet, RNNoise) made names worse; Sortformer best in quiet rooms but fails in crowds. Tip for the finale: register voices in the hall itself.
- Sarvam (optional key): saaras:v4 STT per turn (sync endpoint, ≤30 s), mayura translate, sarvam-105b chat for summaries/Q&A. Without a key: keyword Q&A fallback, demo has bundled text + insights.
- 12 Dec 2026: translation has a last fallback on this computer (`backend/app/localmt.py`, IndicTrans2 indic-en distilled 200M via CTranslate2): Claude → Sarvam → local, English only, lines flagged `translation_offline` and redone by a service later. The 847 MB model is git-ignored (`backend/models/translate`); the Docker build downloads it, or `python3 backend/get_translate_model.py`. Trial results in `docs/benchmark.md` ("Offline translation").
- 12 Dec 2026: words have a last fallback on this computer too (`backend/app/localstt.py`, AI4Bharat IndicConformer for Hindi and Telugu via onnx-asr): used with no Sarvam key, or when Sarvam can't write them (no internet, a Wi-Fi sign-in page, no credit left, a wrong key, timeouts: `diag.stt_down`), quiet rooms only, unsure lines left empty, lines flagged `stt_offline` and redone by Sarvam later. Models (138 MB each) are git-ignored in `backend/models/stt`; the Docker build downloads them, or `python3 backend/get_stt_models.py`. With both fallbacks a quiet-room Hindi or Telugu conversation gets voices, names, words and English with no key and no internet. Later on 12 Dec: English too (NVIDIA Parakeet CTC 110M, 132 MB, `backend/models/stt/en`), because the Indic models wrote English as Telugu letters; the language is picked from the models' own confidence (English 31/31 real conversations, Hindi/Telugu 25/25, code-mixed stays Indic), and a conversation that sounds like none of the three gets no words (`diag.local_skipped = "language"`).
- 12 Dec 2026: the summary has a last fallback too (`backend/app/localinsights.py`): with no key, or when the LLM call fails, it is put together by rules on this computer (who spoke, each person's key lines quoted, promises found by their wording with a date only when one clear day is named, agreements). Counts and quotes only, marked on the page, redone by "Write it again with AI".
- 12 Dec 2026: Sarvam failing in any way (no internet, Wi-Fi sign-in page, no credit, wrong key, timeouts, rate limits) now ends with words written on this computer, not with none (`pipeline._transcribe_all`, `diag.stt_down`); `scripts/sarvam_failures.py` plays each failure with a fake Sarvam.
- 12 Dec 2026: fixes from a mentor-style test of the final build (list and reasons in the decision log of `docs/ARCHITECTURE.md`): Ask falls back to keyword lines when the model fails; "hmm" is not consent to save a voice; a saved voice is never changed by a different-sounding voice with the same name; demos have "Start demo again"; a mic tap after a shown-only reply listens; a name said after a naming pause carries on the naming; Forward into `#/record` no longer records; spoken commands fall back to the models on this computer (`/api/stt`); `RATE_LIMIT_SCALE=10` in the finale `.env` (one laptop = one address for every visitor).
- 12 Dec 2026: "How this was worked out" panel on the conversation page (`frontend/src/hood.jsx`, data in `recordings.diag` from `voice.diarize` + `pipeline.process`): voiceprint counts, room level, each voice's match score against the thresholds, timings, and what ran on this computer vs the internet. Built for the finale's "build depth" criterion (50% of round 1).
- 13 Dec 2026: voice agent rebuilt (branch `voice-agent`): one path for everything said to the app, hear (`speech.js hear`: the clip to `/api/stt` with the app language, the browser's words live and as another reading) → understand (`/api/understand`, `backend/app/nlu.py`: rules first, 98.9% of 550 test sentences with no model; the language model for the rest) → act (`voice.jsx`: standing question, screen, app-wide, else "Sorry, I didn't understand that" with what works here; nothing is searched just because nothing matched) → show (one voice bar). Short clips are heard on this computer by their own rule (`localstt.hear_short`); the app knows and says when Sarvam refuses the key (`sarvam_state`). Tests: `scripts/nlu_test.py`, `scripts/stt_short_test.py`, `scripts/voice_e2e_test.py`, and the browser scenario suite in `scripts/voice`. The Sarvam key ran out of credit on the night of 12 Dec; with a new key on the morning of 13 Dec the Sarvam short-clip path and the model path were tried live (24 clips, 18 sentences: `docs/benchmark.md`, "Short commands and questions"), not yet at scale.
- 13 Dec 2026: visit report for clinic and hospital conversations (`backend/app/report.py`, `frontend/src/report.jsx`, `recordings.report`, `POST /api/recordings/{id}/report`): separate from the summary and written only on request, so other conversations are untouched. Every item cites a transcript line and copies the words it read; numbers (English, Hindi and Telugu number words) and medicine names are checked against that line, and what fails is shown as the person's own words. The card is a plain report (headings and lists, no links into the recording). Needs a language model (no rule-built version); the clinic demo carries a bundled report. Tests: `scripts/report_test.py`; trial in `docs/benchmark.md` ("The visit report": three hand-typed transcripts, no real hospital recording yet). No voice command for it yet.
- 13 Dec 2026: the word said first is "Note" ("Note, start", "Note, stop"); "WhoSaid, start" still works. Chosen by a trial of nine words with synthesised Indian voices (`docs/benchmark.md`, "The starting word": Note 24 of 24 with Sarvam and on this computer, WhoSaid 22 and 16); not yet said through a real microphone. The Round 1 texts above keep "WhoSaid, start" as submitted.
- 13 Dec 2026 (afternoon): the lead story is no longer the clinic but someone who meets many people in a day (a mentor going round project teams, a seminar). Two features for it: (1) a voice that says its own name in the conversation ("My name is Ravi", or the reply to "What's your name?") is named with no naming step (`backend/app/intros.py`, rules for English, Hindi and Telugu plus the model when there is one; only the name is kept, the voiceprint still needs "I agree"; `scripts/intros_test.py`, 107 of 110 short transcripts, no name where none belongs); (2) "Tell me who this is", a switch (off by default) that, while recording, speaks and shows a short recap of a known person when they give their name (`backend/app/whois.py`, `frontend/src/whisper.js`). "Tell me who this is" also checks the last seconds of sound against the saved voices in the background (`POST /api/whois/voice`), so it can answer at the question itself and when the name is misheard; it still speaks only when a name is asked for or given, at 1.07 times the usual pace. Both were tried with synthesised voices and through the endpoints only, not with a real microphone or a real recording. Landing page wording, placeholders, pitch script and runbook follow the new story; the deck slides still lead with the clinic.
- Voice commands: browser Web Speech API (keyless in Chrome); Sarvam `/api/stt` fallback. Spoken prompts in en/hi/te (`frontend/src/lang.js`).
- Demo: every voice is a real person's (13 Dec 2026: the scripted clinic visit made with macOS `say` voices was removed). `scripts/make_demo.py` builds `backend/demo/` from PriMock57 (Babylon Health, CC BY 4.0): two minutes of a real GP and a role-playing patient, in English, with "The doctor" pre-registered from another part of the same consultation, a bundled summary and visit report. The other three demos are real Hindi and Telugu recordings (Indic DiarBench).
- Local Homebrew ffmpeg is broken on this Mac (missing libx265); Docker image has its own ffmpeg.

Still to do: real-device testing of voice flows, overlap detection (biggest DER gap), optional real demo recording, pitch deck PDF (text-only is read), ≤3 min YouTube demo, public GitHub repo, optional live link.
