"""Checks for names people give themselves in a conversation (backend/app/intros.py): rules only, no key, no
network. scripts/intros_corpus.json holds short transcripts with the name each speaker should get ({} = nobody).

    docker run --rm -v "$PWD/backend/app:/app/app:ro" -v "$PWD/scripts:/app/scripts:ro" whosaid:latest \
        python /app/scripts/intros_test.py            # add -v to list every miss in full
"""
from __future__ import annotations

import collections
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="intros-"))
    os.environ["SARVAM_API_KEY"] = os.environ["ANTHROPIC_API_KEY"] = ""
    for p in (HERE.parent / "backend", Path("/app/backend"), Path("/app")):
        if (p / "app" / "intros.py").exists():
            sys.path.insert(0, str(p))
            break
    from app import intros, nlu

    cases = json.loads((HERE / "intros_corpus.json").read_text(encoding="utf-8"))["cases"]
    tally = collections.defaultdict(lambda: [0, 0])
    wrong_name, missed, misses = 0, 0, []
    for c in cases:
        lines = [{"id": i + 1, "speaker_id": ln["s"], "start": i * 4.0, "end": i * 4.0 + 3.0, "text": ln["text"],
                  "translation": ln.get("translation")} for i, ln in enumerate(c["lines"])]
        got = {str(f["speaker_id"]): f["name"] for f in intros.settle(intros.find(lines, []))}
        want = c["want"]
        same = set(got) == set(want) and all(intros._same(got[k], want[k]) for k in want)
        tally[c["g"]][0] += 1
        tally[c["g"]][1] += same
        if not same:
            # a name put on someone who should have none, or a different name: the kind of miss that matters most
            bad = any(k not in want or not intros._same(v, want[k]) for k, v in got.items())
            wrong_name += bad
            missed += not bad
            misses.append(("WRONG NAME" if bad else "missed", c["g"], want, got, " / ".join(f"{ln['s']}: {ln['text']}" for ln in c["lines"])))
    print(f"{'group':10} cases right")
    for g, (n, ok) in tally.items():
        print(f"{g:10} {n:5} {ok:5}")
    total = sum(n for n, _ in tally.values())
    right = sum(ok for _, ok in tally.values())
    print(f"{'all':10} {total:5} {right:5}  ({100 * right / total:.1f}%)  |  a name that should not be there: {wrong_name}  |  a name not picked up: {missed}")
    for kind, g, want, got, text in misses:
        print(f"  {kind} [{g}] wanted {want} got {got}: {text if '-v' in sys.argv else text[:150]}")
    return 1 if wrong_name else 0


if __name__ == "__main__":
    sys.exit(main())
