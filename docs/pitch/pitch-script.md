# WhoSaid pitch script (jury round)

Two versions: **3 minutes** (about 450 spoken words) and **5 minutes** (about 820; if you run long, drop the
**+** lines on slides 5 and 8). Slide numbers match `WhoSaid-pitch-deck.pdf`. Say it, don't read it; the bold
lines are worth getting word for word.

| Jury criterion | Slides | The one line |
|---|---|---|
| Problem and market | 2, 3 | Important things are decided out loud, and nothing records who said what. |
| Competitive edge and adoption | 4, 5, 6 | Built for the room around one phone, in mixed languages, usable without reading. |
| Technical depth | 7, 8 | The part that must be trusted is ours, measured on real recordings; every other step has a fallback. |
| Risks and challenges | 9 | A wrong name is worse than an empty one. Here is what is still open. |

Two answers to have ready, word for word:

- **"Wispr already has a Notetaker: why this?"** Wispr's Notetaker is built for someone at a laptop who reads
  the notes afterwards; WhoSaid is built for the room around one phone, in mixed Indian languages, where some
  people can't read, so naming, asking and hearing the answer all happen by voice.
- **"Why store voiceprints when Wispr chose not to?"** Wispr can skip voiceprints because its user has a
  calendar and can type a name; the people we build for often have neither, so remembering a voice, only after
  that person says "I agree" and deletable any time, is what gives them a named record with nothing to set up.

---

## 3-minute version

**1.** I'm Mokshagna, and I built WhoSaid on my own. **I meet a lot of people in a day. I meet a guy, I ask,
"Bro, what's your name?" He says "Ravi", and he starts talking.** Then the next person, and the next. At the end
of the day I want to ask, "Who said this?", and hear, "Ravi did."

**2. Problem.** A mentor going through everyone's project, a seminar, a supervisor with a new crew: names are
said once, out loud, and then they're gone. **In India, important things are decided out loud, and nothing
records who said what.** Later there's only memory and argument: "Maine aisa kab bola?" When did I ever say that?
The same thing happens at a clinic, where in one Kolkata study only 40% of patients understood how often to take
their medicine. And one in five people can't read, so they can't take notes.

**3. Market.** The need is everywhere; we start with three groups: families at the doctor; informal workers and the people who hire them,
31.89 crore on e-Shram; and groups that meet, like 94 lakh self-help groups. 14% of Wispr Flow's installs are
from India. India already talks to its devices. What's missing is a record of the room.

**4. Product.** Put one phone on the table and say "WhoSaid, start". It tells the voices apart without the
internet. Saved voices are named automatically. When someone says their name, like "My name is Ravi", their
lines get that name on their own, with no naming step. **(new today: confirm before mentors arrive; drop this
sentence if it isn't working)** For the rest, it plays a clip and asks "Who is this?", and you say "Ye Ramesh
hai". Then ask: "Doctor ne kitni tablets boli?" It answers, and plays the doctor saying it.
**Nobody has to read or type.**

**5. Edge.** Teams can enrol voiceprints, but in offices, and in Hindi, not Telugu. Wispr's own Notetaker names
speakers from your calendar. **Wispr's Notetaker is built for someone at a laptop who reads the notes; WhoSaid is
built for the room around one phone, in mixed Indian languages, where some people can't read.**

**6. Adoption.** It spreads through the people who weren't in the room: the summary goes out on WhatsApp, with
the proof. Panchayats and courtrooms already keep voice records; the everyday conversations around them are open.

**7 and 8. Technical depth.** The part that has to be trusted is ours. I benchmarked six voiceprint models on real
Hindi and Telugu recordings and built my own grouping. On recordings it never saw, it gives the wrong name to
2.9% of speech in a quiet room, and 7.8% in a simulated noisy hall, down from 35%. Everything else has a
fallback: when Sarvam fails, in nine ways I tested, the words, the English and the summary are made on the laptop.

**9. Risks.** The biggest risk is a wrong name starting an argument. So a weak match is asked, "Priya?", never
assumed, and every line plays its own audio. Halls are hard: even the best commercial system has 16% error on this
benchmark. A voiceprint is saved only after that person says "I agree". **Wispr can skip voiceprints because its
user can type a name; ours often can't.** Still open: accounts, encryption, a spoken notice at the start.

**10.** WhoSaid turns "Maine aisa kab bola?" into something you can check. Register your voice, ask it something,
then turn the Wi-Fi off and do it again.

---

## 5-minute version

Same order; lines marked **+** are the extra ones.

**1.** I'm Mokshagna, and I built WhoSaid on my own. I meet a lot of people in a day. I meet a guy, I ask, "Bro,
what's your name?" He says "Ravi", and he starts talking. Then the next person, and the next. At the end of the
day I want to ask, "Who said this?", and hear, "Ravi did."

**2. Problem.** Think of a mentor going through everyone's project, someone running a seminar, an interviewer, a
supervisor with a new crew. Names are said once, out loud, and then they're gone. In India, important things are
decided out loud, and nothing records who said what. Later there's only memory and argument: "Maine aisa kab
bola?" When did I ever say that?
**+** The same thing happens at a clinic, where only 40% of 380 patients in a Kolkata study understood their dose.
On a work site, a contractor and five workers agree a wage, and a week later everyone remembers a different rate;
58% of salaried workers have no written contract. These talks happen around one phone, in Hindi, Telugu and
English at once. And one in five people can't read.

**3. Market.** The product is general; the launch is not. Families at the doctor, about 4.3 billion consultations a
year by one estimate. Informal workers, 31.89 crore on e-Shram. Groups that meet, 94 lakh self-help groups.
**+** The market-size number on the slide is a vendor estimate, so I don't lean on it. The one I trust: 14% of
Wispr Flow's installs come from India. What's missing is a record of a room full of people.

**4. Product.** Put one phone on the table and say "WhoSaid, start". It tells the voices apart on our own computer,
no internet. If you saved your voice once, by reading three sentences and saying "I agree", you're named
automatically. If someone says their own name while you talk, "My name is Ravi", or just "Ravi" when you ask,
their lines carry that name with no naming step; saving their voice still needs their "I agree". **(new today:
confirm before mentors arrive; drop this sentence if it isn't working)** For other new voices it plays a clip and
asks "Who is this?", and you answer in any language: "Ye Ramesh hai", "Idi Ramesh".
**+** This screenshot is the clinic demo with no key and no internet. The doctor is named from her saved voice, a
0.96 match. "Doctor ne kitni tablets boli?" came back with her line and a button that plays it. **Nobody has to read
or type.**

**5. Edge.** **+** I checked every competitor on its own pages. Otter's Hindi is "coming soon". Pixel Recorder labels
speakers in US English only. Teams Rooms has enrolled voiceprints: Hindi yes, Telugu no, enterprise licences. Wispr's
Notetaker names speakers from your calendar and stores no voiceprints, by design.
So voiceprints aren't new. **Wispr's Notetaker is built for someone at a laptop who reads the notes; WhoSaid is
built for the room around one phone, in mixed Indian languages, where some people can't read, so naming, asking and
hearing the answer all happen by voice.**

**6. Adoption.** It spreads through the people who weren't in the room: the summary goes out on WhatsApp, with
names and the proof.
**+** Who pays is a plan, not tested yet: free for a family, a monthly fee for the organiser of a group, like a
clinic or a contractor. Running cost is low: Sarvam's words are about 30 rupees per recorded hour.

**7. Pipeline.** The part that has to be trusted is ours. Finding speech, voiceprints, grouping, overlap and names
all run on our own computer, with open models. I didn't use a diarization API, because a diarizer forgets everyone
after each recording.
**+** Everything else has a fallback. Words: Sarvam, then models on the laptop for Hindi, Telugu and English. The
summary: a language model, else rules that only count and quote. I built a fake Sarvam that fails nine ways: no
credit, a Wi-Fi login page, timeouts, dying halfway. Every time, words arrive in 4 to 15 seconds.
**(confirm in the morning with a real microphone, then say it or drop it:)** The voice agent has the same shape.
What you say is heard by Sarvam, or by three small models on the laptop when Sarvam can't; it is understood by
my own rules first, which get 98.9% of 565 test sentences right with no language model, and a model reads only
the freely worded rest. A murmur or a question never counts as "I agree".

**8. Measured.** Tuned on 20 real recordings, confirmed on 10 it never saw: wrong name on 2.9% of speech in a quiet
room, 7.8% in a simulated hall, down from 35%.
**+** The tests changed the product. My first version put 46% of speech on the wrong person, and synthetic test
voices had hidden it. Noise removal made names worse, so it's off. When I tested answers against the real service,
9 of 16 came back as three dots; now 20 of 20 get an answer or a correct "not found".

**9. Risks.** The rule behind it all: **a wrong name is worse than an empty one.** A weak match is asked, "Priya?",
and every line plays its own audio. Halls are hard; the best commercial system has 16% error on this benchmark.
**+** Registering your voice in the room itself takes automatic naming there from 5% to 35%.
A voiceprint is saved only after that person says "I agree", it's 192 numbers, not audio, and deleting a person
erases it everywhere. **Wispr can skip voiceprints because its user can type a name; the people we build for often
can't, so a remembered voice, with their "I agree", is what gives them a named record.**
**+** India's DPDP rules bring consent duties from May 2027. Still open: accounts, encryption, a spoken notice at the
start, and today it runs on one laptop.

**10.** WhoSaid turns "Maine aisa kab bola?" into something you can check. Register your voice, ask it something,
then turn the Wi-Fi off and do it again. Thank you.
