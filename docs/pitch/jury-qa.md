# Jury Q&A: the 25 hardest questions

Lead with the answer, give one number, stop. Where the true answer is "not built" or "not measured", say so and
give the next step. Sources: `docs/benchmark.md` (B), the decision log in `docs/ARCHITECTURE.md` (DL), the deck's
sources slide (S). **[check]** marks a fact I could not verify in the repo.

## 1. Problem and market

**1. Who is your first user, and who pays?**
The first user is someone who meets many people in one day: a mentor, judge or teacher going round student
project teams, hearing each name once. It is subscription based: a free tier for one person, paid tiers for
heavier use, and packages for institutions (a college, an event, an incubator). The prices are not set, and none
of this is tested yet. One teacher who does
research has described the problem to me from their own research expos; I have not done structured interviews
with mentors or organisers yet.

**2. "Any conversation" is too broad. What do you launch with?**
The product is general, the launch is not: student project reviews first, because that is where we already are.
The first step is one college's project reviews, and one expo day. Today is the example: the Smart India Hackathon
2025 finale alone had 1,360 teams and over 1,300 mentors at 60 centres (S). How much a mentor forgets by evening
is not measured; we have no number for it.

**3. How big is the market really?**
I don't claim a TAM. The counts: 15.98 lakh teachers and 4.33 crore students in higher education, at 45,473
colleges (AISHE 2021-22); 68,766 student teams entered the Smart India Hackathon 2025; later, 94.4 lakh self-help
groups (S). Seminars and expos are not counted: we found no figure we would trust. The only market-size number on
the deck is a vendor estimate, $366M in 2025 to $954M in 2030 for Indian speech recognition (MarketsandMarkets),
shown as that.

**4. Do people even want their conversations recorded?**
Not measured yet; that is what the first step tests. The goal: 40% of the people who try it record again within
two weeks. Spoken records do get adopted when there is a reason: SabhaSaar is used by 1,11,486 gram panchayats
(PIB, Jan 2026).

**5. Why voice, and not a better notes app?**
Because the day is already spoken, and a mentor's eyes are on the team, not a keyboard. Names are said out loud
once anyway. Voice is the input, the way to name people, the way to ask, and the proof: every answer plays the
person's own voice.

## 2. Competitive edge and adoption

**6. Wispr already has a Notetaker. Why this?**
Wispr's Notetaker takes names from the calendar, your dictionary and names said aloud, on Mac and Windows, and
Telugu is not in its 21 languages (S). It keeps no voiceprints, by design, so a team you met last week is new
again. WhoSaid does both, a name said once and a saved voice, in person, in mixed Indian languages, with the Wi-Fi
off, and naming, asking and hearing the answer all happen by voice.

**7. Why store voiceprints when Wispr chose not to?**
Wispr can skip voiceprints because its user has a calendar invite and a keyboard to type a name; a mentor on
review day has neither, with no invite per team and eyes on the students. Remembering a voice, only after that
person says "I agree" and deletable any time, is what names them next time with nothing to set up, and lets "Tell
me who this is" recap who they are and what you talked about. We keep 192 numbers per print, never the audio
(README).

**8. Teams Rooms already has enrolled voiceprints. What is left for you?**
Enrolled voiceprints are not new, and the deck says so. Teams needs Teams Rooms and enterprise licences and
covers Hindi but not Telugu (S); WhoSaid runs in a browser, handles mixed languages, and is run by voice. Our case
is reach, price and consent.

**9. What stops Google, Otter or Fireflies adding this next quarter?**
Nothing technical, and I won't pretend there is a moat yet. Today Pixel Recorder labels speakers in US English
only, Otter's Hindi is "coming soon", Fireflies has mixing in beta (S). What we have is a pipeline measured on
real Indian rooms and a voice-only flow; the first college and expo day have to show that people come back.

**10. Why a web app and not WhatsApp?**
A WhatsApp bot can't record a conversation live as it happens; a browser on the device in front of you can.
WhatsApp is at both ends already: you can upload a WhatsApp voice note, and results go out as WhatsApp text or a
voice note. A bot that takes voice notes directly is a next step, not built.

**11. How does it spread without marketing?**
Through the people you met that day: a team gets its own lines, its promises and the clip as a WhatsApp message
or voice note, and sees its names on what it said. One organiser brings a college's mentors and teams, and each
saved voice makes the next recording better. Not measured; the goal for the first step, 40% recording again
within two weeks, is the signal.

## 3. Technical depth

**12. Isn't this just diarization plus an LLM?**
No. The diarization is ours: six voiceprint models benchmarked on real Hindi and Telugu, our own grouping with a
quiet-room and a noisy-room rule, and guards against splitting one person in two (21 of 59 clips before, 6 after;
B). Voiceprints persist across conversations, which a diarizer can't do. The LLM is optional: without one, the
summary is built by rules that only count and quote.

**13. Why not just use pyannote or a newer model?**
We tried. sherpa-onnx's pyannote pipeline merged two female voices; NVIDIA Sortformer was best in quiet rooms (3.3%
wrong name) but missed 46 to 60% of speech in crowds and stops at 4 people; DiariZen's weights are non-commercial
(B). Every one of those results is in the benchmark tables.

**14. How accurate is it in a real noisy hall?**
Not measured in a real hall. In a simulated hall (echo plus a crowd) it gives the wrong name to 7.8% of speech on
recordings it never saw, and counts people within one in 9 of 10 (B). Saved voices are the weak spot: registered in
a quiet room, only 5% were named automatically in the hall; registered in the hall, 35%. That's why I register in
the hall today.

**15. And the words in a hall?**
Rough. Even Sarvam had 57% of characters wrong in the simulated hall (only 8 lines tested), and the on-computer
models are not used at all in a room rated noisy, because their own confidence didn't catch 63% errors (B). The
line still has a name and a play button, so you can listen.

**16. What happens with 12 people?**
Not measured: the test recordings have 2 to 8 people, and the count of people was within one in most of them (80%
on the first benchmark, 9 of 10 in the simulated hall; B). More
people means shorter turns, which is the hard case; clips under one second never become a new voice. Next step: a
real 10 to 12 person recording.

**17. What happens when Sarvam is down?**
It keeps working. A test with a fake Sarvam plays 9 failures (no credit, wrong key, Wi-Fi login page, timeouts,
dying mid-recording); 30 s of Hindi is ready with words in 4 to 15 s, 51 s at worst (DL). Words fall back to models
on the computer (Hindi, Telugu, English, quiet rooms), English to IndicTrans2, the summary to rules, answers to
keyword search; only spoken replies are lost. Lines are flagged and redone when Sarvam is back. This happened for
real: the key ran out of credit the night before the finale, and the app said so on its home screen and carried on.
Spoken commands work the same way: the clip is heard by Sarvam, or by three small models on the laptop plus the
browser's recogniser, and understood by my own rules, which get 98.9% of 565 test sentences right with no language
model (DL); a model only reads the freely worded rest.

**18. How does it scale beyond a laptop?**
One Docker container on CPU: voiceprints cost 0.034 s per second of audio on 4 threads, a 4-minute recording has
voices and names in about 10 to 15 s, and peak memory is about 0.4 GB, or 0.83 GB with on-computer words
(ARCHITECTURE §8). It processes 2 recordings at once. Accounts, a shared multi-group server and models that run on
the user's own device are not built; there is no load test.

**19. What did you build, and what did AI coding tools build?**
I used AI coding agents to write most of the code. I chose the product and its rules ("a wrong name is worse than
an empty one"), directed every change, and tested it. Every measurement and the reason for every decision are in
the repo, so any claim on the deck can be checked. **[check: say it in your own words, as it really was]**

## 4. Risks and challenges

**20. What if a wrong name starts an argument?**
That is risk number one, so names are cautious: 0.75 to name automatically, 0.65 to ask "Priya?", one name never
given to two voices, and no wrong automatic names on the quiet tuning set (B). A lower bar looked better on the
tuning set and named 3 wrong people on the test set, so it was not shipped (DL). Every line plays its own audio and
can be moved by voice.

**21. Consent, and India's DPDP rules?**
A voiceprint is saved only after that person says "I agree"; a murmur like "hmm" doesn't count (DL), and deleting a
person erases their prints in every conversation. I had this attacked the night before: an independent test found
that "should I say I agree?" and a clip heard two ways ("I don't agree" by one model, "I agree" by another) both
saved a voice. Now a question never counts, and every hearing of the clip has to agree (DL); those cases are in
the test suite. The DPDP Rules were notified in Nov 2025, with the main duties
from May 2027; the Act asks for notice in English or any of the 22 scheduled languages and withdrawal as easy as
consent, which suits a voice-first app. Not built yet: encryption at rest, accounts, a spoken notice in each
language. **[check: the Act's exemption for purely personal or domestic use (s.3(c)(i)) likely does not cover a
mentor at work, a college or an event]**

**22. What about recording people who don't know?**
Today the screen shows recording the whole time, and it is announced aloud only when spoken replies are on. Nobody's
voice is saved without their own "I agree"; others stay "Speaker 2". A spoken notice at the start, in everyone's
language, is the next step; a roll call ("I'm Priya, I agree") was set aside for time (DL).

**23. Can someone register my voice under their name?**
No: registering a voice that already matches another saved person at 0.75 or more is refused (DL, 12 Dec). The
same name can add a sample; a different name can't take over a voice.

**24. What would the first step cost?**
Our estimate for one college's project reviews and one expo day: if 100 people record 2 hours a week for 4 weeks,
that is 800 hours, about ₹24,000 of Sarvam speech-to-text at ₹0.49 a minute, about ₹30 per recorded hour (list
price, Dec 2026), plus a few hundred rupees of language model, plus one server. Voices, names and fallbacks cost
nothing per use. **[check: the 100 people and 2 hours a week are assumptions, and server cost is not priced]**

**25. What is the biggest thing that doesn't work yet?**
Crowded rooms: in a hall, saved voices are mostly asked about rather than named, words are rough, and overlap
marking is off in noise. It also runs on one laptop with no accounts, and naming from a spoken name, built today,
has only been tried on test conversations. (Every demo is a real recording with real voices; in the English one,
one speaker is role-playing.) **[check: whether you tested on a real device and microphone end to end; CLAUDE.md
lists real-device testing as still to do]**
