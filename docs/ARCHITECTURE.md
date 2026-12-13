# WhoSaid architecture (rebuild guide)

> Keep this file current. Every change to how WhoSaid works (new endpoint, table, model, threshold, screen,
> dependency) updates the matching section here in the same commit. Goal: someone with only this repo and
> this file can rebuild WhoSaid from zero.

Last updated: 12 Dec 2026 (words and translation on this computer as last fallbacks, the "How this was worked out" panel, voice-flow fixes; before that, 11 Dec: nine prompt languages, eyes-free mode, clips as proof, spoken questions through Sarvam; before that, 10 Dec: Studio design joined with the finale-prep features).

---

## 1. What the product does

Put one phone or laptop in the middle of an in-person conversation and talk normally, in any mix of Indian
languages. WhoSaid:

1. **Separates the voices** (speaker diarization), offline, on CPU.
2. **Names them**:
   - *Registered voices*: a person records ~10 s once and is auto-named in every future recording.
   - *Name them after*: unknown voices become "Speaker 1, 2…"; the user names them by voice ("This is
     Ramesh" / "Ye Ramesh hai" / "Idi Ramesh"), and can save the voice for next time.
3. **Transcribes** each turn (Sarvam speech-to-text, 22 Indian languages, code-mixed).
4. **Understands** it: summary per person, decisions, tasks with owners; answers questions ("Who will book the
   test?") with the supporting lines and the original audio clip.
5. Marks where **two people talk at once** ("Ramesh talking at the same time" + ▶).
6. Knows **who "you" are** (one person marked as the main user) and puts promises made by you or to you into
   **your calendar** with a tap: a prefilled Google Calendar page or an .ics file, no account (§5a).

Trust principle everywhere: **a wrong name on a line is worse than no name.** Weak matches are shown as
"Priya?" for confirmation, low-confidence lines are faded with "?", and the original audio is one tap away.

Privacy principle: **a voiceprint is stored only with the person's consent.** Registration asks for a spoken
"I agree" (or a tap) before recording; naming a voice asks "Save Ramesh's voice for next time? Ramesh, say I
agree." once, with a 5 s listen (silence = name only); typed naming has a "Remember this voice" box, off by
default. Deleting a person erases every print of them, including each conversation's centroid for their voice.

How it is run: locally. `git clone`, optionally put keys in `.env`, `docker compose up --build`, open
http://localhost:3000. With no keys, voice separation, naming, registration and the bundled demos all work.

---

## 2. System overview

```
Browser (React 18 + Vite, no UI library)            Server (one Docker container, FastAPI, Python 3.12)
────────────────────────────────────────            ───────────────────────────────────────────────────
Mic → MediaRecorder (webm/opus or mp4)  ── POST ──▶  guard.py: extension, size, rate limits, job queue
Voice commands: Web Speech API (browser)             audio.py: ffmpeg → 16 kHz mono WAV (whitelisted demuxers)
  (fallback: POST /api/stt → Sarvam)                 pipeline.py (background thread):
Replies on screen + spoken (say() → POST /api/tts)     voice.diarize()  ── voice.py + overlap.py (ONNX, CPU)
Path router: /home, /results/12 …                      voice.match_speakers() vs saved voiceprints
                                                       sarvam.transcribe() per turn (optional key)
                                                     insights.py: summary / tasks / Q&A (Claude or Sarvam LLM,
                                                       keyword fallback without keys)
                                                     localinsights.py: summary and promises by rules on
                                                       this computer (no key, or the service failed)
                                                     report.py: visit report for a clinic or hospital
                                                       conversation, only on request (§4c)
                                                     localstt.py: words on this computer (IndicConformer,
                                                       Hindi and Telugu; Parakeet, English), the last fallback
                                                     localmt.py: translation into English on this computer
                                                       (IndicTrans2, CTranslate2), the last fallback
                                                     memory.py: search, people, promises, ask everything, "you"
                                                     calendar.py: promise dates, Google links, .ics
                                                     share.py: Sarvam Bulbul speech (cached), minutes,
                                                       spoken recap for voice notes
                                                     db.py: SQLite (WAL) in /data/whosaid.db
                                                     main.py: REST API + serves the built web app
```

Single container, single port (3000). Docker volume `whosaid-data` → `/data` holds the database and audio.

---

## 3. Speaker separation pipeline (`backend/app/voice.py`, `overlap.py`)

Input: 16 kHz mono float32. All models run with sherpa-onnx / onnxruntime on CPU, `VOICE_THREADS` threads.

| Step | What | Key settings |
|---|---|---|
| 1. VAD | Silero VAD finds speech regions | threshold 0.5, min silence 0.3 s, min speech 0.25 s, max 30 s |
| 2. Windows | 1.5 s windows, 0.75 s hop, inside each region; regions < 0.5 s get no window | `WIN`, `HOP`, `MIN_WIN` |
| 3. Voiceprints | 3D-Speaker **ERes2NetV2** embedding per window, unit-normalised | `speaker_embedding.onnx` |
| 4. Room check | SNR estimate: 80th pct of speech-frame energy − 15th pct of all frames (400-sample frames). Below `NOISY_SNR_DB` (14 dB) the room is "noisy" | `snr_estimate()` |
| 5. Clustering | Quiet rooms: average-linkage agglomerative on cosine similarity, stop below `CLUSTER_THRESHOLD` 0.35. Noisy rooms (11 Dec): capped Ward, merge cost `sqrt(2·mi·mj/(mi+mj))·|mean_i − mean_j|` with `m = min(size, 40)`, stop at cost ≥ `NOISY_WARD_CUT` 2.6 (one voice found: cut × 0.85, up to 4 times; no "+0.05" step). `NOISY_WARD_CUT=0` falls back to average linkage at 0.30 | `_cluster()`, `_cluster_ward_cap()` |
| 6. Clean-up | Clusters < max(1 s, 3% of speech) never become speakers; 3 rounds of nearest-centroid reassignment (k-means style); A-B-A single-window flips smoothed | `_diarize_once()` |
| 7. Guarded splits | One voice found → raise threshold in 0.05 steps up to `SPLIT_UP_TO` 0.60, accept a split if the smaller voice has ≥ 15% of speech. ≥ 2 voices → try threshold + 0.05 once, accept only if it adds a voice and every voice keeps ≥ 15% | `diarize()` |
| 8. Noisy mode | Drop voices with < 5% of speech (background talkers); overlap detection off | `NOISY_MIN_SHARE` |
| 9. Turns | Window labels stitched into turns (cut halfway between differing windows), same-speaker pieces < 0.6 s apart merged, hard split at 25 s (Sarvam sync STT limit 30 s) | `MERGE_GAP`, `MAX_SEGMENT` |
| 10. Confidence | Per turn: cosine of the mean window print inside it vs its speaker centroid (< 0.55 shown faded) | no extra model run (memory) |
| 11. Best clip | Per speaker, a confident 3-8 s turn, used for "Who is this?" | `best_clip` |
| 12. Overlap | pyannote **segmentation-3.0** over 10 s chunks (2.5 s hop), powerset classes [∅, A, B, C, A+B, A+C, B+C]; P(overlap) = sum of the pair classes; regions ≥ 0.30 s above 0.40. The second speaker = the model's local speaker mapped onto WhoSaid speakers by agreement on single-speaker frames, else nearest other speaker within 3 s. Attached to the host turn. Quiet rooms only | `overlap.second_speakers()` |
| 13. Matching | Each speaker centroid vs each saved person's prints (max cosine). Greedy, one person per speaker. ≥ `AUTO_MATCH` 0.75 → known; ≥ `MAYBE_MATCH` 0.65 → "Priya?"; else unknown | `match_speakers()` |

Registration first checks the room (`main.register_person`): `snr_estimate` on the clip below
`ENROL_MIN_SNR_DB` (5 dB), or under 2 s of detected speech → 422 `too_noisy` ("Too noisy to remember this voice.
Move closer and try again."). Lenient on purpose: the simulated hall's registration clips score ≥ 6.9 dB, and
registering in the hall is the best way to be named there (`docs/benchmark.md`, "Registration in noise").
Then (`enrolment_voiceprint`): VAD → concatenate speech → 3 s windows every 1.5 s → mean of
embeddings. Only the voiceprint is stored, never the enrolment audio. Each person keeps up to 5 voiceprints:
the registration print first, never rotated out (11 Dec), then the newest 4 from confirmed matches
(`db.add_voiceprint(..., registration=True)` puts a new registration first).

### Models (`backend/models`, committed, no downloads at runtime)

| File | Model | Source | Licence |
|---|---|---|---|
| `silero_vad.onnx` (0.6 MB) | Silero VAD | sherpa-onnx release `asr-models/silero_vad.onnx` | MIT |
| `speaker_embedding.onnx` (71 MB, 192-dim) | 3D-Speaker ERes2NetV2, `iic/speech_eres2netv2_sv_zh-cn_16k-common` | sherpa-onnx release `speaker-recongition-models` → `3dspeaker_speech_eres2netv2_sv_zh-cn_16k-common.onnx` | Apache-2.0 |
| `segmentation.onnx` (6 MB) | pyannote segmentation-3.0 | sherpa-onnx `speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0` (`model.onnx`) | MIT (CNRS), see `segmentation.LICENSE` |

Not committed (847 MB, over GitHub's 100 MB file limit), in `backend/models/translate`, git-ignored:

| File | Model | Source | Licence |
|---|---|---|---|
| `translate/model.bin` + `config.json`, `source_vocabulary.json`, `target_vocabulary.json`, `vocab/model.SRC`, `vocab/model.TGT` (856 MB in all) | AI4Bharat **IndicTrans2**, Indic-to-English, distilled 200M ("rotary" variant), CTranslate2 format, float32 on disk, run as int8 | Hugging Face `adalat-ai/ct2-rotary-indictrans2-indic-en-dist-200M` at revision `524aade4…`, folder `indic-en-200m-ct2/ctranslate2_model` (no login; AI4Bharat's own repos need one) | MIT |

| `stt/hi/` and `stt/te/`: `model.int8.onnx` (138 MB each), `vocab.txt`, `config.json` | AI4Bharat **IndicConformer** large, CTC, int8 ONNX, one model per language | Hugging Face `OpenVoiceOS/ai4bharat-indicconformer-hi-onnx` at `8960b861…` and `…-te-onnx` at `d952dec2…` (no login) | MIT |
| `stt/en/`: `model.int8.onnx` (132 MB), `vocab.txt` (the archive's `tokens.txt`), `config.json` (written by the script) | NVIDIA **parakeet-tdt_ctc-110m**, English FastConformer, CTC branch, int8 ONNX | sherpa-onnx GitHub release `asr-models`, `sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8.tar.bz2` (104 MB; the archive and both files SHA-256-pinned) | CC-BY-4.0 |

`backend/get_stt_models.py` does the same for the speech models as the script below does for translation.
`backend/get_translate_model.py` (standard library only) fetches them with the revision and every SHA-256 pinned,
skips files already correct and continues an interrupted download. The Dockerfile runs it after copying
`backend/models`, so a folder filled in beforehand is used as it is and a fresh clone downloads during the build.

### Why these choices (benchmarks in `docs/benchmark.md`)

- ERes2NetV2 won a 6-model comparison on 20 Indic DiarBench recordings (lowest confusion, registered-voice
  EER 8.7%).
- Threshold clustering beat spectral clustering on short clips. Threshold 0.50 (first version) over-split
  badly (46% confusion), so it went to 0.40, and later to 0.35 + guarded splits.
- Overlap + noise study (5 Dec): wrong-name rate on the held-out test set fell from 17.0% to 3.0% (clean)
  and from 35% to 15.7% (simulated hall).
- Tried and dropped: denoisers in front of voiceprints (GTCRN, DeepFilterNet3, DPDFNet, RNNoise: all made
  names worse); voiceprint mean-removal; a loudness filter for background voices; NVIDIA Sortformer (best
  in quiet rooms, collapses in crowds, max 4 speakers, needs PyTorch); DiariZen (non-commercial weights,
  ~3× slower than real time on CPU); sherpa's built-in pyannote diarization (merged two female voices).

---

## 4. Recording lifecycle (`pipeline.py`, `main.py`)

1. `POST /api/recordings` (multipart `audio_file`, `title`). `guard` checks the extension, streams with a
   size limit and saves under a random name; `audio.to_wav16k` decodes with ffmpeg
   (`-format_whitelist`, `-protocol_whitelist file`, stops past the length limit).
2. A row is inserted with `status=processing`; `_start_processing` runs `pipeline.process` in a worker
   (at most `MAX_PARALLEL_JOBS` = 2 at once, queue `MAX_QUEUED_JOBS` = 10).
3. `process`: stage "Listening for different voices" → `voice.diarize` (its `snr_db` and `noisy` are saved on
   the recording at once) → stage "Matching voices" →
   speakers inserted in order of first appearance (that order = colour index) → segments inserted (with
   overlaps JSON) → if a Sarvam key is set, stage "Writing down what everyone said": each turn is cut
   (`audio.clip_wav`, 50 ms pad) and sent to Sarvam STT, 4 in parallel → `recordings.diag` is saved (how it was
   worked out: `voice.diarize`'s `info` plus voices, lines, saved voices compared, where the words came from and
   the seconds each step took; see §7 "How this was worked out") → `status=ready`. `process` starts
   with `clear_partial` (deletes the recording's segments, tasks and speakers, and its insights), so running it
   again on the same row never duplicates anything.
   - **STT retries** (`sarvam._post_with_retry`): 3 tries in all on 429 and 500/502/503/504; 2 tries when
     there was no reply at all (timeout, dropped or unopened connection); waits 1 s then 2 s (+ up to 0.25 s
     jitter), or the server's `Retry-After` (seconds or HTTP date), capped at 30 s. Other errors fail at once.
     A turn that still fails is saved with `text=''` and `stt_failed=1`. Voice commands (`/api/stt`) use 1 try:
     saying it again is quicker. Timeouts: 5 s to open a connection (`sarvam.CONNECT_TIMEOUT`, every Sarvam
     call), 25 s for a speech-to-text reply (`STT_TIMEOUT`; a turn normally comes back in 1 to 3 s).
   - **Giving up on Sarvam** (12 Dec, `pipeline._transcribe_all`). Once it is clear Sarvam won't write this
     recording, the remaining lines are marked `stt_failed` without asking, `fix_stray_languages` is skipped,
     and the words are written on this computer instead (next point). The reason is saved as `diag.stt_down`
     (`diag.stt_unreachable` is true for any of them):
     - `unreachable`: a connection that never opened (`httpx.ConnectError` / `ConnectTimeout`), or a reply
       that isn't JSON with a status under 500, which is a Wi-Fi sign-in page answering in Sarvam's place
       (`sarvam.SarvamUnreachable`);
     - `refused`: Sarvam turned the key down, HTTP 402 `insufficient_quota_error` (no credit left), 403
       `invalid_api_key_error`, 429 `seat_budget_exhausted_error` (`sarvam.SarvamRefused`, never retried);
     - `failing`: the first 3 lines got no usable reply and none worked (timeouts on a crawling connection,
       429, 5xx), or 6 in a row later; or the first 6 clips were all turned away with a 4xx (a retired model
       name); or Sarvam wrote none of a short recording's lines.
     Measured against a fake Sarvam playing each failure, 30 s of Hindi with a key set: ready with words from
     this computer in 4.4 s (402, 403, sign-in page, 400), 6 to 9 s (500, 429), 15 s (Wi-Fi joined but passing
     no traffic), and about 51 s at worst when Sarvam accepts connections and never answers (two 25 s waits).
     Before, only a connection error was handled: every other case ended with no words at all, after up to
     three 60 s waits per line. The conversation page says why ("Sarvam turned the key down (a wrong key, or
     no credit left), so N lines have no words yet. Voices and names are ready.") with Try again; Try again
     updates the reason (`_note_stt_down`). Lines Sarvam wrote before it was given up on are kept.
   - **Short clips on this computer** (13 Dec, `localstt.hear_short`, used by `/api/stt`). On 1 to 3 s clips the
     Hindi and Telugu models write English in their own letters with more confidence than the English model
     has ("yes" scored hi -0.02 against en -0.09 and became `येस`; "That would be Mokshagna" became
     `దస్ వుడ్ బీ మోక్షగ్న`), so a flat contest picked the wrong script. Now English is taken on its own score: at
     -0.30 or better (`LOCAL_STT_EN_MIN_CONF`), or at -0.50 or better (`LOCAL_STT_SHORT_EN_FAIR`) while no Indian
     model reaches -0.15 (`LOCAL_STT_SHORT_INDIC_SURE`); otherwise the surer Indian model at -0.5 or better;
     otherwise no text ("say it again"). The UI language limits the models tried: hi or te, that model plus
     English; other Indian languages, English only (these models write Tamil, Kannada and Bengali in Telugu
     letters with high confidence); English or unknown, all three. `english` is filled at -0.30 or better;
     `alternatives` holds every other model's reading at -0.5 or better, including English in Devanagari or
     Telugu letters, which the understanding step can read (names often survive there when the English model
     garbles them). Models stay loaded for `LOCAL_STT_WARM_SECONDS` (180 s; about 800 MB for the process with
     all three) and are freed before a recording job: a command is heard in 0.15 to 0.4 s warm, 1.3 s cold
     (1.45 s before). Measured in `docs/benchmark.md`, "Short commands and questions".
   - **Quick calls after a dead connection** (12 Dec, `sarvam._fail_fast`). A connection that didn't open
     marks Sarvam down for 10 s (`DOWN_SECONDS`); spoken replies, translation, chat and command understanding
     fail at once in that window instead of each waiting 5 s, and any reply from Sarvam ends it.
     Speech-to-text for a recording always really asks.
   - **Words on this computer** (12 Dec, `localstt.py`, `pipeline._transcribe_local`). With no Sarvam key, or when
     Sarvam was given up on (after a try with Sarvam only the lines it failed on, not lines it heard no words
     in), and only when the room isn't noisy (`d.noisy`), stage "Writing the words on this
     computer": CTC models run with onnx-asr on onnxruntime write every line that has no words: IndicConformer
     for Hindi and Telugu, Parakeet CTC 110M for English (punctuated, and silent on silence or noise). No model
     detects the language, and the Indic ones write English as Hindi or Telugu letters with high confidence, so
     the language comes from the models' own confidence (mean token log-probability) on the three longest turns
     (first 12 s each), each model loaded and freed in turn: English if the English model scores at least
     `LOCAL_STT_EN_MIN_CONF` (-0.30) and is not more than `LOCAL_STT_EN_MARGIN` (0.05) below the best Indic score;
     otherwise the surer of Hindi and Telugu (65 of 65 turns of 2 s or more), unless even that scores below
     `LOCAL_STT_LANG_FLOOR` (-0.45): then it sounds like another language, nothing is written and the lines are
     left as they were (`diag.local_skipped = "language"`). An English conversation goes to the English model
     only, so Indian letters never stand for English. In a Hindi or Telugu conversation each line is also heard by
     the English model: a line it is sure of (>= -0.30) and within 0.05 of the Indic score is written in English
     (`en-IN`); a line that leans English but not clearly is left empty. 12 Dec trial: 31 of 31 real English
     conversations and 0 of 25 Hindi/Telugu ones (code-mixed included) went to English; 7 of 12 in other Indian
     languages were stopped by the floor (`docs/benchmark.md`). Turns are cut at a quiet point every 12 s
     (uncut, the first half of a turn over ~20 s is dropped). A line whose score is below `LOCAL_STT_MIN_CONF`
     (-0.5; English -0.30), or with no text, stays empty with `stt_failed = 1`: unsure words are not shown.
     Lines written are flagged `stt_offline = 1`. With a key, "Write them again with Sarvam" / Try again sends
     them to Sarvam, which replaces them and clears the flag; a retry that can't reach Sarvam never blanks them.
     In a noisy room nothing is written (`diag.local_skipped = "noisy"`): in the simulated hall the confidence
     check still let through 17 of 95 lines with about 63% of their characters wrong. `diag` also has
     `local_language` (the conversation's), `local_model`, `local_english` (lines written in English),
     `local_unsure_language` (lines left empty for leaning English) and `local_scores`. One model is loaded at a
     time (~0.3 s) behind a lock and freed after it (`malloc_trim`), peak ~830 MB for the process; a Hindi or
     Telugu conversation is heard by two models, about 0.06 s per second of audio on 4 threads plus the
     three-model language check (1 minute of Telugu: 13 s locally with other containers busy, 9 s before
     English was added). Never for demos; `fix_stray_languages`
     skips these lines. Code-mixed English comes out in the Indian script.
   - **Try again / Transcribe now**: `POST /api/recordings/{id}/transcribe` re-sends lines with
     `stt_failed=1` or empty text (never hand-edited ones) through the same job queue
     (`pipeline.transcribe_missing`, one run per recording at a time). The recording stays `ready`; its
     `stage` says "Writing down the missing lines" while it runs, and the conversation page polls until it is
     empty again.
   - **Restarts** (`main.resume_interrupted`, on startup): rows still `processing` whose WAV exists are queued
     again ("Starting again after a restart"); demo rows and rows without audio are marked failed (a demo
     reloads in seconds). A `stage` left on a `ready` row by a cut-short re-transcription is cleared.
4. The UI polls `GET /api/recordings/{id}` on the Processing screen, then opens Results. Naming
   (`/api/speakers/{sid}/name|confirm|skip|merge`) and moving lines (`/api/segments/{id}/speaker`) edit rows.
5. Insights are made on demand (`POST /api/recordings/{id}/insights`), and translation too
   (`POST /api/recordings/{id}/translate`).

### 4a. Translation and its fallbacks (`main.translate`, `localmt.py`)

Lines without a translation are translated in this order; each step takes only what the one before left:

1. **Claude** (key set): 60 lines per request. A `ClaudeError` (no internet, rate limit) is kept and the next step runs.
2. **Sarvam** Mayura (key set): one line per request, 20 s timeout, a dropped connection becomes a `SarvamError`.
   It stops at the first failure, since the rest would fail the same way.
3. **This computer** (`localmt.translate_lines`), only for an English target and only when the model is in the
   image (`localmt.available()`, `LOCAL_TRANSLATE`): lines saved with `translation_offline = 1`.

If lines still have no translation and nothing at all was done, the first service error is raised (or "key not
set" without keys), as before. When a key is set, lines flagged `translation_offline` are sent again, so a service
replaces the rougher translation as soon as it can be reached; the conversation page calls the endpoint whenever
a line is untranslated or flagged. In the English view a note says "Translated on this computer, without the
internet. It may be rough; check names, days and numbers against the original." (`lang.js offlineTranslation`,
en/hi/te, English elsewhere).

`localmt.translate_lines`, per line: the script the words are written in picks the language tag (the label only
chooses between languages that share a script, since short lines can carry a neighbour's label); a line with only
Latin letters is skipped (romanised Hindi) or, if labelled English, returned unchanged; the line is split into
sentences at `। . ? !`; punctuation is spaced; every Indian script is shifted to Devanagari (the Unicode blocks
are parallel; offsets below 0x70); SentencePiece `vocab/model.SRC`; input tokens `[<src tag>, eng_Latn, …pieces]`
(at most 200 pieces); `translate_batch(beam_size=4, max_batch_size=16, max_decoding_length=256)`; pieces joined,
`▁` → space, spaces before punctuation and inside "don 't" removed. The model is loaded for the call and freed
after it (load < 1 s, ~840 MB while loaded, ~0.1 s per line on 4 threads), one call at a time (a lock).

### 4b. The summary and its fallback (`insights.generate`, `localinsights.py`, 12 Dec)

1. **Claude or Sarvam's language model** (a key set): the summary prompt of §6 ("Summary prompt"). The reply
   must be an object with an overview or people in it.
2. **This computer** (`localinsights.build`), when no key is set or step 1 raises (no internet, no credit, a
   reply that isn't a summary). If a model-written summary is already saved, the error is raised instead and
   the saved summary stays: a retry must never replace a better summary with a rougher one.

`localinsights.build` uses no language model, so it writes nothing in its own words. Everything it returns is
a count, or a line somebody said, quoted with the speaker's tag (`“…”`, at most 170 characters). Same shape as
the model's reply, with `"source": "local"`:

- Lines with no English yet are first translated by `localmt` when the model is there (saved and flagged
  `translation_offline` like any other line); quotes use the English, or the words as spoken without it.
- `overview`: who spoke, the total talking time, who spoke most (share of the time), and how many promises and
  agreements were found.
- `people`: per person, the two lines that score highest on `sum(idf of the line's content words) / sqrt(number
  of them)`, × 1.5 when the line has a digit or money in it; lines with fewer than 3 content words are skipped.
- `tasks` (promises): a line that is not a question and matches a first-person future: English `I will / I'll /
  we will / I am going to / let me` (not `will not`); Hindi in Latin letters `…unga / …ungi / …oonga`; Devanagari
  `…ूंगा / …ूँगी / …ऊंगा` and the like; Telugu `…తాను / …స్తాను / …తాము`. Matched on the words as spoken and on
  the English. `due_date` is set only when the line names exactly one clear day (today, tomorrow, the day after,
  a weekday name; English, Hindi, Telugu; "Saturday" said on a Saturday is next week); two different days or
  none leave it empty. `due_time` only for "at 5 pm" style times. `owner` is the speaker, `line_id` the line,
  `to` stays empty. At most 8.
- `decisions`: a line with something concrete in it (a digit, money, a named day), not a question, with at
  least 3 content words, followed within 6 s by a different voice whose line starts with a yes ("okay", "theek
  hai", "ठीक है", "సరే"…) and has at most 7 words: `[S3] said “…” and [S5] agreed.` At most 4.

The conversation page marks it ("Put together on this computer from what was counted and people's own words,
without a language model") with **Write it again with AI** when a key is set; with no key the Summarise button
makes it directly. The voice-note recap (`share.recap_text`) makes it too when no summary exists. Step 6 of
"How this was worked out" says which of the two wrote the summary. Checked by `scripts/smoke.py` (the clinic
demo's "I will book the test for Saturday" must come out as a promise dated on a Saturday) and
`scripts/sarvam_failures.py` (Sarvam out of credit).

Demos (`demo.py`): the bundled audio goes through the real diarization and matching; only the words come from
the bundled human transcript (`pipeline._place_lines`: every word of every line goes to exactly one detected
turn, the one that holds the word's moment or the nearest, turns of the line's own voice first within 1.5 s; so
no word is lost in the trimmed edges of a turn and none is shown twice). Every demo voice is a real person's.
The main demo (`clinic`, "Doctor visit": a real GP and a role-playing patient, PriMock57, CC BY 4.0, built by
`scripts/make_demo.py`) pre-registers "The doctor" from `enrol_doctor.wav`, cut from another part of the same
consultation, and ships a ready summary and visit report. Demos never
spend credits. The bundled demo tasks carry `to`, `line_at` (seconds: the line the promise was made in) and, only
where the words name a day, `due_weekday` ("saturday") or `due_offset_days`; `demo._insights` resolves them against
the day the demo is loaded (`calendar.resolve_demo_due`), so the calendar works keylessly on any day. On startup
`demo.upgrade_saved()` gives clinic demos loaded before this change their dates and lines (only while their summary
is still the bundled one; ticks are kept).

### 4c. The visit report (`report.py`, `report.jsx`, 13 Dec)

For a conversation at a clinic or hospital a summary that gives the gist is not enough: the family needs the
medicines, doses, tests and warning signs set out. The report is a separate thing beside the summary, so no
other kind of conversation changes: its own column (`recordings.report`, JSON), its own endpoint
(`POST /api/recordings/{id}/report`) and its own card (`report.jsx`). It is written only when a person asks.
The summary, promises, recap, sharing and Ask never read it.

**When it is offered.** `GET /api/recordings/{id}` carries `report` (once written) and `report_offer`:
`"suggest"` when `report.looks_clinical` says yes (a doctor or hospital word plus one medical word, or three
different medical words, in English, Hindi or Telugu, in the words or their English): the page shows a card
with a button. `"quiet"` otherwise: one small line under the cards ("Was this a clinic or hospital visit? Write
a visit report"). `null` when it can't be written (no words; no model and not the clinic demo): nothing is
shown. The rule only decides how the offer looks; it never writes a report.

**Writing it** (`report.generate`). One call to the configured model (`llm.chat_json`, effort medium, 60 s, asked
once more if the reply has no visit line or no items), with the recording day, the speaker key and the same
`#id [S12] mm:ss: words (English: …)` transcript the summary gets. The reply (JSON schema `report.SCHEMA`):
`clinical`, `visit` (one sentence), `people` (`speaker` tag + `role`: doctor, nurse, patient, family, other),
the sections `reason`, `doctor_said`, `tests`, `advice`, `follow_up`, `warning_signs`, `unclear` (items
`{text, line_id, quote}`) and `medicines` (`{name, dose, when, how_long, line_id, quote}`). `quote` is the
words of the cited line the item was read from, copied exactly. A reply with `clinical: false` (a wage talk,
a class) stores nothing and the page says so. There is no rule-built report: with no model the endpoint
answers `{error}` (a dose picked out by rules is not something to put in front of a family).

**Nothing is shown on trust** (`report.check`, the same for a model's reply and the bundled demo report):

1. the quote must be in the cited line (the exact words, or 80% of them when it has three or more), in the
   words as spoken or their English; if it is in another line, the item moves to that line; if it is nowhere,
   the item is dropped (`dropped` counts them);
2. every number in the item (digits, or English number words; the word "one" is not counted) must be among the
   numbers readable in that line: digits in any script, and number words in English, Hindi (Devanagari 1 to 99,
   सौ, हज़ार, डेढ़, ढाई, साढ़े, and the common romanised ones) and Telugu (script and romanised, with endings:
   రెండుసార్లు), put together as said ("two hundred ten" = 210, "six fifty" = 650, "నూట నాలుగు" = 104). If one
   is not there, the item is not shown; the person's own words go to `not_confirmed` (`{quote, line_id, why}`)
   and the page lists them under "Said, but not confirmed";
3. a medicine's name must be found in the line in any script (`nlu.supported`, the check names said to the app
   go through); otherwise the same. "tablet", "dawai", "goli" and the like are not names: the name is left empty
   and shown as "Name not said";
4. a line in a script whose number words are not read (Tamil, Kannada, Bengali, Gujarati, Malayalam) with no
   English beside it cannot be checked for numbers: the item is kept and marked `numbers_unchecked`, and the
   page says to listen to the recording.

Speakers are `[S12]` tags as in the summary; `report.retag` rewrites them when two voices are merged.
`pipeline.clear_partial` clears the report with the summary. The stored report also has `source` (claude,
sarvam or demo) and `made_at`.

**The clinic demo** carries a report (`REPORT` in `scripts/make_demo.py`, `report` in `backend/demo/demo.json`),
used unless the page asks for a model ("Write it again with AI", body `{ai: true}`), so the flow works with no
key. `demo.report` turns its letters into this copy's speaker tags by time (each bundled line goes to the voice
that speaks most of it, so names, merges and edits made since don't matter) and its `line_at` seconds into
line ids; it then goes through `report.check` like a model's reply.

**The card** (`report.jsx`, full width under the four cards): a plain report read top to bottom: the visit
line, who was there with their roles, then each section as a heading and a list. No item links into the
recording (the first version had a play button on every item; taken out on 13 Dec, see the decision log). The
`line_id` and `quote` of each item are still stored, and the checks above still run; they are just not shown.
Copy and WhatsApp (plain text from `reportText`); a line saying it is a record of what was said, not a medical
record or advice. Not built: a voice command for it, and translating the report (it is in English, like the
summary).

Checked by `scripts/report_test.py` (no key, no network: number reading, the checks above with tampered
items, the demo report coming through whole, which conversations are offered the card). Trial with a model:
`docs/benchmark.md`, "The visit report".

---

## 5. Data model (`backend/app/db.py`, SQLite, WAL)

| Table | Columns | Notes |
|---|---|---|
| `people` | id, name, voiceprints (JSON list of float lists), consent_at, is_demo, created_at, is_owner | voiceprints of a different dimension (an old model) are ignored; `is_owner` = the main user ("you"), at most one (setting one clears the others) |
| `recordings` | id, title, created_at, duration, audio_path, status (processing/ready/error), stage, error, is_demo, insights (JSON), snr_db, noisy, diag (JSON), report (JSON: the visit report, §4c; NULL until asked for) | `snr_db`/`noisy` come from `voice.diarize` (room check, §3 step 4); NULL for recordings made before they were stored. `diag` (12 Dec, a later column): `{speech_regions, speech_seconds, windows, window_seconds, method (average/ward), threshold, used_threshold, runs, split (null/one_to_two/extra_voice), first_voices, dropped_background, overlap (on/off/off_noisy/one_voice), overlap_moments, voices, lines, saved_voices, words (sarvam/demo/none/local), stt_model, stt_unreachable, local_lines, local_unsure, local_language, local_model, local_skipped (only when the local fallback applied), audio_seconds, threads, seconds {voices, names, words, total}}`; NULL on older recordings |
| `speakers` | id, recording_id, label, person_id, suggested_person_id, match_score, status (known/maybe/unknown/named/skipped), voiceprint (centroid JSON), clip_start, clip_end, speech_seconds, color | one row per voice per recording |
| `segments` | id, recording_id, speaker_id, start, end, text, language, translation, confidence, overlaps (JSON `[[speaker_id, start, end], …]`), original_text, original_translation, stt_failed | one row per turn; `original_*` are set on the first hand edit (NULL = never edited) so the edit can be undone; `stt_failed` = 1 when speech-to-text failed after retries (cleared when a retry succeeds); `translation_offline` = 1 when the translation was made on this computer (§4a), 0 when a service made it (a later column, in `db.LATER_COLUMNS`); `stt_offline` = 1 when the words were written on this computer (§4), cleared when Sarvam replaces them; the API shows it as false once a person has edited the line, and undoing the edit brings it back |
| `tasks` | id, recording_id, owner_speaker_id, owner (raw tag), text, due, done, done_at, created_at, to_speaker_id, due_date, due_time, repeats, repeat_until, line_id, calendar_event_id | promises from a summary (`db.sync_tasks`, called by `insights.generate` and the clinic demo); regenerating keeps ticks of unchanged wording; merging speakers moves their tasks (owner and "to"). `due` = the words ("Saturday"); `due_date` YYYY-MM-DD and `due_time` HH:MM only when clear (re-checked by `calendar.clean_due`: real date, recording day −1 to +3 years, real time); `repeats` daily/weekly + `repeat_until` only together; `line_id` = the line it was promised in; `calendar_event_id` reserved for Google sync (after the finale) |
| `segments_fts` | FTS5 external-content index over segments (text, translation) | tokenizer `unicode61 remove_diacritics 0 categories 'L* N* Co M*'` (vowel signs count as letters, so Indic words aren't split); kept in step by insert/update/delete triggers; built with `'rebuild'` when first created |

**People across conversations.** `speakers.person_id` links a voice to a person. A registered voice is
matched automatically; naming a voice ("This is Ramesh") always links it to the person with that name
(`db.person_for_name`, case-insensitive), creating a name-only person (voiceprints `[]`) if needed. The voice
itself is added only when the person agrees (`save_voice`). Name-only people are skipped by matching. Two different
people with the same name become one person (known limitation), so renaming a person to a name someone else has
is refused (409); joining two people (a merge) isn't built.

**Consent and erasure.** `people.consent_at` is set whenever a print is saved with consent (registration with
`consent=true`, or naming with `save_voice=true`). Confirming a "Priya?" match adds the speaker's centroid to her
prints only if `consent_at` is set (a "maybe" can only come from saved prints, i.e. someone who agreed).
`DELETE /api/people/{id}` runs in one transaction: every speaker with `person_id = id`, and every `maybe`
suggesting them, gets `voiceprint = '[]'` (the column is NOT NULL), `person_id = NULL`; by default also
`label = _next_speaker_label(rec)` (computed on the same connection so two relabels in one recording don't
collide), `status = 'unknown'`, `suggested_person_id = NULL`, `match_score = 0`. With `keep_names=true` the label
stays and `known` becomes `named`. Then the people row is deleted. A speaker whose print was erased can be named
again but not saved (`saved: false`).

Migrations: `init()` creates tables and adds missing columns with `ALTER TABLE` (pattern: check
`PRAGMA table_info`; columns added later are listed in `db.LATER_COLUMNS` and added on new and old databases
alike), and creates the FTS index if missing. `backfill()` (on every start) makes task rows for
older summaries and, once (`PRAGMA user_version` 0 → 1), links voices named before people were linked. Insights text refers to people by tags like `[S12]` (speaker id), so renaming a
speaker never requires regenerating; the UI swaps tags for current names (`lang.js fillTags`).

### 5a. The main user and promises in their calendar (`calendar.py`, `memory.me/tasks`)

- **You**: one person with `is_owner = 1`, chosen at registration ("This is me" toggle, route `#/people/0/me`
  asks "Who are you?"), on a Person page, or in Settings. `GET /api/me` also returns a *suggestion* when nobody
  is chosen: the non-demo person in the most conversations (≥ 2, strictly more than anyone else). The app asks;
  it never assumes.
- **Mine**: `memory.tasks` marks each promise `by_me` (owner speaker is one of your voices), `to_me`
  (`to_speaker_id` is yours; for older promises with no "to", your `[S<id>]` tag inside the text) and `mine`.
  It also returns `text_you` (your tags → "you") and `calendar` = `{google, ics, title}` for promises with a `due_date`.
- **Summary prompt** (`insights.SUMMARY_SYSTEM`): tasks gain `to`, `due_date`, `due_time`, `repeat`,
  `repeat_until`, `line_id` (Claude JSON schema: all required, `repeat` enum `"" | daily | weekly`; the Sarvam
  path gets the same keys from the example JSON in the prompt). `{recorded}` is replaced with the recording's
  day, time and zone (`calendar.context_line`: "Thursday 10 December 2026, 14:05 (time zone Asia/Kolkata)").
  Rules in the prompt: due_date only for a clear day ("Saturday" = the first Saturday after the recording day),
  vague or missing → empty, never guess; due_time only for a said clock time; repeat + repeat_until only when both
  the rhythm and the end are clear, else all empty with the rhythm kept in `due`.
- **Events** (`calendar.event`): title "You: book the blood test" / "Dr Rao: call you"; all-day
  (`DTSTART;VALUE=DATE`, end = next day) without a time, else 30 min in UTC; RRULE `FREQ=DAILY|WEEKLY;UNTIL=…`
  (UNTIL a DATE for all-day, a UTC date-time for timed). Description: the original line (and its translation),
  who said it and when, the words for the date, who it was promised to, the conversation and date, "Listen:
  <base>/#/results/<rec>/<line>", and "Check the date against the words above". Base = `PUBLIC_URL` or the
  request's base URL (a middleware puts it in a context variable). UID `whosaid-<rec>-<sha1(text)[:12]>@whosaid`
  (stable, so adding again updates the same event).
- **Google link**: `https://calendar.google.com/calendar/render?action=TEMPLATE&text=…&dates=YYYYMMDD/YYYYMMDD`
  (or `…THHMMSSZ/…Z`)`&details=…&ctz=<TIMEZONE>[&recur=RRULE:…]`, %20 for spaces, details ≤ 1500 chars.
- **.ics** (RFC 5545): CRLF lines, folded at 75 octets (never inside a UTF-8 character, continuation = space),
  TEXT escaping of `\ ; ,` and newlines, VERSION/PRODID/CALSCALE/METHOD:PUBLISH, UID + DTSTAMP per event, URL,
  TRANSP:TRANSPARENT. Served as `text/calendar; charset=utf-8`, attachment.
- **Client**: dated promises show "+ Add to calendar": on iPhone/iPad (`isAppleMobile`, iPadOS = Mac + touch)
  the `.ics` link (Calendar opens it), elsewhere the Google link in a new tab. "Add all my promises to calendar"
  on the Promises screen downloads `/api/tasks/ics` (open promises by or to you with a date). Nothing is ever
  written to a calendar without that tap.

---

## 6. API (`backend/app/main.py`)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/status` | which keys are set, demo available, `offline_translate` (the translation model is in the image), `offline_stt` and `offline_stt_languages` (the speech models in the image, e.g. `["hi","te"]`), limits, thresholds (auto, maybe, noisy_snr_db, enrol_min_snr_db). Also `sarvam_state` ("ok", "refused": no credit or a wrong key, "unreachable", "unknown") and `sarvam_note` (a sentence for Home and Settings; empty when there is nothing to say): what the last call to Sarvam showed, checked in the background every 2 minutes while not ok (`sarvam.probe_soon`), so the note is right from the start and clears soon after credit is added |
| GET / POST / DELETE | `/api/people`, `/api/people/{pid}` | list, register (multipart `name`, `consent` = `true` only after the person agreed, else 400, `audio_file`; optional `expected` (the sentences shown to be read) and `language`: with them the clip must contain the sentences, else 422 `not_read` (13 Dec); a clip with under 3 s of speech gets 422 `not_read`; a clip below `ENROL_MIN_SNR_DB` gets 422 `{detail, code: "too_noisy", snr_db}`), delete (`?keep_names=true` keeps the name on old conversations; always erases their prints there; returns `voices` changed) |
| PATCH | `/api/people/{pid}` | `{name}`: fix the spelling everywhere (people.name, labels of their speakers, "Name?" of maybes suggesting them); 409 `{detail, existing_id}` if another person has that name; rate-limited `rename` 120/h per visitor |
| PATCH | `/api/speakers/{sid}` | `{label}`: fix the name of a named voice linked to nobody (kept after its person was deleted); 409 if it has a person (rename the person), 400 if unnamed; rate-limited `rename` |
| GET / POST | `/api/recordings` | list (with speaker labels and colours), upload. An upload is an audio file (up to `MAX_UPLOAD_MB`, 50) or a video (MP4, MOV, MKV, AVI, M4V, MPG, WMV, FLV, TS, 3GP; up to `MAX_VIDEO_MB`, 500): ffmpeg takes the first sound track out as 16 kHz mono WAV (`audio.to_wav16k`, `-map 0:a:0 -vn`) and the uploaded file is deleted at once; a video with no sound is refused with "Couldn't find any sound in that video" |
| GET / POST | `/api/demos`, `/api/recordings/demo` | demo catalogue, load a demo (reuses an existing one) |
| POST | `/api/recordings/{id}/fresh` | demos only: delete this copy (with the names, merges and edits made in it) and open the demo as new; returns the new `{id}`. The conversation page's **Start demo again** button. People saved from the old copy stay |
| GET / PATCH / DELETE | `/api/recordings/{id}` | full recording (speakers, segments with `edited`, `stt_failed`, `stt_offline` and `translation_offline` flags, insights, `diag`); rename (`{title}`, ≤120 chars); delete (also removes the audio and its peaks cache) |
| POST | `/api/recordings/{id}/transcribe` | speech-to-text again (Sarvam) for failed or empty lines and for lines written on this computer (`stt_offline`), in the background; `{queued: n}`. 503 `key_not_set` without a Sarvam key, 400 for demos, 409 while processing; rate limit 10 per visitor / 100 per hour |
| GET | `/api/recordings/{id}/audio`, `/clip?start&end[&format=mp3]` | full audio; a WAV clip, or with `format=mp3` an MP3 (64 kbps mono, ffmpeg) to send as proof; 120 s at most |
| GET | `/api/recordings/{id}/peaks` | waveform for the player: `{peaks: [600 values 0..1], duration}`; loudest sample per slice, square-rooted; cached as `<audio>.peaks.json` |
| POST | `/api/speakers/{sid}/name`, `/confirm`, `/skip`, `/merge` | naming flow; `/name` takes `{name, save_voice}` (save_voice = consent) and returns `saved` and `voice_differs`. A person who already has a saved voice keeps it unchanged when this voice scores under `SAME_NAME_MIN_MATCH` (0.50) against all their prints (lower than `MAYBE_MATCH` on purpose: the same person on another day or microphone scores around 0.6, and adding that sample is what gets them recognised next time): the lines get the name, `saved` is false, `voice_differs` true, and the app says so (`lang.js voiceDiffers`). `GET /api/recordings/{id}` gives each speaker `voice_saved` (their person has prints) |
| POST | `/api/segments/{id}/speaker` | move a line to another speaker |
| PATCH | `/api/segments/{id}` | fix a line's words (`{text}`; keeps the original, clears the stale translation) or undo (`{revert: true}`) |
| GET | `/api/people` | everyone, with `voice_saved`, samples, conversations, talk_seconds, open_tasks |
| GET | `/api/people/{id}` | one person: stats, `conversation_list`, recent `lines` (40), `languages`, `tasks` |
| GET | `/api/search?q=&person=` | FTS search: every word prefix-matched (AND, then OR if nothing), grouped by conversation, matches marked `\x01…\x02`; also titles and people matching the text |
| GET / PATCH | `/api/tasks?done=&person=&mine=`, `/api/tasks/{id}` | promises (speaker tags in the text replaced by current names; `to_*`, `due_date`, `due_time`, `repeats`, `repeat_until`, `line_id`, `by_me`/`to_me`/`mine`, `calendar` links); `mine=true` = made by or to you; tick or untick (`{done}`) |
| GET / PUT | `/api/me` | `{me, suggestion}`: the main user (with `dated_promises`) or a suggestion to ask about; PUT `{person_id}` sets it (clears others), `null` clears; 404 for an unknown person |
| GET | `/api/tasks/{id}/ics` | one dated promise as a one-event .ics; 404 without a clear date |
| GET | `/api/tasks/ics` | every open promise made by or to you that has a date, one .ics; 409 if no main user, 404 if none dated |
| POST | `/api/ask` | `{question, person_id?}` across all conversations: names in the question pick the person, search finds up to 40 lines, the LLM answers citing line ids (no key: the best lines, said plainly); returns `lines` with recording, time and speaker |
| POST | `/api/recordings/{id}/insights`, `/ask`, `/translate` | LLM features (rate-limited). `/translate` `{target}` falls back to this computer (§4a) and returns `{translated, offline, left}`: lines translated now, how many of them on this computer, lines still without a translation |
| POST | `/api/recordings/{id}/report` | `{ai?}` → the visit report for a clinic or hospital conversation (§4c), written and stored; `{error}` when there is nothing to show (no words, no model, not a clinic visit, nothing matched its line). The clinic demo's bundled report is used unless `ai` is true. Same rate limit as the other LLM features. `GET /api/recordings/{id}` returns it as `report`, with `report_offer` (`suggest`, `quiet` or null) |
| POST | `/api/tts` | `{text, lang}` (≤800 chars) → MP3 from Sarvam Bulbul, cached in `/data/tts` by hash of model, voice, language, pace and text; language from the text's script (Devanagari → hi, Telugu → te, …; Marathi when the user's language is mr), else the user's language; 503 `key_not_set` without a Sarvam key |
| GET | `/api/recordings/{id}/transcript.txt?view=&tz=&download=` | the named transcript as plain text (`share.transcript_text`): a heading (title, when, how long, who), then one line per turn, `[00:07] Dr Rao: …`; `view` is `original` (the words as spoken), `english`, or `both` (English under each line). Unsure names keep their "?" and a line with no words says `[unclear]` |
| GET | `/api/recordings/{id}/minutes.md?tz=&download=` | minutes as Markdown: people with talk share, summary, decisions, promises as checkboxes, what each said, transcript with translations; `tz` = browser `getTimezoneOffset()` |
| POST | `/api/recordings/{id}/audio-summary` | `{lang, tz}` → MP3 voice note of a short recap (title, who spoke, overview, decisions, open promises phrased "X will …"); makes the summary first if missing; for other languages the LLM translates with a rule that names stay names (Mayura translated "Speaker 1" as "chairman 1"), Mayura as fallback; recap text in the `X-Recap-Text` header |
| POST | `/api/understand` | one meaning for any heard utterance (`nlu.py`, §7b). Request `{text, english, alternatives, screen, expect (any/name/yesno/consent/question), asked, lang, speakers, people}`; reply, always 200 with every key: `{intent, name, a, b, to, question, scope, said, denied, wake, source, ms}`. Rules first (instant), then Claude or Sarvam for what the rules can't decide (`NLU_TIMEOUT` 4 s, one retry for an unusable reply; skipped while `sarvam.state()` is "refused", used again when it is "ok"), else the rules' guess or `unknown`. A caller that sends only `{text, expect}` gets the old, smaller intent list |
| POST | `/api/stt` | short speech-to-text for spoken commands, answers and questions. Form fields: `audio_file`, `language` (the UI language or `unknown`; a hint), optional `hint` (what the app asked; logged only). With a key, `sarvam.hear_short` makes two calls in parallel, one try each, 8 s (`STT_SHORT_TIMEOUT`): saaras:v4 in `codemix` mode (`STT_SHORT_MODE`: English words in Latin letters, Indian words in their own script; sent with the UI language when it is Indian, else `unknown`) and in `translate` mode (English; `STT_SHORT_ENGLISH`). The main text is kept when its letters are Latin or its language's own script and a guessed language is English, the UI language or one of `STT_SHORT_LANGS` (hi-IN, te-IN); with an English UI, Indian letters give way to the English text; otherwise the English text is used and the main one goes to `alternatives`. A mode Sarvam turns down (400/422) switches to `transcribe` for the rest of the process. **This path is unmeasured: the key was out of credit on 12 and 13 Dec** (`scripts/stt_short_test.py --budget` measures it once there is credit). With no key, or on any Sarvam error (402 included), `localstt.hear_short` hears the clip (§3, "Short clips on this computer"). Returns `{text, language, offline, english, alternatives}`; an unsure hearing is an empty `text`; 503 `key_not_set` only with no key and no local models |
| GET | `/{path}` | the built web app (SPA fallback) |

LLM routing (`llm.py`): Claude (`ANTHROPIC_MODEL`, structured JSON output) if `ANTHROPIC_API_KEY` is set,
else Sarvam chat (`sarvam-105b`, JSON mode), else keyword fallbacks (`insights.keyword_answer`). Translation has
its own chain with a model on this computer at the end (§4a).

---

## 7. Frontend (`frontend/src`)

- `App.jsx`: **path router (13 Dec; it was a hash router)**. `/` is the landing page and the app starts at `/home` (`/new`, `/record`, `/processing/:id`, `/name/:id[/auto]`, `/results/:id[/:lineId]`, `/people[/add|/me]`, `/person/:id`, `/search`, `/tasks`, `/settings`, `/minutes/:id`). The screens still write links as `href="#/…"`: one click handler on the document turns a plain left-click on such a link into `go()` (clicks with Cmd/Ctrl/Shift/Alt, other mouse buttons, links with a `target` and `download` links are left to the browser). `go(path, {replace})` uses `history.pushState`/`replaceState` and fires `whosaid-route`; `App` re-routes on that event, on `popstate` and on `hashchange`. `fromOldAddress()` runs before the first render and on every `hashchange`: any `#/x` address (`/#/results/12` from old bookmarks, calendar events and shared texts, or `/results/3#/minutes/3` from a link opened in a new tab) becomes `/x` with `replaceState`. The server already answers every non-`/api`, non-`/assets` path with `index.html` (`spa()`); the service worker serves the cached page for any address when offline. Test helpers: `scripts/voice/lib.mjs hash()` returns `'#' + location.pathname`, so the scenarios' patterns are unchanged. Where the notes below say `#/…`, read the same path without the `#`. Before 13 Dec: hash router. No hash is the **landing page** (`landing/Landing.jsx`); the app starts at `#/home`
  (`#/record`, `#/processing/:id`, `#/name/:id[/auto]`, `#/results/:id[/:lineId]` (a line id highlights and scrolls
  to that line), `#/people[/add]`, `#/person/:id`, `#/search`, `#/tasks`, `#/settings`); ⌘K / Ctrl+K or `/` opens
  Search. Shell: a sticky top bar (logo, the navigation tabs: Conversations, Record, People, Promises, Search; the red Recording pill while recording; the always-on microphone button, theme, Settings); the four sections
  (Conversations, People, Promises, Search) are links in that bar on wide screens and a bottom tab bar on phones
  (same `<nav class="mainnav">`; the bar's blur sits on `::before` so the fixed tab bar isn't trapped inside it);
  the voice bar is a floating pill ("dock") over every screen, drawn in the other theme's colours.
- Landing page (`landing/`): `Landing.jsx` + `landing.css` + `strands.js`. The hero is a 360 vh section with a
  pinned stage; `strands.js` draws three voices as threads on a 2D canvas. Scroll progress `p` drives `sep`
  (0 = woven into one sound, 1 = three lanes that vibrate only during that person's turns) and then the name
  tags (Speaker N → name). The pointer plucks a strand when it crosses it; "Sound on" plays a note per pluck
  (Web Audio); "Speak to it" feeds a microphone `AnalyserNode` level into the threads and the headline (nothing
  is recorded or sent). Headline letters animate Geist's weight axis; a crosshair shows the time and speaker under the pointer. Below: marquee ("Who said?" in the nine app languages), **who it is for** (12 Dec, `Who`: the
  line "Maine aisa kab bola?", three users with how often it hurts (a family at the clinic, a contractor and five
  workers, a housing society), and "Why it has to be voice": the problem is spoken, not everyone reads, the proof
  is a voice), two ways
  to name a voice (voiceprint ring, naming dialogue), the four spoken commands, the not-sure rows, the demos from
  `/api/demos` (open in the app), and the closing band. Reduced motion: static threads, no letter animation.
- Screens: `Home` (**Not sent yet** first: recordings kept on this phone, with Send now / Save as file /
  Delete (asks once); then conversations, upload, demos, hands-free "WhoSaid, start"), `Recording` (`Scope.jsx`: the
  mic level scrolling past on a canvas, live browser captions, "WhoSaid, stop"; if the upload fails: "Not uploaded
  yet. Your recording is safe on this phone" (spoken, en/hi/te) with Try again / Save as file / Back home),
  `Processing` (polls stage), `NameSpeakers` (plays each unknown
  voice's clip, "Who is this?", spell-back confirm, names it, then one consent prompt `saveVoice` + 5 s listen,
  `isAgree` saves; typed names with a "Remember this voice (they agreed)" box, off by default; **Fix spelling** on
  named/known voices), `Results` = the conversation page, in this order:
  title (click to rename) and actions (name voices, delete (asks "Delete for good?" first), subtitles .srt, **Share menu** in `share.jsx`: WhatsApp text,
  copy, voice note, minutes, Markdown) → if the room was noisy (`rec.noisy`), a note "Noisy room. Names may be
  less reliable; check lines marked ?" (en/hi/te, `lang.js noisyRoom`; the SNR in its tooltip) → **player** (play/pause,
  1–2× speed, waveform from `/peaks` with each bar in the colour of whoever speaks then, a turns strip with
  dashed overlap marks, a playhead moved per animation frame without re-rendering, a keyboard slider: arrows
  ±5 s, space plays; speaker chips with talk share that hide/show a person's lines) → a row of four cards:
  **Ask about this conversation, Summary, Promises, Who spoke** (talk % per person) → **transcript**: one lane per speaker (ordered by first speech, time in a gutter) on wide
  screens when ≤5 people are shown, else a list (Lanes/List switch); the playing line is highlighted and
  followed if it was on screen; per line: ▶ play from here, ✎ tools (fix the words with undo, or move the
  line to another speaker), overlap chips that play just the overlap, Original/English with the translation
  under the original; a note above the transcript: "N lines weren't transcribed. Try again", or "This
  recording has no words yet. Transcribe now" (key set, not a demo), or the stage while that runs., `People` (everyone named, with stats, linking to their page;
  register a voice (a clip the server refuses as too noisy shows and says "Too noisy to
  remember this voice. Move closer and try again." (`lang.js tooNoisyEnrol`) with Try again): name → consent ("Priya, please say I agree", or the "Priya agrees" button; a no stops, silence
  leaves the buttons) → read 3 sentences; Delete asks first, "Also remove the name from N conversations?" with
  "Yes, remove it everywhere" / "Keep the name there" / Cancel), `Person` (name is a button: Fix spelling, changes it
  everywhere; ring avatar, conversations / talk time / open promises,
  Ask about them, their promises, conversations with their talk share, what they said lately), `Search`
  (search as you type, highlighted lines grouped by conversation, ▶ and open-in-conversation, plus Ask about
  all conversations), `Tasks` (promises: To do / Done / All, grouped by person, in two parts once the main user is set: "Promised by
  you" (your group, "You (Name)"), a line, then "Promised by others", each heading with its count and, when
  empty, a short "Nothing to do." line; with no main user it is one list without headings;
  unnamed voices grouped per conversation; a top card "You are X … Add all my promises to calendar", or "Who are
  you?" when nobody is chosen), shared pieces in `memory.jsx` (`TaskList`: owner shown as "You", "to you"/"to X",
  the date words, the worked-out date, "+ Add to calendar"; `LineCard`, `AskAll`, `Hl`), `Settings` (language,
  **You**, keys status). `me.jsx`: `useMe`, `WhoAreYou` (register my voice / pick myself / the suggestion),
  `YouSettings`, `FirstRunWhoAreYou` (on Home until answered or "Not now", `whosaid.meAsked`), `CalendarLink`,
  `fmtDue`. People: a "you" tag, and the registration flow asks "Who are you?" (`whoAreYou`/`savedYou` prompts in
  en/hi/te) with a "This is me" toggle; Person: "This is me" / "Not me".
- Installable app (PWA): `public/manifest.webmanifest` (standalone, start `/home`; icons drawn by `scripts/make_icons.py` from the same six bars as `Mark` in `ui.jsx`: the tab icon is `icons/favicon.svg`, bars only, with `prefers-color-scheme` inside the SVG, with `icons/favicon-32.png` and `/favicon.ico` as fallbacks on the graphite tile; icon URLs carry `?v=2` and the service-worker cache is `whosaid-app-v3`, both to be bumped after a redraw because `/icons` is served from the cache first; shortcuts to Record,
  Search, Promises), icons drawn by `scripts/make_icons.py` (the mark: a disc in the first three speaker colours on
  graphite; 192, 512, maskable 512, apple-touch 180) plus `icons/mark.svg` as the favicon. `public/sw.js` caches
  only the app shell (navigation network-first with the cached page offline; `/assets` and `/icons` cache-first;
  assets no longer named by the current page are pruned); it never touches `/api`. Registered in `main.jsx` in
  production builds on secure origins (https or localhost). `main.jsx` keeps Chrome's `beforeinstallprompt` for
  the Install button in Settings. The server sends `.webmanifest` as `application/manifest+json` (responses carry
  `nosniff`) and `sw.js` with `Cache-Control: no-cache`.
- **Spoken questions** (11 Dec): with a Sarvam key, `voice.listen()` sends questions to Sarvam (saaras, language
  auto-detected), the same engine as recordings, so a Telugu or mixed question works whatever the Settings language
  is. `listen({ command: true })` keeps the browser's faster recogniser for yes/no, names, consent and start/stop
  (`ask()` always, and the mic on Recording, Processing, Name voices and People). Without a key everything uses the browser.
- **Eyes-free** (11 Dec, `whosaid.eyesfree`, needs a Sarvam key): Settings → Eyes-free. Home then listens for
  "WhoSaid, start" without touching the switch; after a recording `Processing` sets `sessionStorage whosaid.readout`
  and opens `#/name/:id/auto` when there are new voices (else the conversation); `Results.readout()` plays the
  voice-note recap (`/audio-summary`, in the user's language), then asks `askHint` / `anythingElse` and answers up
  to 6 spoken questions until "stop", "no" or silence, and says `eyesDone`. `say()` speaks whenever eyes-free is on.
- **Clip as proof** (11 Dec, `clip.jsx`): every line has a send button and every promise with a `line_id` has
  **Send proof**. Both open the clip bar: the run of lines `{a, b}` is widened or narrowed one line at a time
  (Start and End steppers, 120 s at most), Listen plays it, Send fetches the MP3 and hands it to the share sheet
  with a caption (name, time and words of each line; unsure names keep "?"; conversation title and day). Where
  files can't be shared it downloads the MP3 and copies the caption. If making the clip outlives the tap, the
  clip is kept and the next tap sends it.
- Settings: language, Eyes-free, Spoken replies, *What your keys turn on* (a table built from `/api/status`; the
  row "Translation into English" reads On (Claude) / On (Sarvam) / On (this computer) / Off), Install, Privacy.
- **Voice flow, 12 Dec** (from a voice-only audit and a real-browser run with a fake microphone; where these
  notes name `smartIntent`, `smartName`, `listenQuestion` or `globalIntent`, the 13 Dec voice layer below has
  replaced the mechanism and kept the behaviour):
  - *Naming follows the announcement.* After "…2 are new. Let's name them." `Processing` opens `#/name/:id/auto`
    for the user's own recordings (demos still open their transcript), and "Name N new voices" links to the same
    route. If nobody answers "Who is this?" twice, the flow stops with `pausedNaming` and the voice stays
    unnamed (eyes-free still treats silence as skip, so it can carry on).
  - *A mic tap answers, it doesn't cancel.* `voice.jsx` counts questions in progress (`guided`: inside `ask()` and
    `listen({ guided: true })`). While one is being listened for, `tapMic` does nothing; while it is being spoken,
    the tap skips to listening. `ask()` stops as soon as its flow is cancelled (`flowRef` changed) instead of
    saying "Sorry, I didn't catch that" and listening again.
  - *Questions are not commands.* `lang.js globalIntent(text, { strict })`: a sentence starting with a question
    word is never a navigation command ("How many people spoke?" no longer opens People; "Can you start recording"
    still starts). With an LLM available (`strict`) keywords decide only utterances of 4 words or fewer and longer
    ones go to the LLM. `isStartCommand` (Home, hands-free) and `shareIntent` apply the same rule.
  - *New spoken commands on the conversation page* (`Results` voice handler, parsers in `lang.js`): "Speaker 2 and
    Speaker 5 are the same person" (`mergeIntent` → confirm → merge, the unnamed voice joins the named one),
    "Speaker 2 is Ramesh" (`speakerNameIntent` → spell-back confirm → name), "This isn't Ramesh" about the line
    that is playing (`notThisIntent` → "Who said it?" → `reassign`), "name the voices", "read the summary" (the
    spoken recap when a voice is available), "play" / "pause" / "stop", and short global commands ("go back",
    "start recording", "add a person", "help") are passed on instead of being treated as questions.
  - *Help.* "help" / "what can I say" says the hint for the screen (`App.jsx helpFor`).
  - *Stopping.* After a mic tap on the recording screen `isStopLoose` also accepts "done", "end the meeting",
    "that's it", "ho gaya"; the always-on captions accept those only when addressed ("WhoSaid, we're done").
    The mic tap does not start a second recogniser there: a browser runs one at a time, so a second one cut the
    caption recogniser off and was cut off in turn when that one restarted. `Recording` lends its recogniser
    instead (`v.setLender({ listen, cancel })`): after a tap, the next words the caption recogniser hears go to
    the command handler (7 s at most; a second tap cancels) and not into the captions.
  - *When the browser's recogniser can't reach its service* (`speech.js listenOnce`, errors `network` /
    `service-not-allowed`): the clip is recorded and sent to `/api/stt` instead, and for the next minute
    listening goes straight there. If that fails too the bar says "Listening needs the internet right now. Use
    the buttons or type instead."
  - *While recording* the global handler does nothing except show the hint: no navigation away, nothing spoken
    into the recording.
  - *Sharing.* The WhatsApp window is tried after the spoken "yes"; when the browser refuses it (the tap was too
    long ago) an "Open WhatsApp" button is shown and `tapToSend` is said, instead of claiming it opened.
  - *Spoken replies have three settings* (`whosaid.speak`: `off` default, `reply`, `on`). `reply` speaks only
    within 2 minutes of the user saying something to WhoSaid (`heardAt`, set by `listen()` and by "WhoSaid,
    start/stop"), so it answers a voice with a voice and stays silent for someone tapping. A reply that is only
    shown now stays for 0.7–2.6 s by length.
  - *History.* `go(path, { replace: true })` is used for the automatic hops (recording → processing → naming or
    the conversation), so Back goes to where the user was. A reload or Back/Forward landing on `#/record` goes
    Home instead of starting a recording by itself.
  - *Smaller:* a conversation address that doesn't exist shows "Recording not found" (not the previous
    conversation; the naming screen no longer spins forever); validation errors show a sentence instead of
    "[object Object]"; typing a name another voice already has joins the two voices, like the spoken path.
- **Visit report** (13 Dec, `report.jsx`, under the four cards, above "How this was worked out"): a card with a
  button when the words read like a clinic or hospital visit, one small line otherwise, the report once
  written (§4c). Nothing is shown when a report can't be written.
- **How this was worked out** (12 Dec, `hood.jsx`, between the cards and the transcript): a collapsed bar
  ("4 voices from 220 voiceprints · quiet room, 32.2 dB · voices and names in 12 s") that opens into five steps,
  each tagged This computer / Internet / Demo text / Not done: **Hear** (speech found, room level on a scale with
  the noisy mark), **Tell voices apart** (voiceprints → voices, the grouping rule and cut, passes, a kept split,
  background voices left out, talking-at-once moments), **Put names on them** (each voice's best match on a 0–1
  scale with marks at `MAYBE_MATCH` and `AUTO_MATCH`, and what that led to), **Write the words** (turns with words,
  the engine, failed and unsure turns), **English** (lines done on this computer or by a service). The foot gives
  the seconds per step and what ran on this computer versus over the internet. Numbers come from `rec.diag`;
  older recordings show what their voices and lines still tell. Levels over 40 dB are shown as "over 40 dB"
  (synthetic audio has almost no background).
- Words written on this computer: a note above the transcript ("These words were written on this computer,
  without the internet. They may be rough; play a line to check it.", `lang.js offlineWords`, en/hi/te) with
  "Write them again with Sarvam" when a key is set; lines the model wasn't sure of are counted as "too unclear to
  write down… left empty, not guessed"; a noisy room says why there are no words. The panel's step 4 shows how
  many turns were written here, by which model and language, and how many were left out.
- English view (`Results.translate`): the English button is enabled with a key, with `status.offline_translate`,
  or when translations exist; a note above the transcript when any shown line is `translation_offline`.
- Motion (end of `styles.css` plus `motion.js`, modelled on Lovable's interaction kit): three easings
  (`--ease-out` cubic, `--ease-quint`, `--ease-pop` overshoot). Buttons get a tint on hover (`--glow`, a
  registered `@property` so it can transition) and shrink-and-spring on press; the primary button gets a sheen.
  `motion.js` adds two document listeners: a ripple from the press point (`--rx/--ry`, `.rippling`) and a
  cursor-following light on clickable cards (`--mx/--my` with `--spot`), which also lift 2 px. Pages ease in
  with their blocks staggered; answers, citations, search marks and talk bars animate on arrival; a busy Ask
  card and the thinking mic get a rotating colour border (`--ang`); ticking a promise pops the box, draws the
  check and strikes the text (class `just`). The theme switch is a View Transition circle from the button
  (`revealFrom`). Background hovers must use `background-color`, never the `background` shorthand, or they
  wipe the glow and light layers. `prefers-reduced-motion` turns it all off.
- Name fixes by voice (`fixname.js`, used by Results and NameSpeakers): `lang.js fixIntent` reads "It's Ramesh, not
  Rames" / "Rames nahi, Ramesh" / "Rames kaadu, Ramesh" (sentences starting with a question word are skipped);
  `closestName` picks the shown name within 2 edits of either word (recognition may "correct" the wrong spelling);
  it always asks `fixConfirm` first, then `api.fixName` (person → PATCH people, else PATCH speaker). No match: the
  words go on to Ask as before.
- Keeping recordings (`pending.js`): `startRecorder({onChunk})` hands each 1 s MediaRecorder chunk to a
  session that appends it to IndexedDB `whosaid-pending` (stores `sessions` {id, title, mime, createdAt,
  seconds, bytes} and `chunks` {session, buf} with an index on `session`; chunks are ArrayBuffers, since older
  Safari can't store Blobs). Writes are chained so order is kept; leaving the screen mid-recording keeps what
  was recorded. Stop → flush → `api.upload` (3 tries, waits 1 s and 3 s, only on network errors, 408, 429 and
  5xx) → the session is deleted after the 200. A 400 refusal (too short, unreadable) deletes it; anything else
  leaves it for Home. If IndexedDB is refused (some private windows) the recording stays in memory only and
  the message says to keep the page open or save it as a file.
- **Voice layer (13 Dec, rebuilt).** One path for everything the user says to the app: hear → understand →
  act → show. Files: `voice.jsx` (context: `say`, `ask`, `listen`, `tapMic`, `dispatch`/`act`, `startFlow`,
  `expectNext`, the hands-free listener, `VoiceBar`), `speech.js` (`hear`, `listenContinuously`, spoken replies,
  the recorder), `understand.js` (the call to `/api/understand` and the checks on its answer), `rules.js` (the
  browser's own rules, built on `lang.js`, for when the server can't be reached), `translit.js` (Devanagari and
  Telugu letters read as Latin), `lang.js` (9 languages: English, Hindi, Telugu, Tamil, Kannada, Marathi,
  Bengali, Gujarati, Malayalam, each with all prompts, registration sentences and command words; a missing
  prompt falls back to English; the six added on 11 Dec need a native speaker's check; `help` per screen in
  English, Hindi and Telugu; name extraction, spell-back, tag filling, speaker colours).
  - **Hear** (`speech.js hear`). Every mic tap, every question the app asks ("Who is this?", "Correct?", "say I
    agree") and the words after the wake word use the same step: the clip is recorded (MediaRecorder, with the
    browser's noise suppression) while the browser's recogniser, if there is one, writes the words live into
    the voice bar. The clip ends on a pause measured against the room's own level (1.1 s; 1.0 s when a short
    answer is expected), on a second tap, or at 15 s; with no speech at all after 6 s it gives up. The clip goes
    to `POST /api/stt` with the app language (a hint for which letters to prefer, not a rule) and a `hint`
    (name, yesno, consent, command, question). Which words are used:
    - Sarvam heard it: Sarvam's words; the browser's go along as one more reading.
    - The models on the WhoSaid computer heard it (`offline: true`) in the app's own language, and the browser
      has words: the browser's words first, the server's as the other reading. On a two-second clip the
      browser's recogniser is the stronger of the two ("WhoSaid, start" came back from the small English model
      as "Who said Starve?", "Mokshagna" as "Marioner").
    - The models on the WhoSaid computer heard another language than the app's: their words (the browser's
      recogniser only listens in the app language).
    - The server can't hear at all (no key and no models: 503 `key_not_set`): the browser's words. Any other
      server failure with no browser words: the bar says so plainly ("I couldn't reach WhoSaid to hear that.
      Try again, or type.").
    - A short answer the browser's recogniser is already sure of (yes, no, skip, stop: `rules.js quickRule`,
      three words at most, never a name) ends the clip 0.3 s later and skips the server's hearing.
    Always-on listeners stay on the browser's recogniser: hands-free (the wake listener in `voice.jsx`) and the
    recording screen's captions, which lend their recogniser to a mic tap (`setLender`). Never two recognisers
    at once (checked by the scenario suite on every run). The captions end a recording only on the app's name
    followed by a stop ("WhoSaid, stop"): a bare "stop" or "बस" in the conversation does not.
  - **Understand** (`understand.js`). Every utterance goes to `POST /api/understand` with the screen, what the
    app is waiting for (`expect`: any, name, yesno, consent, question; `command` while recording), the question
    asked, the app language, the voices on screen and the saved people's names; the other readings go along as
    `alternatives`. The server answers with its rules (`nlu.py`, section 7b) at once, or its language model for
    freely worded sentences. The browser's rules decide only when the server can't be reached, and when the
    server's rules say "unknown" (or guess "a question") but the browser's rules are sure of a command
    ("स्पीकर 2 रमेश है", "ये रमेश को भेजो"). Checks on every answer: consent only on a clear word, read from the
    sentence itself (no letter conversion except the full phrase "I agree"), never with a "no", and the
    browser's rules never override the server on consent; while recording only "stop" and "help" mean anything.
  - **Act** (`voice.jsx dispatch`/`act`, `App.jsx setGlobal`). In order: an answer to a question still standing
    (after a pause "Who is this?" stays answerable: a tap and "that would be Mokshagna" carries on the naming,
    `expectNext`), then the open screen's handler (`useVoiceHandler(r)` gets the understood result
    `{ intent, name, a, b, to, question, scope }`), then the app-wide commands (start, demo, add a person, go
    to promises / people / search / settings / home, back, help, cancel, repeat). A question goes to the open
    conversation (as understood: `r.question`, so English heard in Telugu letters is asked in English), or to
    all of them when it says so ("in any other conversation") or none is open; a question about the list of
    promises opens Promises. Anything else: "Sorry, I didn't understand that." plus the first line of what can
    be said here and "Say help for everything". Nothing is searched just because nothing matched. Guided
    questions use `ask(question, { expect })`, which returns the understood answer; a command said instead of
    an answer ("go to promises") is done and ends the question; "no, that's Priya" is used at once.
  - **Show** (`VoiceBar`). One surface with four states, in `data-state`: listening (the question being
    answered, then the live words), thinking (three dots), speaking (the reply), idle. Under the heard words one small
    line says who heard them and who understood them (`howLine`: Sarvam / this computer / the browser; rules on
    this computer / rules in the app / the language model). The bar goes to thinking the moment the clip ends. Answers shown in a card
    (the conversation page's answer card, the all-conversations `AskPanel` in `memory.jsx`: the answer, up to 4
    cited lines with ▶ and a link, the first clip played) are not repeated in the bar. Changing screen clears
    the bar before the new screen renders, so its first question stays.
  - **Sarvam not answering** (`status.sarvam_state` refused or unreachable, `sarvam_note`): a note on Home and
    a "Sarvam right now" row in Settings; no spoken reply is tried (each would only add a wait); words come
    from the models on this computer, understanding from the server's rules. Status is asked again on every
    return to Home or Settings.
  - Screens: `Home` (no handler of its own; the Sarvam note), `Recording` (intent stop only), `NameSpeakers`
    (flow on `startFlow`/`ask` results; pause leaves "Who is this?" answerable; a name already used here
    merges; consent asked once, 6 s, agree only), `Results` (share, english, original, play, pause, summary,
    name the voices, merge, Speaker N is X, this isn't X, fix a name, questions), `People` (registration on
    `ask` results, cancel, "no, it's Priya", 409 "This voice is already saved as …" said aloud), `AskAll`
    (questions only), `Settings` (Sarvam state), `fixname.js` (takes the understood `a`/`b`).
  - **Scenario suite** (`scripts/voice`, README there): `run.mjs` drives the real app in headless Chromium
    with a fake microphone and recogniser, in English, Hindi and Telugu and six server modes (key, offline,
    nokey, bare, old, down); `e2e.mjs` plays recorded clips through the real server. Every run also fails on
    two recognisers at once, on a page error, and when the app listened while it was speaking aloud.
- `say()` shows the reply and, when the server has a Sarvam key that is answering (`sarvam_state`) and "Speak replies" (Settings, stored as
  `whosaid.speak`; **off by default**, only the value `on` enables it) is on, plays it from `POST /api/tts` through one `Audio` element (`speech.js playSpeech`);
  it resolves when the speech ends, so the app never listens to or records its own voice (Recording awaits the
  "Recording. Talk normally." announcement before starting the recorder). Any failure falls back to text only.
  Browser speechSynthesis stays unused (it sounded robotic).
- **New conversation (`#/new`, `frontend/src/screens/NewConversation.jsx`, 13 Dec).** The one place a conversation is started by hand. Two panes: *Record now* (the big ink button, `--accent`, not red since 13 Dec; `go('record')`, which sets the `recordWanted` guard so `#/record` starts) and *Upload a recording* (a dashed drop zone with the "Upload audio or video" button and the limits from `/api/status`). Under the title is the advice line ("Put the phone in the middle…"); the record pane says how to stop and the 30-minute limit, adds a line when the browser will ask for the microphone or has blocked it (`navigator.permissions`), and a line when no Sarvam key is set; a last line names the saved voices that will be named automatically and links to Add a person. **Conversations (`#/home`)** now holds the title, one button ("Record a new conversation", a link to `#/new`), the Sarvam note, "Who are you?", unsent recordings, the four recent cards, the list, the samples line and the hands-free switch; it has no record or upload controls of its own, but a file dragged over it is still uploaded (a veil while dragging, an "Uploading …" line while it is sent). Both screens share `frontend/src/upload.jsx`: `useUpload(status)` (type and size checks, `api.upload`, the hop to `#/processing/{id}`, `busy`/`error`, and window-level drag listeners so a file dropped anywhere in the window is taken) and `DropVeil`. The navigation has a **Record** tab that opens `#/new` (and `#/record` while a recording runs); the top bar's red pill appears only during a recording ("Recording", linking to `#/record`). Voice does not pass through this screen: "WhoSaid, start" records at once from any screen; on `#/new` the voice bar has its own hint (`HINTS.new`) and `screenOf()` reports the screen as `home` to the understanding step.
- **Share & export menu** (`share.jsx`, 13 Dec; it was "Share" plus a separate Subtitles button): three groups. *Send*: WhatsApp message, voice note, copy summary. *Save the transcript*: Transcript (.txt) in the language the page shows, Transcript with English (when there is English), Copy transcript, Subtitles (.srt). *Save the minutes*: print or save as PDF, Markdown. Each action says what happened ("Transcript saved to your downloads."). Older notes: WhatsApp text and copy use the same summary text; **Voice note** calls
  `/audio-summary`, shows an inline player, then hands the MP3 to the Web Share API (phones, Chrome) or downloads
  it; if the share sheet refuses because the click "expired" during generation, the item becomes "Send voice note".
  **Minutes** opens `#/minutes/:id` (`Minutes.jsx`), a plain page with a print stylesheet (rail, top bar and voice
  bar hidden, light colours, no motion) to print or save as PDF; **Markdown** downloads `minutes.md`.
- Styling: one `styles.css`, CSS variables, light/dark (`ThemeToggle`), 12 speaker colours `--spk-0…11`.
  Design direction **Studio** (10 Dec, replaces Lanes; an indigo/khadi "Threads" theme was tried the same day and
  rejected as not modern enough): neutral ground `#f5f5f6` / `#0b0c0e`, near-black ink, 1 px hairline panels,
  no gradients or glass. The interface is monochrome (`--accent` is the ink); colour belongs to voices
  (`--spk-0…11`, the Lanes set: blue, pink, green, amber first) and red (`--rec`) only means a recording is on (the Recording pill, the recording light, the stop square, the listening microphone, the progress bar). The buttons that start a recording (`.record-btn` on Conversations and New conversation, `.l-btn.rec` on the landing page) are ink (`--accent`), like every other main button.
  `.invert` flips a block to the other theme's tokens (landing bands, the voice dock). Detail comes from audio
  tools: dot-grid fields, a tick ruler under the player and the landing hero, a crosshair with a timecode
  readout, mono numerals for anything measured. Each voice is a thread: transcript lines hang off a coloured
  line with a knot; `Voiceprint` (a ring of ticks seeded by the name) stands for a person, `WaveStrip` (seeded
  bars) for a conversation, `Mark` is the logo; all three are in `ui.jsx`. Fonts, bundled from npm so they
  work offline: Geist (`@fontsource-variable/geist`) and Geist Mono (`@fontsource-variable/geist-mono`).
  The swimlane transcript from Lanes is kept.

---

### 7b. Understanding what was said (`backend/app/nlu.py`, 13 Dec)

Every utterance gets one meaning: an intent out of 33 plus its slots. Recording: `start`, `stop`. Going
somewhere: `home`, `people`, `promises`, `search`, `settings`, `demo`, `back`. `addPerson`. Naming: `name`,
`skip`, `nameVoices`, `speakerIs` (a = the voice, name = the person), `merge` (a, b), `notThis` (a = the wrong
name, name = the right one if said), `fixName` (a = wrong spelling, b = right). Answering the app: `yes`, `no`,
`agree`, `cancel`, `repeat`, `help`. On a conversation: `english`, `original`, `play`, `pause`, `summary`,
`share` (to). `ask` (question, scope "this" or "all"), `wake` (the app's name alone), `unknown`. `denied` is
true on a `name` that came with a no ("no, it's Rakesh"); `wake` is true when the utterance began with the
app's name; `said` is the utterance as it should have been written.

- **Rules first** (Python, instant): one-word answers by `expect` in nine languages, their romanised forms and
  common English-in-Indian-letters spellings; names, bare and phrased; "no, that's Priya"; commands made of a
  keyword plus glue words; "go to X"; voice fixes said in a fixed shape. The word lists were ported from
  `lang.js`. English written in Indian letters is read back ("దస్ వుడ్ బీ మోక్షగ్న" = "That would be Mokshagna").
  A "?" on one to three command words is not a question ("Who said Start?"); command words of six letters or
  more may be one letter off ("prromises").
- **Context:** `start` while recording or processing is nothing; `stop` on a conversation is `pause`, or
  `cancel` when a question was asked; a clear yes under consent is `agree`, a murmur under consent is always
  `unknown`; a bare name with nothing asked is `unknown`; the scope of `ask` comes from "other / all / any of
  my conversations" and from the screen.
- **Several readings of one clip:** when the text gives no sure answer, the rules read `english`, each
  alternative, and each Indian-script reading put into Latin letters. A yes or no from another reading counts
  only if no reading says the opposite. Names: a known person or voice that any reading nearly matches wins
  (long names about one letter in five off, short names must sound the same, so Riya never becomes Priya);
  otherwise, among readings that disagree, a common Indian first name (a list of about 230) beats a spelling
  that isn't one (Kria + प्रिया = Priya); a name made of ordinary English words that no reading backs ("Mx
  enough") is dropped, and the app asks again.
- **The model** (Claude, or Sarvam's) gets only what the rules can't decide, with the screen, the question and
  the names, in a prompt with worked examples. Its reply is checked: the intent must be in the list, a name
  must be found in what was heard (in any script) or it is dropped, voices are mapped to their labels, and the
  context rules apply. An unusable reply is asked for once more, inside `NLU_TIMEOUT` (4 s). For `ask` the
  question is always the user's own words (or their English reading) and the scope comes from the words, never
  from the model. Checked with a fake model (`scripts/nlu_test.py --self-check`, 14 cases) and, on the morning
  of 13 Dec with a new key, live through the running app: 18 freely worded sentences, each answered in 0.3 to
  0.4 s; the model read "isko Priya ko WhatsApp kar do" as share and "that line was said by Priya, not Dr Rao"
  as a line fix, left "the blood sample was taken yesterday" alone, and twice shortened a question, which is
  why its version of the question is no longer used.
- **Measured:** rules alone 98.9% of 550 cases (`scripts/nlu_corpus.json`; 94.7% of 374 before the wishes,
  ordinals, relation words and the looser stop were added on 13 Dec); the 6 misses are freely worded sentences
  that need the model and come back `unknown` or an `ask` guess. Clip to action with no key
  (`scripts/voice_e2e_test.py`, 67 scored clips of the voice corpus, server only, no browser words): 62, 53 and
  59 right with the UI in English, Hindi and Telugu (50, 35, 46 before the readings were used). With a Hindi or
  Telugu UI only that language's model and the English one listen, so Telugu said to a Hindi app is not heard
  (most of the Hindi-UI misses); with an English UI both listen.

## 8. Configuration (env vars, all optional; see `.env.example`, `config.py`)

Keys: `SARVAM_API_KEY` (STT + translation + LLM), `ANTHROPIC_API_KEY`/`ANTHROPIC_MODEL` (text features).
Sarvam models: `SARVAM_STT_MODEL` saaras:v4, `SARVAM_LLM_MODEL` sarvam-105b, `SARVAM_TRANSLATE_MODEL`
mayura:v1, `SARVAM_TTS_MODEL` bulbul:v4-flash, `SARVAM_TTS_SPEAKER` empty (then `config.TTS_VOICES` gives each language its
conversational persona: `roopa_en_conversational`, `roopa_hi_conversational`, `roopa_bn_conversational`,
`kavitha_te_conversation`, `chaitra_kn_conversation`, `ishita_mr_conversational`, `pooja_gu_conversational`,
`anand_pa_conversation`; Tamil, Malayalam and Odia have none and use bulbul:v3 `priya`, which is also the
fallback when Sarvam answers 400 for a persona: `share.voice_for`, `share.speech`), `SARVAM_TTS_PACE` 1.2. Voice: `AUTO_MATCH`, `MAYBE_MATCH`, `CLUSTER_THRESHOLD`, `MIN_SPEAKER_SECONDS`, `SPLIT_UP_TO`,
`SPLIT_MIN_SHARE`, `NOISY_SNR_DB`, `NOISY_CLUSTER_THRESHOLD`, `NOISY_WARD_CUT` (2.6), `NOISY_WARD_CAP` (40), `NOISY_MIN_SHARE`, `ENROL_MIN_SNR_DB` (5), `OVERLAP`, `OVERLAP_ON`,
`MIN_OVERLAP`, `VOICE_THREADS` (also the translation and speech models' threads). Translation: `LOCAL_TRANSLATE` (on; `off`
disables the model on this computer). Words: `LOCAL_STT` (on), `LOCAL_STT_MIN_CONF` (-0.5), `LOCAL_STT_EN_MIN_CONF` (-0.30), `LOCAL_STT_EN_MARGIN` (0.05), `LOCAL_STT_LANG_FLOOR` (-0.45). Guards: `MAX_UPLOAD_MB`, `MAX_RECORDING_MINUTES`, `RATE_LIMIT_SCALE`,
`MAX_PARALLEL_JOBS`, `MAX_QUEUED_JOBS`, `TRUST_PROXY_HEADERS`. Calendar: `TIMEZONE` (Asia/Kolkata; without a
time-zone database it falls back to a fixed +05:30, exact for India), `PUBLIC_URL` (link-back base). Paths: `DATA_DIR`, `MODELS_DIR`, `DEMO_DIR`,
`STATIC_DIR`. Compose: `PORT`.

Resources: idle ~180 MB, peak ~370-410 MB while processing a 4-min recording; a 4-min recording is ready in
~10-15 s on a laptop CPU (more with STT). Translating on this computer adds ~840 MB for the second or two it
runs. Writing words on this computer peaks at ~830 MB (one speech model loaded at a time); both local models
loaded at once would be ~1.6 GB. Image size 3.47 GB with the translation model (~0.95 GB) and the three speech
models (~0.71 GB).

---

## 9. Build and run

- `Dockerfile`: stage 1 `node:22-alpine` builds the web app (`npm ci && npm run build`); stage 2
  `python:3.12-slim` + ffmpeg, `pip install -r backend/requirements.txt` (fastapi, uvicorn, python-multipart,
  httpx, anthropic, numpy, soundfile, sherpa-onnx 2.0.3, onnxruntime 1.32.0, ctranslate2 4.9.2, sentencepiece 0.2.3, onnx-asr 0.13.0),
  copies `backend/models`, runs `get_translate_model.py /app/models/translate` (build arg `LOCAL_TRANSLATE=0` skips
  it; a failed download prints a warning, removes the partial folder and the build goes on without offline
  translation), runs `get_stt_models.py /app/models/stt` the same way (build arg `LOCAL_STT=0` skips it), then
  copies `backend/app`, `demo`, and the built web app into `/app/static`. Healthcheck on
  `/api/status`.
- `docker-compose.yml`: service `whosaid`, port `${PORT:-3000}:3000`, keys passed from `.env`, volume
  `whosaid-data:/data`.
- Dev without Docker: `cd backend && uvicorn app.main:app --reload --port 8000` plus
  `cd frontend && npm run dev` (Vite proxies `/api`).

---

## 10. Benchmark harness (`scripts/bench`, not in the image)

Fixed dev (20) and test (10) sets from Indic DiarBench Hindi/Telugu, noisy copies (DEMAND noise at 10/5/0 dB,
babble, simulated hall), a frame scorer (DER, "wrong name" confusion, overlap P/R/F1), registered-voice
evaluation, and runners for other systems in their own venvs. Data lives outside the repo in
`~/projects/wisperflow-bench-data`. `run.py --seg APP` benchmarks exactly what the app ships. See
`scripts/bench/README.md`.

---

## 11. Rebuild from zero (checklist)

1. FastAPI app with SQLite tables from §5 and the endpoints from §6.
2. Download the three ONNX models from §3; implement the pipeline in the order of the §3 table with the
   given constants; check it against `scripts/bench/run.py --seg APP` (dev clean: DER ~23%, wrong name ~4%).
3. Sarvam client: `/speech-to-text` (multipart, `model`, `mode=transcribe`, `language_code`), `/translate`,
   `/v1/chat/completions` (JSON mode), header `api-subscription-key`.
4. Insights prompts with `[S<id>]` tags and JSON schemas (`insights.py`), keyword fallback. The visit report's
   prompt, schema and checks (`report.py`, §4c).
5. React screens from §7; the voice layer on the Web Speech API; path router.
6. Demo data: `scripts/make_demo.py` (a cut of PriMock57 consultation `day1_consultation13`, real voices) for the
   doctor visit demo; DiarBench clips + cleaned
   transcripts for the real demos (`backend/demo/samples`).
7. Docker as §9; then run the smoke test (no `.env`, temp data, ~30 s, exits non-zero on any FAIL):
   `docker compose run --rm -v ./scripts:/app/scripts whosaid python /app/scripts/smoke.py`. It checks
   `/api/status`, each demo's voice count (clinic 2, hindi_001 3, hindi_093 2, telugu_024 4), the Hindi demo
   translated on this computer with every line flagged, 20 s of real Hindi uploaded and written on this computer
   (`diag.words == "local"`, hi-IN; both SKIP when the image has no model), the doctor
   auto-named, naming a voice, a keyword answer, `minutes.md` and a short WAV upload.
8. The main user and the keyless calendar as §5a; check that the doctor visit demo's "Write the prescription" gets
   today's date, the .ics files pass a strict RFC 5545 check, and "every day" promises get no date.

---

## 12. Decision log

| Date | Decision | Why |
|---|---|---|
| 27 Nov | Own pipeline instead of pyannote/Sarvam diarization | works offline, no token; Sarvam diarization labels don't persist across recordings |
| 27 Nov | ERes2NetV2, AUTO 0.75 / MAYBE 0.65 | benchmark §1/§3 of `docs/benchmark.md`; zero wrong auto-names |
| 30 Nov | Turn confidence from window prints | peak memory 670 → ~230 MB (process-level) |
| 30 Nov | Spoken consent removed for now | flow friction during the demo; README notes it is planned |
| 5 Dec | Threshold 0.35 + guarded splits, noisy mode, seg-3.0 overlap notes | overlap + noise benchmark (`docs/benchmark.md`) |
| 5 Dec | No denoiser | every denoiser tested made names worse |
| 5 Dec | Lanes design; insights row under the player | user's pick from six directions; the swimlanes make the speaker separation visible |
| 10 Dec | Studio design; landing page at `/`; top bar + voice dock instead of the icon rail | full redesign: neutral, monochrome UI with instrument details, voices as coloured threads; the app moved to `#/home` |
| 5 Dec | Line edits keep the original text | trust: a correction must be undoable and the first transcription never lost |
| 5 Dec | Every name is a person (voice saved only on request) | lets a person be followed across conversations without saving biometrics by default |
| 5 Dec | Spoken replies with Sarvam Bulbul v3, cached; off without a key | voice-first users need to hear prompts; browser voices sounded robotic; ~1 s per new phrase, 10 ms cached |
| 11 Dec | The registration voiceprint is never rotated out | benchmark: after five noisy confirmations pushed it out, clean-room naming fell 85% → 74%; a wrong confirmation named the wrong person in 33 of 38 trials without it, 21 with it. A quality gate on new prints was not added: at a useful strength it refuses 40-67% of genuine confirmations made in a hall, which are what raise hall naming from 5% to 38% |
| 11 Dec | Registered-voice matching left as it is (0.75 / 0.65) | score normalisation was much worse; a second, lower route to an automatic name looked good on dev and named 3 wrong people on the test set; a wrong person already scores 0.74 on clean test audio |
| 11 Dec | Capped Ward grouping in noisy rooms | held-out test set: wrong names 13.5% → 8.2% across the noisy conditions (hall 15.7 → 7.8), quiet rooms unchanged; see `docs/benchmark.md` |
| 11 Dec | Short lines in a language the conversation barely uses are heard again with the speaker's usual language (`pipeline.fix_stray_languages`); English lines are left alone | six-language test: 24 of 205 lines, nearly all under 2 s, came out in a neighbouring language's script; forcing English lines changed their words |
| 11 Dec | Spoken questions go to Sarvam with language auto-detect; the browser recogniser stays for short commands | a Telugu question asked with Settings on English came back as wrong romanised words; recordings never had this problem |
| 11 Dec | Prompts in nine languages (added Tamil, Kannada, Marathi, Bengali, Gujarati, Malayalam) | the finale is in Bengaluru; a voice-first product for India can't speak only three languages |
| 11 Dec | Eyes-free mode; a clip of the original audio as proof | "nobody has to read" should be true end to end; "I never said that" is settled by the person's own voice |
| 11 Dec | Browser noise suppression off for conversation and registration recording (`startRecorder({denoise})`); on for short spoken questions | benchmark with a simulated suppressor: wrong names in the hall 7.8% raw vs 24.5% suppressed; it had been on since the first version |
| 11 Dec | Roll call ("I'm Priya, I agree" at the start) set aside | judged not possible before the finale; kept as an idea |
| 12 Dec | Translation falls back to IndicTrans2 (distilled 200M, CTranslate2 int8) on this computer; flagged, with a note, and redone by a service later | translation was the one feature with no fallback: no key or no internet meant no English view. Tried on 57 real lines against Sarvam-Translate (4B, GGUF Q4): 0.09 s vs 1.7 s per line, 0.84 GB vs 3.7 GB, MIT vs GPL-3.0, and it stays close to the words where the larger model invented sentences ("no sweets" → "stop eating salt"). It still errs ("by Monday" → "by the time I burn it", the name Preeti → "love"), hence last in the chain and never unmarked (`docs/benchmark.md`) |
| 12 Dec | "How this was worked out" panel; the pipeline saves its own numbers per recording (`recordings.diag`) | half of the finale's first-round score is "the logic, data and fallbacks you built beyond the APIs", and none of it was visible in the product: a judge saw names appear, not the 220 voiceprints, the 0.96 match against a 0.75 bar, or what ran without the internet |
| 12 Dec | Naming starts by itself after a recording; silence pauses it instead of skipping | the app said "Let's name them" and then waited for two taps. A voice-first product should do what it just said; pausing on silence keeps the voice nameable by voice later (a skipped voice is never asked again) |
| 12 Dec | While recording, the mic button borrows the caption recogniser instead of starting its own | two recognisers can't run together in a browser: the tap's one was cut off whenever the caption one restarted, so "stop" after a tap was heard only some of the time |
| 12 Dec | A mic tap during a question is the answer, not a cancel | people tap the mic to reply. Before, that tap cancelled the flow, the app said "Sorry, I didn't catch that", listened again and threw the name away |
| 12 Dec | "Speak when spoken to" as a third spoken-replies setting; the default stays off | keeps the 10 Dec decision (the app doesn't talk unasked) while letting a voice command get a spoken answer. Which one is the default is Mokshagna's call |
| 12 Dec | Automatic screen hops replace the history entry; `#/record` never starts on reload or Back | browser test: Back from a conversation looped back into it, and Back during processing started a new recording by itself |
| 12 Dec | Landing page says who it is for and why voice, before how it works | the finale scores "a clear user, a real pain point, and why voice wins"; the page showed the mechanism but never named a user or the pain. The product stays general; the three groups and their order are the ones from the Round 1 answers |
| 12 Dec | Words fall back to IndicConformer (Hindi, Telugu) on this computer; unsure lines stay empty; nothing in noisy rooms; Sarvam redoes them later | words were the last feature that stopped with the internet. Six local models measured on 97 real Hindi and Telugu turns: IndicConformer 16% / 13% character error in a quiet room at 0.04× real time; the next best 25% / 53%; Whisper small 67% / 121% (`docs/benchmark.md`). In the simulated hall it is 75–87% wrong and its confidence doesn't catch that, so it is not used there: no words is better than wrong ones |
| 12 Dec | English words on this computer too (Parakeet CTC 110M), and the language chosen from the models' confidence | at the finale people speak English, and the Hindi/Telugu models wrote it as Telugu letters that passed the confidence check ("సో ద డెర్ దఫర్డ్ ఇజ్ ఫాయడే"). Measured on 90 real Indian-English clips: Parakeet 13% / 23% word error (read speech / lectures), writes nothing on silence or noise; FastConformer large 6% / 28% but writes "." on silence, so not chosen. Routing by confidence: 31/31 English and 25/25 Hindi/Telugu conversations right, code-mixed ones stay with the Indic model (`docs/benchmark.md`) |
| 12 Dec | Give up on Sarvam for a recording on any sign it won't answer (no credit, wrong key, Wi-Fi sign-in page, timeouts, rate limits), not only a dead connection; 5 s connect timeout everywhere | event Wi-Fi rarely fails cleanly, and a ₹100 credit can run out mid-demo: each of those cases ended with no words at all, some after minutes of waiting, while the model that could write them sat unused |
| 12 Dec | The "one voice found, look again" split is free only up to threshold 0.45 (`SPLIT_SURE_UP_TO`); beyond that, and in noisy rooms, the smaller voice needs 4 s of speech (`SPLIT_MIN_SECONDS`) | one person recorded alone (19 s, English and Telugu) came out as two voices: the first pass found one, then the retry at 0.50 split a 1.8 s opening line off. On clips cut from Indic DiarBench one person talking alone for 9 to 18 s was heard as two in 21 of 59 clips, nearly all at 0.50 to 0.60 with 2 to 4 s in the smaller voice; real two-person clips that needed the second look were mostly split at 0.40 or 0.45. New rule: 6 of 59, two-person clips 117 of 124 right (was 120), and none of the 30 full recordings changes |
| 12 Dec | The "Name?" suggestion stays at 0.65 | the same recording scored 0.63 against the speaker's one saved sample from the day before, so nothing was suggested. Measured on short clips: at 0.60 another person in the same recording reaches the bar 2 times in 13, at 0.65 never. The answer is a second sample (register again under the same name, or name the voice and agree), not a lower bar |
| 12 Dec | Commands said in a sentence are commands on every screen: "let's add a new person" and "go to / open / show me / take me to …" are matched whatever the length (`lang.js globalIntent`, `NAV`), and on a conversation's page a sentence that is told, not asked, goes to the language model for a command before it is treated as a question (`smartIntent`, answer kept 8 s) | "Let's add a new person." said on a conversation's page came back as "I couldn't find that in this conversation": with a language model, keywords only decided utterances of up to four words, and that page never asked the model |
| 12 Dec | While a spoken question is recorded for Sarvam, the browser's recogniser shows the words as they are said (`speech.js recordAndTranscribe`, for show only); the clip ends 1.2 s after the speaker stops (was 1.6 s) | the bar showed "…" until Sarvam's answer came back, which felt dead next to the screens where the browser recogniser shows words at once |
| 12 Dec | Spoken replies use bulbul:v4-flash with the conversational persona of each language, at pace 1.2 (was bulbul:v3 `priya` at 1.0) | asked for: a more human voice, a bit faster. Same sentences, new against old: made in 1.0 to 1.2 s against 1.5 to 2.4 s, and 5.3 / 6.0 / 6.7 s long against 5.5 / 7.8 / 9.5 s (English / Hindi / Telugu, at 1.15). The voice itself was not judged by ear here |
| 13 Dec | Short clips on this computer are heard by a rule made for them (`localstt.hear_short`): English on its own score, the UI language limits the models, every other reading returned as an alternative, models kept warm 3 minutes | "That would be Mokshagna" came back as `దస్ వుడ్ బీ మోక్షగ్న`: Sarvam had no credit, and the whole-recording rule, a flat contest between three models, picks Hindi or Telugu for short English. 83 clips (57 synthetic, 26 real): usable 59 → 69, wrong script 20 → 3, 1.45 s → 0.15 to 0.4 s warm |
| 13 Dec | One understanding step for every utterance (`nlu.py`, `/api/understand`): rules first, the model with context for the rest, checked; the other models' readings of the clip are used for answers and names | meaning was decided by keyword rules scattered over the screens, so mis-scripted or freely worded speech fell through to "search it as a question". Rules alone: 94.7% of 374 cases, never wrong when sure; clip to action with no key 50 → 62 of 67 (English UI) |
| 13 Dec | The app knows when Sarvam turns the key down or can't be reached (`sarvam.state`, `sarvam_state` / `sarvam_note` in `/api/status`, a background check every 2 minutes) and says so on Home and in Settings | the credit ran out during the night of 12 Dec and nothing said so: replies went silent and words came from the fallback models without a word of explanation |
| 13 Dec | One listening path (`speech.js hear`): every tap and every question records a clip for `/api/stt` while the browser's recogniser shows the words live | three paths (browser only, Sarvam only, Sarvam with live words) heard the same sentence differently on different screens |
| 13 Dec | Which hearing is used: Sarvam's when it answers; when the small models on this computer heard the app's own language and the browser has words, the browser's first and the server's as the other reading; the browser's alone only when the server can't hear | with no Sarvam credit the on-computer English model wrote "WhoSaid, start" as "Who said Starve?" and "Mokshagna" as "Marioner"; Chrome's recogniser is stronger on a two-second clip, but only listens in the app language, so another language stays with the server's models. Not measured with a real microphone |
| 13 Dec | The app language goes with every clip (`/api/stt language`) | without it an English app could still get English written in Telugu letters, the failure that started the rebuild; the on-computer rule and Sarvam's both use it to pick the letters |
| 13 Dec | One understanding step for every utterance in the browser too (`understand.js` → `/api/understand`; `rules.js` only when the server is unreachable or its rules are unsure of a command the browser's rules know) | each screen guessed with its own word lists; sentences that matched nothing were searched as questions ("Let's add a new person" → "I couldn't find that") |
| 13 Dec | Dispatch order: standing question → screen → app-wide → "not understood" with what works here; a question goes to all conversations when it says "other/all" | "Are there any promises in any other conversations" was asked of the open one only; a name said after a pause went to search |
| 13 Dec | After a pause the naming question stays answerable (`expectNext`) | "tap the mic and say who it is" sent the name to search |
| 13 Dec | Consent reads only the sentence itself (no letter conversion except the full phrase "I agree"); the browser's rules never override the server on consent; a lone "haan" / "हाँ" is not consent (`nlu.LONE_NASAL`) | real audio of "hmm" came back from the on-computer model as the Telugu letter హ, which converts to "ha", a yes: a voice was saved without consent in a test. "haan" is also what a murmur is heard as; "ji haan", "yes", "I agree", "मैं सहमत हूँ" still count |
| 13 Dec | No spoken reply is tried while Sarvam refuses the key or can't be reached (`status.sarvam_state`) | each try added a wait before the text, and could show an error |
| 13 Dec | Answers in a card are not repeated in the voice bar; the bar is cleared on the screen change, before the new screen asks | "I couldn't find that" showed twice; the People screen's "What's their name?" was wiped by the clean-up of the screen before |
| 13 Dec | More said by rules alone (`nlu.py`): wishes ("I'd like to record a meeting now", "let me hear an example"), "switch the app to Hindi", "the second speaker is actually Ramesh", "Speaker 1 is the same as Dr Rao", "let's put names on these voices", relation words and places around a name ("that's my uncle Prakash", "she is Anjali from the office"), "I'm not sure who that is" as skip, and while recording a sentence that ends on the stop ("we're finished, you can stop now"; "we should stop the medicine" is still nothing) | with no credit there is no language model at the finale unless the key is topped up: the rules are then the whole understanding. Rules alone went from 94.7% of 374 to 98.9% of 550 cases |
| 13 Dec | Consent is never a question or a filler: "should I say I agree?", "is that okay?", "okay, what does that do?", a lone "ho" or "oh" are not agreement; a yes word without "I agree" counts only in a short answer or one that says to save the voice (`nlu.py` consent branch, `CONSENT_ASKING`, `CONSENT_SAVE`; the same veto in `understand.js` and `rules.js`) | code review of the rebuild: all of those came back as `agree`, and a voiceprint would have been saved on a question about saving it |
| 13 Dec | For a name or a yes/no, the server's "unknown" stands (the app asks again); the browser's rules no longer take the last word as a name | "play it again" answered to "Who is this?" was spelt back as "Again, A-G-A-I-N"; "Prakash at home" went Home and dropped the naming |
| 13 Dec | "Who said …" at the start is the app's name only when an answer is awaited, a command follows, or a new question follows; otherwise the sentence is kept whole (`nlu.py`, after `WAKE`) | with no language model "Who said that?" came back "Sorry, I didn't understand that", and "Who said they would book the test?" was asked as "they would book the test?" |
| 13 Dec | The bar goes to "thinking" as soon as the clip ends (`speech.js hear onEnd`); a mic tap that finds nothing to end is ignored | the bar still said "Listening… tap again when you are done" while the words were being worked out; a tap then cancelled the question and threw the name away |
| 13 Dec | Stopping a clip ends the wait on it (`api.js stopAudio`); a mic tap while a naming clip plays skips the clip to the question | "stop" said during the clip left the naming flow waiting for ever on a clip that would never end |
| 13 Dec | A spoken command gives up on the on-computer models after 2 s when they are busy writing a recording (`localstt.hear_short`), and the browser waits 12 s at most for `/api/stt` | with no Sarvam, a mic tap during processing waited behind the whole recording's transcription |
| 13 Dec | "Is this Priya?" is confirmed only by a clear yes, not "hmm" or a question (`NameSpeakers.jsx`) | that yes adds the voice to Priya's saved voiceprints; a murmur is enough for a name on a line, not for changing a saved voice |
| 13 Dec | With no internet the recording screen stops lending its caption recogniser, so a mic tap records a clip for the models on this computer | Chrome's recogniser hears nothing offline, so "stop" by voice could never work with the Wi-Fi off |
| 13 Dec | One line under the heard words says who heard and who understood them ("Heard by this computer · understood by rules on this computer") | half the score is what was built beyond the APIs, and the voice agent's fallbacks were invisible |
| 13 Dec | `/api/stt` skips Sarvam while it is known to refuse the key or be out of reach, and hears the clip on this computer at once; the background check (every 2 minutes) brings Sarvam back | each mic tap first asked Sarvam again: a wasted round trip with no credit, up to 5 s on Wi-Fi that is connected but dead |
| 13 Dec | Consent needs every hearing of the clip to agree: any reading that says no or negates ("I don't agree" from one model, "I agree" from another) means nothing is saved; consent never takes the browser's quick answer alone; "I agree with the doctor", "he said I agree", "I agree to nothing" are not consent (`nlu._says_no`, `CONSENT_WORDS`; `understand.js isNegative`; `voice.jsx quickFor`) | off-script test: with the server hearing "I don't agree" and the browser "I agree" a voice was saved, on the naming screen and on People |
| 13 Dec | A yes/no answer whose readings disagree (yes from one, no from another) is asked again (`nlu._rules_all`) | nobody knows which was said; a name is not written on a guess |
| 13 Dec | The live captions end a recording only on the app's name followed by nothing but a stop ("WhoSaid, stop", "WhoSaid, we're done"), or "stop recording" said alone; a bare "stop", "बस", "रुको" no longer does (`Recording.jsx isStopCommand`, `lang.js isStopOnly`) | off-script test: ordinary talk ended the recording: "please stop", "बस", "रुको", "ఆపు", "who said to stop the medicine". After a mic tap "stop" still works, and the Stop button is always there |
| 13 Dec | "Start the demo", "load the sample", "show me an example" open the demo (server rules and the browser's rules); "new recording" starts one; "add me" / "add Lakshmi" on Home and People start adding a person; sentences that begin with delete / remove / erase are never searched | "Start the demo" started a real recording: the server said unknown and the browser's rules saw "start" |
| 13 Dec | Questions about the app ("What is this app?", "What can I do here?", "How does this work?", "मैं क्या बोल सकता हूँ?") are help | they were searched across all conversations and answered "I couldn't find that", or with an unrelated line |
| 13 Dec | Words that are never a person's name on their own (clue, again, wait, me, before, nurse, maa, perfect, almost…) are not offered as one; "no clue" is a skip; "Priya, the nurse" and "…the doctor's assistant, Priya" give Priya; "perfect" and "that's it" are yes to a spell-back, "almost" is no (`nlu.NOT_NAME`, the comma rule in the name branch) | "Clue, C-L-U-E. Correct?", "Again, A-G-A-I-N", "Perfect, P-E-R-F-E-C-T" in the off-script test |
| 13 Dec | A name the recogniser wrote in Latin letters keeps its spelling when it sounds like a name on the list (Kavitha, Laxmi, Sreya); only near misses and names read from Indian letters get the list's spelling (`nlu.tidy_name`) | "This is Kavitha" was spelt back "Kavita", and "No, it's Kavitha" could not change it by voice |
| 13 Dec | The spell-back spells the letters in the Hindi and Telugu prompts too | only the English prompt used `spell()` |
| 13 Dec | "Go back" never leaves the app: it goes back only over screens opened inside it, else Home (`App.jsx navs`) | a tab opened straight on a screen went to the previous site or a blank page |
| 13 Dec | A no to "Send a summary…?", "Are these the same person?", "Ramesh. Correct?" on the conversation page is acknowledged ("Okay, I won't."); "send this to my wife" confirms without a name; on Search one or two words are searched; the Search answer is shown once | off-script test: the bar kept the question with no reply; "Send a summary to My on WhatsApp?"; "Tablets." came back not understood |
| 13 Dec | A keyword answer first puts a question asked in Indian letters into English on this computer, and treats pills/tablets, medicine/dawa and a few such groups as the same thing (`insights.in_english`, `same_things`; `memory.ask`) | with no key a Telugu question about the clinic conversation (Hindi and English) found nothing, and the Hindi one cited the wrong line. Seven test questions in English, Hindi, Telugu and mixes now cite the right line |
| 13 Dec | In a loud room the clip also ends when the browser's recogniser has written words and then been quiet for 1.8 s (`speech.js hear`) | the pause is measured against the room's level; where speech never rises clearly above it the clip ran to the 15 s limit although the words were already on screen. Reasoned, not measured in a hall |
| 13 Dec | A yes that confirms something (a name, a merge, WhatsApp) is never taken from the browser's quick answer: the clip goes to the server too, and a no from either hearing means "ask again" (`voice.jsx quickFor`; quick answers remain for no, skip, cancel, stop) | second off-script test: with the browser hearing "yes" and the server "no", the name was written and WhatsApp opened, because the quick answer skipped the server's hearing and the "readings disagree" rule never ran |
| 13 Dec | Between two hearings of a name, the main one stays when it is a real name on its own (Rakesh is not given up for Ramesh, Raju for Ravi), also against a saved person; "heard more fully" means longer; a saved person is matched only on the same sound, or one letter off for long names (`nlu.pick_name`, `known_loose`) | Rakesh was spelt back as Ramesh whenever the other model heard Ramesh, and "Speaker 2 is Ramesh" went to a saved Rakesh |
| 13 Dec | An answer to a yes/no question that nobody understood is asked once more (`voice.jsx ask`); after a "no" to the spell-back the app asks "Okay. Who is it, then?"; "go ahead", "send it", "भेज दो" are yes, "don't send", "mat bhejo", "नहीं, रहने दो" are no; "छोड़ दो", "अगला", "telidu", "తర్వాత" skip a voice instead of being spelt back as names | "send it" to "Send a summary…?" was dropped in silence; "no" was answered "Sorry, I didn't catch that"; "Chhor Do, C-H-H-O-R-D-O। सही है?" |
| 13 Dec | More shapes by rules: "Speaker 2 should be / 's name is / number 2 is Ramesh", "label speaker 2 as Ramesh", "स्पीकर 2 सुरेश है" (named in Latin letters, so it is spelt back), "forward this to / share this with Ramesh", "what is the summary?", "sum it up", "switch to English" on a conversation (the translation, not Settings), Telugu questions with ఏమి / ఏం and no question mark, "tell me what …", "I want to add my mother", "can I register my voice?", fillers before "go to …" | each came back as a keyword search, "not understood" or the wrong screen in the second off-script test |
| 13 Dec | "Switch to Telugu", "Hindi mein baat karo" change the app language and say so in it (`lang.js languageNamed`, `App.jsx` settings) | they opened Settings and changed nothing |
| 13 Dec | Words that had begun when the mic opened count as heard once the room's own level shows, if there was a quarter second of them (`speech.js hear`: `maxLvl`, `strongMs`) | people answer the moment they see the question; the first level then became "the room" and nothing rose above it, so the clip waited out its 6 s. A click of the tap is too short to count |
| 13 Dec | With no key, "What did Rahul promise?" is answered from the lines where Rahul says he will do something (`insights.keyword_answer`, `PROMISE_WORDS`) | the word "promise" is in no line, so the keyword answer found nothing |
| 13 Dec | A question goes on in the user's own words and with the scope its words give; the model only says that it is a question (`nlu.from_model`) | first live run with a working key: "what did the doctor tell her about food" came back as "What did the doctor tell her about?" with scope "all" on a conversation's page |
| 13 Dec | While recording, "he said stop it" does not stop (third-person words block the looser stop); a hedged "hmm okay I guess" or "maybe" is not consent (`CONSENT_HEDGE`); "Gota promises" is "go to promises" | the same live run, and Sarvam's hearing of a synthetic "go to promises" |
| 13 Dec | The dot in the top bar is the microphone light: green and glowing exactly while the mic is open, counted in one place (`speech.js onMic`: every stream from `startRecorder`, every browser recogniser from its start to its end), grey otherwise. It no longer shows whether keys are set (Settings and the note on Home say that) | asked for: the green light was always on, which next to a microphone app reads as "it is listening" |
| 13 Dec | Transcript export: a plain-text file and "copy transcript", next to subtitles and minutes in one "Share & export" menu; exported transcripts keep the "?" on unsure names | the named transcript, the product's main output, could only leave the app as subtitles or buried at the end of the minutes; and the minutes wrote "Priya" where the page said "Priya?" |
| 13 Dec | Home shows the four most recent conversations as cards (the rest in a plain list under "Earlier", no table header, a status only when something is processing or failed, "Today, 8:25 am" and "3 min" in ordinary type); the sample conversations are cards only while nothing has been recorded, otherwise a line of links under the list | asked for. The table with a "Ready" pill on every row and monospaced times read as a monitoring console |
| 13 Dec | Pages are up to 1560 px wide with side padding that grows with the window, and the background behind the top is a soft wash of the voices' colours from edge to edge (it was a grid of dots over a 1240 px column) | on a wide dark screen the 1240 px column left two black bands beside it |
| 13 Dec | A file can be dropped anywhere on Home (a veil says "Drop it to upload"); videos are accepted with their own size limit (`MAX_VIDEO_MB`, 500) and only their sound is kept; the picked file keeps its own ending when it is sent | asked for. Before, only the list took a drop, a 60 MB phone video was "too big", and every upload was renamed `audio.webm` so the server could not tell a video from a voice note |
| 13 Dec | Registering a voice checks that the sentences on the screen were read: the clip must hold at least 3 s of speech (`ENROL_MIN_SPEECH_SECONDS`), and when its words can be written (Sarvam when it answers, else the model on this computer for English, Hindi and Telugu) at least a third of the sentences' words must be among them (`ENROL_MIN_WORDS_READ`, `main._sentences_read`; the browser sends the sentences and their language with the clip). Refused with 422 `not_read`: "I couldn't hear you read the sentences" and a Try again button. A language neither can write, and an older page that sends no sentences, fall back to the speech and noise checks | at the finale a person was registered while nobody spoke: other people talking in the room are "2 seconds of speech" to a voice detector, and the room's voiceprint was saved under a name. Tried on 9 clips, with and without a key: a quiet room, far and near talk, and different words are refused; a real reading is saved, also with talk under it |
| 13 Dec | Recording and uploading moved from Conversations to their own screen, New conversation (`#/new`); Conversations keeps one button that opens it, and the top bar's Record link opens it too. Voice "start" still records at once, and a file dropped on Conversations is still uploaded. Upload code shared in `upload.jsx`, with the drop listeners on the window | asked for: Conversations should be the list and one button. A page of its own gives the two ways to start room for a visible drop zone, the limits and short advice. Voice users must not gain a step. Window-level listeners because the new page is short: a file dropped below it would otherwise open in the browser |
| 13 Dec | Record is a tab in the navigation (top bar on wide screens, the bottom bar on phones, now five tabs): it opens New conversation and stays lit while a recording runs, when it leads back to the recording. The red pill in the top bar shows only while recording ("Recording") | asked for. With the tab there, a second red "Record" button in the same bar pointing to the same page was one control too many |
| 13 Dec | A call to Sarvam that opens the connection and then times out counts as "can't be reached" (`sarvam._no_answer`): the quick calls fail at once for 10 s, spoken commands are heard on this computer until the background check (allowed again after 20 s) finds it back, and a recording gives up on it after the first round. One reply may take 15 s for a spoken reply (was 90), 20 s for an answer and 60 s for a summary (both 120) (`TTS_TIMEOUT`, `insights.ASK_TIMEOUT`, `SUMMARY_TIMEOUT`) | fallback-chain test with a service that accepts the connection and never answers (Wi-Fi that is joined but dead): an answer took 121 s to fall back to the matching lines, a summary 120 s, the app sat in "speaking" for 92 s, every spoken command waited 8 s, and a 30 s recording took 108 s to get its words from this computer |
| 13 Dec | A reply from Claude that is not JSON is a failure like any other (`llm._claude_json`): the English view goes on to Sarvam and then this computer; when Sarvam was given up on and nobody wrote any words the panel says so instead of crediting Sarvam (`diag.words = "none"`); the all-conversations answer says "the answering service couldn't be reached" when that is why it shows matching lines; "hmm" heard as a single letter (हा, ह, హ) no longer confirms a "Dr Rao?" match | the same test: `/translate` answered HTTP 500 on a broken Claude reply; a noisy recording with the key refused was labelled "Speech-to-text by Sarvam" over 0 lines; the panel told a user with a key to "add a key"; a murmur added a second voiceprint to Dr Rao |
| 13 Dec | Addresses are paths (`/results/12`) instead of `#/results/12`; links stay `href="#/…"` and one click handler turns them into paths; old `#/` addresses are rewritten on load. The app also answers at `http://whosaid.localhost:3080` with no setup (any `*.localhost` name is this computer and counts as secure, so the microphone works); `scripts/whosaid_dot_com.sh` prepares real `https://whosaid.com` on the laptop (hosts line, a certificate trusted for that name only, a TLS container in front of the app) and its `undo` removes it all: it needs the admin password and is not run by anything | asked for: the address bar should read like a product. Rewriting every link would have clashed with work in progress, and old bookmarks, calendar events and shared texts must keep opening. whosaid.com is a real domain, so mapping it is the owner's step to take and to undo |
| 13 Dec | The buttons that start a recording are ink (`--accent`) instead of red: "Record a new conversation" on Conversations, "Start recording" on New conversation and on the landing page. Red stays for a recording that is on | asked for: the bright red pill was the loudest thing on a monochrome page, and it looked the same as the "Recording" pill that means the microphone is live |
| 13 Dec | The tab icon is the top bar's bars (an SVG that follows the light or dark tab strip, PNG and ICO on a tile), the app icons are redrawn from the same mark, `?v=2` and service-worker cache v3 | asked for: the tab showed the old disc, because the PNGs had never been redrawn and the service worker kept the old icons under unchanged names |
| 13 Dec | Home's "Recent conversations" are the ones opened most recently in this browser (`frontend/src/visited.js`: ids and times in `localStorage` `whosaid.visited`, noted when a conversation's page opens); when fewer than four have been opened, the newest fill the rest; "Earlier" lists everything else, newest first | asked for: the cards showed the four newest recordings, which on a busy day are tests and failed takes, not what the person was working with |
| 13 Dec | The always-on microphone switch is a button in the top bar beside the light and dark switch (it was a checkbox on Home), and with it on a sentence no longer has to start with "WhoSaid": every finished sentence the browser's recogniser writes is read by the server's rules only (`/api/understand` with `model: false`, so no language model is asked or paid for room talk) and acted on when it is a command, an awaited answer or a question; anything else is dropped without touching the bar. Settings has "Only act when I say WhoSaid first" (`whosaid.wakeword`, off by default), which restores the wake word. Still paused while recording | asked for: saying the app's name before every command was one step too many when the switch is already a deliberate "listen to me". The rules-only reading keeps it instant and free; the cost is that a plain "start" or "go home" said in the room is obeyed, which is what the Settings option is for |
| 13 Dec | The voice bar shows what the always-on microphone is doing (`voice.jsx` `ambient`, `VoiceBar`): armed (a green dot, "Listening: just say it", a slow ring on the mic button), hearing (the words as the recogniser writes them, the moving bars), checking (dots, at least 0.45 s), and "Not for me" for 2.2 s when the sentence was not a command or a question, after which the bar goes back to what it showed. `data-ambient` on the bar carries the phase | asked for: with the always-on microphone the bar showed the last reply or the idle hint while someone was talking, so there was no way to tell whether the app was hearing anything |
| 13 Dec | An answer on a conversation's page no longer scrolls to its line or plays the clip by itself: the page stays on the answer, the lines are marked, and "Play the original" goes to the line and plays it. The all-conversations answer no longer plays its first clip by itself either. Eyes-free still plays the proof at once | asked for: asking a question threw the page down into the transcript. A clip playing by itself would also be heard by the always-on microphone |
| 13 Dec | The green microphone light is no longer shown in the top bar (the element stays hidden with `data-mic`, which the scenario suite reads) | asked for: with the always-on microphone it glowed all the time, next to the ear button that already says the same thing |
| 13 Dec | One hover ring for everything that can be pressed inside the app (`frontend/src/hoverRing.js`, started in `main.jsx`; styles `.hover-ring`): a single fixed element is moved over the link, button, card, row, Sort pill or search box under the pointer, and a thin arc runs once round its outer edge (0.9 s) and leaves a faint ring. Mouse only, not on the front page, no lap with reduced motion. The Sort control is one pill (bars, "Sort", the chosen order; the rows settle in when the order changes). The search box opens out when used and its glass "looks"; the Search tab's glass does the same on hover | asked for: a ring that goes round the outside on hover, not too much; a cleaner Sort; motion on search. One moved element because buttons, cards and rows already use their ::before and ::after (ripple, arrow, light) |
| 13 Dec | `/api/understand` takes `model` (`UnderstandBody.model`): `false` means the rules alone. The always-on microphone has sent it since the morning, but the field was missing from the request model, so it was dropped and, with a key, every overheard sentence the rules could not decide went to the language model (2 s and a paid call each, and the model deciding whether room talk was a command) | found while checking Hindi through the second ear: answers marked "claude" where "rules" was asked for. After the fix: chatter 14 ms by rules; 16 of 16 real Hindi and Telugu clips (Sarvam hearing 0.4 to 0.7 s, an English app and an own-language app) to the right action by rules alone |
| 13 Dec | The always-on microphone has a second ear (`speech.js keepClip` + `hearClip`, used in the wake listener of `voice.jsx`): while it is armed a recorder keeps the last few seconds of sound (started afresh every 6 s while nobody speaks); when the browser's recogniser finishes a sentence whose words the rules can make nothing of, that clip goes to `/api/stt` (Sarvam: any language; the models on this computer otherwise) and the server's words are read by the same rules. With the wake word, the words after "WhoSaid" are taken from the server's hearing when it has one. Ordinary talk is still let go, in any language | asked for: Telugu said to the always-on microphone of an English app was not understood. The recogniser listens in one language, the app's; a tap on the mic already sent the clip to the server. Cost: one short hearing per sentence the rules could not use, and that sound now goes to Sarvam as well as to the browser's recogniser |
| 13 Dec | Conversations: the list under the four recent cards holds every conversation (it used to leave out the four on the cards) under "All conversations", with a "Sort by" choice beside the search box: newest, oldest, title A to Z, longest, shortest, most people. The choice is kept in this browser (`whosaid.sort`) | asked for |
| 13 Dec | A conversation gets a suggested title once its words are written (`backend/app/titles.py`, called at the end of `pipeline.process`, stage "Giving it a title"): the model writes 3 to 7 words on what it was about (one call, 12 s at most; 1.4 to 1.9 s with Claude in a trial: "Left-sided sharp chest pain since last night", "AI tools for presentations and bias concerns", "Uniform civil code and gender justice" for a Telugu talk); with no model or a failed call, "About headache" from the English subject word said most (three times, twice in a short talk); with fewer than 8 words, or nothing to go on, the title it arrived with stays. Never for demos (a loaded copy is found by its title). `diag.title_by` (claude, sarvam, local) and `diag.title_before` record it; the page says "Title suggested by …" until the person renames it (`PATCH /api/recordings/{id}` drops `title_by`) | asked for: a list of "Conversation, 13 Dec" and file names tells nobody which is which. One word only in the rule-built title: a second word was as often an adjective as a subject ("About headache and stronger") |
| 13 Dec | No synthesised voices anywhere: the scripted clinic visit (macOS `say` voices, "Dr Rao", three people, Hindi and English) is removed, with `enrol_dr_rao.wav` and the old `make_demo.py`. The main demo is now "Doctor visit": 125 s of a real GP and a role-playing patient in English (PriMock57 by Babylon Health, CC BY 4.0, consultation `day1_consultation13`, 7:35 to 9:40, two channels mixed), with "The doctor" registered beforehand from 23 s of the same doctor elsewhere in the consultation (match 0.93), a bundled summary, three promises and a visit report whose every quote sits inside one detected turn. The old demo's lines and report live on as text in `scripts/report_fixture.json`, for the report checks only | asked for: a demo of telling voices apart should be heard on real voices. No openly licensed recording of a real Hindi or Telugu consultation was found (the two clinic clips in Indic DiarBench are advertisements that name a patient), so the doctor visit is in English; the Hindi and Telugu demos are the three DiarBench ones |
| 13 Dec | Demo words are placed word by word (`pipeline._place_lines` replaces `_best_line`): each word goes to the one turn that holds its moment, or the nearest | on the real recording the old way (each turn takes the share of a line inside its own time) dropped the words spoken in the trimmed edges of turns ("Is it anything in particular you were hoping…" lost four words, "three a day" became "three" and "day"), and the report check then rejected five correct items |
| 13 Dec | Hover and keyboard-focus feedback on the conversation list (CSS only: a recent card rises 2px with its shadow, a row gets a hairline ring, an arrow slides in; off on touch screens, still with reduced motion). Texts removed: the count line on Conversations, the "Sample conversations" line under the list (samples stay on the empty page and by voice), the "Put the phone in the middle" line; New conversation invites "Add a person" (first worded "Add a person so they are recognised automatically"; shortened the same day, the line under it already says why) in place of listing who is saved | asked for |
| 13 Dec | The everyday ways of asking are rules, not left to the model (`nlu.asked_for`): "tell me about …", "show me what …", "what about …", "I want to know …", "any mention of …", "check whether …", "can you find …", and the Hindi and Telugu word orders ("… ke baare mein batao", "… గురించి చెప్పు", "… dhoondo"). They become a question with the words after the opening as the question; commands keep their turn first ("show me the demo", "show me people", "tell me what I can say") | asked for after the Search miss: a sentence people commonly say must not depend on a model reading it the right way |
| 13 Dec | A question that names a conversation by its title brings that conversation's lines to the model, up to two conversations, 40 lines each (`memory._with_titled`); with no model, only when nothing else matched | "who came along with the patient in the clinic?" found nothing: nobody in the Clinic visit says "clinic" or "patient", so the word search had no lines to show the model. With the lines it answers "Rahul, the patient's son" in 2.5 s |
| 13 Dec | "Search for …", "find …", "look up …" followed by two or more words is a question about all conversations, with those words as the question (`nlu.search_for`, in the rules and applied to the model's answer in `context_fix`); "search" alone still opens the Search screen | at the finale "Search for who was the guy in the clinic that came along with the patient", said on the Search screen, did nothing: the model called it the command "search", and the screen was already open |
| 12 Dec | Hands-free on every screen (`voice.jsx` wake listener, `lang.js wakeCommand`): with the Home switch on (kept in `whosaid.handsfree`; eyes-free includes it) the browser recogniser runs whenever nothing else is going on, and words that start with the app's name ("WhoSaid, go to promises", "हू सेड …") go to the same routing as after a mic tap; the name alone starts listening. Off while the app listens, thinks or speaks aloud, and on the recording screen, which has its own listener: never two recognisers. Words through the wake word that nobody understands are let go quietly | the mic only listened after a tap, except "WhoSaid, start" on Home and "WhoSaid, stop" while recording, so moving around the app still needed a hand |
| 12 Dec | New commands "promises" (the Promises screen) and "search"; a question about the list of promises opens it; on a conversation's page a question about other conversations goes to all of them (`aboutPromises`, `aboutOtherConversations`) | "Are there any promises in any other conversations than this?" was looked up in the open conversation only and answered "I couldn't find that in this conversation" |
| 12 Dec | An open tab reloads itself after a rebuild: on a move to another screen (once a minute at most, not into recording, processing or naming) the page is fetched and compared with the script that is running (`App.jsx reloadIfRebuilt`) | the app never loads the page again by itself, so after a rebuild and restart an open tab kept running the old files and a new feature "wasn't there" |
| 12 Dec | While the summary is written, the card shows each person's voice running into lines (`Results.jsx Summarising`), for at least 2.2 s | the reply takes one or two seconds; a button that only says "Summarising…" read as nothing happening |
| 12 Dec | Ask prompts give three worked examples with the keys in the order lines, quote, answer, found (`ASK_SCHEMA` gains `quote`); the user turn names the answer's script; a "not found" or wordless reply is asked for once more (`insights.ask_model`) | live test with the Sarvam key: with the old example (`"answer": "..."`) Sarvam's model returned the dots themselves for 9 of 16 questions. With worked examples 20 of 20 were answered or correctly not found. English questions were then often answered in Hindi (the transcript's language), so the script is spelled out and an answer in the wrong script is asked for again |
| 12 Dec | Summary prompt ends with a complete worked example; an empty reply or one missing a part is asked for once more; a summary with no promises gets the ones the rules find (`localinsights.promises`, `tasks_by_rule`); bare speaker tags get their brackets back (`fix_tags`) | live test: Sarvam's model returned an empty summary 1 time in 4 and stopped before the promises another time. After the change 6 of 6 were complete, each with the Saturday promise dated (4 times from the rules, 2 from the model) |
| 12 Dec | Ask falls back to the best-matching lines when the model fails (`insights.ask`, `memory.ask`, `fallback: true`); a reply with no words in it ("...") counts as a failure; Sarvam chat asks once more for a reply that isn't JSON | mentor-style test, key set and no internet: Ask, ask-everything and the mic all ended in "Sarvam AI error … (ConnectError)", although the keyword path that works without a key was right there. Sarvam errors are now worded plainly (`main.sarvam_error`) |
| 13 Dec | A keyword answer first gets English for lines that have none, from the model on this computer (`insights.keyword_answer`) | with no key, an English question about a Hindi or Telugu conversation shared no words with its lines and always came back "couldn't find that" |
| 12 Dec | Keyword answers: word forms match by a shared start (tablet/tablets), not by one word sitting inside another; a line that is itself a question counts for less; "the doctor" finds "Dr Rao"; a named person only adds to lines that already match | "How many tablets did the doctor say?" returned the doctor's own question, and `onerror` matched lines containing "one" |
| 12 Dec | "hmm" is a yes for confirming a name, not for keeping a voice (`lang.js isAgree`) | a murmur saved a voiceprint three times in the test. Consent has to be a clear word |
| 12 Dec | Naming a voice after an existing person never changes that person's saved voice unless the voice sounds like theirs | typing "Priya" with "Remember this voice" on a stranger added the stranger's print to Priya. The lines still get the name |
| 12 Dec | Demos can be started again (`POST /api/recordings/{id}/fresh`) | a demo is shared: the next person opened it with the last person's names, merges and deletions |
| 12 Dec | A mic tap while a reply is only shown listens; while it is spoken it stops the voice (`voice.jsx aloud`) | with spoken replies off the state was still "speaking" for up to 2.6 s and the tap was swallowed |
| 12 Dec | After naming pauses, a name said after a mic tap carries on the naming (`looksLikeNaming`, `runFlow(rec, first)`); "no, that's Priya" uses the name given with the no; skipped voices keep their name box | the pause message says "tap the mic", but the words then went to search across all conversations |
| 12 Dec | `#/record` reached by Forward or Back inside the app goes Home (`App.jsx recordWanted`) | Back out of a recording and Forward started a new one by itself |
| 12 Dec | Spoken commands and questions fall back to the models on this computer (`/api/stt`) | with English added to the local models, the mic can keep working with no key and no internet |
| 12 Dec | Registering a voice that already names someone else (score at or above `AUTO_MATCH` against another person's prints) is refused with 409 `voice_taken` | the doctor's voice registered again as "Kiran" made the next recording label the doctor Kiran. The same name is still allowed: that adds a sample |
| 12 Dec | A spoken question ends on a pause measured against the room's own level, not a fixed 0.08 (`speech.js recordAndTranscribe`) | with people talking nearby the level never fell below the fixed mark: the mic listened for the full 15 s and sent the room's talk as the question |
| 12 Dec | `RATE_LIMIT_SCALE=10` in the finale `.env` | every browser on one laptop arrives from the same address, so all visitors shared 20 recordings an hour |
| 12 Dec | With no key, or when the service fails, the summary is put together by rules on this computer: counts and quotes only | the summary was the last feature that stopped without a key or the internet. Rules can find who spoke, each person's most telling lines, promises by their wording and a date when one clear day is named; they can't paraphrase, so nothing is paraphrased |
| 12 Dec | Stop asking Sarvam for words once it can't be reached | with a key set and the internet down, every line waited through three tries: a 21-line conversation spent 20 s failing. Names don't need the internet, so the conversation should be ready as soon as they are |
| 12 Dec | Freely worded commands and names understood by Sarvam when there is no Claude key | the endpoint only accepted Claude, so with the usual Sarvam-only setup "could you start noting this down" matched nothing. Sarvam got 8 of 8 trial phrases right in 0.25–0.6 s; a 6 s limit and the built-in phrases behind it |
| 12 Dec | The translation model is fetched at build time, not committed | 847 MB is over GitHub's 100 MB file limit; pinned revision and SHA-256, and a failed download doesn't fail the build |
| 10 Dec | Spoken replies off by default; on only after the user turns them on in Settings | the app shouldn't talk unasked (shared rooms, recordings); prompts are always shown on screen |
| 5 Dec | Service worker caches the app shell only | installable and opens offline, but conversations and voiceprints stay server-side and always fresh; network-first page so a rebuild shows at once |
| 5 Dec | Recap translated by the LLM, not Mayura | Mayura translated "Speaker 1" as "अध्यक्ष 1" (chairman); names must survive in a who-said-what product |
| 10 Dec | Spoken consent back: a voiceprint only after "I agree" (registration and naming), typed box off by default | privacy is the judges' likeliest question; the app sent `consent: true` without asking and contradicted the README. Cost: one short prompt per new person (one ask, 5 s listen, silence = no) |
| 10 Dec | Confirming "Priya?" still learns, but only for a person with `consent_at` | she agreed when her voice was saved; never adds a print for someone who didn't |
| 10 Dec | Deleting a person erases their prints in every conversation (speaker centroids → `[]`); voices go back to Speaker N unless "keep the name" | before, the people row went but each conversation's voiceprint and name stayed: not a real erasure |
| 10 Dec | Rename a person everywhere (PATCH, 409 on a name clash); a person-less voice is fixed per conversation | misheard names are common; summaries store `[S<id>]` tags so they follow at once; a clash would silently merge two people, so it's refused |
| 5 Dec | SQLite FTS5 with mark categories, not LIKE | ranking, prefix matching and highlights; LIKE can't rank and the default tokenizer splits Hindi words at vowel signs |
| 10 Dec | Recordings kept in IndexedDB until the server answers 200; interrupted processing resumes on start | a failed upload or a restart must never lose a conversation; demos are cheap to reload so they stay failed |
| 10 Dec | STT retried 3 times (backoff, Retry-After), failures flagged per line with a "Try again" | rate limits and short outages were silently saved as empty lines |
| 10 Dec | Main user = one `is_owner` person; suggested, never assumed | promises need a "you"; guessing the owner would put someone else's promises in your calendar |
| 10 Dec | Keyless calendar (Google template link / .ics), Google OAuth sync deferred to after the finale | works offline, no account or consent screen, nothing is written without a tap; `calendar_event_id` reserved for sync |
| 10 Dec | Dates only when clear, re-checked server-side; repeats only with a clear end; every event carries the original words and a link back | a misread date puts a wrong event in a real calendar, so the user must be able to check it against what was said |
| 10 Dec | Demo dates relative to the load day (`due_weekday`) | the finale demo shows a real upcoming date with no key, and no date is invented for "every day" promises |
| 10 Dec | Ask by voice from any screen (global handler → `/api/ask`), commands first, ≥ 2 words | the pitch question "Sharma-ji ne deadline kab ki boli?" failed on Home; a cough must not cost an LLM call |
| 10 Dec | Store each recording's SNR and noisy flag; note on the conversation page | hall wrong-name rate 15.7% vs 3.0% quiet; users should know which case they are in |
| 10 Dec | Registration refuses SNR < 5 dB or < 2 s of speech | below 6 dB prints drift badly, but the simulated hall never scored under 6.9 dB and registering in the hall is the plan |
| 13 Dec | A visit report for clinic and hospital conversations, as a separate thing (`report.py`, `recordings.report`, its own endpoint and card), written only on request | asked for: a hospital conversation needs medicines, doses, tests and warning signs set out, not a gist. Kept apart from the summary because promises, the recap, sharing and Ask all read the summary's shape, and changing it for one kind of conversation would touch every other |
| 13 Dec | Every report item cites a line and copies the words it read; numbers and medicine names are checked against that line, and what fails is replaced by the person's own words | a wrong dose on a page is worse than a missing one. Tried on a Telugu visit: the model wrote "102" from "nooru rendu" and the first number table could not read it, so the family saw the spoken words, not an unchecked number |
| 13 Dec | No rule-built report; with no model the report is not offered (the clinic demo carries its own) | the summary's rule-built fallback quotes whole lines, which is safe; a report has to pull a dose out of a sentence, and rules that get that wrong would look as sure as ones that get it right |
| 13 Dec | A word rule decides only how the report is offered (a card, or one small line), never whether it is written | a wage talk that mentions a doctor must not get a report by mistake, and a clinic visit the rule misses must still be able to get one |
| 13 Dec | The report card is a plain report: headings and lists, no play button or time on the items | asked for after the first run: it should read like a normal report, not a list of links into the recording. Each item is still checked against its line before it is shown, and the line is still stored |
| 13 Dec | The Promises page is in two parts, "Promised by you" and "Promised by others", with a line between | asked for: your own promises were only the first card among many and did not stand apart. A promise made to you by someone else stays under others, since the page is grouped by who promised |
| 13 Dec | The word said first is "Note" ("Note, start", "Note, stop"); "WhoSaid" and its misheard forms are still taken (`nlu.WAKE`, `lang.js WAKE`). "Note down …", "note kar lo" and the like are the verb and are left whole (`NOTE_VERB`) | asked for: a one-syllable word that is easier to say and to recognise. Nine candidates were spoken by four synthesised Indian voices through `/api/stt`: "Note" was written first in 24 of 24 clips with Sarvam and 24 of 24 on this computer, "WhoSaid" in 22 and 16; the other one-syllable words did worse than "WhoSaid" ("Pen" 4 of 24), so short is not what makes a word easy to recognise. Both are kept because the deck, the landing page video and people's habit say "WhoSaid, start" |
| 13 Dec | A loaded demo's title is the conversation's own name, with no "(demo)" after it (`demo._title`; copies already loaded are renamed once on startup, `demo.drop_demo_suffix`). The landing page has no Demos link or Demos section; its "Hear a real doctor visit" button and the samples on the empty Conversations page still open them. The bench uploads (`scripts/bench/langtest.py`) are titled by language and setting only, without "Test:" or the recording id | asked for: the conversation list should read like a list of conversations, with names only. Demos are still told apart by `is_demo` (Start demo again, the bundled report), never by their title |
| 13 Dec | A voice that says its own name is named without a naming step (`backend/app/intros.py`, run by the pipeline after the words and before the title, never for demos; `speakers.intro_line_id` keeps the line; `POST /api/speakers/{id}/unname` and a "Not Ravi" button undo it). Accepted: the speaker's own "my name is …", "myself …", "मेरा नाम …", "నా పేరు …", or their reply to a name question asked by another voice just before; the name must be in that line (`nlu.supported`); a voice that gives two names, a name two voices give, and a voice that asked for the name itself (two people joined into one voice) are not named. Rules for English, Hindi and Telugu, plus the language model when there is one, through the same checks. Only the name is kept (a person in People with no voice): the voiceprint is still saved only after "I agree" | asked for: someone who meets many people in a day (a mentor going round project teams, a seminar) asks each name once and wants "who said this?" answered with a name. `scripts/intros_test.py` on 110 short transcripts: 107 right, no name on anyone who should have none; the 2 counted as wrong are spellings from the letter table ("Imaran", "Vikram Sinh"), which the model's spelling replaces when a model is there. One spoken trial with synthesised voices: the name was found, but the voice separation had joined two of the voices and the recogniser dropped the other person's "My name is …", which is what the joined-voice rule was added for. Not tried on a real recording |
| 13 Dec | "Tell me who this is" (off by default; Settings and a switch on the recording screen; `frontend/src/whisper.js`, `Recording.jsx`, `backend/app/whois.py`, `POST /api/whois`): while recording, a finished caption in which someone gives their name is checked against the people already known, and for one with earlier conversations a short recap is shown and spoken (their last conversation's points or their own longest lines, and their open promises; no model, so it answers at once) | asked for: meeting someone again and hearing, in earphones, who they are and what was talked about. It goes by the name said, not the voice, because voices are not told apart until a recording has ended, and so that it still works on a day the voice does not match. Spoken through the device, so without earphones the room and the recording hear it: that is why it is a switch. Tried through the endpoint only; not yet with a real microphone |
| 13 Dec | The clinic is no longer the lead example: the landing page's sample lines, names and "who it is for" rows are a mentor's project review, the Ask and Search placeholders are neutral, and the pitch script and demo runbook open with someone who meets many people in a day. The doctor visit sample and the visit report stay as one kind of conversation | asked for: a doctor visit is one-to-one and you already know who is speaking; telling voices apart matters most where many people speak once each. The deck's slides (images) still lead with the clinic and were not changed |
| 13 Dec | "Tell me who this is" also goes by the voice: while recording with the switch on, the browser keeps the last 12 seconds of sound in memory (`speech.js startRecorder`, `tail`), sends the last 10 as a WAV every 6 seconds to `POST /api/whois/voice` (`whois.heard_voices`: `voice.diarize` on the clip, then `voice.match_speakers` against the saved voices; sure matches only, never the main user; the clip is not kept), and passes the people heard in the last 15 seconds to `POST /api/whois` as `voices`. It still speaks only when a name is asked for or given: a known name wins; otherwise a voice heard gives the recap, opening "This sounds like …". The reply says how the person was known (`by`: name, name and voice, voice) and the card shows it. The recap is read at 1.07 times the app's usual pace (`speed` on `POST /api/tts`; 1.25 was tried first and was too fast) | asked for: recognise people faster, and still know them when the name in the captions is wrong. On a test copy with one saved voice, 4 of 5 ten-second slices of a real two-person recording matched it (0.76 to 0.85, about half a second each), ordinary talk and a clip of 1.2 s gave nothing, and with no voice heard nothing was said. Limits: two people cannot share a name in People yet, so the voice cannot tell two Ravis apart; a saved voice that spoke in the last 15 seconds can be given for a new person who is asked their name straight after; not tried with a real microphone |
| 13 Dec | Settings, Spoken replies: a voice picker for English (`GET /api/voices`, `config.TTS_CHOICES`: seven voices of `bulbul:v4-flash`; the choice is kept in the browser as `whosaid.voice` and sent as `voice` with `POST /api/tts`, where anything not on the list is ignored) and a speaking-speed slider, 1 to 2 times the usual pace (`whosaid.speed`, sent as `speed`). Sarvam's pace stops at 2.0 times the model's own, which is 1.66 times the app's usual 1.2, so above 1.66 the rest is played faster in the browser (`playRate` on the blob, read by `speech.js playSpeech`). Once a speed is picked it applies to everything spoken, the recap included (before that the recap alone is at 1.07) | asked for: a more natural voice and control over how fast it reads. Measured: the same sentence took 4.8 s at 1, 3.3 s at 1.5, and at 2 it was 2.9 s of audio played at 1.2. The voice note that is shared is still made at the usual pace and voice |
| 13 Dec | "Tell me who this is" says the name and one short line (`whois.gist`): written by the language model from the person's own lines and open promise in their last conversation (at most 14 words asked for), kept on the person (`people.gist`, JSON with the recording it came from), written when a recording is worked out (`whois.refresh`, after the recording is ready) or on the first ask. With no model: the first point of the summary, or the first 16 words of their longest line | asked for: the first recap read two of the person's long lines word for word, too much to listen to in the middle of a conversation. On six real people the line came to 12 to 23 words with the name, 1.2 to 1.7 s the first time and at once after that |
| 13 Dec | Tried an hour-long recording for the first time: the first hour of a public hearing (Vermont Public Service Board, 21 Oct 2015, archive.org, CC BY-NC-SA 3.0; one chair, members of the public who each say their name). With the limit raised to 90 minutes on a test copy it was worked out in 345 s with about 1 GB of memory, but came out as 2 voices and nobody was named. Its six ten-minute pieces, loaded as six conversations, came out with 2 or 3 voices each and people named from their own words. Grouping the hour in ten-minute pieces and linking the pieces' voices by voiceprint was tried on the kept voiceprints and not adopted: at no linking strength did it give more than 4 to 6 voices, and the similarities between pieces' voices had no gap to cut at (speakers were on a video link from remote sites, which makes voices sound alike). The 30-minute limit stays | the new lead user has long days; the honest state is that a long day is many short recordings, and one long recording does not work yet. The one-pass grouping was tuned on recordings of one to four minutes: average linkage keeps merging as groups grow, and a voice needs 3% of all the speech |
