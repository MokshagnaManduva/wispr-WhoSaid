"""What happens to a recording when Sarvam misbehaves in each way event Wi-Fi or an empty balance can cause.

A fake Sarvam on 127.0.0.1 plays each failure (no credit, wrong key, a Wi-Fi sign-in page, rate limits, server
errors, clips turned away, a connection that never answers, Wi-Fi that passes no traffic, dying mid-recording),
and each time 30 s of Hindi must come out ready, quickly, with words written on this computer. No real key and
no real network use. Needs the offline speech models (backend/get_stt_models.py). About 90 seconds.

    docker compose run --rm -v ./scripts:/app/scripts whosaid python /app/scripts/sarvam_failures.py
"""
import io
import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.environ["SARVAM_API_KEY"] = "sk_test_not_a_real_key"
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["SARVAM_BASE_URL"] = "http://127.0.0.1:9999"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="whosaid-failures-")
os.environ["RATE_LIMIT_SCALE"] = "0"
here = Path(__file__).resolve().parent
sys.path.insert(0, next((str(c) for c in (here.parent / "backend", here.parent, Path("/app"))
                         if (c / "app" / "main.py").exists()), "/app"))

MODE = {"m": "ok", "hits": 0}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, status, body, ctype="application/json", headers=None):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(n)
        MODE["hits"] += 1
        m = MODE["m"]
        err = lambda code, msg: json.dumps({"error": {"code": code, "message": msg}})  # noqa: E731
        if m == "402":
            return self._send(402, err("insufficient_quota_error", "No credits available."))
        if m == "403":
            return self._send(403, err("invalid_api_key_error", "Invalid API key."))
        if m == "429":
            return self._send(429, err("rate_limit_exceeded_error", "Too many requests."), headers={"Retry-After": "1"})
        if m == "500":
            return self._send(500, err("internal_server_error", "boom"))
        if m == "400":
            return self._send(400, err("invalid_request_error", "model not found"))
        if m == "html":
            return self._send(200, "<html><body>Sign in to Venue-WiFi</body></html>", "text/html")
        if m == "hang":
            time.sleep(120)
            return
        if m == "ok_then_500" and MODE["hits"] > 4:
            return self._send(500, err("internal_server_error", "boom"))
        if self.path.endswith("/speech-to-text"):
            return self._send(200, json.dumps({"transcript": "ठीक है", "language_code": "hi-IN"}))
        if self.path.endswith("/translate"):
            return self._send(200, json.dumps({"translated_text": "okay"}))
        return self._send(200, json.dumps({"choices": [{"message": {"content": "{}"}}]}))


srv = ThreadingHTTPServer(("127.0.0.1", 9999), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()

from fastapi.testclient import TestClient  # noqa: E402

from app import audio, config, main, sarvam  # noqa: E402

sarvam.BACKOFF = 0.2   # don't sit through real backoff in the test
ok_all = True


def check(name, ok, detail=""):
    global ok_all
    ok_all &= bool(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}  ({detail})", flush=True)


def record(client, mode, base=None, stt_timeout=None, seconds=30.0):
    MODE.update(m=mode, hits=0)
    config.SARVAM_BASE_URL = base or "http://127.0.0.1:9999"
    sarvam.STT_TIMEOUT = stt_timeout or 25.0
    sarvam._mark_up()
    samples = audio.load(config.DEMO_DIR / "samples" / "hindi_093.wav")
    a, b = int(3.0 * audio.SR), int((3.0 + seconds) * audio.SR)
    t = time.monotonic()
    r = client.post("/api/recordings", data={"title": f"Sarvam {mode}"},
                    files={"audio_file": ("hindi.wav", io.BytesIO(audio.to_bytes(samples[a:b])), "audio/wav")})
    rec_id = r.json()["id"]
    rec = client.get(f"/api/recordings/{rec_id}").json()
    while rec["status"] == "processing" and time.monotonic() - t < 300:
        time.sleep(0.3)
        rec = client.get(f"/api/recordings/{rec_id}").json()
    return rec, time.monotonic() - t


with TestClient(main.app) as client:
    st = client.get("/api/status").json()
    check("status: key set, offline models there", st["sarvam"] and st["offline_stt"], json.dumps(st)[:160])

    def case(mode, want_down, want_local, max_s, **kw):
        rec, secs = record(client, mode, **kw)
        segs = rec["segments"]
        worded = [s for s in segs if s["text"]]
        off = [s for s in worded if s["stt_offline"]]
        d = rec.get("diag") or {}
        good = (rec["status"] == "ready" and (d.get("stt_down") or "") == want_down and secs <= max_s
                and (len(off) * 2 >= len(segs) > 0 if want_local else len(off) == 0))
        check(f"{mode}: down={want_down or 'no'}, local words={'yes' if want_local else 'no'}, under {max_s}s", good,
              f"status={rec['status']} {secs:.1f}s; stt_down={d.get('stt_down')} words={d.get('words')}; "
              f"{len(worded)}/{len(segs)} with words, {len(off)} offline; {MODE['hits']} requests to Sarvam")
        return rec

    case("ok", "", False, 30)
    case("402", "refused", True, 30)                 # credit ran out
    case("403", "refused", True, 30)                 # key not accepted
    case("html", "unreachable", True, 30)            # Wi-Fi sign-in page answers instead
    case("429", "failing", True, 45)                 # rate limited on every line
    case("500", "failing", True, 45)                 # server errors on every line
    case("400", "failing", True, 45)                 # every clip turned away (e.g. retired model name)
    # connects, then never answers (timeout shortened for the test). Since 13 Dec a call that times out counts as
    # "can't be reached", so the recording gives up on Sarvam after the first round instead of the second.
    case("hang", "unreachable", True, 40, stt_timeout=4.0)
    case("blackhole", "unreachable", True, 45, base="http://10.255.255.1:9")   # joined Wi-Fi, no traffic
    rec, secs = record(client, "ok_then_500", seconds=110.0)   # works for 4 lines, then dies mid-recording
    segs = rec["segments"]
    d = rec.get("diag") or {}
    sarvam_lines = [s for s in segs if s["text"] and not s["stt_offline"]]
    local_lines = [s for s in segs if s["text"] and s["stt_offline"]]
    check("ok_then_500: gives up mid-recording, keeps Sarvam's lines, this computer writes the rest",
          d.get("stt_down") == "failing" and len(sarvam_lines) == 4 and len(local_lines) >= (len(segs) - 4) // 2,
          f"{secs:.1f}s; {len(segs)} lines: {len(sarvam_lines)} by Sarvam, {len(local_lines)} on this computer; "
          f"stt_down={d.get('stt_down')} words={d.get('words')}; {MODE['hits']} requests")

    # "Try again" once Sarvam is back: offline words replaced, reason cleared
    rec, _ = record(client, "402")
    MODE.update(m="ok", hits=0)
    r = client.post(f"/api/recordings/{rec['id']}/transcribe")
    t = time.monotonic()
    time.sleep(0.5)
    now = client.get(f"/api/recordings/{rec['id']}").json()
    while now.get("stage") and time.monotonic() - t < 60:
        time.sleep(0.3)
        now = client.get(f"/api/recordings/{rec['id']}").json()
    d = now.get("diag") or {}
    check("try again after credit is back: Sarvam's words, reason cleared",
          r.status_code == 200 and not any(s["stt_offline"] for s in now["segments"]) and not d.get("stt_down")
          and d.get("words") == "sarvam",
          f"HTTP {r.status_code}; offline left={sum(s['stt_offline'] for s in now['segments'])}; "
          f"stt_down={d.get('stt_down')} words={d.get('words')}")

    # the summary: Sarvam's language model has no credit either, so it is put together on this computer
    rec, _ = record(client, "402")
    r = client.post(f"/api/recordings/{rec['id']}/insights")
    ins = r.json() if r.status_code == 200 else {}
    check("summary with no credit: put together on this computer",
          ins.get("source") == "local" and ins.get("people"), f"HTTP {r.status_code} source={ins.get('source')}: "
          f"{ins.get('overview', r.text)[:110]}")

    # a spoken command with Sarvam out of credit: heard on this computer instead
    MODE.update(m="402", hits=0)
    fixture = here / "fixtures" / "english_cv.wav"
    if fixture.exists():
        clip = audio.load(fixture)[: 6 * audio.SR]
        r = client.post("/api/stt", data={"language": "unknown"},
                        files={"audio_file": ("q.wav", io.BytesIO(audio.to_bytes(clip)), "audio/wav")})
        got = r.json() if r.status_code == 200 else {}
        check("spoken question with no credit: heard on this computer, in English letters",
              got.get("offline") is True and got.get("text") and got["text"].isascii(),
              f"HTTP {r.status_code} {str(got)[:120]}")

    # quick calls fail fast right after a dead connection
    config.SARVAM_BASE_URL = "http://10.255.255.1:9"
    sarvam._mark_up()
    t = time.monotonic()
    r1 = client.post("/api/tts", json={"text": "hello there one", "lang": "en-IN"})
    first = time.monotonic() - t
    t = time.monotonic()
    r2 = client.post("/api/tts", json={"text": "hello there two", "lang": "en-IN"})
    second = time.monotonic() - t
    check("dead connection: first spoken reply gives up in about 5 s, the next at once",
          r1.status_code == 502 and r2.status_code == 502 and first < 7 and second < 0.5,
          f"first {first:.1f}s HTTP {r1.status_code}; second {second:.2f}s HTTP {r2.status_code} {r2.text[:90]}")

print("ALL PASS" if ok_all else "SOME FAILED")
sys.exit(0 if ok_all else 1)
