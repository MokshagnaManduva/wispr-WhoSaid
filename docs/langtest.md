# Six-language test: Tamil, Kannada, Marathi, Bengali, Gujarati, Malayalam

Run on 11 Dec 2026 against the app in Docker at `http://localhost:3080` (branch `finale-merged`, Sarvam key set).
Scripts: `scripts/bench/langtest.py` (clips, separation, upload, words) and `scripts/bench/langtest_prompts.mjs`
(spoken prompts). Downloads and raw results are outside the repo in `~/projects/wisperflow-bench-data/langtest/`.

## Summary

- **Data:** all six languages are in Indic DiarBench, with human speaker turns and transcripts, so no substitute or
  synthetic audio was needed. 12 real clips (2 per language), 19.3 minutes in total.
- **Separation:** the right number of voices in 9 of 12 clips. In the other 3 the missed voices spoke for 1.4 to 7.9
  seconds. Wrong-name rate 0.3% to 10.5% (unweighted mean 3.6%); DER 5.0% to 36.1% (unweighted mean 18.4%).
- **Words:** no empty lines and no failed lines in any clip. Character error rate 5% to 40% (see the table).
- **Language per line:** 181 of 205 lines carried the right language. The 24 wrong ones are nearly all turns shorter
  than about 2 seconds ("hmm", "okay", "yes"), which came back as English, Marathi, Odia, Hindi or Gujarati, some in
  the wrong script. This is the clearest app-side problem found (details below).
- **Spoken prompts:** speech came back for every prompt in all six languages. The consent phrase passed `isAgree` in
  all six. The stop word and the "this is Ramesh" phrase failed in several languages (details below).

## Source and licence

| What | Value |
|---|---|
| Dataset | Indic DiarBench, `sarvamai/indic-diarbench` |
| URL | https://huggingface.co/datasets/sarvamai/indic-diarbench |
| Licence | CC BY 4.0 (as declared on the dataset card) |
| Paper | "Indic DiarBench: A Multilingual Joint Diarization and ASR Benchmark for Indian Languages" (Interspeech 2026), arXiv 2607.23808 |
| Access | No login or token. Metadata columns were read from the parquet files over HTTP; only the 12 chosen rows of audio were downloaded through the Hugging Face dataset viewer API |
| Languages covered | All 22 scheduled languages, including the six tested here |

Nothing else was downloaded. No broadcast, film or YouTube audio was fetched by these scripts. Note that the
dataset's own "In the wild" clips sound like interviews and talk shows; they are used here only as distributed in the
dataset under its stated licence.

Clip choice (`langtest.py pick`, fixed random seed): per language one "Near field" clip and one harder clip ("Far
field", or "In the wild" where there was none), 2 to 5 speakers, 75 to 135 seconds, from different source recordings.
Where no clip was short enough, a longer one was cut to the whole turns inside its first 120 seconds (marked below).

## Results per clip

Separation columns come from the app's own `voice.diarize` through the harness (`systems.SEGMENTERS["APP"]`, scored
by `score.py`: 10 ms frames, no collar, overlapped speech counted). "Wrong name" is confusion where the app shows one
speaker. Word columns come from the uploaded conversation in the app.

| Language | Clip | Kind | Length | App id | Speakers found / true | DER | Missed | False alarm | Confusion | Wrong name | Lines | Empty | Language right | WER | CER |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Tamil | tamil_038 | In the wild | 78 s | 4 | 4 / 4 | 5.0 | 1.5 | 3.2 | 0.3 | 0.3 | 6 | 0% | 100% | 17.8 | 5.3 |
| Tamil | tamil_011 | Near field | 115 s (cut from 204 s) | 5 | 2 / 2 | 5.9 | 5.1 | 0.3 | 0.5 | 0.5 | 11 | 0% | 100% | 28.3 | 7.6 |
| Kannada | kannada_045 | In the wild | 133 s | 6 | 2 / 2 | 8.3 | 4.2 | 1.9 | 2.3 | 2.3 | 14 | 0% | 100% | 18.6 | 9.5 |
| Kannada | kannada_020 | Near field | 120 s (cut from 208 s) | 7 | 3 / 5 | 36.1 | 16.0 | 8.9 | 11.3 | 5.9 | 26 | 0% | 80.8% | 53.1 | 39.9 |
| Marathi | marathi_088 | Near field | 76 s | 8 | 2 / 2 | 18.3 | 16.3 | 1.0 | 1.0 | 1.0 | 17 | 0% | 88.2% | 33.5 | 13.7 |
| Marathi | marathi_063 | Far field | 119 s (cut from 306 s) | 9 | 2 / 2 | 30.9 | 16.8 | 9.7 | 4.4 | 4.4 | 25 | 0% | 88.0% | 34.8 | 19.1 |
| Bengali | bengali_099 | Near field | 78 s | 10 | 2 / 2 | 9.7 | 6.8 | 2.2 | 0.7 | 0.7 | 17 | 0% | 76.5% | 32.9 | 15.8 |
| Bengali | bengali_078 | Far field | 101 s | 11 | 2 / 2 | 32.0 | 9.6 | 11.9 | 10.5 | 10.5 | 27 | 0% | 81.5% | 41.5 | 29.2 |
| Gujarati | gujarati_090 | Near field | 76 s | 12 | 2 / 2 | 13.8 | 5.4 | 4.7 | 3.7 | 3.7 | 16 | 0% | 81.2% | 28.5 | 14.9 |
| Gujarati | gujarati_042 | In the wild | 83 s | 13 | 2 / 2 | 15.4 | 3.6 | 7.5 | 4.3 | 4.3 | 18 | 0% | 100% | 51.4 | 27.3 |
| Malayalam | malayalam_023 | Near field | 102 s | 14 | 3 / 4 | 24.8 | 11.2 | 10.0 | 3.7 | 2.4 | 22 | 0% | 90.9% | 39.1 | 22.5 |
| Malayalam | malayalam_028 | In the wild | 79 s | 15 | 2 / 3 | 20.7 | 3.9 | 9.1 | 7.7 | 7.4 | 6 | 0% | 100% | 37.1 | 16.2 |

All numbers are percentages except counts. Two clips per language is a spot check, not a benchmark: do not quote
per-language averages from this table.

Other facts from the uploads: every clip finished as `ready` in 16 to 36 seconds; none was flagged `noisy` (SNR 15 to
57 dB); no line had `stt_failed`; no speaker was matched to the two voices already registered in the app (best match
score 0.54, below the 0.65 "maybe" threshold), so no false "Mokshagna?" or "Dr Rao?" labels appeared.

### How the word numbers were computed

- Reference: the human transcript of all speech turns, joined in time order. WhoSaid: all lines joined in time order.
  Whole-recording comparison, because the two sides cut turns differently.
- Normalising (both sides): Unicode NFC, lower case, tags such as `<noise>` and `[Laughter]` removed, punctuation and
  symbols removed. On the reference only, the English gloss in brackets is removed (the reference writes
  `ஆடியன்ஸ் (audience)`; WhoSaid writes `ஆடியன்ஸ்`).
- WER = word edit distance / reference words. CER = character edit distance / reference characters, spaces removed.
- These are rough upper bounds. Things that count as errors but are not mishearings: digits ("2" for "બે" or "രണ്ട്"),
  spelling variants and word joins in agglutinative languages (this is why WER is far above CER), English words
  written in Latin by WhoSaid, and words the app's separation dropped or attached to overlapped speech. CER is the
  more trustworthy column. Clips with the highest CER are the ones with the most missed or overlapped speech
  (kannada_020, bengali_078) or strong dialect (gujarati_042).

### Speakers not found

| Clip | True voices and their speech time | Found |
|---|---|---|
| kannada_020 | 62.0 s, 36.5 s, 17.0 s, 7.9 s, 1.4 s | 3 (the 7.9 s and 1.4 s voices were not separated) |
| malayalam_023 | 41.6 s, 30.4 s, 17.8 s, 2.5 s | 3 (the 2.5 s voice was not separated) |
| malayalam_028 | 36.8 s, 33.2 s, 1.8 s | 2 (the 1.8 s voice was not separated) |

Voices under about 3 seconds are below what the app can separate by design (short clips never create a speaker). The
7.9 s voice in kannada_020 is a real miss: its lines were given to another speaker.

## Sample lines (reference vs WhoSaid)

**Tamil**
- tamil_038, 0.2-10.2 s. Reference (Speaker A): இந்த மனிதர்கள் சாவதை விட மிக குறைவுதான் ஆர்மில சாவு உயிர் போய் இன்னொருத்தனை காப்பாத்துவோம் டிராபிக்ல (traffic)-ல அது கிடையாது
  WhoSaid (Speaker 1, ta-IN): இல்ல மனிதர்கள் சாவதை விட மிகக் குறைவுதான் ஆர்மில சாவு. உயிர் போய் இன்னொருத்தனை காப்பாத்துவோம். டிராஃபிக்கில் அது கிடையாது.
- tamil_011, 41.6-49.8 s. Reference (SPEAKER_02): ஆமா. ஏன்னா சில பேருக்கு நல்ல ஸ்கில்ஸ்(skills) இருந்துமே வந்து அவங்களுக்கு இந்த ரிசர்வேஷன்(reservation)னால வந்து எக்ஸாக்ட்(exact)டா அவங்க இருக்க பொசிஷன்(position)ல இருக்க முடியல அவங்களால.
  WhoSaid (Speaker 2, ta-IN): ஆமா. ஏன்னா சில பேருக்கு நல்ல skills இருந்தும்மே வந்து அவங்களுக்கு இந்த ரிசர்வேஷன்னால வந்து எக்ஸாக்ட்டா அவங்க இருக்க பொசிஷன்ல இருக்க முடியல அவங்களால.
- tamil_011, 50.6-58.4 s. Reference (SPEAKER_03): ம்ம்(mmm) கரெக்ட்(correct). ஏன்னா அது தகுதியான ஆளுக்கு போகாம தகுதி இல்லாத ஆட்களுக்கு சில நேரங்கள்ல போகும்போது அது அந்த மாதிரியான அஃபெக்ட்(affect) பண்ணுதுன்னு நான் நெனைக்கிறேன். இல்லயா? சோ(so)...
  WhoSaid (Speaker 1, ta-IN): ம், கரெக்ட். ஏன்னா அது தகுதியான ஆளுக்கு போகாம, தகுதி இல்லாத ஆட்களுக்கு சில நேரங்கள்ல போகும்போது, அது அந்த மாதிரியான அஃபெக்ட் பண்ணுதுன்னு நான் நினைக்கிறேன்.

**Kannada**
- kannada_045, 5.4-9.2 s. Reference (Speaker A): ಶ್ವೇತಾ ಅವರು ಮೇಡಂ(madam) ಯಾವಾಗಿಂದ ಶುರುವಾಗಿದ್ದು ಟೈನಿ(Tiny) ಇಟ್ಯಾಲಿಯನ್(Italian)
  WhoSaid (Speaker 1, kn-IN): ಶ್ವೇತಾ ಅವರು ಮೇಡಂ, ಯಾವಾಗಿಂದ ಶುರುವಾಗಿದ್ದು ಟೈನಿ ಟ್ಯಾಲಿಯನ್ನ?
- kannada_020, 2.5-9.2 s. Reference (SPEAKER_04): ಹೌದು. ಓಕೆ(okay). ಈಗ ಮೈಸೂರಲ್ಲಿ ಇರೋರು ಹೇಗೆ ನಡೀತಾ ಇದೆ ದಸರಾ ತಯಾರಿ? ದಿನ ಬೆಳಗ್ಗೆ ಆನೆ ನೋಡ್ತಾ ಇದ್ದೀರಾ?
  WhoSaid (Speaker 1, kn-IN): ಓಕೆ, ಈಗ ಮೈಸೂರಲ್ಲಿ ಇರೋರು ಹೇಗೆ ನಡೀತಾ ಇದೆ ದಸರಾ ತಯಾರಿ? ದಿನ ಬೆಳಗ್ಗೆ ಆನೆ ನೋಡ್ತಾ ಇದ್ದೀರಾ?
- kannada_020, 10.2-20.9 s (two WhoSaid lines). Reference (SPEAKER_06): ಆ ರುಟೀನ್(routine) ಅದೇ ರುಟೀನ್(routine) ಆಗಿದೆ. ಹೋಗೋದು ನೋಡೋದು. ಯಾವ ಊರಲ್ಲಿ ಸಿಗುತ್ತೆ ಇದು? ನಾನೆಲ್ಲರಿಗೂ ಅದನ್ನೇ ಕೇಳ್ತಿದ್ದೆ ಬೇರೆ ಊರಲ್ಲಿ ಇರೋರು ಫೋನ್(phone) ಮಾಡ್ತಾರೆ ಬನ್ನಿ ನಮ್ಮ ಊರಿಗೆ ನೋಡಿ ಆನೆಗಳನ್ನ ಅಂತ.
  WhoSaid (Speaker 2, kn-IN): ಅದೇ ರೊಟೀನ್ ಆಗಿದೆ, ಹೋಗೋದು ನೋಡೋದು. ಯಾವ ಊರಲ್ಲಿ ಸಿಗುತ್ತೆ ಈ ತರ? / ನಾನು ಎಲ್ಲರಿಗೂ ಅದನ್ನೇ ಕೇಳ್ತಿರೋದು, ಬೇರೆ ಊರಲ್ಲಿ ಇರೋರು ಬನ್ನಿ ನಮ್ಮ ಊರಿಗೆ ನೋಡಿ ಆನಂದ್ ಅಣ್ಣ ಅಂತ. (the end is misheard: "elephants" became a name)

**Marathi**
- marathi_088, 14.8-18.4 s. Reference (Speaker0): आता काही नाही मी ऑफिस(office)मध्ये आहे. स्टुडन्ट (student) आलेले आहेत. कम्प्युटर(computer) करून राहिले.
  WhoSaid (Speaker 2, mr-IN): आता काही नाही, मी ऑफिसमध्ये आहे. स्टुडंट आलेले आहेत. (the last sentence is missing from this line)
- marathi_063, 24.5-31.8 s. Reference (Speaker1): आता न्यूज(news)मध्ये तर वेगवेगळे, सर्व वेगवेगळे सांगत आहेत आता माहिती नाही खरं काय आणि खोटं काय आहे तर. तुम्हाला काय वाटतंय?
  WhoSaid (Speaker 2, mr-IN): आता न्यूजमध्ये तर वेगवेगळे सर्व वेगवेगळे सांगत आहेत, आता माहिती नाही खरं काय आणि खोटं काय आहे, तर तुम्हाला काय वाटतं आहे?
- marathi_063, 43.6-47.0 s. Reference (Speaker1): भीती वाटते, हो ना त्यांची हिंमत कशी होते एकमेकांना [Laughter] मारायला समजतच नाही.
  WhoSaid (Speaker 2, mr-IN): त्यांची हिंमत कशी होते, एकमेकाला मारायला समजतच नाही.

**Bengali**
- bengali_099, 14.4-20.6 s. Reference (Speaker0): তুমি আগে যে ক্লাব (club) এ খেলতে তাহলে আমাকে একটু দেখিয়ে দেবে ওটা। কীভাবে ক্লাব (club) এ ঢুকতে হবে।
  WhoSaid (Speaker 1, bn-IN): তুমি আগে যে ক্লাবে খেলতে, তাহলে আমাকে একটু দেখিয়ে দেবে ওটা? কি, কিভাবে ওই ক্লাবে ঢুকতে হবে?
- bengali_099, 34.7-38.5 s. Reference (Speaker0): ঠিক আছে আজকে বিকেলে তাহলে চলো তোমায় দেখছি ওখানে গিয়ে কথা বলছি।
  WhoSaid (Speaker 1, bn-IN): ঠিক আছে, আজকে বিকালে তাহলে চলো। তুমি দেখছো, আমি এখানে কথা বলছি। (second half misheard)
- bengali_078, 33.6-38.1 s. Reference (Speaker 1): [Laughter] এই এইগুলা না বহুত লেটে (late) এ বলে রে মহিলাগুলো না আমার বিরক্ত লাগে ।
  WhoSaid (Speaker 1, bn-IN): এই এইগুলা না বহুত লেটে বলে রে, মহিলাগুলা না আমার কিছু বিরক্ত লাগে।

**Gujarati**
- gujarati_090, 59.0-62.6 s. Reference (Speaker 0): હા, બટેટા બાફી નાખો. એમાં સરસ મજાનો મસાલો ઉમારો.
  WhoSaid (Speaker 2, gu-IN): હા, બટેટા બાફી નાખો, એમાં સરસ મજાનો મસાલો ઉમેરો.
- gujarati_090, 68.4-72.7 s. Reference (Speaker 1): મને એમ લાગે છે કે, મારે તમારા, ભાવનગર(Bhavnagar)થી મસાલો મંગાવવો પડશે. કે અહીં, તમારા મસાલા તો, અહીં હોય નહીં.
  WhoSaid (Speaker 1, gu-IN): મને એમ લાગે છે કે મારે તમારા ભાવનગરથી મસાલો મંગાવવો પડશે, કે અહીં તમારા મસાલા તો અહીં હોય નહીં.
- gujarati_042, 78.3-83.0 s (rural dialect). Reference (Speaker A): ના બીયાવું જ નહીં ભૂંડા આમાં કશુંએ ન હોય અત્યારે તો આટલી પબ્લિક છે કશુંએ ભૂત પ્રેત કંઈ ન હોય
  WhoSaid (Speaker 2, gu-IN): હા, બી આવું જ દે ભૂડા, આમાં કશુંય ના હોય, અત્યારે તો આટલી પબ્લિકે કશુંય ભૂતપ્રેત કઈ ના હોય. (the opening "no" became "yes")

**Malayalam**
- malayalam_023, 41.1-45.0 s. Reference (SPEAKER_04): അല്ല അത് ഇത് കൈകാര്യം ചെയ്യുന്നവര് കുറെ പേര് അങ്ങനെയുള്ളതായിരിക്കാം.
  WhoSaid (Speaker 1, ml-IN): അത് ഇത് കൈകാര്യം ചെയ്യുന്നവർ കുറേ പേര് അങ്ങനെയുള്ളതായിരിക്കാം.
- malayalam_023, 57.0-60.7 s. Reference (SPEAKER_01): എനിക്കറിയത്തില്ല എനിക്ക് ഇങ്ങനെ ഇങ്ങോട്ട് വന്നു ഒരു ജോയിൻ(join) ചെയ്യാൻ പ്രോംപ്റ്റ്(prompt) ആയിട്ട് വന്നു.
  WhoSaid (Speaker 2, ml-IN): എനിക്ക് അറിയത്തില്ല, എനിക്ക് ഇങ്ങനെ ഇങ്ങോട്ട് വന്നു ജോയിൻ ചെയ്യാൻ പ്രോംപ്റ്റ് ആയിട്ട് വന്നു.
- malayalam_028, 3.9-7.3 s. Reference (Speaker B): നമസ്കാരം പുത്തൻ സിനിമ(cinema)-യുടെ വിശേഷം പങ്കുവെക്കാൻ രണ്ട് അതിഥികൾ രണ്ടുപേർക്കും സ്വാഗതം
  WhoSaid (Speaker 1, ml-IN): നമസ്കാരം, പുത്തൻ സിനിമയുടെ വിശേഷം പങ്കുവെക്കാൻ 2 അതിഥികൾ, രണ്ടുപേർക്കും സ്വാഗതം.

## Problem 1 (app): short turns get the wrong language and script

Each turn is sent to Sarvam on its own with automatic language detection (`pipeline._transcribe_all` →
`sarvam.transcribe(clip)`), with no hint from the rest of the recording. On turns of about 2 seconds or less the
detection is unreliable. All 24 wrong-language lines in this test, as shown in the app:

| Clip (true language) | Time | Stored language | Text shown |
|---|---|---|---|
| kannada_020 | 21.7-22.0 | mr-IN | हम्म। |
| kannada_020 | 65.5-66.6 | od-IN | ଓ ଆମ। |
| kannada_020 | 72.4-73.1 | en-IN | Okay. |
| kannada_020 | 78.3-78.7 | en-IN | Hmm. |
| kannada_020 | 104.2-104.7 | mr-IN | हम्म। |
| marathi_088 | 5.1-5.5 | en-IN | Hi. |
| marathi_088 | 21.0-21.4 | en-IN | Hmm. |
| marathi_063 | 6.0-6.5 | od-IN | ଆଚ୍ଛା। |
| marathi_063 | 64.3-64.8 | en-IN | Lini-r mula. |
| marathi_063 | 67.6-68.6 | en-IN | M. |
| bengali_099 | 52.0-52.6 | hi-IN | जी। |
| bengali_099 | 70.5-71.2 | en-IN | As it is. |
| bengali_099 | 73.2-73.7 | en-IN | Yes. |
| bengali_099 | 74.8-75.5 | od-IN | ଠିକ୍ ଅଛି ତାହେଲେ। |
| bengali_078 | 0.1-0.8 | mr-IN | बोल। |
| bengali_078 | 25.9-27.0 | od-IN | ଗ୍ରାମ। |
| bengali_078 | 81.7-83.8 | gu-IN | હે ભગવાન! |
| bengali_078 | 87.4-88.2 | en-IN | The world. |
| bengali_078 | 88.7-89.8 | en-IN | Nischali. |
| gujarati_090 | 0.0-0.5 | en-IN | Fresh. |
| gujarati_090 | 1.4-2.0 | mr-IN | अरे एकदम। |
| gujarati_090 | 65.5-67.0 | mr-IN | मुळा तळी ना हो. |
| malayalam_023 | 27.9-29.5 | en-IN | That's natural. |
| malayalam_023 | 61.5-65.5 | en-IN | And and. |

Some of the English ones may be right (speakers do say "Okay", "Yes", "Hi"). The Odia, Marathi, Hindi and Gujarati
lines in Kannada, Marathi, Bengali and Gujarati conversations are wrong: a Bengali "ঠিক আছে তাহলে" shown in Odia
script, a Kannada "hmm" in Devanagari. Tamil had no such lines in these two clips. A likely fix (not tried, source
files were not to be edited): after the first pass, take the recording's majority language and re-send short turns
whose detected language differs with that language set, or send short turns with the majority language from the start.

## Problem 2 (app): spoken prompts round trip

Method (`langtest_prompts.mjs`): `/api/tts` speaks the phrase in that language; the MP3 goes to `/api/stt` twice,
with `language=unknown` ("auto") and with the language's own code ("fixed"); the recognised text goes through the
real `isAgree`, `isStop` and `extractName` from `frontend/src/lang.js`. All three matchers accept the phrase when it
is typed exactly, so every failure below is in recognition or in the matcher's tolerance.

Which mode matters in the app: questions, including the reply to "Anything else? ... say stop" on Results
(`v.listen({ timeoutMs: 8000 })`), go to Sarvam with `unknown` ("auto"). Consent, names, yes/no and start/stop
(`command: true`) use the browser's recogniser in the Settings language, and fall back to Sarvam with the fixed
language only where the browser has no recogniser.

`/api/tts` returned a valid MP3 for `askHint`, the consent phrase, the stop word and the name phrase in all six
languages (24 of 24).

| Language | Consent phrase → `isAgree` | Stop word → `isStop` | "This is Ramesh" → `extractName` |
|---|---|---|---|
| Tamil | நான் ஒப்புக்கொள்கிறேன்: auto pass, fixed pass | நிறுத்து: auto heard `Niruthu.` (en-IN), passes only because "niruthu" is in the list; fixed pass | இது ரமேஷ்: auto heard `ఇది రమేష్.` (te-IN, Telugu script) → name `రమేష్` in the wrong script; fixed pass |
| Kannada | ನಾನು ಒಪ್ಪುತ್ತೇನೆ: pass, pass | ನಿಲ್ಲಿಸಿ: **auto FAIL** heard `Nellisi.` (en-IN); **fixed FAIL** heard `ನೆಲ್ಲಿಸಿ.` | ಇವರು ರಮೇಶ್: pass, pass |
| Marathi | मी सहमत आहे: auto heard `मैं सहमत हूँ।` (hi-IN) but passes; fixed pass | थांबा: pass, pass | हे रमेश आहेत: pass, pass |
| Bengali | আমি সম্মত: pass, pass | থামুন: **auto FAIL** heard `Thamon.` (en-IN); fixed pass | ইনি রমেশ: **auto FAIL and fixed FAIL**, heard `তিনি রমেশ।` → name `তিনি রমেশ` |
| Gujarati | હું સહમત છું: pass, pass | બંધ કરો: auto heard `बंद करो।` (hi-IN) but passes; fixed pass | આ રમેશ છે: pass, pass |
| Malayalam | ഞാൻ സമ്മതിക്കുന്നു: pass, pass | നിർത്തൂ: **auto FAIL** heard `Nertu.` (en-IN); fixed pass | ഇത് രമേശ് ആണ്: **auto FAIL and fixed FAIL**, heard `ഇത് രമേശാണ്.` → name `രമേശാണ്` |

Extra phrases from the same lists, tried after the failures (auto / fixed):

| Phrase | Auto | Fixed |
|---|---|---|
| Kannada ನಿಲ್ಲಿಸು | `ನಿಲ್ಲಿಸು.` pass | pass |
| Kannada ಸಾಕು | `Saku.` (en-IN) FAIL | `ಸಾಕು.` pass |
| Bengali থামো | `Thamo.` (en-IN) FAIL | `থামো।` pass |
| Bengali বন্ধ | `বন্ধ।` pass | pass |
| Malayalam നിർത്തുക | `നിർത്തുക.` pass | pass |
| Malayalam മതി | `Madi.` (en-IN) FAIL | `മാടി.` FAIL |
| Tamil போதும் | `போதும்.` pass | pass |
| Bengali এটা রমেশ | name `রমেশ` pass | pass |
| Bengali ওঁর নাম রমেশ | heard `ওর নাম রমেশ।` → `ওর নাম রমেশ` FAIL | same FAIL |
| Malayalam ഇത് രമേശ് | heard `इधर रमेश।` (hi-IN) FAIL | heard `ഇടർ രമേശ്.` FAIL |
| Malayalam പേര് രമേശ് | heard `13 Ramesh.` (en-IN) FAIL | heard `13 രമേഷ്.` FAIL |
| Tamil இவர் பெயர் ரமேஷ் | heard `Now, ready Ramesh.` (en-IN) FAIL | heard `இவர் தயார் ரமேஷ்.` FAIL |

What this shows:

1. **Consent works** in all six languages on this path, in both modes.
2. **A single stop word with automatic detection is often written in Latin letters as English** (`Nellisi.`,
   `Thamon.`, `Nertu.`, `Saku.`, `Thamo.`, `Madi.`). `isStop` has no romanised forms for these, so on Results, saying
   the stop word the prompt itself asks for would be taken as a new question in Kannada, Bengali and Malayalam. Tamil
   passes only because "niruthu" happens to be listed.
3. **Kannada ನಿಲ್ಲಿಸಿ came back as ನೆಲ್ಲಿಸಿ even with the language fixed.** This may be the synthetic voice's
   pronunciation; ನಿಲ್ಲಿಸು was recognised correctly.
4. **`extractName` gaps that do not depend on the synthetic voice:** Bengali "তিনি" and "ওর নাম" (no chandrabindu)
   are not in `PREFIXES`; Malayalam joins "ആണ്" to the name in normal writing ("രമേശാണ്"), which the separate-word
   suffix rule cannot strip. In both cases the app would save the wrong name unless the user corrects it.
5. With automatic detection a short Tamil name phrase came back in Telugu script. Name replies normally use the
   fixed-language path, so this matters only if that is changed.

Limits of this check: the speaker is Sarvam's own synthetic voice in a silent room, and very short synthetic phrases
can be mispronounced (the "13 Ramesh" and "ready Ramesh" results probably are). A pass here does not prove a real
user passes; the failures in points 2 and 4 are text-level and would also happen with a real voice producing the same
recognised text.

## Not tested, and why

- **The browser's own speech recogniser** (Web Speech API), which is what handles consent, names and start/stop in
  Chrome. It needs a real browser, microphone and a speaker of each language.
- **Real people saying the prompts.** Only synthetic speech was used.
- **Registered-voice naming, summaries, questions and translation** in these languages. Only upload, separation and
  transcription were run, to limit Sarvam spend.
- **Noise.** Clips were used as distributed; none was rated noisy by the app.
- **Whether the spoken prompts sound natural or are correctly worded.** Only that audio is returned.
- **Statistical confidence.** Two clips per language.

## Sarvam usage

- Recordings: 12 uploads, 19.3 minutes of audio, of which 16.6 minutes of speech turns were sent to speech-to-text.
- Prompts: 37 short text-to-speech phrases (about 1,000 characters) and 62 short speech-to-text calls, estimated at
  1.5 minutes of audio in total (estimated from MP3 sizes, not measured).
- About 18 minutes of speech-to-text in total.

## Test conversations left in the app

| Id | Title |
|---|---|
| 4 | Test: Tamil in the wild (tamil_038, 4 speakers) |
| 5 | Test: Tamil near field (tamil_011, 2 speakers) |
| 6 | Test: Kannada in the wild (kannada_045, 2 speakers) |
| 7 | Test: Kannada near field (kannada_020, 5 speakers) |
| 8 | Test: Marathi near field (marathi_088, 2 speakers) |
| 9 | Test: Marathi far field (marathi_063, 2 speakers) |
| 10 | Test: Bengali near field (bengali_099, 2 speakers) |
| 11 | Test: Bengali far field (bengali_078, 2 speakers) |
| 12 | Test: Gujarati near field (gujarati_090, 2 speakers) |
| 13 | Test: Gujarati in the wild (gujarati_042, 2 speakers) |
| 14 | Test: Malayalam near field (malayalam_023, 4 speakers) |
| 15 | Test: Malayalam in the wild (malayalam_028, 3 speakers) |

The number in each title is the true number of voices, not what the app found.

## Reproduce

```bash
P=~/projects/wisperflow-bench-data/.venv/bin/python
cd scripts/bench
$P langtest.py pick && $P langtest.py fetch     # choose and download the 12 clips
$P langtest.py sep                              # separation scores, no Sarvam credit
$P langtest.py app                              # upload to the running app (spends credit)
$P langtest.py words && $P langtest.py report   # word numbers, tables, sample lines
node langtest_prompts.mjs                       # spoken-prompt round trip
```
