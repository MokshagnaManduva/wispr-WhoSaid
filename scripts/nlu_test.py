"""Accuracy test for understanding what was said (backend/app/nlu.py, POST /api/understand).

Reads scripts/nlu_corpus.json (utterance x context -> expected intent and slots) and reports accuracy per group,
latency and every miss. Old-style cases (ctx legacy_*) go through the real endpoint with FastAPI's TestClient.

    # rules only (no key needed, no calls):
    docker run --rm -v "$PWD/backend/app:/app/app:ro" -v "$PWD/scripts:/app/scripts:ro" whosaid:latest \
        python /app/scripts/nlu_test.py --rules-only
    # with the model (spends credit; replies cached on disk by request so reruns are free):
    docker run --rm --env-file .env -v "$PWD/backend/app:/app/app:ro" -v "$PWD/scripts:/app/scripts:ro" \
        -v /some/cache:/cache whosaid:latest python /app/scripts/nlu_test.py --cache /cache --max-calls 150

--max-calls stops before the model is asked more than that many times (cached replies are free). A 402 (no
credit) stops the run at once. --group / --grep pick cases; --out writes every result as JSON.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def find_backend() -> Path:
    for p in (HERE.parent / "backend", Path("/app/backend"), Path("/app")):
        if (p / "app" / "nlu.py").exists():
            return p
    sys.exit("can't find the backend (app/nlu.py)")


class Budget(BaseException):   # passes through the app's own error handling
    pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rules-only", action="store_true", help="never ask the model")
    ap.add_argument("--cache", default="", help="folder for cached model replies")
    ap.add_argument("--max-calls", type=int, default=150, help="most real model calls in this run")
    ap.add_argument("--group", default="", help="only cases of these groups (comma separated)")
    ap.add_argument("--grep", default="", help="only cases whose text contains this")
    ap.add_argument("--out", default="", help="write all results here as JSON")
    ap.add_argument("--corpus", default=str(HERE / "nlu_corpus.json"))
    ap.add_argument("--self-check", action="store_true",
                    help="check the model path with a fake model (no key, no calls): retries, checks, fallbacks")
    args = ap.parse_args()
    if args.self_check:
        return self_check()

    os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="nlu-"))
    if args.rules_only:
        os.environ["SARVAM_API_KEY"] = ""
        os.environ["ANTHROPIC_API_KEY"] = ""
    sys.path.insert(0, str(find_backend()))
    from app import config, nlu  # noqa: E402

    real_calls: list[float] = []      # seconds per real model call
    cached_calls = 0
    stats = {"calls": 0, "stopped": ""}
    cache_dir = Path(args.cache) if args.cache else None
    if cache_dir:
        cache_dir.mkdir(parents=True, exist_ok=True)
    seen: dict[str, int] = {}          # attempts per request, within one utterance

    real_once = nlu.model_once

    def cached_once(system: str, user: str, timeout: float):
        nonlocal cached_calls
        attempt = seen.get(user, 0) + 1
        seen[user] = attempt
        key = nlu.cache_key(system, user, attempt)
        f = cache_dir / f"{key}.json" if cache_dir else None
        if f and f.exists():
            cached_calls += 1
            data = json.loads(f.read_text())
            real_calls_cached.append(data.get("s", 0.0))
            return data["reply"]
        if stats["stopped"]:
            raise Budget(stats["stopped"])
        if stats["calls"] >= args.max_calls:
            stats["stopped"] = f"call budget of {args.max_calls} reached"
            raise Budget(stats["stopped"])
        stats["calls"] += 1
        nlu.last_error.clear()
        t = time.monotonic()
        reply = real_once(system, user, timeout)
        s = time.monotonic() - t
        real_calls.append(s)
        if nlu.last_error.get("status") == 402:
            stats["stopped"] = "HTTP 402 from the model: no credit. Stopped using the key."
            raise Budget(stats["stopped"])
        if f and (reply is not None or not nlu.last_error):
            f.write_text(json.dumps({"reply": reply, "s": round(s, 3), "user": user}, ensure_ascii=False))
        return reply

    real_calls_cached: list[float] = []
    nlu.model_once = cached_once

    corpus = json.loads(Path(args.corpus).read_text())
    ctxs, cases = corpus["contexts"], corpus["cases"]
    groups = set(args.group.split(",")) if args.group else None
    cases = [c for c in cases if (not groups or c["g"] in groups) and args.grep in c["text"]]

    client = None
    if any(c["ctx"].startswith("legacy") for c in cases):
        from fastapi.testclient import TestClient
        from app.main import app
        client = TestClient(app)

    mode = "rules only" if args.rules_only or not nlu.provider() else f"rules + model ({nlu.provider()})"
    print(f"{len(cases)} cases, {mode}, timeout {config.NLU_TIMEOUT} s\n")

    results = []
    for c in cases:
        body = dict(ctxs[c["ctx"]])
        body["text"] = c["text"]
        for k in ("english", "alternatives"):
            if k in c:
                body[k] = c[k]
        seen.clear()
        t = time.monotonic()
        try:
            if c["ctx"].startswith("legacy"):
                r = client.post("/api/understand", json=body)
                got = r.json() if r.status_code == 200 else {"intent": f"HTTP {r.status_code}"}
            else:
                got = nlu.understand(body)
        except Budget as e:
            print(f"STOPPED: {e}")
            break
        ms = (time.monotonic() - t) * 1000
        ok, why = check(c, got, nlu)
        results.append({"case": c, "got": got, "ok": ok, "why": why, "ms": ms})

    report(results, real_calls, real_calls_cached, stats, cached_calls)
    if args.out:
        Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=1))
    return 0 if all(r["ok"] for r in results) else 1


def self_check() -> int:
    """The model path with a fake model: what happens to good, empty, partial, invented and refused replies."""
    os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="nlu-"))
    os.environ["SARVAM_API_KEY"] = ""
    os.environ["ANTHROPIC_API_KEY"] = ""
    sys.path.insert(0, str(find_backend()))
    from app import nlu  # noqa: E402

    replies: list = []
    calls = {"n": 0}
    sarvam_state = {"v": "unknown"}     # stands in for sarvam.state(): a 402 notes "refused" there
    nlu.sarvam.state = lambda: (sarvam_state["v"], "")
    nlu.sarvam.probe_soon = lambda: None

    def fake(system, user, timeout):
        calls["n"] += 1
        r = replies.pop(0) if replies else None
        if isinstance(r, Exception):
            raise r
        if r == "402":
            nlu.last_error.update(status=402, message="insufficient_quota_error")
            sarvam_state["v"] = "refused"
            return None
        if r == "slow":
            time.sleep(timeout + 0.05)
            return None
        return r

    nlu.provider = lambda: "sarvam"
    nlu.model_once = fake
    name_ctx = {"screen": "name", "expect": "name", "asked": "Who is this?", "speakers": ["Speaker 1", "Speaker 2"],
                "people": []}
    res_ctx = {"screen": "results", "expect": "any", "speakers": ["Speaker 1", "Dr Rao", "Speaker 2"],
               "people": ["Dr Rao", "Priya"]}
    trigger = "దస్ వుడ్ బీ మోక్షగ్న"
    checks = [
        ("good reply is used", name_ctx, trigger,
         [{"said": "That would be Mokshagna", "english": "That would be Mokshagna", "intent": "name",
           "name": "Mokshagna"}], {"intent": "name", "name": "Mokshagna", "source": "sarvam"}, 1),
        ("an invented name is dropped", name_ctx, trigger,
         [{"said": "That would be Suresh", "intent": "name", "name": "Suresh"}], {"intent": "unknown"}, 1),
        ("empty reply: asked once more", name_ctx, trigger,
         [{}, {"said": "That would be Mokshagna", "intent": "name", "name": "mokshagna"}],
         {"intent": "name", "name": "Mokshagna"}, 2),
        ("two bad replies: the rules' guess", name_ctx, trigger, [{"intent": "dance"}, None],
         {"intent": "name", "name": "Mokshagna", "source": "rules"}, 2),
        ("an answer of dots becomes the heard question", res_ctx, "doctor ne kitni goliyan boli",
         [{"said": "...", "intent": "ask", "question": "...", "scope": "this"}],
         {"intent": "ask", "question": "doctor ne kitni goliyan boli", "scope": "this"}, 1),
        ("model 'start' on the recording screen is not start", {"screen": "record", "expect": "any"},
         "could you begin taking this down", [{"said": "x", "intent": "start"}], {"intent": "unknown"}, 1),
        ("model 'stop' on a conversation is pause", res_ctx, "could you hold it there",
         [{"said": "x", "intent": "stop"}], {"intent": "pause"}, 1),
        ("voices said loosely map to their labels", res_ctx, "speaker to and doctor rao is one guy",
         [{"said": "x", "intent": "merge", "a": "speaker to", "b": "Dr. Rao"}],
         {"intent": "merge", "a": "Speaker 2", "b": "Dr Rao"}, 1),
        ("scope comes from the screen when missing", {"screen": "home", "expect": "any"},
         "the rent thing what happened", [{"said": "x", "intent": "ask", "question": "the rent thing"}],
         {"intent": "ask", "scope": "all"}, 1),
        ("old callers never get a new intent", {"expect": "command"}, "how many tablets in total",
         [{"said": "x", "intent": "ask", "question": "how many tablets"}], {"intent": "unknown"}, 1),
        ("a slow model gives way to the rules in time", res_ctx, "what did the doctor say", ["slow", "slow"],
         {"intent": "ask", "source": "rules"}, None),
        ("402: rules at once", res_ctx, "where was the rent discussed", ["402"],
         {"intent": "ask", "source": "rules"}, 1),
        ("after a 402 the model is not asked", res_ctx, "where was the fee discussed", [],
         {"intent": "ask", "source": "rules"}, 0),
        ("credit back (state ok): the model is asked again", res_ctx, "where was the fee discussed",
         ["ok", {"said": "x", "intent": "ask", "question": "where was the fee discussed"}],
         {"intent": "ask", "source": "sarvam"}, 1),
    ]
    from app import config
    config.NLU_TIMEOUT = 1.0
    bad = 0
    for title, ctx, text, rs, want, n_calls in checks:
        rs = list(rs)
        if rs[:1] == ["ok"]:
            sarvam_state["v"] = "ok"
            rs = rs[1:]
        replies[:] = rs
        calls["n"] = 0
        t = time.monotonic()
        got = nlu.understand({**ctx, "text": text})
        took = time.monotonic() - t
        ok = all(str(got.get(k)).lower() == str(v).lower() for k, v in want.items())
        ok = ok and (n_calls is None or calls["n"] == n_calls) and took < config.NLU_TIMEOUT + 0.5
        bad += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {title}: {json.dumps({k: got[k] for k in want}, ensure_ascii=False)}"
              f", {calls['n']} call(s), {took:.2f} s")
    print(f"\n{len(checks) - bad} of {len(checks)} self-checks passed")
    return 1 if bad else 0


def _eq(a: str, b) -> bool:
    opts = b if isinstance(b, list) else [b]
    return any((a or "").strip().lower() == (o or "").strip().lower() for o in opts)


def check(c: dict, got: dict, nlu) -> tuple[bool, str]:
    want = c["want"] if isinstance(c["want"], list) else [c["want"]]
    if got.get("intent") not in want:
        return False, f"intent {got.get('intent')!r}, wanted {'/'.join(want)}"
    if got.get("intent") == "merge" and "a" in c and "b" in c:
        if not ({got.get("a", "").lower(), got.get("b", "").lower()} == {c["a"].lower(), c["b"].lower()}):
            return False, f"merge {got.get('a')!r} + {got.get('b')!r}, wanted {c['a']!r} + {c['b']!r}"
    else:
        for k in ("a", "b"):
            if k in c and not _eq(got.get(k, ""), c[k]):
                return False, f"{k} {got.get(k)!r}, wanted {c[k]!r}"
    for k in ("name", "to", "scope"):
        if k in c and not _eq(got.get(k, ""), c[k]):
            return False, f"{k} {got.get(k)!r}, wanted {c[k]!r}"
    if "denied" in c and bool(got.get("denied")) != c["denied"]:
        return False, f"denied {got.get('denied')!r}, wanted {c['denied']!r}"
    return True, ""


def pct(n: int, d: int) -> str:
    return f"{100 * n / d:5.1f}%" if d else "   - "


def report(results, real_calls, cached_lat, stats, cached_calls) -> None:
    by_group: dict[str, list] = {}
    for r in results:
        by_group.setdefault(r["case"]["g"], []).append(r)
    print(f"{'group':<10} {'cases':>5} {'right':>6} {'intent':>7} {'by rules':>9}")
    tot = tot_ok = tot_int = tot_rules = 0
    for g, rs in by_group.items():
        n = len(rs)
        ok = sum(r["ok"] for r in rs)
        intent_ok = sum(r["ok"] or r["why"].startswith(("name", "a ", "b ", "to", "scope", "denied", "merge"))
                        for r in rs)
        rules = sum(r["got"].get("source") == "rules" for r in rs)
        print(f"{g:<10} {n:>5} {pct(ok, n):>6} {pct(intent_ok, n):>7} {rules:>9}")
        tot += n
        tot_ok += ok
        tot_int += intent_ok
        tot_rules += rules
    print(f"{'all':<10} {tot:>5} {pct(tot_ok, tot):>6} {pct(tot_int, tot):>7} {tot_rules:>9}")
    print("\n'right' = intent and every slot; 'intent' = intent only; 'by rules' = answered without the model")

    rule_ms = [r["ms"] for r in results if r["got"].get("source") == "rules"]
    model_s = real_calls + cached_lat
    if rule_ms:
        print(f"\nrules: median {statistics.median(rule_ms):.1f} ms, p95 {p95(rule_ms):.1f} ms")
    if model_s:
        print(f"model call: median {statistics.median(model_s):.2f} s, p95 {p95(model_s):.2f} s, "
              f"max {max(model_s):.2f} s over {len(model_s)} calls (measured when first made)")
    print(f"model calls this run: {stats['calls']} real, {cached_calls} from the cache")
    if stats["stopped"]:
        print(f"STOPPED: {stats['stopped']}")

    misses = [r for r in results if not r["ok"]]
    if misses:
        print(f"\n{len(misses)} misses:")
        for r in misses:
            c, got = r["case"], r["got"]
            slots = {k: got.get(k) for k in ("name", "a", "b", "to", "scope", "denied") if got.get(k)}
            print(f"  [{c['g']}/{c['ctx']}] {c['text']!r}: {r['why']} (source {got.get('source')}, "
                  f"said {got.get('said')!r}, {slots})")


def p95(xs: list[float]) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(0.95 * (len(xs) - 1))))]


if __name__ == "__main__":
    sys.exit(main())
