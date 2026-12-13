"""Checks for the visit report (backend/app/report.py): no key, no network, no model.

What is tested is the part that decides what may be shown: reading numbers out of a line, tying each item to
its line by its quote, and setting aside what the line does not bear out. The clinic demo's bundled report goes
through the same check and must come out whole.

    docker run --rm -v "$PWD/backend/app:/app/app:ro" -v "$PWD/backend/demo:/app/demo:ro" \
        -v "$PWD/scripts:/app/scripts:ro" whosaid:latest python /app/scripts/report_test.py

--live <recording id> also asks the configured model for a report of that recording in a running app's database
(spends a little credit; run it inside the app's container so DATA_DIR and the keys are the app's).
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def find_backend() -> Path:
    for p in (HERE.parent / "backend", Path("/app/backend"), Path("/app")):
        if (p / "app" / "report.py").exists():
            return p
    sys.exit("can't find the backend (app/report.py)")


def main() -> int:
    live = int(sys.argv[sys.argv.index("--live") + 1]) if "--live" in sys.argv else None
    if live is None:
        os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="report-"))
        os.environ["SARVAM_API_KEY"] = os.environ["ANTHROPIC_API_KEY"] = ""
    backend = find_backend()
    sys.path.insert(0, str(backend))
    from app import report

    if live is not None:
        out = report.generate(live, ai=True)
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return 1 if out.get("error") else 0

    fails: list[str] = []

    def expect(name: str, got, want) -> None:
        if got != want:
            fails.append(f"{name}: got {got!r}, wanted {want!r}")

    # ---- numbers, as spoken ------------------------------------------------------------------------------------
    spoken = {
        "Morning mein two hundred ten thi": {210},
        "दिन में दो टैबलेट, एक सुबह और एक रात को": {2, 1},
        "रोज़ बीस मिनट चलना है": {20},
        "शुगर तीन सौ से ऊपर जाए": {300},
        "Paracetamol 650 din mein teen baar": {650, 3},
        "six fifty wali goli, din mein do baar": {6, 50, 650, 2},
        "पाँच सौ एम जी, पंद्रह दिन तक": {500, 15},
        "ढाई सौ एम एल": {250},
        "साढ़े तीन बजे आइए": {3.5},
        "రెండు మాత్రలు, రోజుకు మూడుసార్లు, పది రోజులు": {2, 3, 10},
        "ఇరవై ఒకటి రోజులు": {21},
        "Ninna raatri nooru rendu vachindi, moodu rojula nunchi": {102, 3},
        "జ్వరం నూట నాలుగు దాటితే వెంటనే తీసుకురండి": {104},
        "షుగర్ రెండొందలు దాటింది, పదిహేను రోజులు": {200, 15},
        "BP १४० over ९० था": {140, 90},
        "one thousand five hundred steps": {1500},
        "ninety nine point five": {99, 5},
        "no numbers here at all": set(),
    }
    for text, want in spoken.items():
        expect(f"numbers(spoken) {text!r}", report.numbers(text, spoken=True), {float(x) for x in want})
    written = {
        "2 tablets a day: 1 after breakfast and 1 after dinner": {2, 1},
        "[S12] should walk for 20 minutes; no one else needs to": {20},
        "Paracetamol 650, three times a day for 5 days": {650, 3, 5},
        "A 20-minute walk and 500mg after food": {20, 500},
    }
    for text, want in written.items():
        expect(f"numbers(written) {text!r}", report.numbers(text, spoken=False), {float(x) for x in want})

    # ---- the demo's own report comes through whole (a real doctor visit in English) ----------------------------
    demo_meta = json.loads((backend / "demo" / "demo.json").read_text(encoding="utf-8"))
    dlines = [{"id": 200 + i, "start": ln["start"], "end": ln["end"], "text": ln["text"], "translation": None,
               "speaker_id": {"A": 1, "B": 2}[ln["who"]], "label": ln["who"]} for i, ln in enumerate(demo_meta["lines"])]
    drep = json.loads(json.dumps(demo_meta["report"], ensure_ascii=False).replace("[A]", "[S1]").replace("[B]", "[S2]"))
    for key, items in drep.items():
        if isinstance(items, list) and key != "people":
            for it in items:
                at = it.pop("line_at")
                it["line_id"] = next(ln["id"] for ln in dlines if ln["start"] <= at <= ln["end"] and ln["end"] - ln["start"] > 2)
    dkept = report.check(copy.deepcopy(drep), dlines)
    expect("the demo: dropped", dkept["dropped"], 0)
    expect("the demo: not confirmed", dkept["not_confirmed"], [])
    for sec in (*report.SECTIONS, "medicines"):
        expect(f"the demo: {sec} kept", len(dkept[sec]), len(drep[sec]))
    expect("the demo: people", [p["role"] for p in dkept["people"]], ["doctor", "patient"])
    expect("the demo: medicines named", [m["name"] for m in dkept["medicines"]], ["Ibuprofen", "Naproxen", "Paracetamol or Codeine"])
    expect("the demo: reads as a clinic visit", report.looks_clinical(dlines), True)

    # ---- a Hindi-English clinic visit (text only, scripts/report_fixture.json) comes through whole ---------------
    meta = json.loads((Path(__file__).resolve().parent / "report_fixture.json").read_text(encoding="utf-8"))
    sid = {"A": 1, "B": 2, "C": 3}
    lines = [{"id": 100 + i, "start": ln["start"], "end": ln["end"], "text": ln["text"],
              "translation": ln["translation"], "speaker_id": sid[ln["who"]], "label": ln["who"]}
             for i, ln in enumerate(meta["lines"])]

    def loaded(rep: dict) -> dict:
        """What demo.report does for a loaded copy: letters to tags, line_at to a line id."""
        rep = json.loads(json.dumps(rep, ensure_ascii=False).replace("[A]", "[S1]").replace("[B]", "[S2]").replace("[C]", "[S3]"))
        for key, items in rep.items():
            if isinstance(items, list) and key != "people":
                for it in items:
                    at = it.pop("line_at")
                    it["line_id"] = next(ln["id"] for ln in lines if ln["start"] <= at <= ln["end"])
        return rep

    bundled = loaded(meta["report"])
    kept = report.check(copy.deepcopy(bundled), lines)
    expect("demo: dropped", kept["dropped"], 0)
    expect("demo: not confirmed", kept["not_confirmed"], [])
    for sec in (*report.SECTIONS, "medicines"):
        expect(f"demo: {sec} kept", len(kept[sec]), len(bundled[sec]))
    expect("demo: people", [p["role"] for p in kept["people"]], ["doctor", "patient", "family"])
    expect("demo: reads as a clinic visit", report.looks_clinical(lines), True)

    # The same report without the English beside the lines (a recording nobody has translated yet).
    bare = [{**ln, "translation": None} for ln in lines]
    kept = report.check(copy.deepcopy(bundled), bare)
    expect("demo, no English: dropped", kept["dropped"], 0)
    expect("demo, no English: not confirmed", kept["not_confirmed"], [])

    # ---- what the line does not bear out is not shown ----------------------------------------------------------------
    def tampered(change) -> dict:
        rep = copy.deepcopy(bundled)
        change(rep)
        return report.check(rep, lines)

    k = tampered(lambda r: r["medicines"][0].update(dose="3 tablets a day"))
    expect("wrong dose: medicine not shown", k["medicines"], [])
    expect("wrong dose: the person's words listed instead", [(n["why"], n["line_id"]) for n in k["not_confirmed"]],
           [("number", 103)])

    k = tampered(lambda r: r["medicines"][0].update(name="Metformin"))
    expect("a medicine name nobody said: not shown", k["medicines"], [])
    expect("a medicine name nobody said: why", [n["why"] for n in k["not_confirmed"]], ["name"])

    k = tampered(lambda r: r["medicines"][0].update(name="tablet"))
    expect("'tablet' is not a name", [m["name"] for m in k["medicines"]], [""])

    k = tampered(lambda r: r["warning_signs"][0].update(text="Call at once if the sugar goes above 250."))
    expect("wrong reading: warning not shown", k["warning_signs"], [])

    k = tampered(lambda r: r["advice"].append({"text": "Stop taking salt.", "line_id": 105, "quote": "namak bilkul band"}))
    expect("an item whose quote is nowhere: dropped", (len(k["advice"]), k["dropped"]), (1, 1))

    k = tampered(lambda r: r["tests"][0].update(line_id=100))   # the wrong line named, the right words quoted
    expect("wrong line id, right quote: put on its line", [t["line_id"] for t in k["tests"]], [105, 107])

    k = tampered(lambda r: r["reason"][0].update(text="S3's sugar was 210 this morning."))
    expect("a bare tag gets its brackets", k["reason"][0]["text"], "[S3]'s sugar was 210 this morning.")

    k = tampered(lambda r: r["people"].append({"speaker": "[S9]", "role": "nurse"}))
    expect("a speaker who is not in the recording", len(k["people"]), 3)

    # A real medicine name, said in Devanagari, written by the model in Latin letters.
    med_lines = [{"id": 1, "start": 0, "end": 4, "speaker_id": 1, "label": "Dr",
                  "text": "पैरासिटामोल छह सौ पचास दिन में तीन बार, पाँच दिन तक", "translation": None}]
    med = {"visit": "x", "people": [], "medicines": [{"name": "Paracetamol", "dose": "650", "when": "3 times a day",
           "how_long": "5 days", "line_id": 1, "quote": "पैरासिटामोल छह सौ पचास दिन में तीन बार"}]}
    k = report.check(copy.deepcopy(med), med_lines)
    expect("a name across scripts", [m["name"] for m in k["medicines"]], ["Paracetamol"])
    med["medicines"][0]["how_long"] = "7 days"
    k = report.check(copy.deepcopy(med), med_lines)
    expect("a name across scripts, wrong days", (k["medicines"], [n["why"] for n in k["not_confirmed"]]), ([], ["number"]))

    # A line in a script whose number words are not read, with no English: kept, and marked as not checked.
    ta_lines = [{"id": 1, "start": 0, "end": 4, "speaker_id": 1, "label": "Dr",
                 "text": "தினமும் இரண்டு மாத்திரை சாப்பிடுங்கள்", "translation": None}]
    ta = {"visit": "x", "people": [], "advice": [{"text": "Take 2 tablets every day.", "line_id": 1,
                                                   "quote": "இரண்டு மாத்திரை சாப்பிடுங்கள்"}]}
    k = report.check(copy.deepcopy(ta), ta_lines)
    expect("Tamil, no English: kept and marked", [a.get("numbers_unchecked") for a in k["advice"]], [True])
    k = report.check(copy.deepcopy(ta), [{**ta_lines[0], "translation": "Take three tablets every day."}])
    expect("Tamil with English that says otherwise", (k["advice"], [n["why"] for n in k["not_confirmed"]]), ([], ["number"]))

    # ---- which conversations get the report offered in a card --------------------------------------------------------
    def talk(*texts: str) -> list[dict]:
        return [{"text": t, "translation": None} for t in texts]

    offers = [
        (talk("Painting ke liye 600 rupaye roz dunga", "Nahi, 700 chahiye", "Theek hai, 650. Monday se shuru"), False),
        (talk("Kal doctor ke paas gaya tha", "Accha? Chalo, cricket dekhte hain"), False),
        (talk("Sir, the test is on Friday and the report is due on Monday", "Okay, I will submit it"), False),
        (talk("డాక్టర్ గారు, నిన్నటి నుంచి జ్వరం ఉంది", "ఈ మాత్రలు రోజుకు రెండుసార్లు వేసుకోండి"), True),
        (talk("Bukhar teen din se hai", "Yeh goli din mein do baar, aur khansi ka syrup raat ko"), True),
        (talk("The doctor said my blood pressure is high", "Did he change the tablets?"), True),
    ]
    for lines_, want in offers:
        expect(f"looks_clinical {lines_[0]['text']!r}", report.looks_clinical(lines_), want)

    for f in fails:
        print("FAIL", f)
    total = len(spoken) + len(written) + 30
    print(f"{'FAILED' if fails else 'ok'}: {len(fails)} of about {total} checks failed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
