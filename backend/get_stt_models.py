"""Fetch the offline speech-to-text models (too big for git) into backend/models/stt/<lang>.

    python3 backend/get_stt_models.py              # into backend/models/stt
    python  get_stt_models.py /app/models/stt      # what the Dockerfile runs

Hindi and Telugu: AI4Bharat IndicConformer (large, CTC; MIT), int8 ONNX as exported by OpenVoiceOS:
https://huggingface.co/OpenVoiceOS/ai4bharat-indicconformer-hi-onnx and ...-te-onnx (no login needed), 138 MB each.
Each repository's revision and every file's SHA-256 are pinned.

English: NVIDIA parakeet-tdt_ctc-110m (FastConformer, CTC branch; CC-BY-4.0), int8 ONNX as exported by sherpa-onnx,
from its GitHub release (one 104 MB .tar.bz2; the archive and both files taken from it are pinned by SHA-256).
Only model.int8.onnx and tokens.txt (saved as vocab.txt) are kept, plus a config.json written here, so onnx-asr
loads it exactly like the Indic models.

Files already present and correct are skipped, and an interrupted download continues where it stopped. Standard
library only. Exit code 1 if any file is missing or wrong at the end.
"""
from __future__ import annotations

import hashlib
import sys
import tarfile
import time
import urllib.error
import urllib.request
from pathlib import Path

CONFIG = (119, "4bfb1d53736f8b675b784d6ece61f5b8e7ae73ca2c0ed4c232e9135ac44ab909")   # same for both languages
MODELS = {  # language: (repository, revision, {file: (bytes, sha256)})
    "hi": ("OpenVoiceOS/ai4bharat-indicconformer-hi-onnx", "8960b8611af5b8c375d442d52907360176410c8b", {
        "config.json": CONFIG,
        "vocab.txt": (2700, "152e58dc9469feb8f74fb006245616ad7cd91b3f7a5ace72ec53f970db10c981"),
        "model.int8.onnx": (137677313, "c2044177b6d44494fe40be755466845a4c7bd1b5a5d1f6a15b33b2b4ba6011cd"),
    }),
    "te": ("OpenVoiceOS/ai4bharat-indicconformer-te-onnx", "d952dec2a1d256a1569cdfc9a9615cba05a1a2e3", {
        "config.json": CONFIG,
        "vocab.txt": (2706, "dc0b7bbb9eca8d3c8aebf1eb86e3144c90d692b4008cf5a32d46437b942b23ac"),
        "model.int8.onnx": (137677313, "d615acecbfcffca3fa04ed8bc62284ba30cf48f90f537d4d0040b1b0e75f0b1c"),
    }),
}
EN_NAME = "sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8"
ARCHIVES = {  # language: (url, bytes, sha256, {member in the archive: (saved as, bytes, sha256)}, config.json)
    "en": (f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{EN_NAME}.tar.bz2",
           104337827, "17f945007b52ccd8b7200ffc7c5652e9e8e961dfdf479cefcabd06cf5703630b", {
               f"{EN_NAME}/model.int8.onnx": ("model.int8.onnx", 131652171,
                                              "9177a9146cf32ee0cc8152276ef95116f312018d316be37ccf57f7efea81fc1a"),
               f"{EN_NAME}/tokens.txt": ("vocab.txt", 9953,
                                         "450e56bd2f036fe5b6aa821865838cc5aa9d8b0106134ce9a9ba0664abe6cd10"),
           },
           '{\n  "model_type": "nemo-conformer-ctc",\n  "features_size": 80,\n  "subsampling_factor": 8\n}\n'),
}
TRIES = 5


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fetch(url: str, dest: Path, size: int) -> None:
    """Download to `<dest>.part`, continuing a partial file, then move it into place."""
    part = dest.with_name(dest.name + ".part")
    for attempt in range(1, TRIES + 1):
        have = part.stat().st_size if part.exists() else 0
        if have > size:
            part.unlink()
            have = 0
        if have == size:
            break
        req = urllib.request.Request(url, headers={"User-Agent": "whosaid-build"})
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
            print(f"  {dest.name}: try {attempt} of {TRIES} stopped ({e})", flush=True)
            time.sleep(min(20, 2 * attempt))
    part.replace(dest)


def main() -> int:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "models" / "stt"
    bad = []
    for lang, (repo, revision, files) in MODELS.items():
        base = f"https://huggingface.co/{repo}/resolve/{revision}/"
        for name, (size, digest) in files.items():
            dest = target / lang / name
            label = f"{lang}/{name}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists() and dest.stat().st_size == size and sha256(dest) == digest:
                print(f"ok       {label}", flush=True)
                continue
            print(f"fetching {label} ({size / 1e6:.1f} MB)", flush=True)
            try:
                fetch(base + name, dest, size)
            except (urllib.error.URLError, OSError) as e:
                print(f"  {label}: {e}", flush=True)
            if dest.exists() and dest.stat().st_size == size and sha256(dest) == digest:
                print(f"ok       {label}", flush=True)
            else:
                if dest.exists():
                    dest.unlink()   # never leave a file that doesn't match its checksum
                bad.append(label)
    for lang, (url, size, digest, members, config_json) in ARCHIVES.items():
        folder = target / lang
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "config.json").write_text(config_json)

        def ready() -> bool:
            return all((folder / name).exists() and (folder / name).stat().st_size == n and sha256(folder / name) == d
                       for name, n, d in members.values())
        if ready():
            print(f"ok       {lang}/ (from {url.rsplit('/', 1)[1]})", flush=True)
            continue
        archive = folder / url.rsplit("/", 1)[1]
        print(f"fetching {lang}/{archive.name} ({size / 1e6:.1f} MB)", flush=True)
        try:
            if not (archive.exists() and archive.stat().st_size == size):
                fetch(url, archive, size)
            if archive.stat().st_size != size:   # stopped early: keep it as .part so the next run continues
                archive.replace(archive.with_name(archive.name + ".part"))
                raise OSError("archive download incomplete")
            if sha256(archive) != digest:
                archive.unlink()
                raise OSError("archive checksum does not match")
            with tarfile.open(archive, "r:bz2") as tar:
                inside = {m.name.removeprefix("./"): m for m in tar.getmembers()}   # names may start with ./
                for member, (name, _n, _d) in members.items():
                    info = inside[member]
                    if not info.isfile():
                        raise OSError(f"{member} is not a file")
                    with tar.extractfile(info) as src, (folder / name).open("wb") as dst:
                        for block in iter(lambda: src.read(1 << 20), b""):
                            dst.write(block)
        except (urllib.error.URLError, OSError, KeyError, tarfile.TarError) as e:
            print(f"  {lang}: {e}", flush=True)
        finally:
            for leftover in (archive, archive.with_name(archive.name + ".part")):
                if leftover.exists() and ready():
                    leftover.unlink()   # the archive is only needed until its files are out
        if ready():
            print(f"ok       {lang}/ (from {archive.name})", flush=True)
        else:
            for name, _n, _d in members.values():
                if (folder / name).exists():
                    (folder / name).unlink()   # never leave a file that doesn't match its checksum
            bad.append(f"{lang}/")
    if bad:
        print("offline speech-to-text models incomplete: " + ", ".join(bad), flush=True)
        return 1
    print(f"offline speech-to-text models ready in {target}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
