"""Fetch the offline translation model (847 MB, too big for git) into backend/models/translate.

    python3 backend/get_translate_model.py            # into backend/models/translate
    python  get_translate_model.py /app/models/translate   # what the Dockerfile runs

Model: AI4Bharat IndicTrans2, Indic-to-English, distilled 200M (MIT), as converted to CTranslate2 by Adalat AI:
https://huggingface.co/adalat-ai/ct2-rotary-indictrans2-indic-en-dist-200M (no login needed). The revision and
every file's SHA-256 are pinned, files already present and correct are skipped, and an interrupted download
continues where it stopped. Standard library only. Exit code 1 if any file is missing or wrong at the end.
"""
from __future__ import annotations

import hashlib
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = "adalat-ai/ct2-rotary-indictrans2-indic-en-dist-200M"
REVISION = "524aade4f724dccbc6cd5ffb5e3c5c832a2baee4"
BASE = f"https://huggingface.co/{REPO}/resolve/{REVISION}/indic-en-200m-ct2/ctranslate2_model/"
FILES = {  # path: (bytes, sha256)
    "config.json": (197, "10874b31f398169314575b99a04560b6d8944fba1c7a0d96eb89f7676bf08979"),
    "source_vocabulary.json": (4532115, "26d1ba4b6e918bef2bdccf1e0370130a3d641d30f7a945898a00f56043a9d8ad"),
    "target_vocabulary.json": (543196, "debadde275c3afb460bf97913d02959537a4e24350376b93f1cba878e3661453"),
    "vocab/model.SRC": (3256903, "ac9257c8e76b8b607705b959cc3d075656ea33032f7a974e467b8941df6e98d4"),
    "vocab/model.TGT": (759425, "3cedc5cbcc740369b76201942a0f096fec7287fee039b55bdb956f301235b914"),
    "model.bin": (847167702, "a88c1c56918d267c4003279b2b3d4ed47f7e18a859d38ebb8491da6c422e4de8"),
}
TRIES = 5


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fetch(name: str, dest: Path, size: int) -> None:
    """Download to `<dest>.part`, continuing a partial file, then move it into place."""
    part = dest.with_name(dest.name + ".part")
    for attempt in range(1, TRIES + 1):
        have = part.stat().st_size if part.exists() else 0
        if have > size:
            part.unlink()
            have = 0
        if have == size:
            break
        req = urllib.request.Request(BASE + name, headers={"User-Agent": "whosaid-build"})
        if have:
            req.add_header("Range", f"bytes={have}-")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                if have and r.status != 206:   # the server sent the whole file again
                    have = 0
                with part.open("ab" if have else "wb") as f:
                    for block in iter(lambda: r.read(1 << 20), b""):
                        f.write(block)
        except (urllib.error.URLError, OSError) as e:
            print(f"  {name}: try {attempt} of {TRIES} stopped ({e})", flush=True)
            time.sleep(min(20, 2 * attempt))
    part.replace(dest)


def main() -> int:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "models" / "translate"
    bad = []
    for name, (size, digest) in FILES.items():
        dest = target / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() and dest.stat().st_size == size and sha256(dest) == digest:
            print(f"ok       {name}", flush=True)
            continue
        print(f"fetching {name} ({size / 1e6:.1f} MB)", flush=True)
        try:
            fetch(name, dest, size)
        except (urllib.error.URLError, OSError) as e:
            print(f"  {name}: {e}", flush=True)
        if dest.exists() and dest.stat().st_size == size and sha256(dest) == digest:
            print(f"ok       {name}", flush=True)
        else:
            if dest.exists():
                dest.unlink()   # never leave a file that doesn't match its checksum
            bad.append(name)
    if bad:
        print("offline translation model incomplete: " + ", ".join(bad), flush=True)
        return 1
    print(f"offline translation model ready in {target}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
