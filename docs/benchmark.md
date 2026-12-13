# How well does WhoSaid tell people apart? (benchmark, 27 Nov 2026)

**Data:** 20 real recordings from [Indic DiarBench](https://huggingface.co/datasets/sarvamai/indic-diarbench)
(Sarvam AI + AI4Bharat, CC BY 4.0): 10 Hindi + 10 Telugu, 41 minutes, 2-8 speakers, near-field meetings,
far-field and in-the-wild audio. Human-labelled speaker turns. 20.5% of reference speech is overlapped
(up to 35% in Telugu meetings).

**Scoring:** frame-level diarization error rate (DER), no collar, overlap counted, the same convention as the
Anuvani-Diarization paper (arXiv 2610.20327). Split into *miss* (speech nobody was assigned to),
*confusion* (speech given to the wrong person) and speaker-count accuracy. For WhoSaid, **confusion is the
number that matters**: it is "the wrong name on a line".

## 1. Voiceprint model (same pipeline, best clustering setting for each)

| Voiceprint model (via sherpa-onnx) | Confusion | Speakers counted within ±1 | Registered-voice EER | Speed (s per s of audio, 4 CPU threads) |
|---|---|---|---|---|
| **3D-Speaker ERes2NetV2** (chosen) | **5.5-8.7%** | 75-80% | **8.7%** | 0.034 |
| NVIDIA TitaNet-Small | 6.0% | 70% | 10.9% | 0.008 |
| NVIDIA TitaNet-Large | 6.3% | 70% | 15.4% | – |
| 3D-Speaker CAM++ (zh-en advanced) | 6.3% | 70% | 22.8% | 0.009 |
| 3D-Speaker ERes2Net base (first version) | 7.8% | 75% | 25.7% | 0.017 |
| WeSpeaker ResNet34-LM | 20.8% | 45% | – | – |

Registered-voice EER: each speaker was enrolled from 4-20 s of their own non-overlapped speech in one half
of a recording, then matched against the speakers WhoSaid found in the other half.

## 2. Clustering

| Setting | Full recordings: confusion / count ±1 | First 30 s only: confusion / count ±1 |
|---|---|---|
| First version (threshold 0.50) | 46.4% / 0% | – |
| **Threshold 0.40 + reassignment (chosen)** | **8.7% / 80%** | **9.1% / 75%** |
| Spectral clustering (eigengap) | 5.5% / 75% | 36.8% / 40% |

Spectral clustering is slightly better on long meetings but unstable on short clips and sensitive to its
pruning setting, so WhoSaid uses threshold clustering everywhere.

## 3. Name thresholds (ERes2NetV2)

| Auto-name at | Suggest "Name?" at | Registered person auto-named | Suggested | Wrong person auto-named* |
|---|---|---|---|---|
| **0.75** | **0.65** | **72%** | 14% | 4.3% |
| 0.80 | 0.65 | 54% | 32% | 2.9% |

\* per (speaker, registered person) pair, before WhoSaid's rule that one name is never given to two
speakers, so the real rate is lower. Enrolment in the app is 10 s of clean reading, which is easier than the
conversational snippets used here.

## 4. Full pipelines

| System | DER | Miss | Confusion |
|---|---|---|---|
| WhoSaid (ERes2NetV2, threshold 0.40) | 35.0% | 24.8% | 8.7% |
| sherpa-onnx pyannote-segmentation-3.0 + TitaNet-Small | 28.0% | 15.4% | 10.4% |
| Published, IndicDiarBench full set: pyannote community-1 / Anuvani | 21.7% / 17.1% | – | – |

WhoSaid's higher DER comes almost entirely from **overlapped speech**: it gives each moment to one person,
so the 20% of speech where two people talk at once counts as missed. Its confusion (wrong person) is lower
than the overlap-aware pipeline. Overlap detection is the next improvement.

**Caveat:** 20 recordings is a small sample; differences of 1-2 points are within noise.

---

# Overlapping speech and noisy rooms (benchmark, 5 Dec 2026)

**Why:** the finale is a live demo in a busy hall. WhoSaid gave each moment to one person (so overlapped speech
was "missed"), and its noise robustness had never been measured.

**Data:** a new, fixed split of Indic DiarBench (CC BY 4.0) chosen by `scripts/bench/prepare.py`: a **dev set**
of 20 recordings for tuning (10 Hindi + 10 Telugu; near-field, far-field and in-the-wild; 2-8 speakers,
33 min) and a separate **test set** of 10 recordings from different source recordings, used only to confirm.
Each recording also has 5 noisy copies (`scripts/bench/noise.py`, fixed seed):

| Condition | What was added |
|---|---|
| noise10 / noise5 / noise0 | DEMAND background noise (cafeteria, restaurant, hallway, traffic, kitchen) at 10 / 5 / 0 dB SNR |
| babble5 | 5-7 other people talking (other DiarBench recordings) at 5 dB SNR: a crowded room |
| hall | the finale case: room echo (RT60 0.7 s, phone 1.5-2.5 m away) + babble at 10 dB + hallway noise at 15 dB |

**Scoring:** as before (10 ms frames, no collar, overlap counted). Confusion is now split: **"wrong name"** is
confusion on the lines WhoSaid shows (the trust number); confusion on added "also talking" notes is reported
separately. Overlap detection is scored as precision / recall / F1 on overlapped frames.

## Result: what changed in WhoSaid

| Wrong name on a line | Clean | Noise 10 dB | Noise 5 dB | Noise 0 dB | Babble | Hall |
|---|---|---|---|---|---|---|
| Before, dev set | 12.5% | 10.2% | 15.3% | 13.0% | 22.1% | 27.4% |
| **Now, dev set** | **3.9%** | **6.4%** | **9.8%** | **7.3%** | **15.4%** | **16.7%** |
| Before, test set (never tuned on) | 17.0% | 12.4% | 16.6% | 22.7% | 35.1% | 35.0% |
| **Now, test set** | **3.0%** | **9.8%** | **8.5%** | **14.8%** | **18.8%** | **15.7%** |

| DER (all errors) | Clean | Noise 5 dB | Babble | Hall |
|---|---|---|---|---|
| Before, dev / test | 33.6% / 27.1% | 39.6% / 29.2% | 46.9% / 48.3% | 55.7% / 57.4% |
| **Now, dev / test** | **23.0% / 12.8%** | **35.4% / 21.8%** | **41.5% / 32.6%** | **46.5% / 38.3%** |

Number of people found within ±1: babble 10% → 100% and hall 10% → 60% (test set). Overlapped speech on clean
audio (dev): WhoSaid now marks 48% of it with a second person, and 78% of what it marks really is two people
talking (before: 0%).

Registered voices (enrolled from the first half of a recording, matched in the second half, dev set):
auto-named correctly 64% → **85%** on clean audio, with wrong auto-names 3 → **0**. In noise, no wrong person
was auto-named in any setting; most people get a "Name?" suggestion instead. **Registering in the same room
helps a lot**: in the hall, enrolling in the hall itself raises correct auto-naming from 5% to 35%.

## What WhoSaid does now (backend/app/voice.py, overlap.py)

1. Clustering threshold **0.35** (was 0.40), plus two guarded splits: if only one voice is found, try stricter
   thresholds up to 0.60 and accept a split where the smaller voice has ≥ 15% of the speech (far-field
   recordings often blurred two people into one: the biggest single source of wrong names); with two or more
   voices, one stricter step is accepted only if every voice keeps ≥ 15% of the speech.
2. **Room check:** a rough SNR estimate (loud end of speech vs the quiet floor). Below 14 dB WhoSaid uses
   threshold 0.30 (one person's voiceprints spread out in noise) and drops "voices" with under 5% of the speech
   (background talkers).
3. **Overlap:** pyannote segmentation-3.0 (MIT, 6 MB ONNX, CPU) finds where two people talk at once; the second
   person is taken from the model's local speakers mapped onto WhoSaid's speakers. Shown on the line as
   "Ramesh talking at the same time" with a ▶ for just that moment. Off in noisy rooms (below 14 dB), where the
   detector mistakes the crowd for overlap. Cost: ~+0.01 s per second of audio, ~+30 MB peak memory.

## Everything that was tried (dev set unless noted)

| System | Clean DER / wrong name / overlap F1 | Babble DER / wrong name | Hall DER / wrong name | Verdict |
|---|---|---|---|---|
| WhoSaid before (threshold 0.40) | 33.6 / 12.5 / – | 46.9 / 22.1 | 55.7 / 27.4 | baseline |
| + threshold 0.35 and split guard | 26.1 / 5.2 / – | 44.0 / 19.2 | 48.1 / 19.9 | **kept** |
| + room check (noisy mode) | 26.1 / 5.2 / – | 41.5 / 15.4 | 46.5 / 16.7 | **kept** |
| + seg-3.0 overlap detector (hybrid) | 23.4 / 4.5 / 0.62 | 42.0 / 14.2 (F1 0.43) | 46.9 / 15.6 (F1 0.41) | **kept, quiet rooms only** |
| Voiceprint mean-removal | worse everywhere | | | dropped |
| Loudness filter for background voices | miss +8 pts on clean | wrong name −3.5 | wrong name −5.6 | dropped (removes quiet real people) |
| Denoiser in front of everything: GTCRN (MIT) | 27.1 / 6.6 / – | 49.1 / 26.0 | 42.7 / 20.2 | dropped: distorts voiceprints |
| Denoiser: DeepFilterNet3 (MIT/Apache) | 28.9 / 7.3 / – | 48.2 / 23.6 | 53.0 / 23.8 | dropped |
| Denoiser: DPDFNet-2 / -8 (sherpa-onnx) | 33.3 / 11.5 (old threshold) | 40.4 / 16.4 | 62.3 / 11.1 (miss 48%) | dropped: removes real speech in echo |
| Denoiser for speech detection only (GTCRN) | 23.2 / 4.9 / 0.62 | 46.1 / 17.4 | 47.3 / 19.3 | no clear gain |
| NVIDIA Streaming Sortformer v2.1 (NeMo) | **20.4 / 3.3 / 0.72** | 70.7 / 6.3 (miss 46%) | 77.8 / 5.6 (miss 60%) | best in quiet rooms, breaks in crowds; max 4 people; 470 MB + PyTorch |
| Sortformer, test set | 10.8 / 1.1 / 0.66 | 57.3 / 10.9 | 84.5 / 10.9 | same picture |
| DiariZen wavlm-large-s80-md-v2 (BUT) | 20.2 / 3.0 / 0.72 | not run | not run | reference only: non-commercial weights, ~3× slower than real time on CPU |

Not completed: ClearerVoice FRCRN (too slow to finish all conditions; denoisers hurt anyway), pyannote
community-1 (needs a Hugging Face token), DiariZen on noisy audio (too slow on CPU), speech separation of overlapped regions (MossFormer2 / SepFormer; next step if needed).

**Caveats:** 20 + 10 recordings; differences of 1-2 points are within noise. Babble and echo are simulated
(one shared room path for all talkers). The real test is a recording made in a real noisy room.

Reproduce: see `scripts/bench/README.md`.

## Registration in noise: when to refuse a clip (10 Dec 2026)

**Question:** registration (`POST /api/people`) should refuse audio too noisy to make a usable voiceprint, but
never block registering in the finale hall, which is the best way to be recognised there (above: 5% → 35%).

**Method:** for every person in the dev + test sets (30 recordings, 77 people), a registration-like clip: 12 s
of continuous audio from 1 s before their first turn of ≥ 2 s (pauses and the room floor included, like a real
reading). The app's own `voice.snr_estimate` on it, in each condition, and the clip's voiceprint
(`enrolment_voiceprint`) compared with the same clip's print on clean audio.

App SNR estimate of the registration-like clips (dB):

| Condition | Lowest | 5th pct | Median |
|---|---|---|---|
| Clean (real phone recordings) | 9.6 | 12.1 | 22.4 |
| Noise 10 dB | 7.4 | 9.0 | 12.0 |
| Noise 5 dB | 5.5 | 6.4 | 9.2 |
| Noise 0 dB | 4.3 | 4.9 | 7.4 |
| Babble 5 dB | 6.0 | 6.6 | 8.4 |
| **Hall (simulated)** | **6.9** | **7.4** | **10.6** |
| Bundled demos: Dr Rao enrolment / clinic / hindi_001 / hindi_093 / telugu_024 | 37.2 / 73.6 / 57.4 / 26.4 / 32.2 (whole files) | | |

How good is the voiceprint, by app SNR (all conditions pooled, 461 clips):

| App SNR | Clips | Median cosine to own clean print | ≥ 0.75 (auto-name level) | Closer to another person than to self |
|---|---|---|---|---|
| < 5 dB | 4 | 0.60 | 0% | 0% |
| 5-6 dB | 12 | 0.51 | 0% | 36% |
| 6-7 dB | 43 | 0.73 | 42% | 16% |
| 7-8 dB | 53 | 0.78 | 68% | 13% |
| 8-10 dB | 117 | 0.83 | 76% | 11% |
| 10-14 dB | 132 | 0.83 | 72% | 7% |
| ≥ 14 dB | 100 | 1.00 | 98% | 0% |

**Choice:** `ENROL_MIN_SNR_DB` = **5 dB**. It refuses only the worst tail of 0 dB cafeteria/traffic noise (4 of
77 clips) and leaves ~2 dB of margin under the lowest simulated-hall clip (6.9 dB). 6 dB would also refuse the
5-6 dB band, where prints are clearly bad, but sits only 0.9 dB under the hall: too close, as the real hall may be
noisier than the simulation. The estimator is compressed in noise (0 dB of added noise still reads ~7 dB), so the
number is a rough room check, not a true SNR. Registration also refuses a clip with under 2 s of detected speech:
white noise at -3 dB over the Dr Rao reading was accepted before (the VAD found no speech, `snr_estimate` then
reports 99 dB, and the voiceprint was made from the whole clip). With white noise added to the Dr Rao reading:
10 / 6 / 4 dB accepted, 2 dB (app 4.7) and 0 dB (3.6) refused, -3 dB refused (no speech found).

Scripts (scratch, not in the repo): the survey loops `common.sets()` dev + test over the six conditions and calls
`voice.speech_regions`, `voice.snr_estimate` and `voice.enrolment_voiceprint`, run in the `whosaid-dev` image with
the bench data mounted read-only.

## Noisy rooms, round two: grouping, words, and what the microphone does (11 Dec 2026)

**Shipped: capped Ward grouping in noisy rooms.** When the room check says noisy (below 14 dB), windows are no
longer grouped by average linkage at 0.30. The merge cost is `sqrt(2·mi·mj/(mi+mj)) · |mean_i − mean_j|` with
`m = min(size, 40)`, and grouping stops when the cheapest merge costs 2.6 or more (`voice._cluster_ward_cap`,
`NOISY_WARD_CUT`, `NOISY_WARD_CAP`). Small clusters merge readily, which pulls one person's noise-scattered
windows together; big clusters are compared by their mean voiceprints only, so the cut doesn't drift with the
length of the recording. One voice found: retry with the cut × 0.85, up to 4 times, same 15% share guard.
Quiet rooms are unchanged. Cost: grouping only, no extra model runs.

Wrong name on a line, the app's own pipeline (`run.py --seg APP`):

| | Clean | Noise 10 dB | Noise 5 dB | Noise 0 dB | Babble | Hall |
|---|---|---|---|---|---|---|
| Before, test set | 3.0% | 9.8% | 8.5% | 14.8% | 18.8% | 15.7% |
| **Now, test set (never tuned on)** | **2.9%** | **4.9%** | **5.8%** | **10.8%** | **11.5%** | **7.8%** |
| Before, dev set (no overlap notes) | 4.6% | 6.8% | 9.8% | 7.3% | 15.4% | 16.7% |
| Now, dev set (no overlap notes) | 4.7% | 7.8% | 8.9% | 6.7% | 10.5% | 10.6% |

DER on the test set: noise10 20.5 → 15.8, noise5 21.8 → 18.4, noise0 44.6 → 40.2, babble 32.6 → 24.7,
hall 38.3 → 30.0. People found within ±1 in the hall: 60% → 90%. On babble + hall test recordings it won 10
and lost 1. It also held on the first 30 s and 60 s of recordings and on 2 and 4 recordings joined end to end
(dev, noisy average: 12.3 → 10.0, 12.4 → 7.7, 14.1 → 10.2, 15.7 → 11.4).

Tried in the same round and not shipped (dev set, `scripts/bench/exp_cluster*.py`):

| Idea | Result | Verdict |
|---|---|---|
| Capped Ward in quiet rooms too | clean wrong name 4.6 → 7.2 | noisy rooms only |
| Complete, WPGMA, centroid linkage | worse everywhere (complete: babble 24.1) | dropped |
| Two-pass grouping over 10 s blocks | babble 16.7, hall 16.8 | dropped |
| Noisy threshold 0.25 / 0.20 / 0.35 | worse | 0.30 stays as the fallback |
| Leaving the worst 20% of windows (local SNR) out of grouping | hall 14.6, rest within noise | not worth the code |
| Viterbi / median smoothing of window labels, more reassignment rounds, SNR-weighted centres | within 1-2 points | noise |
| Dropping voices under 8-10% of speech in noisy rooms | babble 10.7-12.1, but 7 real people hidden (1 today) | dropped: hides people |
| Longer windows (2-3 s), stricter speech detection, shifted-window averaging | not finished (machine overloaded) | open |

Caveat: the cut and cap were picked after many variants on 20 recordings, then confirmed once on 10. Babble and
echo are simulated. 3 of 20 clean dev recordings already read under 14 dB and so use the noisy path.

**Words in noise (`scripts/bench/exp_stt.py`).** First measurement of the words, not the names: 8 reference
lines (51 s; a bug in the first version of the script reduced the sample, fixed since), each sent to Sarvam
as the app does. Character error rate against the human transcript:

| | Clean | Noise 5 dB | Babble | Hall |
|---|---|---|---|---|
| As recorded | 23% | 37% | 50% | 62% |
| GTCRN denoiser first | 24% | 40% | 63% | 84% |
| Half denoised, half original | 24% | 38% | 47% | 62% |
| Language given instead of guessed | 11% | 22% | 36% | 50% |
| 0.3 s of context either side | 24% | 35% | 49% | 62% |

Denoising before speech-to-text makes the words worse, like the names. Giving the language looks better mostly
because a mixed line guessed as English is written in Latin letters ("Next question hai…"), which is right but
scores badly against a Devanagari reference; on same-script lines there is no clear difference. Too few lines
to say more.

**Short lines in the wrong script.** In the six-language test (`docs/langtest.md`) 24 of 205 lines, nearly all
under 2 s, were guessed as a neighbouring language (Bengali written as Odia). `pipeline.fix_stray_languages`
now hears such a line again with the language of that speaker's nearest line in one of the conversation's
languages; lines heard as English are left alone.

**Registered voices in noise (`scripts/bench/exp_enrol*.py`, full tables in `scripts/bench/results/exp_enrol.md`).**
Nothing tested gives a large, safe gain; the thresholds stay at 0.75 / 0.65.

| Registered in a quiet room, then recorded in | Clean | Noise 5 dB | Noise 0 dB | Babble | Hall |
|---|---|---|---|---|---|
| Today: named automatically (dev, 39 people) | 85% | 38% | 33% | 18% | 5% |
| + three synthetic copies of the registration (echo, pink noise) stored as extra prints | 85% | 44% | 44% | 21% | 18% |
| + a second route to a name (score ≥ 0.69, 0.05 clear of rivals) | 87% | 56% | 56% | 33% | 33% |
| Today, test set (18 people) | 94% | 33% | 22% | 6% | 0% |
| + synthetic copies, test set | 94% | 39% | 28% | 17% | 6% |
| + second route, test set | 94% | 50% | 33% | 33% | 22% |

Wrong automatic names were zero in every dev row. On the test set the second route named **3 wrong people**
(plus 2 strangers), so it is not shipped. The synthetic copies kept zero wrong names but raised wrong-person
scores (0.62 → 0.73) and wrong suggestions (2 → 6): not shipped either, kept as an option. Score normalisation
(s/z/t-norm) was much worse than plain cosine. Registering in the hall itself is still the biggest lever
(dev 5% → 36%, test 0% → 28%), and prints confirmed in the same noisy room raise hall naming from 5% to 38%.

Shipped from this study: **the registration print is never rotated out** (`db.add_voiceprint`). After five noisy
confirmations pushed it out, clean-room naming fell from 85% to 74%; after one wrong confirmation, the other
person was named wrongly in 33 of 38 trials without the registration print and 21 with it. Registration length:
5 s is too short (73% vs 88% at 10 s); 15-20 s adds little.

### What the microphone does (11 Dec)

Browsers can clean the microphone signal before the app sees it. The app asked for all three options (echo
cancellation, noise suppression, automatic gain) since the first version. `scripts/bench/exp_capture.py` passes the
benchmark audio through a simulated copy of each and runs the shipped pipeline. Held-out test set, wrong name on a
line (%):

| Front-end | clean | noise10 | noise5 | noise0 | babble | hall |
|---|---|---|---|---|---|---|
| none (raw) | 2.9 | 4.9 | 5.8 | 10.8 | 11.5 | 7.8 |
| noise suppression | 6.1 | 12.9 | 13.0 | 20.9 | 19.8 | 24.5 |
| automatic gain | 6.3 | 4.4 | 8.5 | 5.4 | 15.1 | 10.5 |
| both | 6.3 | 15.6 | 10.3 | 20.0 | 20.3 | 26.9 |

Shipped: **noise suppression is off for conversation recordings and voice registration** (`startRecorder` in
`frontend/src/speech.js`); it stays on for short spoken questions, where only the words matter. Automatic gain and
echo cancellation are left on: gain is mixed in this test and a phone on a table may record too quietly without it.

Caveats: this is a simulated suppressor, not Chrome's or a phone's own; some phones ignore the setting; the
dereverberation and high-pass variants and the registered-voice check of this study were not finished. Not tested
on a real device.

# Offline translation: which model can run on this computer? (12 Dec 2026)

Question: translation needed a key and the internet. Can a model inside the app's container do it as a last
fallback, on CPU, without breaking the rule "never guess"?

Test set: 57 real lines (55 not English): the clinic demo (9, with human translations, 5 of them romanised Hindi),
the Hindi and Telugu Indic DiarBench demos (6 each), one own Telugu/Hindi conversation as Sarvam transcribed it (6),
and 5 lines each from the six-language test recordings (Tamil, Kannada, Marathi, Bengali, Gujarati, Malayalam).
Real transcripts are in the native script with English words written in that script ("క్వశ్చన్ పేపర్").
Translations were read line by line against the originals; no automatic score was computed.

| | IndicTrans2 indic-en distilled 200M (CTranslate2, int8) | Sarvam-Translate (Gemma 3 4B fine-tune, GGUF Q4_K_S) |
|---|---|---|
| Where it ran | the app's container, 4 threads, no network | llama.cpp on the Mac, CPU only (`-ngl 0`), 4 threads |
| Time per line | median 0.09 s, worst 0.39 s (57 lines in 6.4 s) | median 1.7 s, worst 10.5 s (142 s) |
| Memory | 0.84 GB peak | 3.7 GB |
| Size on disk | 847 MB | 2.4 GB |
| Licence | MIT | GPL-3.0 |
| Romanised Hindi | left as it is (5 of 5) | translated |
| Invented content | none seen | several lines |

float32 instead of int8 for IndicTrans2: 3.4× slower (21.7 s), 0.97 GB, different wording on 45 of 57 lines with
no visible gain, so int8 is used.

Errors that matter for a who-said-what product:

- IndicTrans2: "మండే కల్లా" (by Monday) → "by the time I burn it"; the name प्रीती → "love"; "ছক্কাটা মারলো না" (that
  six he hit, didn't he) → "the six that he didn't hit"; "அன்னைக்கு நைட்" (that night) → "at night with my mother".
- Sarvam-Translate: "मीठा बिल्कुल बंद" (no sweets at all) → "Stop eating salt completely"; "by Monday" → "by
  tomorrow"; "main roz walk karungi" → "I will come tomorrow"; a Kannada line gained "We have a whole new world of
  opportunities waiting for you. (Restaurant Manager)"; a Tamil line about soldiers at the border became a
  complaint about an "overdramatic and pathetic" audience.

Decision: IndicTrans2, last in the chain (Claude → Sarvam → this computer), English only, every line flagged and
noted on the page, and replaced by a service when one can be reached. A model that invents sentences is worse
here than one that sometimes picks the wrong word, and it also would not fit beside the voice models in memory.

Not tested: English into Indian languages; TranslateGemma (download needs manual approval); IndicTrans2 1B;
Sarvam-Translate at higher precision than Q4 (its errors may partly come from the quantisation).

# Offline words: which speech-to-text model can run on this computer? (12 Dec 2026)

Question: with no Sarvam key or no internet a new recording had voices and names but no words. Can a model inside
the app's container write them as a last fallback?

Test set: real speaker turns cut at the human turn boundaries of Indic DiarBench: 53 Hindi turns from 14 recordings
and 44 Telugu turns from 11 (16 of them under 2 s). Character error rate (CER) with the method of
`docs/langtest.md`, pooled. Speed and memory measured in the app's image with 4 CPUs and 4 threads.

| Model | Disk | Licence | CER Hindi | CER Telugu | CER under 2 s (hi / te) | Compute per second of audio | Peak memory |
|---|---|---|---|---|---|---|---|
| **AI4Bharat IndicConformer large, CTC, int8, one per language (OpenVoiceOS export, onnx-asr)** | 138 MB per language | MIT | **16.0%** | **13.2%** | 31.3% / 35.8% | **0.037 s** | **519 MB** |
| Meta Omnilingual 300M CTC v2 int8 | 366 MB | Apache-2.0 | 24.7% | 52.6% | 83.2% / 95.8% | 0.080 s | 1067 MB |
| whisper-small Hindi / Telugu fine-tunes (CTranslate2 int8) | 248 MB per language | Apache-2.0 | 39.4% | 32.6% | 70.6% / 39.2% | 0.31 s | 663 MB |
| Whisper small multilingual int8 | 375 MB | MIT | 67.1% | 120.7% | 81.3% / 226.7% | 0.85 s | 1205 MB |
| Dolphin small CTC int8 | 250 MB | Apache-2.0 | 79.6% | 91.2% | 66.4% / 82.5% | 0.041 s | 747 MB |

Why the others fail: Omnilingual writes short turns in Chinese, Arabic or Korean letters; Whisper small loops on
Telugu; the fine-tunes drop most words of conversational turns; Dolphin returns mostly nothing.

Against Sarvam (no new API calls; the 8 Hindi and Telugu lines Sarvam had already been run on, and the 95 turns
for the local model):

| Condition | Sarvam, language guessed (as the app calls it) | Sarvam, language given | Local, same 8 lines | Local, 95 turns (hi / te) |
|---|---|---|---|---|
| Clean | 23.5% | 12.7% | 19.6% | 15.5% / 13.2% |
| Noise 5 dB | 33.6% | 20.8% | 38.1% | 27.7% / 34.5% |
| Babble | 44.8% | 32.2% | 57.3% | 47.4% / 65.1% |
| Simulated hall | 57.3% | 46.1% | 79.8% | 74.8% / 86.9% |

Eight lines is a thin comparison. On the six other languages (12 clips, the same model family, not shipped):
Sarvam 17.9% pooled, local 29.6%.

What the numbers mean for the product:

- Quiet room: long turns are readable and mostly right; there is no punctuation, and names and English words
  written in the Indian script often come out wrong. Turns under 2 s have about a third of their characters wrong.
- Hall: too wrong to show. The model's confidence (mean token log-probability) does not rescue it: with the -0.5
  cut, 17 of 95 hall lines still passed, about 63% of their characters wrong. So in a room the app rates noisy
  (below 14 dB) no local words are written at all.
- Long turns: uncut, the first half of a turn over about 20 s is dropped (Hindi 21.9% instead of 16.0%). Cutting
  at the quietest point every 12 s fixes it.
- Language: each model knows one language. Running both on the three longest turns and keeping the surer one was
  right on 65 of 65 turns of 2 s or more (Hindi against Telugu); among eight languages it is not reliable enough.

End to end, no keys and no network, on the two real sample conversations in `audio/` (about a minute each): ready
in 6 to 7 s with words on 10 of 11 and 19 of 20 lines, then translated on this computer. The words are usable; the
English made from them is rougher still ("मुझे ना एक हेल्प चाहिए" came out as "I don't need a helper"), which is why
both are marked on the page and redone by the services when they can be reached.

Not tested: x86_64 (only arm64 was run); a real hall; Vosk; Whisper medium or larger (about 1 GB, over budget);
Indian English (there is no English IndicConformer).

## English words on this computer, and choosing the language (12 Dec 2026, later)

Problem: with no key, English speech went to the Hindi or Telugu model, which wrote it phonetically in Indian
letters and passed the confidence check. A clean 4-turn English conversation (macOS voices) came out as
"సో ద డెర్ దఫర్డ్ ఇజ్ ఫాయడే ఐ వోజ్ సెండ ద ఫస్ట్ట్రాఫ్ట్ బై వన్స్ డే ఈవ్నింగ్" for "Okay, so the deadline for the report is Friday.
I will send the first draft by Wednesday evening."

Test set, all real Indian-accented English: 45 Common Voice clips from the "India and South Asia" accent group
(`WillHeld/india_accent_cv`, one shard: one female speaker, read sentences) and 45 NPTEL lecture clips
(`skbose/indian-english-nptel-v0`, 44 speakers). Plus the 97 Hindi and Telugu turns of the trial above (45 of them
code-mixed: two or more English words in the reference), 48 turns in six other Indian languages, and hard cases:
silence, white noise, 0.6 s and 1 s cuts of English turns, English under Hindi babble and under white noise at 5 dB.
Word error rate (WER) after lower-casing and dropping punctuation. Speed and memory in the app's image, 4 threads.

| English model (int8 ONNX, run with onnx-asr like the Indic ones) | Disk / download | Licence | WER read / lectures | Compute per second of audio | Peak memory (process) | Silence and noise (4 clips) |
|---|---|---|---|---|---|---|
| **NVIDIA parakeet-tdt_ctc-110m, CTC branch (sherpa-onnx export)** | 132 MB / 104 MB | CC-BY-4.0 | **13.1% / 23.1%** | **0.024 s** | 570 MB | **writes nothing** |
| NVIDIA FastConformer hybrid large, CTC branch (`stt_en_fastconformer_hybrid_large_pc`) | 132 MB / 104 MB | CC-BY-4.0 | 6.2% / 28.1% | 0.026 s | 569 MB | writes "." or "I." with a score of -0.24 to -0.55 |

Both write punctuation and capitals. Parakeet was chosen: about the same pooled error, nothing written on silence
or noise, and it separates English from Hindi and Telugu more cleanly (3 of the 97 Hindi/Telugu turns scored
-0.30 or better with it, one of them really English; 8 of 97 with FastConformer). Whisper and Moonshine were not tried: they invent text on
short or noisy clips and give no usable confidence here, and Whisper small already did badly in the trial above.

English model's own confidence as the gate (Parakeet, a line is written at -0.30 or above):

| Lines | Written | WER of written lines |
|---|---|---|
| Read English (45) | 43 | 12.0% |
| Lecture English (45) | 44 | 21.3% |
| English with babble at 5 dB (10) | 3 | 30.3% |
| English with white noise at 5 dB (10) | 2 | 28.0% |
| 0.6 s and 1 s cuts (20) | 6 | (cut mid-word, not scored) |
| Silence, white noise (4) | 0 | |

Choosing the language. No model detects it; the decision uses each model's mean token log-probability on the
conversation's three longest turns (conversations: each real Hindi or Telugu recording; English clips in groups of
three). Rule: English if English scores -0.30 or better and no more than 0.05 below the best of Hindi and Telugu;
otherwise the better of those two, unless it is below -0.45.

| Conversations | Went to English | Went to Hindi/Telugu | Nothing written |
|---|---|---|---|
| Real English (30) + the macOS sample (1) | **31** | 0 | 0 |
| Hindi (14, 11 of them code-mixed) | 0 | 14 | 0 |
| Telugu (11, 8 of them code-mixed) | 0 | 11 (2 as Hindi, as before) | 0 |
| Six other Indian languages (12) | 0 | 5 | 7 |

English conversations scored -0.05 to -0.26 with the English model; Hindi and Telugu ones -0.48 or worse. Lines
in a Hindi or Telugu conversation are also heard by the English model and written in English when it is sure
(-0.30 or better) and within 0.05 of the Indic score, left empty when they lean English but not clearly. On the
97 Hindi/Telugu turns: 1 went to English, rightly ("sorry, my has been really busy" for "नहीं sorry माँ I have been
really busy"), 4 short ones were left empty, the rest unchanged. Every one of the 90 English clips, heard inside a
Hindi or Telugu conversation, was written in English or left empty: none in Indian letters (6 would have been
without the 0.05 margin; the margin was tuned on this set).

End to end, no key, in the app (other containers running on the same machine):

| Recording | Before | After |
|---|---|---|
| macOS English sample, 21 s | Telugu letters, 4 of 4 lines | English, 4 of 4: "O, so the deadline for the report is Friday. I will send the first draft by Wednesday evening." |
| Real English (3 lecturers, 1 read voice), 36 s | not run | English, 9 of 11 lines, 2 short ones left empty |
| Clinic demo audio (Hinglish), 51 s | Hindi, 9 of 9 | Hindi, 9 of 9 (same) |
| hindi_093, 46 s | Hindi | Hindi, 11 of 12 |
| hindi_001, 75 s | Hindi | Hindi, 14 of 18; "Exactly." written in English (the reference has "एग्ज़ैक्टली") |
| telugu_024, 60 s | Telugu, 20 of 21; local step 9.0 s | Telugu, 20 of 21 (1 left empty as leaning English); local step 13.3 s |
| Kannada, 60 s | (Telugu or Hindi letters) | nothing written: "sounded like another language" |
| Tamil, 60 s | (Telugu letters) | still Telugu letters, 6 of 7 lines: it scored -0.37 in Telugu, above the floor |

Peak memory of the whole app process during these runs: 822 MB (827 MB before), because only one model is
loaded at a time. The language check now runs three models on the probe turns, and Hindi/Telugu lines are heard by
two models, so the local step takes about 1.5 times as long.

Not tested: x86_64; a real hall (noisy rooms still get no local words); Indian English in conversation from many
speakers at once (the read set is one speaker); Tamil, Bengali and the other languages are still sometimes written
in Hindi or Telugu letters when they score above the floor.

# One person alone, heard as two (12 Dec 2026)

Question: a 19 s recording of one person (English, then Telugu) came out as two voices. The first pass found
one voice; the "only one voice, look again with stricter thresholds" rule then split the 1.8 s opening line off
at 0.50. How often does that happen, and what does a right split look like?

Clips cut from the 30 clean Indic DiarBench recordings at the human turn boundaries, no overlapped speech:
59 one-person clips (9 or 18 s of one speaker's turns, 0.6 s apart) and 124 two-person clips (10 s of A with
2, 3, 4.5 or 6 s of B in the middle). Script kept outside the repo (scratch), method as in `scripts/bench`.

| Rule for the second look | One person heard as more | Two people heard as two (B = 2 / 3 / 4.5 / 6 s) | Full recordings changed |
|---|---|---|---|
| Before: any split up to 0.60 with 15% of the speech | 21 of 59 | 31, 30, 30, 29 of 31 | – |
| Smaller voice needs 4 s at every threshold | 4 of 59 | 23, 22, 30, 29 | none |
| **Now: free up to 0.45, then the smaller voice needs 4 s** | **6 of 59** | **29, 29, 30, 29** | **none** |
| Free up to 0.45, then 5 s | 5 of 59 | 27, 28, 30, 29 | none |
| Free up to 0.40, then 4 s | 5 of 59 | 27, 25, 30, 29 | none |

Why the threshold matters: 16 of the 19 wrong two-way splits were made at 0.50 to 0.60, with 2 to 4 s in the
smaller "voice"; 28 of the 38 right splits that needed the second look were made at 0.40 or 0.45.

Name thresholds on short clips (18 voices registered from 7 s, tested on later 6 s clips): the right person
scored 0.79 or more in 9 of 10 tests (same recording, so the easy case). Someone else in the same recording
reached 0.55 in 6 of 13 tests, 0.60 in 2 of 13 and 0.65 in none; someone from another recording reached 0.55 in
1.6% of 378 and 0.60 in none. So the "Name?" bar stays at 0.65. Small sample: 13 same-room pairs.

# Short commands and questions (13 Dec 2026)

Question: a spoken "That would be Mokshagna" came back in Telugu letters. How well are short clips heard on this
computer, and how often does a clip end as the right action?

Corpus (kept outside the repo, built by scripts in the scratch area): 83 clips, 16 kHz mono. 57 synthetic (macOS
voices Rishi, Aman, Tara, Lekha, Geeta, Vani, Soumya, Piya: commands, names, yes/no, consent, corrections,
questions, fillers in English, Hindi, Telugu, a few in Tamil, Kannada, Bengali) and 26 real (16 Hindi and Telugu
turns of 1 to 4 s from Indic DiarBench, 10 Common Voice clips of Indian English). A clip is usable when it has
text, no letters outside Latin and its own script, at most 40% character error (50% for real speech) against the
text or an accepted spelling, and its names kept.

Hearing on this computer (`scripts/stt_short_test.py --offline`), usable / wrong script / wrong text / empty:

| Group | Before: the whole-recording rule | Now, UI language sent | Now, English UI or unknown |
|---|---|---|---|
| synthetic English (13) | 10 / 3 / 3 / 0 | 13 / 0 / 0 / 0 | 13 / 0 / 0 / 0 |
| synthetic Hindi (4) | 3 / 0 / 1 / 0 | 3 / 0 / 1 / 0 | 3 / 0 / 1 / 0 |
| synthetic Telugu (6) | 6 / 0 / 0 / 0 | 6 / 0 / 0 / 0 | 6 / 0 / 0 / 0 |
| synthetic code-mixed (9) | 7 / 2 / 2 / 0 | 9 / 0 / 0 / 0 | 8 / 1 / 1 / 0 |
| synthetic names (18) | 7 / 10 / 10 / 1 | 12 / 1 / 4 / 2 | 12 / 3 / 6 / 0 |
| synthetic fillers (4) | 2 / 2 / 2 / 0 | 2 / 2 / 2 / 0 | 2 / 2 / 2 / 0 |
| synthetic Tamil, Kannada, Bengali (3) | 0 / 3 / 3 / 0 | 0 / 0 / 1 / 2 | 0 / 2 / 3 / 0 |
| real English (10) | 10 / 0 / 0 / 0 | 10 / 0 / 0 / 0 | 10 / 0 / 0 / 0 |
| real Hindi (3), real Telugu (3) | 6 / 0 / 0 / 0 | 6 / 0 / 0 / 0 | 6 / 0 / 0 / 0 |
| real code-mixed (10) | 8 / 0 / 0 / 2 | 8 / 0 / 1 / 1 | 8 / 0 / 1 / 1 |
| **All (83)** | **59 / 20 / 21 / 3** | **69 / 3 / 9 / 5** | **68 / 8 / 14 / 1** |

Time per clip: 1.45 s before; now 1.3 s for the first command (models loading), 0.15 to 0.4 s after (models warm
for 3 minutes). Memory with all three models warm: about 800 MB for the app process. The two new limits were
swept: usable stays between 67 and 70 of 83 from -0.4 to -0.6.

What still fails on this computer: a name said alone in English ("Priya" heard as "Three year"), unusual names
("Mokshagna" as "Mokhagna" or "Mx enough"), हाँ in a synthetic voice heard as क्या, "okay" as ओके, Tamil, Kannada
and Bengali (empty with the right UI language, Telugu letters without it), a Hindi speaker with a Telugu UI.

Clip to action with no key (`scripts/voice_e2e_test.py`: `/api/stt` then `/api/understand`, compared with
`/api/understand` on the true text in the same context; 67 scored clips):

| UI language | Rules read only the text | Rules also read the other models' readings |
|---|---|---|
| English | 50 | 62 |
| Hindi | 35 | 52 |
| Telugu | 46 | 59 |

Remaining misses with an English UI: "Mx enough" (the app asks again), three one-syllable yes words heard as
something else, one code-mixed question heard as nothing. With a Hindi UI, 9 of the 15 misses are Telugu or
code-mixed clips heard as nothing (only the Hindi and English models are tried), and "hmm" was heard as हाँ.

Later on 13 Dec the rules learnt more freely worded sentences (wishes such as "I'd like to record a meeting
now", "the second speaker is actually Ramesh", "Speaker 1 is the same as Dr Rao", relation words around a name,
"we're finished, you can stop now" while recording): rules alone went from 94.7% of 374 corpus sentences to
98.9% of 550 (`scripts/nlu_test.py --rules-only`), and the clip measure stayed at 62 / 53 / 59.

In the app, the browser's own recogniser adds one more reading of every clip, and when the models on this
computer heard the app's own language its words are used first (`speech.js hear`). That path is checked with a
simulated recogniser only (`scripts/voice`), not with a real microphone.

Sarvam for short clips, measured once on the morning of 13 Dec with a new key (through the running app:
`/api/stt` then `/api/understand`, English UI, 24 clips of the corpus, 39 s of audio): every clip was heard by
Sarvam in 0.4 to 1.3 s (most 0.4 to 0.8 s), names came back right ("That would be Mokshagna" as "Mokshana",
which the rules snapped to the saved Mokshagna), Hindi and Telugu clips came back in English with the original
as the other reading ("ఇది లక్ష్మి" → "This is Lakshmi."), and 22 of the 24 ended in the right action. The two
others: a synthetic "go to promises" heard as "Gota Promises" (now a rule), and "WhoSaid stop" said on Home, where
there is nothing to stop. Not measured: the full 83 clips, the Hindi and Telugu UI, and real voices in a hall.

## The transcript end to end (13 Dec)

Three real recordings from Indic DiarBench (the app's own real demos, 60 s, 75 s and 202 s; two, three and four
people) uploaded as audio and compared with the dataset's reference transcript. Characters and words are
compared after lower-casing and dropping punctuation, over the whole conversation.

| Recording | Words by | Ready in | Voices found (true) | Speech on the right voice | Characters wrong | Words wrong | Lines left empty |
|---|---|---|---|---|---|---|---|
| Hindi, 2 people, 60 s | Sarvam | 10 s | 2 (2) | 99% | 11.1% | 23.6% | 0 of 12 |
| | this computer | 9 s | 2 (2) | 99% | 22.8% | 39.6% | 1 of 12 |
| Hindi, 3 people, 75 s | Sarvam | 13 s | 3 (3) | 95% | 21.5% | 26.8% | 0 of 18 |
| | this computer | 9 s | 3 (3) | 95% | 34.5% | 43.4% | 4 of 18 |
| Telugu, 4 people, 202 s | Sarvam | 28 s | 4 (4) | 94% | 20.7% | 37.5% | 0 of 21 |
| | this computer | 22 s | 4 (4) | 94% | 28.4% | 54.3% | 1 of 21 |

Read with care: three recordings, quiet rooms, and the references spell English words in the Indian script while
Sarvam often writes them in Latin letters, which counts as wrong here. Empty lines are counted as wrong
characters; on this computer they are left empty on purpose when the model is unsure. Who spoke is the same
with and without a key, because that part always runs on this computer. The Telugu recording has 54 short
reference turns and comes out as 21 longer lines: back-and-forth inside 30 s is written as one line per voice.

# The visit report (13 Dec 2026)

Question: can a model write a report of a clinic visit (reason, what the doctor said, medicines, tests, advice,
warning signs) from the transcript, with nothing on the page that the transcript does not bear out?
`backend/app/report.py`; how it works is in `docs/ARCHITECTURE.md` §4c.

Checks with no model (`scripts/report_test.py`, about 52, all pass): numbers read from spoken lines in English,
Hindi and Telugu (18 lines, such as "two hundred ten", "तीन सौ", "ढाई सौ", "నూట నాలుగు", "BP १४० over ९०"); the
clinic demo's bundled report comes through whole, with and without English beside the lines; a wrong dose, a
wrong reading, a medicine name nobody said and a quote that is nowhere are each kept off the page; a medicine
said in Devanagari and written by the model in Latin letters is accepted; six short conversations get the
right offer (three clinic ones a card, a wage talk, a chat that mentions a doctor and an office talk about a
"test" and a "report" only the small line).

Trial with Claude (`claude-haiku-5-5`, the app's default), three transcripts typed by hand, the second and third
written for this trial. It was run three times; the table has the first two:

| Transcript | Model's verdict | Items written | Shown | Set aside as not confirmed | Dropped | Time |
|---|---|---|---|---|---|---|
| Clinic demo, 9 Hinglish lines, no English beside them | clinic visit | 11, then 8 | 11, then 8 | 0 | 0 | 12.7 s, 9.3 s |
| Telugu fever visit, 7 lines (script and romanised mixed), two named medicines | clinic visit | 9, then 10 | 7, then 9 | 2, then 1 | 0 | 8.3 s, 7.3 s |
| Wage talk, 4 Hindi lines | not a clinic visit: nothing written | | | | | 2.1 s, 1.7 s |

The two items set aside in the first run were right readings that the number table could not confirm: "nooru
rendu" (102) and "నూట నాలుగు" (104); those forms were added before the second run. The third run again set one
item aside, "iddaru saarlu" read as 2 times, since added too (which item it was in the second run was not
printed). In each case the page would have shown the person's own words, not the model's number. Both
medicine names (అజిత్రోమైసిన్, పారాసిటమాల్) were written in Latin letters by the model and found in their lines.
Through the running app the clinic demo's report took 9.7 s with the model; the bundled one is immediate.

Read with care: three short hand-typed transcripts and one model. No real hospital recording has been tried, and
the model has not yet written a wrong number in a trial, so the check that sets a wrong number aside has only been
exercised with tampered items in the offline test. Sarvam's model (used when there is no Claude key) has not been
tried on this prompt.

# The starting word (13 Dec 2026)

Question: would a one-syllable word be heard more reliably than "WhoSaid" as the word said first ("WhoSaid, start")?

Nine words, each in three commands ("…, start", "…, stop", "…, go to promises"), spoken by four macOS voices
(Rishi, Tara and Aman, Indian English; Lekha, Hindi) and sent to the running app's `/api/stt` with the app
language set to English and to Hindi: 24 clips per word. A clip counts when any reading that came back (the
words, their English, the alternatives) starts with the word or a spelling the rules would accept.

| Word | Written first, of 24 | Whole command right, of 24 | Notes |
|---|---|---|---|
| WhoSaid | 22 | 19 | "The start." twice |
| **Note** | **24** | 18 | |
| Scribe | 21 | 16 | "Subscribe" |
| Voice | 18 | 14 | the Hindi voice came out as "was …" |
| Tape | 17 | 15 | "Step", "T", "Table" |
| Log | 15 | 12 | "Lord", "Lock" |
| Mic | 13 | 11 | "Make", "Mix" |
| Jot | 13 | 8 | "Jat", or Telugu and Hindi letters |
| Pen | 4 | 4 | "Fan", "Fen", or nothing |

With no internet (the models on this computer, the same 24 clips each): **Note 24 of 24, WhoSaid 16 of 24**
("Wh said", "The start.").

"Note" is now the word the app teaches; "WhoSaid" is still accepted. `scripts/nlu_test.py` has 15 new cases
(commands after "Note" in English, Hindi and Telugu, and "note down the medicines", "note kar lo" and "note that
…", which must not count as the word): 565 cases, 98.9% by rules, the same six misses as before.

Read with care: synthesised voices in silence, which is the easiest case, so this compares the words with each
other and does not predict a hall. During the run Sarvam stopped answering part of the way through (the clips
for Log, Pen, Jot, Scribe and Voice were mostly heard on this computer), so those five rows are not a fair
comparison with the first four; Note and WhoSaid were both heard by Sarvam throughout. The browser's own
recogniser, which hears the always-on microphone, was not part of this trial, and nobody has said "Note, start"
through a real microphone yet.

