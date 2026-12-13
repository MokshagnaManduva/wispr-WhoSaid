"""All settings come from environment variables; every one is optional."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
MODELS_DIR = Path(os.getenv("MODELS_DIR", BASE_DIR / "models"))
DEMO_DIR = Path(os.getenv("DEMO_DIR", BASE_DIR / "demo"))
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
STATIC_DIR = Path(os.getenv("STATIC_DIR", BASE_DIR / "static"))

# Sarvam AI powers transcription, translation and the LLM. Without a key, voice
# separation, naming and the demo still work; text features show "key not set".
SARVAM_API_KEY = os.getenv("SARVAM_API_KEY", "").strip()
SARVAM_BASE_URL = os.getenv("SARVAM_BASE_URL", "https://api.sarvam.ai").rstrip("/")
SARVAM_STT_MODEL = os.getenv("SARVAM_STT_MODEL", "saaras:v4")
SARVAM_LLM_MODEL = os.getenv("SARVAM_LLM_MODEL", "sarvam-105b")
SARVAM_TRANSLATE_MODEL = os.getenv("SARVAM_TRANSLATE_MODEL", "mayura:v1")
# Spoken replies and voice-note summaries. bulbul:v4-flash is Sarvam's newest speech model; its voices are
# personas made for one language and one style, so with SARVAM_TTS_SPEAKER empty the voice is picked per language
# from TTS_VOICES (the conversational persona of each language). A language without one, or a persona Sarvam
# no longer accepts, falls back to bulbul:v3 with TTS_FALLBACK_SPEAKER. Set SARVAM_TTS_SPEAKER to use one voice
# (of SARVAM_TTS_MODEL) for everything.
SARVAM_TTS_MODEL = os.getenv("SARVAM_TTS_MODEL", "bulbul:v4-flash")
SARVAM_TTS_SPEAKER = os.getenv("SARVAM_TTS_SPEAKER", "").strip()
TTS_VOICES = {
    "en-IN": "roopa_en_conversational", "hi-IN": "roopa_hi_conversational", "bn-IN": "roopa_bn_conversational",
    "te-IN": "kavitha_te_conversation", "kn-IN": "chaitra_kn_conversation", "mr-IN": "ishita_mr_conversational",
    "gu-IN": "pooja_gu_conversational", "pa-IN": "anand_pa_conversation",
}
# Voices a person can pick in Settings (13 Dec: asked for), per language: (speaker id of SARVAM_TTS_MODEL, name
# shown, style). English only so far: the other languages keep their one conversational persona above. The first
# is the default. All seven were generated once with the same recap before being offered.
TTS_CHOICES = {
    "en-IN": [("roopa_en_conversational", "Roopa", "conversational"), ("simran_en_conversation", "Simran", "conversational"),
              ("deven_en_conversation", "Deven", "conversational, male"), ("shalini_en_companion", "Shalini", "companion"),
              ("aparna_en_companion", "Aparna", "companion"), ("shubh_en_narration", "Shubh", "narration, male"),
              ("simran_en_narration", "Simran", "narration")],
}
TTS_FALLBACK_MODEL = "bulbul:v3"
TTS_FALLBACK_SPEAKER = "priya"

# How fast it speaks: 1.0 is the model's own pace, 1.1 to 1.2 is brisk (Sarvam's range is 0.5 to 2.0).
SARVAM_TTS_PACE = float(os.getenv("SARVAM_TTS_PACE", "1.2") or 1.2)

# Anthropic Claude (optional). When set, Claude handles the text work: summaries, answers,
# translation and understanding voice commands. Claude can't hear audio, so speech-to-text
# for recordings still needs Sarvam.
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")


def _f(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


# Understanding a spoken command or answer (nlu.py): the most seconds to wait on the language model, retry
# included. Sarvam's model answers in 0.2 to 0.6 s; past this the rules' answer is returned.
NLU_TIMEOUT = _f("NLU_TIMEOUT", 4.0)

# Voice matching thresholds (cosine similarity between voiceprints).
AUTO_MATCH = _f("AUTO_MATCH", 0.75)        # >= this: named automatically
MAYBE_MATCH = _f("MAYBE_MATCH", 0.65)      # >= this: shown as "Priya?" to confirm
CLUSTER_THRESHOLD = _f("CLUSTER_THRESHOLD", 0.35)  # windows above this are the same voice
# Naming a voice after a person who already has a saved voice adds this voice to theirs only at or above this.
# Lower than MAYBE_MATCH on purpose: the same person on another day or microphone scores around 0.6 (12 Dec:
# 0.63 against a single sample saved the day before), and adding that sample is what gets them recognised next
# time. Below it the voice is most likely another person with the same name, and the saved voice is left alone.
SAME_NAME_MIN_MATCH = _f("SAME_NAME_MIN_MATCH", 0.50)
MIN_SPEAKER_SECONDS = _f("MIN_SPEAKER_SECONDS", 1.0)  # less speech never makes a new speaker
# If only one voice is found, try stricter thresholds up to this one and accept a two-voice split when the
# smaller voice has at least SPLIT_MIN_SHARE of the speech (far-field recordings often blur two people into one).
SPLIT_UP_TO = _f("SPLIT_UP_TO", 0.60)
SPLIT_MIN_SHARE = _f("SPLIT_MIN_SHARE", 0.15)
# A split found at a threshold above SPLIT_SURE_UP_TO (and any split in a noisy room) also needs the smaller voice
# to have SPLIT_MIN_SECONDS of speech. 12 Dec, clips cut from Indic DiarBench: one person talking alone for 9 to
# 18 s was heard as two in 21 of 59 clips, nearly all of them splits at 0.50 to 0.60 with 2 to 4 s in the smaller
# "voice"; real two-person clips that needed the second look were mostly split at 0.40 or 0.45.
SPLIT_SURE_UP_TO = _f("SPLIT_SURE_UP_TO", 0.45)
SPLIT_MIN_SECONDS = _f("SPLIT_MIN_SECONDS", 4.0)
# Noisy rooms (estimated signal-to-noise below NOISY_SNR_DB): one person's voiceprints spread out more, so merge
# more readily and drop "voices" with under NOISY_MIN_SHARE of the speech (usually background talkers).
NOISY_SNR_DB = _f("NOISY_SNR_DB", 14.0)
NOISY_CLUSTER_THRESHOLD = _f("NOISY_CLUSTER_THRESHOLD", 0.30)
NOISY_MIN_SHARE = _f("NOISY_MIN_SHARE", 0.05)
# In noisy rooms the windows are grouped with a capped Ward rule instead of average linkage (11 Dec benchmark:
# wrong names 13.5% -> 8.2% across the noisy test conditions, clean rooms unchanged). NOISY_WARD_CUT is the
# merge cost at which grouping stops; a cluster's size counts only up to NOISY_WARD_CAP windows, so the cut
# does not drift with the length of the recording. NOISY_WARD_CUT=0 goes back to NOISY_CLUSTER_THRESHOLD.
NOISY_WARD_CUT = _f("NOISY_WARD_CUT", 2.6)
NOISY_WARD_CAP = _f("NOISY_WARD_CAP", 40.0)
# Registration refuses a clip whose estimated SNR is below this (dB), or with under 2 s of detected speech.
# Deliberately lenient: registration-like clips from the simulated finale hall scored 6.9 dB at the lowest, and
# registering in the hall itself is what makes people recognisable there; below 6 dB voiceprints drift badly
# (docs/benchmark.md, "Registration in noise"). 0 turns the SNR part off.
ENROL_MIN_SNR_DB = _f("ENROL_MIN_SNR_DB", 5.0)
# Registering a voice: the person reads three sentences aloud. At least this much speech must be found, and when
# the words can be written (Sarvam, or the model on this computer for English, Hindi and Telugu) at least this
# share of the sentences' words must be among them. Other people talking in the room pass a "was there speech"
# check; they don't read the sentences on the screen.
ENROL_MIN_SPEECH_SECONDS = _f("ENROL_MIN_SPEECH_SECONDS", 3.0)
ENROL_MIN_WORDS_READ = _f("ENROL_MIN_WORDS_READ", 0.34)
# Overlapped speech (two people at once), detected with pyannote segmentation-3.0. Only in rooms that are not
# noisy: in crowd noise the detector mistakes background talkers for overlap.
OVERLAP = os.getenv("OVERLAP", "on").strip().lower() not in ("0", "off", "false", "no")
OVERLAP_ON = _f("OVERLAP_ON", 0.40)        # overlap probability needed
MIN_OVERLAP = _f("MIN_OVERLAP", 0.30)      # shortest overlap reported (seconds)

# Translation into English on this computer (app/localmt.py) when no key is set or the services can't be
# reached. Needs the model in MODELS_DIR/translate (backend/get_translate_model.py). "off" turns it off.
LOCAL_TRANSLATE = os.getenv("LOCAL_TRANSLATE", "on").strip().lower() not in ("0", "off", "false", "no")

# Speech-to-text on this computer (app/localstt.py), Hindi, Telugu and English, when no Sarvam key is set or Sarvam
# can't be reached. Needs the models in MODELS_DIR/stt/<lang> (backend/get_stt_models.py). "off" turns it off.
LOCAL_STT = os.getenv("LOCAL_STT", "on").strip().lower() not in ("0", "off", "false", "no")
# A line whose mean token log-probability is below this is left without words: the model is unsure, and a wrong
# word shown confidently is worse than none (12 Dec trial: below -0.5 most words were wrong).
LOCAL_STT_MIN_CONF = _f("LOCAL_STT_MIN_CONF", -0.5)
# English model (stricter, its scores run higher): a conversation is English, and an English line is written,
# only at or above this. 12 Dec trial: English conversations scored -0.26 or better, Hindi/Telugu ones -0.48 or worse.
LOCAL_STT_EN_MIN_CONF = _f("LOCAL_STT_EN_MIN_CONF", -0.30)
# A line goes to English when the English model is at least this close to the Hindi/Telugu model's score; closer
# than that with English below the bar, the line is left empty (it sounded English, but not clearly).
LOCAL_STT_EN_MARGIN = _f("LOCAL_STT_EN_MARGIN", 0.05)
# A conversation whose best Hindi/Telugu score is below this sounds like neither: nothing is written (12 Dec trial:
# 24 of 25 Hindi/Telugu conversations scored -0.40 or better; 7 of 12 in other Indian languages scored below -0.45).
LOCAL_STT_LANG_FLOOR = _f("LOCAL_STT_LANG_FLOOR", -0.45)
# Short clips (spoken commands and questions, /api/stt) on this computer: English is also taken when the English
# model scores at least this and neither Indian model is sure (below LOCAL_STT_SHORT_INDIC_SURE). 12 Dec corpus of 83
# short clips: the Indian models write short English ("yes", "This is Ramesh") in their own letters with more
# confidence than the English model, so the whole-recording rule wrote 20 clips in the wrong script; this rule 8.
LOCAL_STT_SHORT_EN_FAIR = _f("LOCAL_STT_SHORT_EN_FAIR", -0.50)
LOCAL_STT_SHORT_INDIC_SURE = _f("LOCAL_STT_SHORT_INDIC_SURE", -0.15)
# Seconds the short-clip models stay in memory after a spoken command (0: load and free them every time). All three
# loaded: 760 MB for the process; a command is then heard in about 0.2 s instead of about 1 s.
LOCAL_STT_WARM_SECONDS = _f("LOCAL_STT_WARM_SECONDS", 180)

# Short clips with Sarvam (/api/stt). The main call uses STT_SHORT_MODE: "codemix" keeps English words in Latin
# letters and Indian words in their own script (Sarvam docs), so English said to a Telugu guess no longer comes back
# in Telugu letters. A second call in parallel asks for English ("translate") when STT_SHORT_ENGLISH is on: it fills
# `english` and stands in when the main call's language can't be trusted. Auto-detected languages other than
# English, the UI language and STT_SHORT_LANGS are not trusted (Odia, Marathi, Gujarati guesses on 1 s clips).
STT_SHORT_MODE = os.getenv("STT_SHORT_MODE", "codemix").strip() or "codemix"
STT_SHORT_ENGLISH = os.getenv("STT_SHORT_ENGLISH", "on").strip().lower() not in ("0", "off", "false", "no")
STT_SHORT_LANGS = [c.strip() for c in os.getenv("STT_SHORT_LANGS", "hi-IN,te-IN").split(",") if c.strip()]
STT_SHORT_TIMEOUT = _f("STT_SHORT_TIMEOUT", 8.0)   # seconds; a 2-4 s clip normally comes back in about 1 s

# Promises in the calendar: dates like "Saturday" are worked out in this time zone, from the day of the recording.
TIMEZONE = os.getenv("TIMEZONE", "Asia/Kolkata").strip() or "Asia/Kolkata"
# The address calendar events link back to (e.g. https://whosaid.example.com). Empty: the address the app was opened on.
PUBLIC_URL = os.getenv("PUBLIC_URL", "").strip().rstrip("/")

# Guards for a public deployment (see app/guard.py).
MAX_UPLOAD_MB = int(_f("MAX_UPLOAD_MB", 50))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
# A video is much bigger than its sound: only the sound track is kept (ffmpeg takes it out, the video file is
# deleted at once), so videos get their own, larger limit. The length limit is the same as for audio.
MAX_VIDEO_MB = max(int(_f("MAX_VIDEO_MB", 500)), MAX_UPLOAD_MB)   # never below the audio limit
MAX_VIDEO_BYTES = MAX_VIDEO_MB * 1024 * 1024
MAX_RECORDING_MINUTES = _f("MAX_RECORDING_MINUTES", 30)
RATE_LIMIT_SCALE = _f("RATE_LIMIT_SCALE", 1.0)        # 0 turns rate limits off, 2 doubles them
MAX_PARALLEL_JOBS = max(1, int(_f("MAX_PARALLEL_JOBS", 2)))
# CPU threads for the voice models. On a tiny free server (0.1 CPU) use 1.
VOICE_THREADS = max(1, int(_f("VOICE_THREADS", 4)))
MAX_QUEUED_JOBS = max(1, int(_f("MAX_QUEUED_JOBS", 10)))
# Behind a proxy (Hugging Face Spaces, Render, nginx) set to 1 so limits apply per visitor, not per proxy.
TRUST_PROXY_HEADERS = os.getenv("TRUST_PROXY_HEADERS", "0").strip().lower() in ("1", "true", "yes")

DATA_DIR.mkdir(parents=True, exist_ok=True)
(DATA_DIR / "audio").mkdir(exist_ok=True)


def sarvam_enabled() -> bool:
    return bool(SARVAM_API_KEY) and not SARVAM_API_KEY.startswith("your_")


def claude_enabled() -> bool:
    return bool(ANTHROPIC_API_KEY) and not ANTHROPIC_API_KEY.startswith("your_")


def llm_enabled() -> bool:
    """Summaries, answers and translation work with either key."""
    return claude_enabled() or sarvam_enabled()
