"""Six-language test (Tamil, Kannada, Marathi, Bengali, Gujarati, Malayalam) on real Indic DiarBench recordings.

Data: sarvamai/indic-diarbench (CC BY 4.0), https://huggingface.co/datasets/sarvamai/indic-diarbench
Everything downloaded goes to $BENCH_DATA/langtest (outside the repo). Results: docs/langtest.md.

  P=$BENCH_DATA/.venv/bin/python
  $P langtest.py pick      # read metadata columns remotely, choose 2 clips per language -> picks.json
  $P langtest.py fetch     # download only the chosen rows (audio + human turns + transcript)
  $P langtest.py sep       # score the app's own voice.diarize against the human turns (no Sarvam credit)
  $P langtest.py app       # upload each clip to the running app (spends Sarvam credit), save the results
  $P langtest.py words     # language detection, empty lines, WER / CER against the reference transcript
  $P langtest.py report    # print the tables and sample lines used in docs/langtest.md

The spoken-prompt round trip is in langtest_prompts.mjs (Node, because the matchers live in frontend/src/lang.js).
"""
from __future__ import annotations

import io
import json
import random
import re
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np
import requests
import soundfile as sf

import common

LT = common.DATA / "langtest"
LANGS = {"Tamil": "ta", "Kannada": "kn", "Marathi": "mr", "Bengali": "bn", "Gujarati": "gu", "Malayalam": "ml"}
REPO_ID = "sarvamai/indic-diarbench"
PARQUET = "https://huggingface.co/datasets/" + REPO_ID + "/resolve/main/{lang}/test-00000-of-00001.parquet"
ROWS = "https://datasets-server.huggingface.co/rows"
APP = "http://localhost:3080"
MIN_S, MAX_S = 75, 135  # keeps 12 clips under ~25 minutes of Sarvam audio
CUT_S = 120        # longer clips are cut to their first two minutes


def picks() -> list[dict]:
    return json.loads((LT / "picks.json").read_text())


# ---- pick -----------------------------------------------------------------

def cmd_pick() -> None:
    import fsspec
    import pyarrow.parquet as pq
    fs = fsspec.filesystem("https")
    (LT / "meta").mkdir(parents=True, exist_ok=True)
    rng = random.Random(11)
    chosen = []
    for lang in LANGS:
        mp = LT / "meta" / f"{lang}.json"
        if mp.exists():
            rows = json.loads(mp.read_text())
        else:
            rows, idx = [], 0
            with fs.open(PARQUET.format(lang=lang), block_size=2**20) as f:
                pf = pq.ParquetFile(f)
                for rg in range(pf.num_row_groups):
                    for r in pf.read_row_group(rg, columns=["sample_id", "recording_id", "dataset_type", "num_speakers",
                                                            "num_segments", "duration_seconds"]).to_pylist():
                        r["row_idx"], r["row_group"] = idx, rg
                        idx += 1
                        rows.append(r)
            mp.write_text(json.dumps(rows))
        ok = sorted((r for r in rows if MIN_S <= r["duration_seconds"] <= MAX_S and 2 <= r["num_speakers"] <= 5),
                    key=lambda r: r["sample_id"])
        rng.shuffle(ok)
        # one near-field clip and one harder clip (far field, else in the wild), from different source recordings
        got, recs = [], set()
        for kinds in (("Near field",), ("Far field", "In the wild")):
            for kind in kinds:
                c = next((r for r in ok if r["dataset_type"] == kind and r["recording_id"] not in recs), None)
                if c:
                    got.append(c)
                    recs.add(c["recording_id"])
                    break
        if len(got) < 2:  # nothing short enough: take a longer clip and keep its first CUT_S seconds
            longer = sorted((r for r in rows if MAX_S < r["duration_seconds"] <= 600 and 2 <= r["num_speakers"] <= 5),
                            key=lambda r: r["sample_id"])
            rng.shuffle(longer)
            have = {r["dataset_type"] for r in got}
            for kinds in (("Near field",), ("Far field", "In the wild")):
                if have & set(kinds):
                    continue
                c = next((r for k in kinds for r in longer if r["dataset_type"] == k and r["recording_id"] not in recs), None)
                if c:
                    got.append({**c, "cut": CUT_S})
                    recs.add(c["recording_id"])
        for r in got:
            chosen.append({**r, "language": lang, "code": LANGS[lang]})
            print(lang, r["sample_id"], r["dataset_type"], r["num_speakers"], "spk", round(r["duration_seconds"], 1), "s", "cut" if r.get("cut") else "")
    (LT / "picks.json").write_text(json.dumps(chosen, indent=1))
    print("total", round(sum(r["duration_seconds"] for r in chosen) / 60, 1), "min")


# ---- fetch ----------------------------------------------------------------

def cmd_fetch() -> None:
    from prepare import load_any
    out = LT / "clean"
    out.mkdir(parents=True, exist_ok=True)
    for p in picks():
        sid = p["sample_id"]
        if (out / f"{sid}.json").exists():
            continue
        for attempt in range(5):
            r = requests.get(ROWS, params={"dataset": REPO_ID, "config": p["language"], "split": "test",
                                           "offset": p["row_idx"], "length": 1}, timeout=120)
            if r.status_code == 200:
                break
            time.sleep(5 * (attempt + 1))
        r.raise_for_status()
        row = r.json()["rows"][0]["row"]
        assert row["sample_id"] == sid, (row["sample_id"], sid)
        raw = requests.get(row["audio"][0]["src"], timeout=300).content
        x = load_any(raw)
        turns = [{"start": round(s["start_time"], 3), "end": round(s["end_time"], 3), "speaker": s["speaker_id"],
                  "text": s["transcript"]}
                 for s in row["annotated_transcript"] if common.is_speech(s["transcript"]) and s["end_time"] > s["start_time"]]
        if p.get("cut"):  # keep whole turns only, end the audio at the last kept turn
            turns = [t for t in turns if t["end"] <= p["cut"]]
            x = x[:int(max(t["end"] for t in turns) * common.SR) + common.SR // 4]
        sf.write(out / f"{sid}.wav", x, common.SR)
        (out / f"{sid}.json").write_text(json.dumps({
            "sample_id": sid, "recording_id": row["recording_id"], "language": p["language"],
            "dataset_type": row["dataset_type"], "num_speakers": len({t["speaker"] for t in turns}),
            "duration": round(len(x) / common.SR, 2), "cut_from": row["duration_seconds"] if p.get("cut") else None,
            "turns": turns}, ensure_ascii=False))
        print(sid, row["dataset_type"], len({t["speaker"] for t in turns}), "spk", round(len(x) / common.SR, 1), "s", flush=True)


def meta(sid: str) -> dict:
    return json.loads((LT / "clean" / f"{sid}.json").read_text())


def audio(sid: str) -> np.ndarray:
    x, sr = sf.read(LT / "clean" / f"{sid}.wav", dtype="float32")
    assert sr == common.SR
    return x


# ---- sep: the app's own voice.diarize vs human turns ----------------------

def cmd_sep() -> None:
    import systems
    from score import score
    res = {}
    for p in picks():
        sid = p["sample_id"]
        m = meta(sid)
        ref = [(t["start"], t["end"], t["speaker"]) for t in m["turns"]]
        t0 = time.perf_counter()
        hyp = systems.SEGMENTERS["APP"](audio(sid))
        s = score(ref, hyp, m["duration"])
        res[sid] = {"n_ref": s.n_ref, "n_hyp": s.n_hyp, "DER": round(100 * s.der, 1), "miss": round(s.pct(s.miss), 1),
                    "fa": round(s.pct(s.fa), 1), "conf": round(s.pct(s.conf), 1), "wrong_name": round(s.pct(s.conf1), 1),
                    "ref_overlap_pct": round(100 * s.ov_ref / max(s.ref_speech, 1e-9), 1),
                    "seconds": round(time.perf_counter() - t0, 1)}
        print(f"{sid:14s} {m['dataset_type']:11s} ref {s.n_ref} hyp {s.n_hyp}  DER {res[sid]['DER']:5.1f}  miss {res[sid]['miss']:5.1f}"
              f"  fa {res[sid]['fa']:4.1f}  conf {res[sid]['conf']:5.1f}  wrong-name {res[sid]['wrong_name']:5.1f}", flush=True)
    (LT / "sep.json").write_text(json.dumps(res, indent=1))


# ---- app: upload to the running app ---------------------------------------

def cmd_app() -> None:
    out = LT / "app"
    out.mkdir(parents=True, exist_ok=True)
    s = requests.Session()
    for p in picks():
        sid = p["sample_id"]
        if (out / f"{sid}.json").exists():
            continue
        m = meta(sid)
        # the name only (13 Dec: asked for): no "Test:" before it and no id after it; the id is kept in the results
        title = f"{p['language']} {m['dataset_type'].lower()}"
        with open(LT / "clean" / f"{sid}.wav", "rb") as f:
            r = s.post(f"{APP}/api/recordings", files={"audio_file": (f"{sid}.wav", f, "audio/wav")}, data={"title": title},
                       timeout=600)
        r.raise_for_status()
        rid = r.json()["id"]
        t0 = time.time()
        while True:
            time.sleep(4)
            rec = s.get(f"{APP}/api/recordings/{rid}", timeout=60).json()
            if rec.get("status") in ("ready", "error", "failed") or time.time() - t0 > 900:
                break
        rec["_title"] = title
        rec["_wall_seconds"] = round(time.time() - t0, 1)
        (out / f"{sid}.json").write_text(json.dumps(rec, ensure_ascii=False))
        print(sid, "id", rid, rec.get("status"), "speakers", len(rec.get("speakers", [])), "segments",
              len(rec.get("segments", [])), rec["_wall_seconds"], "s", flush=True)


# ---- words ----------------------------------------------------------------

_TAG = re.compile(r"<[^>]*>|\[[^\]]*\]")
_GLOSS = re.compile(r"\(([^()]*)\)")  # DiarBench writes English words twice: native script, then "(English)"
SCRIPT = {"ta": "TAMIL", "kn": "KANNADA", "mr": "DEVANAGARI", "bn": "BENGALI", "gu": "GUJARATI", "ml": "MALAYALAM"}


def normalise(text: str, drop_gloss: bool = True) -> str:
    """Lower-case, drop tags like <noise>, drop the "(English)" gloss the reference adds after a transliterated
    word, drop punctuation and symbols, collapse spaces. Letters, combining marks and digits are kept."""
    t = _TAG.sub(" ", text or "")
    if drop_gloss:
        t = _GLOSS.sub(" ", t)
    t = unicodedata.normalize("NFC", t).lower()
    t = "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in t)
    return " ".join(t.split())


def edit_distance(a: list, b: list) -> int:
    if not a or not b:
        return len(a) + len(b)
    bb = np.array([hash(x) for x in b])
    prev = np.arange(len(b) + 1)
    for i, x in enumerate(a, 1):
        sub = prev[:-1] + (bb != hash(x))
        cur = np.minimum(prev[1:] + 1, sub)
        cur = np.concatenate(([i], cur))
        cur = np.minimum.accumulate(cur - np.arange(len(b) + 1)) + np.arange(len(b) + 1)  # insertions
        prev = cur
    return int(prev[-1])


def cmd_words() -> None:
    res = {}
    for p in picks():
        sid = p["sample_id"]
        code = p["code"]
        f = LT / "app" / f"{sid}.json"
        if not f.exists():
            continue
        rec = json.loads(f.read_text())
        m = meta(sid)
        segs = sorted(rec.get("segments", []), key=lambda s: s["start"])
        n = len(segs)
        empty = [s for s in segs if not (s.get("text") or "").strip() or (s.get("text") or "").strip() == "[unclear]"]
        langs: dict[str, int] = {}
        for s in segs:
            if s in empty:
                continue
            langs[s.get("language") or "none"] = langs.get(s.get("language") or "none", 0) + 1
        nonempty = n - len(empty)
        right = sum(v for k, v in langs.items() if (k or "").lower().startswith(code))
        # script check: share of letters written in the language's own script
        hyp_raw = " ".join((s.get("text") or "") for s in segs if s not in empty)
        letters = [c for c in hyp_raw if unicodedata.category(c)[0] == "L"]
        own = sum(1 for c in letters if SCRIPT[code] in unicodedata.name(c, ""))
        latin = sum(1 for c in letters if "LATIN" in unicodedata.name(c, ""))
        ref = normalise(" ".join(t["text"] for t in sorted(m["turns"], key=lambda t: t["start"])))
        hyp = normalise(hyp_raw, drop_gloss=False)
        wer = edit_distance(ref.split(), hyp.split()) / max(1, len(ref.split()))
        cer = edit_distance(list(ref.replace(" ", "")), list(hyp.replace(" ", ""))) / max(1, len(ref.replace(" ", "")))
        res[sid] = {"id": rec.get("id"), "title": rec.get("_title"), "status": rec.get("status"),
                    "speakers_found": len(rec.get("speakers", [])), "speaker_names": [s.get("name") or s.get("label") for s in rec.get("speakers", [])],
                    "true_speakers": m["num_speakers"], "lines": n, "empty_lines": len(empty),
                    "empty_pct": round(100 * len(empty) / max(1, n), 1), "lang_counts": langs,
                    "lang_right_pct": round(100 * right / max(1, nonempty), 1),
                    "own_script_pct": round(100 * own / max(1, len(letters)), 1),
                    "latin_pct": round(100 * latin / max(1, len(letters)), 1),
                    "ref_words": len(ref.split()), "hyp_words": len(hyp.split()),
                    "WER": round(100 * wer, 1), "CER": round(100 * cer, 1),
                    "snr_db": rec.get("snr_db"), "noisy": rec.get("noisy"), "duration": m["duration"],
                    "wall_seconds": rec.get("_wall_seconds")}
        r = res[sid]
        print(f"{sid:14s} id {r['id']} spk {r['speakers_found']}/{r['true_speakers']} lines {n} empty {r['empty_pct']}% "
              f"lang-right {r['lang_right_pct']}% {langs} WER {r['WER']} CER {r['CER']} own-script {r['own_script_pct']}%")
    (LT / "words.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))


def cmd_samples() -> None:
    """Print reference turns next to the WhoSaid lines that overlap them most (for the report)."""
    for p in picks():
        sid = p["sample_id"]
        f = LT / "app" / f"{sid}.json"
        if not f.exists():
            continue
        rec = json.loads(f.read_text())
        names = {s["id"]: (s.get("name") or s.get("label")) for s in rec.get("speakers", [])}
        m = meta(sid)
        turns = [t for t in m["turns"] if 3 <= t["end"] - t["start"] <= 12]
        print(f"\n## {sid} ({p['language']})")
        for t in turns[1:8]:
            hyp = [s for s in rec["segments"] if min(s["end"], t["end"]) - max(s["start"], t["start"]) > 0.5 * (s["end"] - s["start"])]
            print(f"REF [{t['start']:.1f}-{t['end']:.1f}] {t['speaker']}: {t['text']}")
            print("APP " + " | ".join(f"[{s['start']:.1f}-{s['end']:.1f}] {names.get(s.get('speaker_id'))} ({s.get('language')}): {s.get('text')}" for s in hyp))


def cmd_report() -> None:
    """Markdown tables and sample lines for docs/langtest.md (printed; the prose around them is written by hand)."""
    sep = json.loads((LT / "sep.json").read_text())
    words = json.loads((LT / "words.json").read_text())
    print("| Language | Clip | Kind | Length | App id | Speakers found / true | DER | Missed | False alarm | Confusion | Wrong name |"
          " Lines | Empty | Language right | WER | CER |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for p in picks():
        sid = p["sample_id"]
        m, s, w = meta(sid), sep[sid], words[sid]
        cut = f" (first {m['duration']:.0f} s of {m['cut_from']:.0f} s)" if m.get("cut_from") else ""
        print(f"| {p['language']} | {sid} | {m['dataset_type']} | {m['duration']:.0f} s{cut} | {w['id']} | "
              f"{w['speakers_found']} / {w['true_speakers']} | {s['DER']} | {s['miss']} | {s['fa']} | {s['conf']} | {s['wrong_name']} | "
              f"{w['lines']} | {w['empty_pct']}% | {w['lang_right_pct']}% | {w['WER']} | {w['CER']} |")
    print()
    for p in picks():
        sid = p["sample_id"]
        rec = json.loads((LT / "app" / f"{sid}.json").read_text())
        names = {s["id"]: s["label"] for s in rec["speakers"]}
        turns = meta(sid)["turns"]
        print(f"\n**{p['language']} — {sid}**\n")
        n = 0
        for s in rec["segments"]:
            if not 3 <= s["end"] - s["start"] <= 11:
                continue
            ref = [t for t in turns if s["start"] - 0.3 <= (t["start"] + t["end"]) / 2 <= s["end"] + 0.3]
            if not ref or len({t["speaker"] for t in ref}) > 1:
                continue
            print(f"- {s['start']:.1f}-{s['end']:.1f} s  \n  Reference ({ref[0]['speaker']}): {' '.join(t['text'] for t in ref)}  \n"
                  f"  WhoSaid ({names[s['speaker_id']]}, {s['language']}): {s['text']}")
            n += 1
            if n == 3:
                break


if __name__ == "__main__":
    {"pick": cmd_pick, "fetch": cmd_fetch, "sep": cmd_sep, "app": cmd_app, "words": cmd_words,
     "samples": cmd_samples, "report": cmd_report}[sys.argv[1]]()
