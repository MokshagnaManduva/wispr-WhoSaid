"""Build the bundled demo in backend/demo from a real recorded consultation. No synthesised voices.

The demo is two minutes of a GP and a patient talking through a headache (the patient is role-played, both
voices are real people), cut from PriMock57 by Babylon Health (Korfiatis et al., 2022), consultation
`day1_consultation13`, licensed CC BY 4.0: https://github.com/babylonhealth/primock57

It writes three files:
  conversation.wav   7:35 to 9:40 of the consultation, the doctor's and the patient's channels mixed into one
  enrol_doctor.wav   the doctor alone, from two other parts of the same consultation (5:29 and 6:14), which is
                     what "a voice registered beforehand" means: the app has never heard the demo's own audio
  demo.json          the lines (PriMock57's human transcript, timed), who is registered, the summary and the
                     visit report, so the demo works with no key

Run (needs numpy and soundfile):
  python scripts/make_demo.py <day1_consultation13_doctor.wav> <day1_consultation13_patient.wav>
The two files are at
  https://media.githubusercontent.com/media/babylonhealth/primock57/main/audio/day1_consultation13_doctor.wav
  https://media.githubusercontent.com/media/babylonhealth/primock57/main/audio/day1_consultation13_patient.wav

Until 13 Dec 2026 this script made a scripted clinic visit with macOS `say` voices. It was replaced because a
demo of telling voices apart should be heard on real voices.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

OUT = Path(__file__).resolve().parent.parent / "backend" / "demo"
SR = 16000
CUT = (455.0, 580.0)                          # seconds of the consultation that become the demo
ENROL = [(373.7, 386.9), (329.0, 338.9)]      # the doctor alone, outside the cut

SOURCE = ("PriMock57 by Babylon Health (Korfiatis et al., 2022), consultation day1_consultation13, 7:35 to 9:40, "
          "the doctor's and the patient's channels mixed into one. CC BY 4.0: "
          "https://github.com/babylonhealth/primock57")

# A = the doctor, B = the patient. Times are seconds into the cut; words are PriMock57's human transcript
# ("…" where the transcriber could not make the words out).
LINES = [
    ("A", 0.22, 4.26, "OK. Is it anything in particular you were hoping I could do for you today?"),
    ("B", 5.40, 14.17, "Yeah maybe just kinda, if you have any recommendations of … that I can take something "
                       "stronger. Because apparently, Ibuprofen doesn't help me. Uh"),
    ("A", 13.07, 13.65, "OK."),
    ("B", 14.17, 20.65, "Usually it gets resolved if I have headache in like, after like one or two days. But "
                        "currently it, it didn't help me."),
    ("A", 20.75, 22.60, "How many tablets did you take of Ibuprofen?"),
    ("B", 23.72, 27.05, "Uh, three a day."),
    ("A", 27.50, 39.78, "Three a day, OK. All right. Um, so uh, Adriana, so um, really what I think is going on "
                        "here. I … uh, unfortunately I do think this could be, a headache very similar to a migraine."),
    ("A", 40.55, 49.64, "Um, the reason I say that is because the history is very suggestive of it, given your mum "
                        "and your sister also migraines. I think it's something for us to think about."),
    ("A", 49.64, 59.75, "Um, now I'm not saying it's gonna, keep happening, but, it may just be a one-off. But it's "
                        "certainly worth treating it today stronger analgesia or painkillers."),
    ("A", 60.63, 73.86, "Um, now moving forward, we have some options which we can discuss. Uh, you tried the "
                        "Ibuprofen. Now, my only worry is, I'm not sure whether you're taking, the correct dose. "
                        "You can take up to two tablets, three times a day."),
    ("B", 74.62, 75.86, "Ohh right."),
    ("A", 74.86, 85.25, "So, so … there's definitely room for, improvement there. Or, I can prescribe you something "
                        "stronger, like Naproxen, which is another anti-inflammatory, which can be helpful."),
    ("B", 85.87, 86.87, "Mm-hmm."),
    ("A", 86.00, 93.35, "Um, we can also add in other, painkillers like, Paracetamol, or Codeine. Which might be "
                        "helpful as well."),
    ("B", 94.17, 101.30, "Mm, yeah. I think … is what my mom takes for when she has um, um migraines."),
    ("A", 100.71, 117.47, "OK. And I think it's … certainly worth looking into that, so I can give you a … "
                          "prescription for that today. Um, with regards to um, the next few days. It may be worth "
                          "keeping a headache diary so we can try and work out what's, you know, if there's any "
                          "triggers which could be causing your headaches to become worse."),
    ("B", 117.84, 119.26, "Mm-hmm."),
    ("A", 118.03, 124.80, "And, and, you know I'd like you to come back and see me, in about uh, a week's time, "
                          "week to two weeks' time."),
]

# The summary a model would write, kept with the demo so it works with no key. Letters become this copy's
# speakers when it is loaded (app/demo.py); `line_at` is a second inside the line a promise was made in.
INSIGHTS = {
    "overview": "[B] came in about a headache that ibuprofen has not helped. [A] thinks it is very like a "
                "migraine, given the family history, and offers a stronger painkiller, a headache diary and a "
                "visit in a week or two.",
    "people": [
        {"speaker": "[A]", "points": [
            "Thinks the headache is very similar to a migraine: her mum and her sister have them too",
            "Ibuprofen can be taken up to two tablets, three times a day; she may not be on the right dose",
            "Can prescribe something stronger, like Naproxen, and add Paracetamol or Codeine",
            "A headache diary for the next few days, to look for triggers; come back in one to two weeks"]},
        {"speaker": "[B]", "points": [
            "Asked for something stronger, because Ibuprofen has not helped this time",
            "Headaches usually go after one or two days; this one has not",
            "Has been taking three Ibuprofen tablets a day"]},
    ],
    "decisions": [
        "[A] will write a prescription for a stronger painkiller today",
        "[B] keeps a headache diary for the next few days, to look for triggers",
        "[B] comes back to see [A] in one to two weeks",
    ],
    "tasks": [
        {"owner": "[A]", "task": "Write the prescription for a stronger painkiller", "due": "Today", "to": "[B]",
         "due_offset_days": 0, "line_at": 104.0},
        {"owner": "[B]", "task": "Keep a headache diary to look for triggers", "due": "The next few days",
         "line_at": 110.0},
        {"owner": "[B]", "task": "Come back to see [A]", "due": "In one to two weeks", "to": "[A]",
         "line_at": 121.0},
    ],
}

# The visit report (app/report.py), in the shape a model replies with. Every item cites a line and copies the
# words it was read from; report.check holds it to them like any model's reply. The lines on the page are the
# turns the app detects, shorter than the lines above, so each quote is kept inside one turn (and a medicine's
# dose is only given where its name is said in the same turn: here the doses are under "What the doctor said").
REPORT = {
    "clinical": True,
    "visit": "[B] saw [A] about a headache that ibuprofen has not helped.",
    "people": [{"speaker": "[A]", "role": "doctor"}, {"speaker": "[B]", "role": "patient"}],
    "reason": [
        {"text": "[B] wants something stronger, because Ibuprofen does not help.", "line_at": 9.0,
         "quote": "that I can take something stronger. Because apparently, Ibuprofen doesn't help me"},
        {"text": "Her headaches usually go after one or two days; this one has not.", "line_at": 17.0,
         "quote": "Usually it gets resolved if I have headache in like, after like one or two days"},
        {"text": "She has been taking three Ibuprofen tablets a day.", "line_at": 25.0, "quote": "three a day"},
    ],
    "doctor_said": [
        {"text": "[A] thinks this is a headache very similar to a migraine.", "line_at": 39.3,
         "quote": "very similar to a migraine"},
        {"text": "The history points to it: her mum and her sister also have migraines.", "line_at": 45.0,
         "quote": "the history is very suggestive of it, given your mum and your sister also migraines"},
        {"text": "It may be a one-off, but it is worth treating today with stronger painkillers.", "line_at": 55.0,
         "quote": "it may just be a one-off. But it's certainly worth treating it today stronger analgesia or painkillers"},
        {"text": "She may not be on the right dose of the tablets she tried: up to two tablets, three times a day, "
                 "can be taken.", "line_at": 71.0, "quote": "You can take up to two tablets, three times a day"},
    ],
    "medicines": [
        {"name": "Ibuprofen", "dose": "", "when": "", "how_long": "", "line_at": 64.0,
         "quote": "you tried the Ibuprofen"},
        {"name": "Naproxen", "dose": "", "when": "", "how_long": "", "line_at": 80.0,
         "quote": "I can prescribe you something stronger, like Naproxen, which is another anti-inflammatory"},
        {"name": "Paracetamol or Codeine", "dose": "", "when": "", "how_long": "", "line_at": 91.0,
         "quote": "painkillers like, Paracetamol, or Codeine. Which might be helpful as well"},
    ],
    "tests": [],
    "advice": [
        {"text": "Keep a headache diary over the next few days, to work out whether anything triggers the headaches.",
         "line_at": 114.0, "quote": "keeping a headache diary so we can try and work out what's"},
    ],
    "follow_up": [
        {"text": "[A] will give a prescription today.", "line_at": 104.0,
         "quote": "so I can give you a … prescription for that today"},
        {"text": "Come back to see [A] in one to two weeks.", "line_at": 121.0,
         "quote": "I'd like you to come back and see me, in about uh, a week's time, week to two weeks' time"},
    ],
    "warning_signs": [],
    "unclear": [
        {"text": "Which medicine the prescription is for was not said in this part of the visit.", "line_at": 104.0,
         "quote": "so I can give you a … prescription for that today"},
    ],
}


def load(path: str) -> np.ndarray:
    x, sr = sf.read(path, dtype="float32", always_2d=True)
    x = x.mean(axis=1)
    if sr != SR:                                   # PriMock57 is 16 kHz already; a plain resample otherwise
        n = int(round(len(x) * SR / sr))
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype("float32")
    return x


def cut(x: np.ndarray, a: float, b: float) -> np.ndarray:
    return x[int(a * SR):int(b * SR)]


def speech_level(x: np.ndarray) -> float:
    """The loudness of the loud tenth of the frames: the level of the speech, whatever the share of silence."""
    frames = x[:len(x) // 400 * 400].reshape(-1, 400)
    rms = np.sqrt((frames ** 2).mean(axis=1))
    return float(np.sort(rms)[int(len(rms) * 0.9):].mean()) or 1e-6


def fade(x: np.ndarray, ms: int = 30) -> np.ndarray:
    n, x = int(SR * ms / 1000), x.copy()
    x[:n] *= np.linspace(0, 1, n)
    x[-n:] *= np.linspace(1, 0, n)
    return x


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    doctor, patient = load(sys.argv[1]), load(sys.argv[2])
    d, p = cut(doctor, *CUT), cut(patient, *CUT)
    p = p * (speech_level(d) / speech_level(p))    # the two channels at the same speaking level
    mix = fade(d + p)
    mix = mix * (0.89 / float(np.abs(mix).max()))
    OUT.mkdir(parents=True, exist_ok=True)
    sf.write(OUT / "conversation.wav", mix, SR, subtype="PCM_16")

    gap = np.zeros(int(0.3 * SR), dtype="float32")
    enrol = np.concatenate([part for a, b in ENROL for part in (fade(cut(doctor, a, b)), gap)])
    enrol = enrol * (0.89 / float(np.abs(enrol).max()))
    sf.write(OUT / "enrol_doctor.wav", enrol, SR, subtype="PCM_16")

    meta = {
        "title": "Doctor visit",
        "subtitle": "A doctor and a patient talk through a headache and its medicine, in English. Real voices; "
                    "the patient is role-played. The doctor's voice is already registered.",
        "language": "en-IN",
        "people": 2,
        "duration": round(len(mix) / SR, 1),
        "source": SOURCE,
        "registered": [{"who": "A", "name": "The doctor", "audio": "enrol_doctor.wav"}],
        "lines": [{"who": who, "start": a, "end": b, "text": text, "language": "en-IN"} for who, a, b, text in LINES],
        "insights": INSIGHTS,
        "report": REPORT,
    }
    (OUT / "demo.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n")
    print(f"conversation.wav {len(mix) / SR:.1f} s, enrol_doctor.wav {len(enrol) / SR:.1f} s, "
          f"{len(LINES)} lines -> {OUT}")


if __name__ == "__main__":
    main()
