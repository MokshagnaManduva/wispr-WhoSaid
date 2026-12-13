# Round 1 demo runbook (mentors use it themselves)

Scoring: build depth 50%, live reliability 20%, voice-first flow 15%, user fit for voice 15%.
The app: the finale container at **http://localhost:3080/home** (or http://whosaid.localhost:3080/home) in Chrome on the laptop (Sarvam key set).
Steps marked **(confirm in the morning)** use the voice agent rebuilt on the night of 12 Dec. It passes its tests
with a simulated microphone (every voice workflow, English, Hindi and Telugu, with and without Sarvam), but nobody
has spoken to it through a real microphone yet: run each marked step once before mentors arrive and drop or swap
any that misbehave.
Steps marked **(new today: confirm before mentors arrive)** use naming from a name said in the conversation
("My name is Ravi", or "Ravi" as the answer to "What's your name?"), built on 13 Dec and not tested yet. If it
misbehaves, the old path still works: it asks "Who is this?" and the person says their name.

## Before mentors arrive (15 minutes)

The word said first is now **"Note"** ("Note, start", "Note, stop"), changed on 13 Dec because recognisers write it
more reliably than the app's name (`docs/benchmark.md`, "The starting word"). The deck says "Note" too.
"WhoSaid, start" still works, so the landing video is not wrong. It was tried with synthesised voices only: say it
once through the real microphone before mentors arrive.

0. **Sarvam credit.** The key ran out of credit on the night of 12 Dec (every call answered "no credits"). Top it
   up at dashboard.sarvam.ai (Billing) before anything else, then open Home: if a note says "Sarvam is not
   answering this key", it is still empty. Without credit everything still works on the laptop (voices, names,
   words for Hindi, Telugu and English, English view, a rule-built summary, keyword answers, voice commands), but
   there are no spoken replies, no model-written summary or answers, and words are weaker in a loud hall.
1. **Register your voice in the hall itself.** People → *+ Add a person* → your name → say "I agree" → read the
   three sentences, laptop where it will sit during demos. In the simulated hall this raised automatic naming from
   5% to 35%. If it says "Too noisy to remember this voice", move closer and try again. Then mark it as you
   (*This is me* on your page, or Settings → You), so your promises show as "You".
2. **Settings:** language English. **Spoken replies: "When I speak to it"** (answers a voice with a voice, stays
   quiet for taps; needs Sarvam, so it goes silent with the Wi-Fi off). Eyes-free off unless you plan to show it.
3. **Home: turn the hands-free switch on** ("Hands-free on every screen: say 'Note, start' or 'Note, go to
   promises'"). Test "Note, go to promises" once. **(confirm in the morning)**
   Five-minute voice check, in this order (stop at the first one that misbehaves and use taps for that step):
   tap the mic and say "go to promises", then "go home"; open the doctor visit demo and say "Let's add a new person"
   (it should open People), go back and ask "How many tablets can she take?"; press *Name 1 new voice*,
   answer "That would be Mokshagna", then "yes", then "hmm" to the save question (it must not save); stay silent
   twice (it pauses), tap and say a name (it carries on); record 10 s and say "Note, stop". Under the words
   you said, a small line shows who heard and understood them (Sarvam, this computer or the browser).
4. **Each demo:** open it and press **Start demo again**, so nobody sees the last person's names. The doctor visit demo
   should show 2 voices, with "The doctor" recognised by voice.
5. **Delete tonight's test conversations** (conversation page → Delete → "Delete for good?").
6. **Make one quiet backup clip:** record 20 s of yourself and a friend in a quiet corner (Hindi, Telugu or
   English, one promise with a day in it) and keep the file on the desktop. It is the fallback for the Wi-Fi-off
   moment if the hall is too loud.
7. Check that Home shows no note about Sarvam, and that Wi-Fi is on. Chrome has microphone permission for localhost.
   (The dot in the top bar is the microphone light: green and glowing only while the mic is open.)

## The 3 minutes

| Time | Do / say | Mentor should notice | Quote |
|---|---|---|---|
| 0:00-0:20 **User fit** | "Some people meet a lot of people in one day: a mentor going through everyone's project, someone running a seminar or a workshop, a stall at a research expo. You ask 'What's your name?', they say 'Ravi', and they start talking. By evening you want to ask 'Who said this?' and hear 'Ravi did'. You're that person today: a new team every few minutes." | A pain the mentor has right now, and why it has to be voice: names are already said out loud, so the app only has to listen. | "Who said this?" "Ravi did." |
| 0:20-1:15 **Voice-first** | Say **"Note, start"**. Ask the mentor **"What's your name?"** and let them answer ("Ankit", or "My name is Ankit"). Talk 20-30 s, mixing languages, and make a promise: "Main Monday ko report bhej dunga." Say **"Note, stop"**. **(confirm in the morning)** **(new today: confirm before mentors arrive)** | The mentor's name is already on their lines, with no naming step: it heard them say it. They show up in People, name only. Their voice is saved only if they say "I agree"; silence keeps only the name. **(new today: confirm before mentors arrive)** If they are not named automatically, it plays the mentor's clip and asks "Who is this?"; the mentor says "This is Ankit" (or "Ye Ankit hai"), it spells it back and asks "Save Ankit's voice? Ankit, say I agree". **(confirm in the morning)** | You said your name once, the way you always do; no typing anywhere. |
| 1:15-1:45 **Ask** | Tap the mic (or "Note, ...") and ask **"What did I promise, and when?"** **(confirm in the morning)** | The answer; press **Play the original** and it goes to the line and plays the person's own voice. The Promises card shows the promise with a date and *+ Add to calendar*. | Every answer comes with the original audio. |
| 1:45-2:20 **Build depth** | Open **How this was worked out** under the cards. | Voiceprints found, room level against the 14 dB noisy mark, each voice's match score against the 0.75 and 0.65 bars, seconds per step, what ran on this computer. | Six voiceprint models benchmarked; wrong name on 2.9% of speech in a quiet room, 7.8% in a simulated hall. |
| 2:20-3:00 **Wi-Fi off** | "Now I turn the Wi-Fi off and do it again." Tap **Start recording** (tap, don't rely on the wake word), talk 15 s, stop. | Voices and names as before. A note: "These words were written on this computer, without the internet." Press English, then Summarise: both made on the laptop and marked. The panel says what ran where. | A fake Sarvam fails 9 ways in our tests; words still arrive in 4 to 15 s. |

Do the Wi-Fi-off moment on the laptop's own microphone: another device reaches the laptop over the network, so it
stops working when the Wi-Fi does. **Turn the Wi-Fi back on** straight after.

## Hand it over

Give the mentor the laptop and say: "This is the conversation we just had. Ask it anything about it, by voice,
in any language."
Good questions: "Who promised what?", "What did Ankit say?", "Ankit ne kya bola?". If they were named, turn on **Tell me
who this is** (the switch on the recording screen, or Settings), start a new recording and let them say their
name: it shows and says who they are and what you talked about. **(new today: confirm before mentors arrive)** Only if there is time, one more example: a bundled
demo (Start demo again), for instance the short English doctor visit, which has a voice already registered.
"Name Speaker 1 by voice": they press *Name 1 new voice* and answer "Who is this?". **(confirm in the morning)**
After each mentor: Start demo again, delete their recording, Wi-Fi on.

## If a step fails

| Step | What to do |
|---|---|
| Wake word not heard | Tap the mic button, or the red Start recording button. Say "the buttons are always there as a backup", then go on. |
| The name said in the conversation was not picked up | Go on with the old path: press *Name 1 new voice*, it plays the clip and asks "Who is this?", and the mentor says their name. Say "when it isn't sure, it asks instead of guessing". Next time, ask "What's your name?" on its own and let them answer before anyone else talks. **(new today: confirm before mentors arrive)** |
| Naming by voice mishears | Say "no" and repeat; after two misses it offers a keyboard. Or type the name in the box. |
| Your voice not named automatically | Common in a loud hall (5% named automatically without registering in the hall). Show "Priya?"-style asking instead: "it asks rather than guesses". Open the doctor visit demo: the doctor named at 0.93. |
| Ask gives a weak answer | Open the doctor visit demo and ask "How many tablets can she take?": it works with no key (keyword answer, "Matched by keywords"). |
| Recording hangs or the upload fails | It is kept on the laptop ("Not sent yet" on Home: Send now). Meanwhile load a demo. |
| Wi-Fi off: no words appear | The room was rated noisy, and words are not written in a noisy room on purpose (they were about 63% wrong). Say so, show that names still work, then **Upload audio** with the quiet backup clip: words appear from the laptop. |
| Wi-Fi off: the mic doesn't listen | It should: with no internet a mic tap records a clip for the laptop's own models (the line under your words says "Heard by this computer"). "Note, stop" in the live captions does need the internet: tap the mic and say "stop", or press Stop. If it still doesn't listen, type the question. **(confirm in the morning)** |
| Anything else | The doctor visit demo (English) plus the three other real demos (Hindi, Hindi and English, Telugu): all load in seconds with no key and no internet. |

## Numbers to have in your head

2.9% wrong name, quiet room · 7.8% simulated hall (was 35.0%) · 85% of saved voices named automatically in a quiet
room, none wrongly · 6 voiceprint models compared · 9 Sarvam failures tested · 16% / 13% characters wrong for
Hindi / Telugu written on the laptop · 4-minute recording: voices and names in 10 to 15 s.
