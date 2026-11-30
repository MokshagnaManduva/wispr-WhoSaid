"""Export the four demos, processed by the real pipeline, for the browser-only (static) build.

Run the full app first (docker compose up), load every demo in it, then:
    python3 scripts/export_static_demo.py http://localhost:3080 <recording ids...>
Writes frontend/static-demo/demos.json and <demo>.json; the audio is converted separately to <demo>.mp3.
"""
import json
import sys
import urllib.request
from pathlib import Path

base, ids = sys.argv[1], sys.argv[2:]
out = Path(__file__).resolve().parent.parent / "frontend" / "static-demo"
out.mkdir(parents=True, exist_ok=True)
get = lambda path: json.load(urllib.request.urlopen(base + path))

catalogue = get("/api/demos")
people = [p for p in get("/api/people") if p["is_demo"]]
by_title = {d["title"]: d["id"] for d in catalogue}
for rid in ids:
    rec = get(f"/api/recordings/{rid}")
    demo_id = by_title[rec["title"].removesuffix(" (demo)")]
    rec.pop("sarvam", None)
    rec["demo_id"] = demo_id
    (out / f"{demo_id}.json").write_text(json.dumps(rec, ensure_ascii=False))
    print(demo_id, len(rec["speakers"]), "speakers", len(rec["segments"]), "lines",
          "insights" if rec["insights"] else "no insights",
          sum(1 for s in rec["segments"] if s.get("translation")), "translated")
(out / "demos.json").write_text(json.dumps({"demos": catalogue, "people": people}, ensure_ascii=False, indent=1))
