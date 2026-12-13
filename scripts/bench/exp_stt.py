"""Words in noise: does cleaning the audio before speech-to-text help, when voiceprints keep the original?

For a fixed set of reference lines from the dev set (one speaker, no overlap, 4-10 s), each condition
(clean, noise5, babble5, hall) is sent to Sarvam as the app does (saaras, language auto-detected), these ways:
  raw        the audio as recorded
  lang       raw audio, with the line's true language given to Sarvam (how much is lost to wrong language guesses)
  pad300     raw audio with 0.3 s of context either side
  gtcrn      GTCRN denoiser (MIT, 0.5 MB, sherpa-onnx) on the whole file, then cut
  gtcrn50    half denoised, half original
Scored by character error rate against the human transcript. Every reply is cached in
results/exp_stt.json, so a rerun spends nothing.

  SARVAM_API_KEY=... $BENCH_DATA/.venv/bin/python exp_stt.py [--n 20]
"""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pyarrow.parquet as pq

import common
import systems
from app import audio, sarvam  # noqa: E402  (common puts backend/ on the path)

OUT = common.BENCH / "results" / "exp_stt.json"
CONDS = ["clean", "noise5", "babble5", "hall"]
FRONTS = {"raw": lambda x: x, "gtcrn": lambda x: systems.a1(x), "gtcrn50": lambda x: systems.a1(x, fe_mix=0.5),
          # not front-ends, but other ways to help the recogniser, on the raw audio:
          "lang": lambda x: x,    # tell Sarvam the language instead of letting it guess (upper bound: the true one)
          "pad300": lambda x: x}  # 0.3 s of context either side instead of 0.05 s
CODE = {"Hindi": "hi-IN", "Telugu": "te-IN"}


def norm(text: str) -> str:
    """Letters and digits only: glosses like (exactly), tags, punctuation and spaces don't count."""
    text = re.sub(r"\([^)]*\)|<[^>]*>|\[[^\]]*\]", "", text or "")
    text = unicodedata.normalize("NFC", text).lower()
    return "".join(ch for ch in text if unicodedata.category(ch)[0] in "LMN")


def cer(ref: str, hyp: str) -> float:
    r, h = norm(ref), norm(hyp)
    if not r:
        return 0.0
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev = cur
    return d[len(h)] / len(r)


def pick(n: int) -> list[dict]:
    """Up to n clean reference lines, alternating Hindi and Telugu samples from the dev set."""
    dev = set(common.sets()["dev"])
    by_lang: dict[str, list[dict]] = {}
    for lang in ("Hindi", "Telugu"):
        f = common.DATA / "diarbench" / lang / "test.parquet"
        rows = pq.read_table(f, columns=["sample_id", "annotated_transcript"]).to_pylist()
        for r in rows:
            if r["sample_id"] not in dev:
                continue
            segs = [s for s in r["annotated_transcript"] if common.is_speech(s["transcript"])]
            for s in segs:
                a, b = s["start_time"], s["end_time"]
                alone = all(o is s or o["end_time"] <= a - 0.2 or o["start_time"] >= b + 0.2 for o in segs)
                if alone and 4.0 <= b - a <= 10.0 and len(norm(s["transcript"])) >= 20:
                    by_lang.setdefault(lang, []).append({"sid": r["sample_id"], "lang": lang, "start": a, "end": b,
                                                         "ref": s["transcript"]})
    lines: list[dict] = []
    for lang, items in by_lang.items():
        per: dict[str, list[dict]] = {}
        for s in sorted(items, key=lambda s: (s["sid"], s["start"])):
            per.setdefault(s["sid"], []).append(s)
        chosen = []
        for rnd in range(3):  # spread over samples: first one line per sample, then a second, a third
            for sid in sorted(per):
                if rnd < len(per[sid]) and len(chosen) < n // 2:
                    chosen.append(per[sid][rnd])
        lines += chosen
    return lines


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20)
    args = ap.parse_args()
    lines = pick(args.n)
    done = json.loads(OUT.read_text()) if OUT.exists() else {}
    print(f"{len(lines)} lines, {sum(s['end'] - s['start'] for s in lines):.0f} s per variant, "
          f"{len(CONDS) * len(FRONTS)} variants")

    jobs = []
    for cond in CONDS:
        for fname, front in FRONTS.items():
            cache: dict[str, object] = {}
            for s in lines:
                key = f"{s['sid']}|{s['start']:.2f}|{cond}|{fname}"
                if key in done:
                    continue
                if s["sid"] not in cache:
                    cache[s["sid"]] = front(common.load_audio(s["sid"], cond))
                x = cache[s["sid"]]
                pad = 0.3 if fname == "pad300" else 0.05
                a, b = int(max(0, s["start"] - pad) * common.SR), int((s["end"] + pad) * common.SR)
                jobs.append((key, audio.to_bytes(x[a:b]), CODE[s["lang"]] if fname == "lang" else "unknown"))

    def run(job):
        key, wav, code = job
        try:
            text, lang = sarvam.transcribe(wav, code)
            return key, {"text": text, "lang": lang}
        except Exception as e:  # noqa: BLE001 - keep going; a failed line is reported, not hidden
            return key, {"error": str(e)[:200]}

    with ThreadPoolExecutor(3) as ex:
        for key, res in ex.map(run, jobs):
            if "error" not in res:
                done[key] = res
            else:
                print("failed:", key, res["error"])
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(done, ensure_ascii=False, indent=0))

    print(f"\n{'condition':9} {'front':8}  CER all   Hindi  Telugu  empty  wrong-lang  n")
    for cond in CONDS:
        for fname in FRONTS:
            rows = [(s, done.get(f"{s['sid']}|{s['start']:.2f}|{cond}|{fname}")) for s in lines]
            rows = [(s, r) for s, r in rows if r]
            if not rows:
                continue
            def mean(sel):
                v = [cer(s["ref"], r["text"]) for s, r in rows if sel(s)]
                return 100 * sum(v) / len(v) if v else float("nan")
            empty = sum(not r["text"] for _, r in rows)
            wrong = sum((r["lang"] or "")[:2] != {"Hindi": "hi", "Telugu": "te"}[s["lang"]] for s, r in rows)
            print(f"{cond:9} {fname:8}  {mean(lambda s: True):6.1f}  {mean(lambda s: s['lang'] == 'Hindi'):6.1f} "
                  f"{mean(lambda s: s['lang'] == 'Telugu'):6.1f}  {empty:5d}  {wrong:10d}  {len(rows)}")


if __name__ == "__main__":
    main()
