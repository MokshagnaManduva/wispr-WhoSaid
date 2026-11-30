"""Builds the bundled demo conversation (backend/demo/) with macOS text-to-speech voices.

Usage (macOS only, needs numpy + soundfile):  python scripts/make_demo.py

Three people at a clinic visit, code-mixed Hindi/English:
  A = the son (registered by the user during the demo, by voice)
  B = Dr Rao (pre-registered: their voice is auto-named)
  C = the mother
The script records exact start/end times, so the demo transcript lines up with the audio.
Speaker separation and voice matching still run for real on this audio when it is loaded.
"""
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

OUT = Path(__file__).resolve().parent.parent / "backend" / "demo"
SR = 16000
VOICES = {"A": "Rishi", "B": "Lekha", "C": "Tara"}

LINES = [
    ("A", "hi-IN", "Doctor sahab, mummy ki sugar kal se zyada aa rahi hai. Morning mein two hundred ten thi.",
     "Doctor, Mom's sugar has been high since yesterday. It was 210 this morning."),
    ("B", "hi-IN", "मैं रिपोर्ट देख लेती हूँ। दवाई अभी दिन में कितनी बार ले रही हैं?",
     "Let me look at the report. How many times a day is she taking the medicine now?"),
    ("C", "hi-IN", "Subah ek tablet leti hoon. Raat ko kabhi kabhi bhool jaati hoon.",
     "I take one tablet in the morning. Sometimes I forget at night."),
    ("B", "hi-IN", "ठीक है। अब से दिन में दो टैबलेट, एक सुबह नाश्ते के बाद और एक रात को खाने के बाद।",
     "Okay. From now on, two tablets a day: one in the morning after breakfast and one at night after dinner."),
    ("A", "hi-IN", "Okay, two tablets a day. Aur khaane mein kya change karna hai?",
     "Okay, two tablets a day. And what should change in her food?"),
    ("B", "hi-IN", "मीठा बिल्कुल बंद, चावल कम, और रोज़ बीस मिनट चलना है। दो हफ्ते बाद फिर से शुगर टेस्ट करवाइए।",
     "No sweets at all, less rice, and a 20-minute walk every day. Get the sugar test done again after two weeks."),
    ("C", "hi-IN", "Theek hai doctor, main roz walk karungi. Rahul, tum test book kar dena.",
     "Okay doctor, I will walk every day. Rahul, you book the test."),
    ("A", "hi-IN", "Haan, main Saturday ka test book kar dunga, aur report aapko WhatsApp kar dunga.",
     "Yes, I will book the test for Saturday and WhatsApp you the report."),
    ("B", "hi-IN", "बढ़िया। अगर चक्कर आए या शुगर तीन सौ से ऊपर जाए, तो तुरंत फ़ोन कीजिए।",
     "Great. If she feels dizzy or the sugar goes above 300, call immediately."),
]

ENROL = ("B", "नमस्ते, मैं डॉक्टर राव हूँ। मैं इस क्लिनिक में दस साल से मरीज़ों को देख रही हूँ। "
              "आज मौसम अच्छा है और मैं अपनी आवाज़ रजिस्टर कर रही हूँ।")

INSIGHTS = {
    "overview": "A follow-up clinic visit about [C]'s high blood sugar. [B] increased the dose and set a food and walking plan.",
    "people": [
        {"speaker": "[A]", "points": ["Reported the sugar reading was 210 this morning",
                                       "Asked what food changes are needed",
                                       "Will book Saturday's test and WhatsApp the report"]},
        {"speaker": "[B]", "points": ["Two tablets a day: after breakfast and after dinner",
                                       "No sweets, less rice, a 20-minute walk every day",
                                       "Repeat the sugar test in two weeks; call at once if dizzy or above 300"]},
        {"speaker": "[C]", "points": ["Takes one tablet in the morning, sometimes forgets at night",
                                       "Agreed to walk every day"]},
    ],
    "decisions": ["[B] increased the dose to two tablets a day, after breakfast and after dinner",
                  "No sweets, less rice and a 20-minute walk every day",
                  "Repeat the sugar test after two weeks"],
    "tasks": [
        {"owner": "[A]", "task": "Book the sugar test and WhatsApp the report to [B]", "due": "Saturday"},
        {"owner": "[C]", "task": "Walk for 20 minutes", "due": "Every day"},
        {"owner": "[C]", "task": "Take the second tablet after dinner", "due": "Every night"},
    ],
}


def speak(voice: str, text: str) -> np.ndarray:
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "x.wav"
        subprocess.run(["say", "-v", voice, "--file-format=WAVE", f"--data-format=LEI16@{SR}", "-o", str(out), text],
                       check=True)
        data, sr = sf.read(out, dtype="float32")
        assert sr == SR
        return data


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    gap = np.zeros(int(0.6 * SR), dtype=np.float32)
    parts, lines, t = [gap], [], len(gap) / SR
    for who, lang, text, translation in LINES:
        a = speak(VOICES[who], text)
        lines.append({"who": who, "start": round(t, 2), "end": round(t + len(a) / SR, 2),
                      "text": text, "language": lang, "translation": translation})
        parts += [a, gap]
        t += (len(a) + len(gap)) / SR
    sf.write(OUT / "conversation.wav", np.concatenate(parts), SR, subtype="PCM_16")
    sf.write(OUT / "enrol_dr_rao.wav", speak(VOICES[ENROL[0]], ENROL[1]), SR, subtype="PCM_16")
    meta = {
        "title": "Clinic visit (demo)",
        "registered": [{"who": "B", "name": "Dr Rao", "audio": "enrol_dr_rao.wav"}],
        "lines": lines,
        "insights": INSIGHTS,
    }
    (OUT / "demo.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    print(f"wrote {OUT} ({t:.1f} s, {len(lines)} lines)")


if __name__ == "__main__":
    main()
