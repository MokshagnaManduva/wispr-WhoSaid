"""Translation into English on this computer: no key, no internet. The last fallback, after Claude and Sarvam.

Model: AI4Bharat IndicTrans2, Indic-to-English, distilled (200M parameters), in CTranslate2 format
(`models/translate`, see backend/get_translate_model.py). It is rougher than the services (docs/benchmark.md,
"Offline translation"): it can mistranslate a name or an English word written in an Indian script, so lines
translated here are flagged `translation_offline` and are done again when a key is available.

What it can't do: text written in Latin letters (romanised Hindi is left untranslated; English is kept as it
is), and any target other than English.
"""
from __future__ import annotations

import logging
import re
import string
import threading

from . import config

log = logging.getLogger("whosaid.localmt")

MODEL_DIR = config.MODELS_DIR / "translate"
FILES = ("model.bin", "config.json", "source_vocabulary.json", "target_vocabulary.json", "vocab/model.SRC")

# Sarvam language codes ("hi-IN" -> "hi") to the model's language tags.
TAGS = {"hi": "hin_Deva", "mr": "mar_Deva", "ne": "npi_Deva", "sa": "san_Deva", "kok": "gom_Deva",
        "mai": "mai_Deva", "doi": "doi_Deva", "brx": "brx_Deva", "bn": "ben_Beng", "as": "asm_Beng",
        "gu": "guj_Gujr", "pa": "pan_Guru", "od": "ory_Orya", "or": "ory_Orya", "ta": "tam_Taml",
        "te": "tel_Telu", "kn": "kan_Knda", "ml": "mal_Mlym", "ur": "urd_Arab"}
# Unicode blocks of the Indian scripts (each 0x80 wide, laid out in parallel) and the tag used when the
# line's language label is missing or doesn't fit the script it is written in.
SCRIPTS = ((0x0900, "Deva", "hin_Deva"), (0x0980, "Beng", "ben_Beng"), (0x0A00, "Guru", "pan_Guru"),
           (0x0A80, "Gujr", "guj_Gujr"), (0x0B00, "Orya", "ory_Orya"), (0x0B80, "Taml", "tam_Taml"),
           (0x0C00, "Telu", "tel_Telu"), (0x0C80, "Knda", "kan_Knda"), (0x0D00, "Mlym", "mal_Mlym"))
ARABIC = (0x0600, 0x06FF)
DEVANAGARI = 0x0900
COORDINATED = 0x70   # the part of each block that lines up with Devanagari
MAX_TOKENS = 200     # a longer sentence is cut here (a 25 s turn is far shorter)
PUNCT = re.compile("([" + re.escape(string.punctuation) + "।॥])")
SENTENCE_END = re.compile(r"(?<=[।॥.?!])\s+")

_lock = threading.Lock()   # one translation at a time: the model is loaded for the call and freed after it
_importable: bool | None = None


def available() -> bool:
    """True when the model files are in the image and its two libraries import."""
    global _importable
    if not config.LOCAL_TRANSLATE or not all((MODEL_DIR / f).exists() for f in FILES):
        return False
    if _importable is None:
        try:
            import ctranslate2  # noqa: F401
            import sentencepiece  # noqa: F401
            _importable = True
        except Exception:  # noqa: BLE001 - a missing or broken wheel just means no offline translation
            log.warning("offline translation is off: ctranslate2 or sentencepiece can't be imported")
            _importable = False
    return _importable


def language_tag(text: str, language: str | None) -> str | None:
    """The model's tag for a line, or None when the line has no Indian-script letters to translate.
    The script the words are written in decides; the label only picks between languages sharing a script
    (Hindi or Marathi), because short lines sometimes carry a neighbouring language's label."""
    counts: dict[str, int] = {}
    for ch in text:
        o = ord(ch)
        if 0x0900 <= o < 0x0D80:
            if (o - 0x0900) % 0x80 in (0x64, 0x65):   # danda: used by every script
                continue
            script = SCRIPTS[(o - 0x0900) // 0x80]
            counts[script[1]] = counts.get(script[1], 0) + 1
        elif ARABIC[0] <= o <= ARABIC[1]:
            counts["Arab"] = counts.get("Arab", 0) + 1
    if not counts:
        return None
    script = max(counts, key=counts.get)
    labelled = TAGS.get((language or "").split("-")[0].lower())
    if labelled and labelled.endswith(script):
        return labelled
    return "urd_Arab" if script == "Arab" else next(tag for _, name, tag in SCRIPTS if name == script)


def to_devanagari(text: str) -> str:
    """The model reads every Indian script as Devanagari (the blocks are parallel, so it is a shift)."""
    out = []
    for ch in text:
        o = ord(ch)
        if 0x0980 <= o < 0x0D80 and (o - 0x0900) % 0x80 < COORDINATED:
            out.append(chr(DEVANAGARI + (o - 0x0900) % 0x80))
        else:
            out.append(ch)
    return "".join(out)


def sentences(text: str) -> list[str]:
    return [p for p in SENTENCE_END.split(text.strip()) if p]


def _prepare(sentence: str, tag: str, sp) -> list[str]:
    sentence = re.sub(r"\s+", " ", PUNCT.sub(r" \1 ", sentence)).strip()
    return [tag, "eng_Latn"] + sp.encode(to_devanagari(sentence), out_type=str)[:MAX_TOKENS]


def _detokenize(tokens: list[str]) -> str:
    s = "".join(tokens).replace("▁", " ").strip()
    s = re.sub(r"\s+([,.?!;:%])", r"\1", s)
    s = re.sub(r"(\w)\s+'\s*(t|s|re|ve|m|ll|d|am)\b", r"\1'\2", s)   # don 't -> don't, Ma 'am -> Ma'am
    s = re.sub(r"([₹$])\s+(\d)", r"\1\2", s)                    # ₹ 100 -> ₹100
    return re.sub(r"\s+", " ", s)


def translate_lines(lines: list[dict]) -> dict[int, str]:
    """Translate transcript lines ({id, text, language}) into English. Returns {id: translation} for the
    lines it could do; a line with nothing to translate (Latin letters only) is left out, except an English
    line, which is returned as it is."""
    out: dict[int, str] = {}
    jobs: list[tuple[int, str, str]] = []   # (line id, tag, sentence)
    for ln in lines:
        text = (ln.get("text") or "").strip()
        if not text:
            continue
        tag = language_tag(text, ln.get("language"))
        if tag is None:
            if (ln.get("language") or "").lower().startswith("en"):
                out[ln["id"]] = text
            continue
        jobs += [(ln["id"], tag, s) for s in sentences(text)]
    if not jobs:
        return out

    import ctranslate2
    import sentencepiece as spm

    with _lock:
        translator = ctranslate2.Translator(str(MODEL_DIR), device="cpu", compute_type="int8",
                                            intra_threads=config.VOICE_THREADS)
        sp = spm.SentencePieceProcessor(model_file=str(MODEL_DIR / "vocab" / "model.SRC"))
        batch = [_prepare(s, tag, sp) for _, tag, s in jobs]
        results = translator.translate_batch(batch, beam_size=4, max_batch_size=16, max_decoding_length=256)
        del translator   # ~840 MB while loaded; loading takes under a second, so it isn't kept

    parts: dict[int, list[str]] = {}
    for (line_id, _, _), res in zip(jobs, results):
        english = _detokenize(res.hypotheses[0]) if res.hypotheses else ""
        if english:
            parts.setdefault(line_id, []).append(english)
    out.update({line_id: " ".join(p) for line_id, p in parts.items()})
    return out
