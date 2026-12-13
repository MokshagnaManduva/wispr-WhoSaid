"""One meaning for every heard utterance (POST /api/understand).

Two layers. Rules in Python decide what is plain (yes, no, I agree, skip, a bare name after "Who is this?",
short commands) at once, with no model call. A language model reads everything else, with the screen, the
app's last question and the names in view in its prompt. When the model is slow, fails or there is no key,
the rules' best guess is returned, else "unknown". Nothing here invents a name: a name the model gives must
be found in what was heard (in any script), or it is dropped.

The word lists are ported from frontend/src/lang.js, which stays the source of truth for what words mean.
Words added here say why next to them.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

from . import config, sarvam

log = logging.getLogger("whosaid.nlu")

INTENTS = (
    "start", "stop",                                                          # recording
    "home", "people", "promises", "search", "settings", "demo", "back",       # going somewhere
    "addPerson",                                                              # people
    "name", "skip", "nameVoices", "speakerIs", "merge", "notThis", "fixName",  # naming
    "yes", "no", "agree", "cancel", "repeat", "help",                         # answering the app
    "english", "original", "play", "pause", "summary", "share",               # on a conversation
    "ask", "wake", "unknown",
)
# What the first version answered. Callers that send no screen get only these, so an old page never meets an
# intent it has no code for.
LEGACY_INTENTS = {"start", "stop", "demo", "addPerson", "people", "settings", "home", "name", "search",
                  "promises", "help", "unknown"}
SCREENS = {"home", "record", "processing", "name", "results", "people", "person", "search", "tasks",
           "settings", "welcome"}
EXPECTS = {"any", "command", "name", "yesno", "consent", "question"}
CONVERSATION_SCREENS = {"results", "name", "record", "processing"}

LANGUAGE_NAMES = {
    "en-IN": "English", "hi-IN": "Hindi", "te-IN": "Telugu", "ta-IN": "Tamil", "kn-IN": "Kannada",
    "ml-IN": "Malayalam", "mr-IN": "Marathi", "bn-IN": "Bengali", "gu-IN": "Gujarati",
}


# ---- text ------------------------------------------------------------------

def norm(text: str) -> str:
    """Lower case, letters/marks/digits only, single spaces, padded with a space at each end (as lang.js norm)."""
    out = []
    for ch in unicodedata.normalize("NFC", (text or "").lower()):
        cat = unicodedata.category(ch)
        out.append(ch if cat[0] in "LMN" or ch in "'-" else " ")
    return " " + " ".join("".join(out).split()) + " "


def has_any(t: str, words) -> bool:
    return any(f" {w} " in t for w in words)


def words_of(t: str) -> list[str]:
    return t.split()


def is_latin(s: str) -> bool:
    return all(ch.isascii() for ch in s if ch.isalpha())


# ---- word lists (from lang.js) ---------------------------------------------

YES = ['yes', 'yeah', 'yep', 'yup', 'correct', 'right', 'sure', 'perfect', 'exactly', "that's it", 'thats it',
       'that is it', "that's right", 'spot on', 'go ahead', 'send it', 'do it', 'please do', 'bhej do', 'भेज दो',
       'kar do', 'कर दो', 'పంపు', 'పంపించు', 'అవునండి', 'avunandi', 'సరిగ్గా', 'sarigga', 'correct hai', 'bilkul sahi', 'haan', 'han', 'haa', 'ha', 'hmm', 'sahi', 'theek',
       'thik', 'ok', 'okay', 'avunu', 'aunu', 'sare', 'aamaa', 'aama', 'houdu', 'ho', 'hya', 'हाँ', 'हां', 'हा', 'सही',
       'ठीक', 'అవును', 'సరే', 'ஆமா', 'ஆம்', 'சரி', 'ಹೌದು', 'হ্যাঁ', 'होय', 'हो', 'बरोबर', 'ಸರಿ', 'হ্যা', 'ঠিক', 'હા',
       'બરાબર', 'athe', 'അതെ', 'ശരി',
       # added: full Tamil "aamaam"; "avenue" is how the English model hears Telugu "avunu" (yes/no questions only)
       'ஆமாம்', 'aamaam', 'aamam', 'avenue', 'ఆమా', 'आमा']
NO = ['no', 'nope', 'wrong', 'almost', 'not quite', 'incorrect', 'mat', 'मत', 'rehne do', 'rahne do', 'रहने दो',
      'tappu', 'తప్పు', 'కాదండి', 'kaadandi', 'vaddu', 'వద్దు', 'పంపొద్దు', "don't", 'dont', 'nahi', 'nahin', 'nai', 'na', 'galat', 'kaadu', 'kadu', 'ledu', 'illa', 'illai', 'nako',
      'नहीं', 'नही', 'ना', 'ग़लत', 'गलत', 'కాదు', 'లేదు', 'இல்லை', 'ಇಲ್ಲ', 'না', 'नाही', 'नको', 'ಬೇಡ', 'ಅಲ್ಲ', 'নয়',
      'ના', 'નહીં', 'નથી', 'alla', 'venda', 'അല്ല', 'വേണ്ട', 'ഇല്ല', 'வேண்டாம்',
      'ఒప్పుకోను', 'oppukonu', 'ఒప్పుకోవడం']   # added: Telugu "I won't agree"
AGREE = ['i agree', 'agree', 'agreed', 'sahmat', 'manzoor', 'मैं सहमत हूँ', 'सहमत', 'मंज़ूर', 'मंजूर', 'ఒప్పుకుంటున్నాను',
         'ఒప్పుకుంటాను', 'ஒப்புக்கொள்கிறேன்', 'ಒಪ್ಪುತ್ತೇನೆ', 'সম্মত', 'சம்மதம்', 'ಒಪ್ಪಿಗೆ', 'मान्य', 'রাজি', 'સહમત',
         'મંજૂર', 'സമ്മതിക്കുന്നു', 'സമ്മതം',
         # added: the Telugu spoken form drops the last syllable ("ఒప్పుకుంటున్నా"), and its romanised spelling
         'ఒప్పుకుంటున్నా', 'oppukuntunnanu', 'oppukuntunna', 'oppukuntanu', 'sammatham', 'sammat']
SKIP = ['skip', 'next', 'pass', 'pata nahi', 'pata nahin', 'maloom nahi', 'dont know', "don't know", 'not sure',
        'chhodo', 'chodo', 'पता नहीं', 'छोड़ो', 'తెలియదు', 'వదిలేయ్', 'தெரியாது', 'ಗೊತ್ತಿಲ್ಲ', 'माहीत नाही', 'জানি না',
        'ખબર નથી', 'അറിയില്ല',
        # added: romanised Telugu "I don't know", "leave it"
        'teliyadu', 'teliyadhu', 'vadileyi', 'vadilesey', "no idea", "no clue", 'skip it', 'telidu', 'teleedu',
        'తెలీదు', 'chhod do', 'chhor do', 'chod do', 'छोड़ दो', 'छोड़ दीजिए', 'agla', 'अगला', 'aage', 'आगे',
        'मालूम नहीं', 'malum nahi', 'baad mein', 'बाद में', 'తర్వాత', 'tarvata', 'tarvatha', 'later', 'skip this', 'skip this one',
        "don't no", 'dont no']   # "I don't know" written in Devanagari letters comes back as "don't no"
UNSURE = ['not sure', 'dont know', "don't know", 'no idea', 'pata nahi', 'pata nahin', 'maloom nahi', 'पता नहीं',
          'teliyadu', 'teliyadhu', 'తెలియదు', "don't no", 'dont no']   # "I'm not sure who that is"
START = ['start', 'record', 'recording', 'shuru', 'chalu', 'begin', 'शुरू', 'शुरु', 'चालू', 'ప్రారంభించు',
         'మొదలుపెట్టు', 'మొదలు', 'தொடங்கு', 'ಪ್ರಾರಂಭಿಸು', 'ஆரம்பி', 'ಶುರು', 'सुरू', 'শুরু', 'શરૂ', 'തുടങ്ങൂ',
         'തുടങ്ങുക',
         # added: romanised Telugu, and the polite Telugu form
         'modalu', 'modalupettu', 'prarambhinchu', 'మొదలుపెట్టండి', 'ప్రారంభించండి',
         # added: "shuru karo" written as one word by the English model ("Shirukaro" is one letter off)
         'shurukaro', 'shurukaren', 'shurukar']
STOP = ['stop', 'ruko', 'roko', 'band', 'khatam', 'bas', 'finish', 'aapu', 'apu', 'niruthu', 'रुको', 'रोको', 'बंद',
        'बस', 'ఆపు', 'ఆపండి', 'நிறுத்து', 'ನಿಲ್ಲಿಸು', 'చాలు', 'நிறுத்துங்கள்', 'போதும்', 'ನಿಲ್ಲಿಸಿ', 'ಸಾಕು', 'थांबा',
        'थांब', 'থামো', 'থামুন', 'বন্ধ', 'બંધ', 'રોકો', 'നിർത്തൂ', 'നിർത്തുക', 'മതി', 'nillisi', 'nellisi',
        'nillisu', 'saaku', 'saku', 'thamo', 'thamun', 'thamon', 'tamo', 'bondho', 'bandh', 'thamba', 'thamb',
        'nirthu', 'nirthoo', 'nertu', 'nirutu', 'mathi', 'niruthungal', 'podhum', 'chaalu', 'chalu aapu', 'ನೆಲ್ಲಿಸಿ',
        'aapandi', 'ruk', 'ruk jao', 'रुक जाओ']  # added: romanised polite Telugu; Hindi "ruk jao"
STOP_LOOSE = ['end', 'done', 'finished', "that's it", 'thats it', "that's all", 'thats all', 'ho gaya', 'हो गया',
              'ayipoyindi', 'అయిపోయింది', 'ముగిసింది']
# While recording: a sentence that ends on "stop" (nothing after it to stop: "stop the medicine" is not this), or
# says the talk is over.
RECORD_STOP = re.compile(r" (?:stop|finish|end)(?: (?:it|this|now|please|the recording|recording|here))* $"
                         r"| (?:we're|we are|i'm|i am|that's|thats|it's|its) (?:all )?(?:done|finished|over)"
                         r"(?: (?:now|here|then|thanks|thank you|for now|for today))* $")
HELP = ['help', 'madad', 'मदद', 'సహాయం', 'உதவி', 'ಸಹಾಯ', 'সাহায্য', 'મદદ', 'സഹായം']
HELP_PHRASES = ['how it works', 'how this works', 'what i can say', 'what i can ask', 'what you can do', 'what can i say', 'what can you do', 'what can i ask', 'what do i say', 'what is this app',
                'what is this', 'what can i do', 'how does this work', 'how does it work', 'what are the commands',
                'what should i say', 'how do i use', 'what does whosaid do', 'what does this app do', 'who are you',
                'what is whosaid', 'tell me about this app', 'kya bol sakte', 'kya bol sakta', 'kya kya bol',
                'ye app kya karta', 'yeh app kya karta', 'क्या बोल सकता', 'क्या बोल सकते', 'ये ऐप क्या करता',
                'यह ऐप क्या करता', 'ఏం చెప్పగలను', 'ఏమి చెప్పగలను', 'ఈ యాప్ ఏం చేస్తుంది', 'em cheppagalanu']
BACK = ['back', 'wapas', 'वापस', 'వెనక్కి', 'venakki', 'go back']
ADD_PHRASES = ['add a person', 'add person', 'add a new person', 'add new person', 'add someone',
               'add somebody', 'register a voice', 'register a new voice', 'save a voice', 'save a new voice']
# "add" as the small English model on this computer writes it at the start of a two-second clip.
ADD_MISHEARD = re.compile(r"^ (?:a|ad|at|ed|had|and|adda|adu|ada) (?:a |an |the )?(?:new )?person $")
ADD_WORDS = ['add a person', 'add person', 'register', 'new person', 'add someone', 'jodo', 'जोड़ो', 'జోడించు',
             'కొత్త వ్యక్తి', 'புதிய நபர்', 'ಹೊಸ ವ್ಯಕ್ತಿ', 'नवीन व्यक्ती', 'নতুন লোক', 'નવી વ્યક્તિ', 'പുതിയ ആൾ']
DEMO = ['demo', 'डेमो', 'డెమో', 'டெமோ', 'ಡೆಮೊ', 'ডেমো', 'ડેમો', 'ഡെമോ']   # "sample" only after go to / open
PEOPLE = ['people', 'voices', 'profiles', 'persons', 'लोग', 'వ్యక్తులు', 'மக்கள்', 'ಜನರು', 'लोक', 'লোকজন', 'લોકો',
          'ആളുകൾ']
SETTINGS = ['settings', 'setting', 'language', 'bhasha', 'भाषा', 'భాష', 'மொழி', 'ಭಾಷೆ', 'ভাষা', 'ભાષા', 'ഭാഷ']
# added: "add a person" said as verb + noun in any order ("naya person add karo", "కొత్త వ్యక్తిని జోడించు")
ADD_VERBS = {'add', 'jodo', 'जोड़ो', 'जोड़ें', 'జోడించు', 'జోడించండి', 'register', 'save', 'jodna', 'जोड़ना',
             'remember'}
PERSON_NOUNS = {'person', 'vyakti', 'व्यक्ति', 'banda', 'बंदा', 'aadmi', 'आदमी', 'someone', 'somebody', 'వ్యక్తి',
                'వ్యక్తిని', 'మనిషి', 'manishi', 'manishini'}
THIRD_PERSON = {'he', 'she', 'they', 'will', 'did', 'said', 'ne', 'ने', 'was', 'were'}
HOME = ['home', 'main screen', 'होम', 'హోమ్', 'ஹோம்', 'ಹೋಮ್', 'হোম', 'હોમ', 'ഹോം', 'conversations', 'recordings',
        'बातचीत', 'సంభాషణలు']
PROMISES = ['promises', 'promise list', 'tasks', 'vaade', 'vade', 'वादे', 'హామీలు', 'వాగ్దానాలు']
SEARCH = ['search', 'khojo', 'खोजो', 'వెతుకు']
# added: getting out of a question the app asked ("never mind"), and asking it to say its question again
CANCEL = ['cancel', 'never mind', 'nevermind', 'forget it', 'leave it', 'rehne do', 'rehene do', 'chhodo yaar',
          'रहने दो', 'cancel karo', 'vaddu', 'వద్దు', 'వదిలేయండి', 'वदिलेय', 'वेंडा', 'വേണ്ട', 'ரத்து', 'ರದ್ದು']
REPEAT = ['repeat', 'say again', 'say that again', 'say it again', 'come again', 'pardon', 'what did you say',
          'phir se', 'phir se bolo', 'dobara', 'fir se', 'फिर से', 'दोबारा', 'malli cheppu', 'malli cheppandi',
          'మళ్ళీ చెప్పు', 'మళ్ళీ చెప్పండి', 'once more', 'one more time']
# added: ending the "Anything else?" loop
DONE = ["that's all", 'thats all', "that's it", 'thats it', 'nothing', 'nothing else', 'no thanks', 'no thank you',
        'thanks', 'thank you', 'kuch nahi', 'कुछ नहीं', 'bas itna hi', 'emi ledu', 'ఏమీ లేదు', 'అంతే', 'ante',
        'enough', 'done']
MURMURS = {'hmm', 'hm', 'mm', 'mhm', 'uh', 'um', 'hmmm', 'umm', 'uhh', 'ah', 'aa', 'हम्म', 'హ్మ్', 'ம்ம்',
           # added: "hmm" as the Telugu and Hindi models write it
           'హమ్', 'ham', 'हमम', 'hamam', 'हम्'}
CLEAR_YES = [w for w in YES if w not in MURMURS and w != 'avenue']
# A lone "haan" / "ha" is what a murmur is most often heard as (the Hindi model wrote "hmm" as हाँ). Said alone
# it is a yes to a yes/no question, but not enough to keep someone's voice: the app asks again.
LONE_NASAL = {'haan', 'han', 'haa', 'ha', 'हाँ', 'हां', 'हा', 'హా', 'ఆ', 'హాన్', 'ha.', 'han.', 'ho', 'oh', 'हो',
              'ओह', 'ఓ', 'ఓహ్'}
# said with a yes in a longer answer: "sure, go ahead and save it", "हाँ, मेरी आवाज़ सेव कर लो"
CONSENT_SAVE = ['save', 'voice', 'go ahead', 'awaaz', 'aawaz', 'आवाज़', 'आवाज', 'सेव', 'గొంతు', 'సేవ్', 'kar lo',
                'कर लो', 'रख लो', 'rakh lo', 'remember']
CONSENT_WORDS = {'i', 'yes', 'yeah', 'yep', 'ok', 'okay', 'sure', 'fine', 'please', 'do', 'go', 'ahead', 'it', 'this',
                 'that', 'my', 'the', 'you', 'can', 'may', 'to', 'and', 'so', 'well', 'of', 'course', 'definitely',
                 'absolutely', 'alright', 'right', 'me', 'we', 'is', "that's", "it's", 'good', 'with', 'for', 'next',
                 'time', 'now', 'ji', 'haan', 'han', 'hai', 'theek', 'thik', 'bilkul', 'zaroor', 'kar', 'lo', 'do',
                 'karo', 'rakh', 'mera', 'meri', 'apni', 'naa', 'sare', 'avunu', 'cheyandi', 'cheyi', 'too', 'am',
                 'happy', 'consent', 'give', 'permission', 'allow', 'yes.', 'by', 'all', 'means', 'thanks', 'thank'}
# half-hearted: "hmm okay I guess", "maybe", "if you want" are not a clear agreement
CONSENT_HEDGE = ['i guess', 'i suppose', 'maybe', 'not sure', 'i think so', 'whatever', 'if you want', 'if you say so',
                 'shayad', 'शायद', 'dekhte hain', 'emo', 'ఏమో']
CONSENT_ASKING = ['what', 'why', 'how', 'should', 'wait', 'which', 'who', 'kya', 'kyun', 'kyon', 'kaise', 'enti',
                  'enduku', 'ela', 'ఏంటి', 'ఎందుకు', 'ఎలా', 'क्या', 'क्यों', 'कैसे']
NEGATIVE = ['not', "don't", 'dont', 'do not', 'disagree', 'never']

# added: single English words that speech-to-text wrote in Telugu or Devanagari letters (the failure that
# started this rewrite). Read as the English word by the rules.
MISSCRIPT = {
    'యెస్': 'yes', 'యస్': 'yes', 'ఎస్': 'yes', 'నో': 'no', 'ఓకే': 'okay', 'ఒకే': 'okay', 'స్టాప్': 'stop',
    'స్టార్ట్': 'start', 'స్కిప్': 'skip', 'క్యాన్సిల్': 'cancel', 'హెల్ప్': 'help', 'ప్లే': 'play', 'పాజ్': 'pause',
    'ఐ': 'i', 'అగ్రీ': 'agree', 'కరెక్ట్': 'correct', 'రైట్': 'right', 'రాంగ్': 'wrong', 'నెక్స్ట్': 'next',
    'येस': 'yes', 'यस': 'yes', 'ओके': 'okay', 'स्टॉप': 'stop', 'स्टाप': 'stop', 'स्टार्ट': 'start', 'स्किप': 'skip',
    'कैंसिल': 'cancel', 'हेल्प': 'help', 'प्ले': 'play', 'पॉज़': 'pause', 'पॉज': 'pause', 'आई': 'i', 'एग्री': 'agree',
    'करेक्ट': 'correct', 'राइट': 'right', 'रॉन्ग': 'wrong', 'नेक्स्ट': 'next', 'नो': 'no',
    # the naming phrases and screen names, as they come out in those letters
    'దిస్': 'this', 'దస్': 'that', 'దట్': 'that', 'దట్స్': "that's", 'ఇట్స్': "it's", 'ఈజ్': 'is', 'ఇజ్': 'is',
    'వుడ్': 'would', 'బీ': 'be', 'दिस': 'this', 'दैट': 'that', 'दैट्स': "that's", 'इट्स': "it's", 'इज़': 'is',
    'इज': 'is', 'वुड': 'would', 'बी': 'be', 'పీపుల్': 'people', 'पीपल': 'people', 'సెట్టింగ్స్': 'settings',
    'सेटिंग्स': 'settings', 'सेटिंग': 'settings', 'ఇంగ్లీష్': 'english', 'ఇంగ్లిష్': 'english', 'इंग्लिश': 'english',
    'రికార్డింగ్': 'recording', 'रिकॉर्डिंग': 'recording', 'रेकॉर्डिंग': 'recording', 'ரெக்கார்டிங்': 'recording',
    'ರೆಕಾರ್ಡಿಂಗ್': 'recording', 'রেকর্ডিং': 'recording', 'గో': 'go', 'गो': 'go', 'టూ': 'to', 'टू': 'to',
    'లెట్స్': "let's", 'लेट्स': "let's", 'ऐड': 'add', 'యాడ్': 'add', 'न्यू': 'new', 'న్యూ': 'new',
    'पर्सन': 'person', 'పర్సన్': 'person', 'शो': 'show', 'షో': 'show', 'హోమ్': 'home', 'होम': 'home',
    'ప్రామిసెస్': 'promises', 'प्रॉमिसेस': 'promises', 'సమ్మరీ': 'summary', 'समरी': 'summary',
    'इट': 'it', 'ఇట్': 'it', 'इन': 'in', 'व्हाट': 'what', 'వాట్': 'what', 'कैन': 'can', 'కెన్': 'can',
    'క్యాన్': 'can', 'हाउ': 'how', 'హౌ': 'how', 'मेनी': 'many', 'మెనీ': 'many', 'डिड': 'did', 'డిడ్': 'did',
    'द': 'the', 'ద': 'the', 'डॉक्टर': 'doctor', 'డాక్టర్': 'doctor', 'डोंट': "don't", 'డోంట్': "don't", 'ऐ': 'i',
    'టాబ్లెట్స్': 'tablets', 'टैबलेट्स': 'tablets', 'సే': 'say', 'ప్లీజ్': 'please', 'प्लीज़': 'please',
    'ది': 'the', 'నేమ్': 'name', 'नेम': 'name', 'మై': 'my', 'माय': 'my', 'హిజ్': 'his', 'हिज़': 'his',
    'ద్యాట్': 'that', 'ద్యాట్స్': "that's", 'वुल्ड': 'would', 'బి': 'be', 'ఇస్': 'is', 'स्पेकर': 'speaker',
    'హర్': 'her', 'రికార్డ్': 'record', 'रिकॉर्ड': 'record', 'वॉट्सऐप': 'whatsapp', 'వాట్సాప్': 'whatsapp',
    'వుల్': 'would', 'వుల్డ్': 'would', 'వుడ్డ్': 'would', 'वुड्ड': 'would', 'విల్': 'will', 'विल': 'will',
    'gota': 'go to', 'gotta': 'go to', 'goto': 'go to', 'टु': 'to', 'టు': 'to', 'సెర్చ్': 'search', 'सर्च': 'search', 'డెమో': 'demo', 'डेमो': 'demo', 'బ్యాక్': 'back',
    'बैक': 'back', 'ఒరిజినల్': 'original', 'ओरिजिनल': 'original', 'ప్రామిస్': 'promise', 'प्रॉमिस': 'promise',
    'प्रोमिसेस': 'promises', 'ప్రోమిసెస్': 'promises', 'టాస్క్స్': 'tasks', 'टास्क्स': 'tasks', 'ఓపెన్': 'open',
    'ओपन': 'open', 'పేజ్': 'page', 'पेज': 'page', 'एड': 'add', 'ఆడ్': 'add', 'ए': 'a', 'ఎ': 'a',
}

# Glue words that may sit around a one-word command or answer without changing it.
FILLER = {
    'please', 'now', 'the', 'a', 'my', 'all', 'okay', 'ok', 'go', 'to', 'open', 'show', 'me', 'take', "let's", 'lets',
    'page', 'screen', 'list', 'ji', 'andi', 'sir', 'madam', 'just', 'it', 'this', 'that', 'is', "it's", 'its',
    "that's", 'thats', 'one', 'jao', 'chalo', 'kholo', 'dikhao', 'karo', 'kar', 'do', 'kijiye', 'ki', 'ke', 'ka', 'pe',
    'par', 'mein', 'ko', 'cheyyi', 'cheyandi', 'chey', 'vellu', 'vellandi', 'choopinchu', 'chupinchu', 'kku', 'ku',
    'జీ', 'అండి', 'కి', 'కు', 'వెళ్ళు', 'వెళ్ళండి', 'చూపించు', 'చూపించండి', 'తెరువు', 'తెరవండి', 'చేయి', 'చేయండి',
    'जी', 'पर', 'पे', 'में', 'को', 'खोलो', 'दिखाओ', 'जाओ', 'चलो', 'करो', 'कीजिए', 'करें', 'oh', 'yes', 'haan',
    'again', 'new', 'conversation', 'meeting', 'now', 'here', 'can', 'you', 'could', 'would', 'change', 'badlo',
    'बदलो', 'మార్చు', 'marchu', 'లో', 'lo', 'में', 'karte', 'hain', 'karein', 'karenge', 'cheddam', 'చేద్దాం',
    'kotha', 'kottha', 'naya', 'nayi', 'nai', 'नई', 'नया', 'కొత్త', 'ఒక', 'ek', 'एक', 'సంభాషణ', 'बातचीत',
}
RECORDING = {'recording', 'record', 'பதிவைத்', 'பதிவை', 'பதிவு'}
START_VERBS = [w for w in START if w != 'recording']

# Questions: a sentence starting with one of these is asked, not told (lang.js QUESTION).
QUESTION = re.compile(
    r"^ (why|what|when|who|whom|whose|how|where|which|did|does|do|was|were|will|can|is|are|kya|kab|kaun|kyun|kyon|"
    r"kaise|kahan|kitn\S*|enduku|eppudu|evaru|ela|ekkada|क्या|कब|कौन|क्यों|कैसे|कहाँ|ఎందుకు|ఎప్పుడు|ఎవరు|ఏమి|ఏం) ")
POLITE = re.compile(r"^ (can|could|will|would) you ")
QUESTION_TAIL = re.compile(r" (kya|kab|kaun|kitne|kitni|kitna|kaise|kahan|enti|enni|eppudu|evaru|ekkada|ela|emi|"
                           r"emiti|entha|evariki|ఏమి|ఏం|ఎంత|ఎవరికి|ఏది|किसने|किसको|"
                           r"क्या|कब|कौन|कितने|कितनी|कितना|कैसे|कहाँ|ఏంటి|ఎన్ని|ఎప్పుడు|ఎవరు|ఎక్కడ|ఎలా|ఏమిటి|ఏమన్నారు|"
                           r"யார்|எப்போது|என்ன|ಯಾರು|ಯಾವಾಗ|ಏನು|কে|কখন|কী|কি) ")
# The word said first to speak to the app. 13 Dec: "Note" is the one the app teaches (one syllable; in a trial of
# nine candidates through /api/stt it was written first in 24 of 24 clips with Sarvam and 24 of 24 on this
# computer, against 22 and 16 for "WhoSaid": docs/benchmark.md, "The starting word"). "WhoSaid" and the ways
# recognisers write it are still taken.
WAKE = re.compile(r"^ (?:(?:hey|hi|ok|okay|hello|arre) )?(?:whosaid|who said|who's said|whose said|hu said|hoo said|"
                  r"who say|हू सेड|हु सेड|हूसेड|హూ సెడ్|హు సెడ్|హూసెడ్|note|नोट|నోట్) ")
# "note down the medicines", "note kar lo": the verb, not the app's name. The sentence is kept whole.
NOTE_VERB = re.compile(r"^ (?:(?:hey|hi|ok|okay|hello|arre) )?(?:note|नोट|నోట్) (?:down|that|this|it|kar|karo|karna|"
                       r"kijiye|kiya|book|pad|कर|करो|करना|कीजिए|किया|చేయి|చేయండి|చెయ్యి) ")
WAKE_MISHEARD = {'starve': 'start', 'star': 'start', 'stat': 'start', 'started': 'start', 'starts': 'start',
                 'stark': 'start', 'stopped': 'stop', 'stopp': 'stop', 'stops': 'stop'}
NAV = re.compile(r"^ (?:(?:please|ok|okay|now|um|uh|so|like|well|hey|just|can you|could you|would you|i want to|"
                 r"let's) )*(?:go to|go back to|back to|open|show me|show|take me to|let's go to|"
                 r"lets go to|let's open|lets open|switch to) (?:(?:the|my|all|our) )*(.+?) $")
# "I'd like to ...", "could you ...", "let me ...": what follows is what they want done.
WISH = re.compile(r"^ (?:(?:okay|ok|please|now|so|hey) )*(?:i'd like to|i would like to|i want to|i wanna|let's|lets|"
                  r"let us|let me|can you|could you|can we|could we|shall we|please|i need to|we want to|"
                  r"we need to) (?:please )?(.+?) $")
OTHER_CONVERSATIONS = re.compile(
    r" (other|others|all|every|across|baaki|sab|sabhi|saari|doosri|dusri|doosre|dusre|vere|inkoka|ఇతర|అన్ని|వేరే|"
    r"अन्य|सभी|सारी|बाकी|दूसरी|दूसरे) (?:\S+ ){0,2}"
    r"(conversation|conversations|recording|recordings|meeting|meetings|baat|baatcheet|बातचीत|సంభాషణ|సంభాషణల్లో|"
    r"సంభాషణలలో|సంభాషణలు) ")
OTHER_CONVERSATIONS_2 = re.compile(r" (anywhere else|everything i recorded|ever|any conversation|all conversations|"
                                   r"any (?:of )?(?:my |the )?(?:other )?(?:conversations|recordings|meetings)) ")

PREFIXES = [
    "no no", "no", "nahi", "nahin", "kaadu", "नहीं", "కాదు",
    "this is", "that is", "that's", "thats", "it's", "its", "it is", "he is", "she is", "he's", "she's",
    "his name is", "her name is", "their name is", "the name is", "name is", "my name is", "i am", "i'm",
    "call him", "call her", "this one is", "that one is",
    "ye to", "yeh to", "ye hai", "yeh hai", "ye", "yeh", "ya", "wo", "woh", "inka naam", "iska naam", "unka naam",
    "mera naam", "naam", "idi", "eeyana", "eeyana peru", "aame", "ame", "atanu", "ivaru", "ithu", "ivar", "peru",
    "naa peru", "ये तो", "ये", "यह", "वो", "इनका नाम", "इसका नाम", "उनका नाम", "मेरा नाम", "नाम",
    "ఇది", "ఈయన", "ఈమె", "ఈయన పేరు", "ఈమె పేరు", "పేరు", "నా పేరు", "இது", "இவர்", "இவர் பெயர்", "ಇವರು", "ಇದು",
    "பெயர்", "என் பெயர்", "ಇವರ ಹೆಸರು", "ಹೆಸರು", "ನನ್ನ ಹೆಸರು", "हे", "यांचे नाव", "त्यांचे नाव", "माझे नाव",
    "ইনি", "উনি", "তিনি", "এটা", "এর নাম", "ওর নাম", "ওঁর নাম", "ওনার নাম", "আমার নাম", "নাম", "આ", "આમનું નામ",
    "તેમનું નામ", "મારું નામ", "નામ", "ഇത്", "ഇവർ", "ഇദ്ദേഹം", "പേര്", "എന്റെ പേര്",
    # added: answers to "Who is this?" heard tonight and their close forms
    "that would be", "it would be", "this would be", "that will be", "i think", "i think it's", "i think that's",
    "i think this is", "maybe", "probably", "he's called", "she's called", "it was", "that was", "yeah", "yes",
    "oh", "um", "uh", "hmm", "ji", "ఇది మా", "ఇతను", "ఆమె", "అతను", "dis is", "dat is", "dats", "a", "is", "the speaker is", "this speaker is", "the voice is",
    "this voice is", "that's me", "it's me", "this is me",
    # Telugu "he" / "she" (respectful), spoken and romanised
    "ఆయన", "ఆయన పేరు", "ఆవిడ", "ఆవిడ పేరు", "ఈవిడ", "ఈవిడ పేరు", "ayana", "ayana peru", "aayana", "aayana peru",
    "aavida", "aavida peru", "avida", "eevida", "eevida peru",
    # who they are to the speaker, said before the name ("that's my uncle Prakash", "ये मेरी बहन कविता है")
    "my uncle", "my aunt", "my aunty", "my friend", "my brother", "my sister", "my father", "my mother", "my dad",
    "my mom", "my mum", "my wife", "my husband", "my son", "my daughter", "my boss", "my colleague", "my cousin",
    "my neighbour", "my neighbor", "my teacher", "my classmate", "my roommate", "my teammate", "my manager",
    "our friend", "our teacher", "our doctor", "and", "well", "so", "ah", "okay", "ok",
    "mera bhai", "meri behen", "meri behan", "mera dost", "meri dost", "mere papa", "meri mummy", "mere dost",
    "मेरा भाई", "मेरी बहन", "मेरा दोस्त", "मेरी दोस्त", "मेरे दोस्त", "मेरे पापा", "मेरी मम्मी", "मेरे पिताजी",
    "मेरी माँ", "मेरी पत्नी", "मेरे पति", "naa friend", "maa anna", "maa akka", "maa tammudu", "maa chelli",
    "maa nanna", "maa amma", "నా ఫ్రెండ్", "మా అన్న", "మా అక్క", "మా తమ్ముడు", "మా చెల్లి", "మా నాన్న", "మా అమ్మ",
    "నా స్నేహితుడు", "నా స్నేహితురాలు",
    # filler before a name in Hindi and Telugu speech
    "arre", "ye toh", "yeh toh", "apne", "apna", "adi", "adi maa", "idi maa", "maa", "మా", "అది", "అది మా",
    # "this is" / "he is" in other languages, as the Latin readings of their scripts come out (ivaru, eta, yahi)
    "यही", "yahi", "yehi", "ye hi", "yahi to", "itanu", "ithanu", "eeme", "ivanu", "ivalu", "idu", "eta", "ini",
    "uni", "idhu", "ivar", "ithu",
]
SUFFIXES = ["hai", "hain", "he", "h", "hu", "hoon", "here", "is", "speaking", "ji hai", "garu", "అండి", "है", "हैं",
            "హే", "గారు", "ಅವರು", "தான்", "आहे", "आहेत", "છે", "ആണ്",
            "ji", "जी", "gaaru", "garu andi", "గారు అండి", "అని", "ani", "bhai", "andi", "hain", "haya", "hay", "hey",
            "ahe", "aahe", "achhe"]  # added: honorifics said after a name

def _nfc_all() -> None:
    """Indian-script words compare in one Unicode form (ड़ typed two ways)."""
    g = globals()
    for k in ("YES", "NO", "AGREE", "SKIP", "START", "STOP", "STOP_LOOSE", "HELP", "BACK", "ADD_PHRASES",
              "ADD_WORDS", "DEMO", "PEOPLE", "SETTINGS", "HOME", "PROMISES", "SEARCH", "CANCEL", "REPEAT", "DONE",
              "CLEAR_YES", "START_VERBS", "PREFIXES", "SUFFIXES"):
        g[k] = [unicodedata.normalize("NFC", w) for w in g[k]]
    for k in ("FILLER", "MURMURS", "LONE_NASAL", "ADD_VERBS", "PERSON_NOUNS", "RECORDING", "THIRD_PERSON"):
        g[k] = {unicodedata.normalize("NFC", w) for w in g[k]}
    g["MISSCRIPT"] = {unicodedata.normalize("NFC", k): v for k, v in g["MISSCRIPT"].items()}


_nfc_all()
PREFIXES_SORTED = sorted(set(PREFIXES), key=len, reverse=True)
PREFIX_SET = {p for p in PREFIXES if is_latin(p) and " " not in p} - {"a", "is", "no", "yes", "oh", "maa", "ji"}
SUFFIX_SET = {s for s in SUFFIXES if is_latin(s) and len(s) >= 3}

# Words that are never part of a person's name: if one is left after the naming words are taken off, the
# utterance was a sentence, not a name, and the model reads it.
NOT_NAME = {
    'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been', 'would', 'will', 'should', 'could', 'can', 'i', 'you',
    'he', 'she', 'it', 'we', 'they', 'my', 'your', 'his', 'her', 'our', 'their', 'this', 'that', 'these', 'those',
    'what', 'who', 'when', 'where', 'why', 'how', 'which', 'not', 'and', 'or', 'but', 'to', 'of', 'in', 'on', 'at',
    'for', 'with', 'from', 'by', 'about', 'so', 'do', 'does', 'did', 'have', 'has', 'had', 'think', 'know', 'said',
    'say', 'tell', 'me', 'him', 'them', 'us', 'please', 'sorry', 'hello', 'hi', 'here', 'there', 'then', 'now',
    'just', 'also', 'very', 'one', 'two', 'speaker', 'voice', 'name', 'person', 'same', 'like', 'if', 'all', 'any',
    'some', 'go', 'open', 'show', 'add', 'new', 'save', 'send', 'share', 'play', 'pause', 'summary', 'english',
    'original', 'translate', 'again', 'wait', 'cancel', 'repeat', 'help', 'home', 'people', 'settings', 'search',
    'demo', 'promises', 'tasks', 'back', 'kya', 'hai', 'ka', 'ki', 'ke', 'ko', 'ne', 'se', 'mein', 'aur', 'toh',
    'kaun', 'kab', 'kyun', 'kaise', 'idi', 'adi', 'enti', 'evaru', 'ela', 'emi', 'ledu', 'unnaru', 'chesaru',
    'cheppu', 'bolo', 'karo', 'wala', 'wali', 'don', "don't", 'dont', 'does', 'think', 'maybe', 'okay', 'ok',
    'everyone', 'nobody', 'somebody', 'someone', 'it’s', 'thing', 'blood', 'sample', 'test', 'report',
}
for _lst in (YES, NO, AGREE, SKIP, START, STOP, STOP_LOOSE, HELP, BACK, PEOPLE, SETTINGS, HOME, PROMISES, SEARCH,
             CANCEL, REPEAT, DEMO):
    for _w in _lst:
        if " " not in _w:
            NOT_NAME.add(_w)
# added: words that follow "I am" / "it is" without being a name, and pronouns said alone
NOT_NAME |= {'fine', 'good', 'great', 'sorry', 'late', 'sure', 'ready', 'done', 'busy', 'coming', 'going', 'right',
             'wrong', 'old', 'different', 'only', 'still', 'well', 'okay', 'happy', 'tired', 'free', 'early', 'here',
             'him', 'her', 'mine', 'yours', 'that', 'guy', 'man', 'woman', 'lady', 'boy', 'girl', 'one', 'it',
             'मैं', 'मै', 'हम', 'तुम', 'आप', 'वो', 'ये', 'నేను', 'నువ్వు', 'మీరు', 'అతను', 'ఆమె', 'వాళ్ళు', 'main',
             'mai', 'hum', 'aap', 'tum', 'nenu', 'meeru', 'nuvvu'}
# said instead of a name to "Who is this?": "no clue", "play it again", "wait", "that is me", "the same person as
# before", "the nurse", "ye meri maa hai"
NOT_NAME |= {'clue', 'idea', 'again', 'wait', 'me', 'myself', 'before', 'same', 'perfect', 'almost', 'minute', 'moment',
             'hold', 'course', 'nurse', 'assistant', 'patient', 'teacher', 'student', 'person', 'someone', 'somebody',
             'nobody', 'anyone', 'mother', 'father', 'mom', 'mum', 'mummy', 'dad', 'papa', 'wife', 'husband', 'brother',
             'sister', 'uncle', 'aunt', 'aunty', 'friend', 'boss', 'colleague', 'maa', 'meri', 'mera', 'mere', 'amma',
             'nanna', 'bhai', 'behen', 'dost', 'play', 'replay', 'repeat', 'listen', 'hear', 'please', 'know', 'think',
             'remember', 'recognise', 'recognize', 'माँ', 'मां', 'पापा', 'मम्मी', 'भाई', 'बहन', 'दोस्त', 'అమ్మ', 'నాన్న'}
NOT_NAME |= {'do', 'rehne', 'rahne', 'rahane', 'chhod', 'chhor', 'chod', 'alag', 'vere', 'mat', 'bhejo', 'agla',
             'agala', 'tappu', 'telidu', 'tarvata', 'रहने', 'दो', 'छोड़', 'अलग', 'वेरे', 'వేరే', 'मत', 'भेजो', 'अगला',
             'తప్పు', 'తర్వాత', 'send', 'ahead', 'different', 'separate'}
NOT_NAME |= set(MISSCRIPT) | MURMURS
COMMAND_WORDS = {w for lst in (START, STOP, STOP_LOOSE, HELP, BACK, DEMO, PEOPLE, SETTINGS, HOME, PROMISES, SEARCH,
                               CANCEL, REPEAT, YES, NO, SKIP) for w in lst if " " not in w} | FILLER | {
    'play', 'pause', 'summary', 'english', 'original', 'translate', 'whosaid', 'note'}
# Ordinary English words: a "name" made of them ("Mx enough") is suspect when the other readings don't back it.
COMMON_EN = {
    'enough', 'three', 'year', 'years', 'more', 'less', 'much', 'many', 'some', 'thing', 'things', 'way', 'day', 'days',
    'time', 'times', 'good', 'bad', 'new', 'old', 'big', 'small', 'long', 'little', 'own', 'other', 'same', 'next',
    'last', 'first', 'second', 'great', 'high', 'low', 'early', 'young', 'important', 'few', 'public', 'able', 'free',
    'full', 'sure', 'real', 'best', 'better', 'true', 'whole', 'clear', 'hard', 'easy', 'strong', 'possible', 'open',
    'man', 'men', 'woman', 'women', 'child', 'people', 'world', 'life', 'hand', 'part', 'place', 'case', 'week',
    'company', 'system', 'program', 'question', 'work', 'number', 'night', 'point', 'home', 'water', 'room', 'mother',
    'area', 'money', 'story', 'fact', 'month', 'lot', 'right', 'study', 'book', 'eye', 'job', 'word', 'business',
    'issue', 'side', 'kind', 'head', 'house', 'service', 'friend', 'father', 'power', 'hour', 'game', 'line', 'end',
    'member', 'law', 'car', 'city', 'name', 'team', 'minute', 'idea', 'kid', 'body', 'information', 'back', 'face',
    'others', 'level', 'office', 'door', 'health', 'person', 'art', 'war', 'history', 'party', 'result', 'change',
    'morning', 'reason', 'research', 'girl', 'guy', 'moment', 'air', 'teacher', 'force', 'education', 'avenue',
    'street', 'road', 'and', 'or', 'but', 'so', 'then', 'there', 'here', 'now', 'well', 'also', 'only', 'just',
    'very', 'even', 'still', 'too', 'again', 'never', 'always', 'often', 'ever', 'once', 'all', 'any', 'each', 'every',
    'both', 'either', 'neither', 'none', 'nothing', 'something', 'anything', 'everything', 'one', 'two', 'four',
    'five', 'six', 'seven', 'eight', 'nine', 'ten', 'hundred', 'thousand', 'go', 'get', 'make', 'know', 'think',
    'take', 'see', 'come', 'want', 'look', 'use', 'find', 'give', 'tell', 'call', 'try', 'ask', 'need', 'feel',
    'become', 'leave', 'put', 'mean', 'keep', 'let', 'begin', 'seem', 'help', 'talk', 'turn', 'show', 'hear', 'play',
    'run', 'move', 'live', 'believe', 'bring', 'happen', 'write', 'sit', 'stand', 'lose', 'pay', 'meet', 'include',
    'continue', 'set', 'learn', 'lead', 'understand', 'watch', 'follow', 'stop', 'create', 'speak', 'read', 'spend',
    'grow', 'walk', 'win', 'offer', 'remember', 'love', 'consider', 'appear', 'buy', 'wait', 'serve', 'die', 'send',
    'expect', 'build', 'stay', 'fall', 'cut', 'reach', 'kill', 'remain', 'suggest', 'raise', 'pass', 'sell',
    'require', 'report', 'decide', 'pull', 'is', 'was', 'be', 'are', 'not', 'yes', 'no', 'okay', 'please', 'thanks',
}
NOT_NAME -= {'dr'}

NUM = {'one': 1, 'two': 2, 'to': 2, 'too': 2, 'do': 2, 'three': 3, 'tree': 3, 'four': 4, 'for': 4, 'five': 5,
       'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10, 'eleven': 11, 'twelve': 12, 'ek': 1, 'teen': 3,
       'char': 4, 'paanch': 5, 'okati': 1, 'rendu': 2, 'moodu': 3, 'nalugu': 4, 'एक': 1, 'दो': 2, 'तीन': 3,
       'चार': 4, 'पांच': 5, 'ఒకటి': 1, 'రెండు': 2, 'మూడు': 3, 'నాలుగు': 4}
ORDINAL = {'first': 1, 'second': 2, 'third': 3, 'fourth': 4, 'fifth': 5, 'sixth': 6, '1st': 1, '2nd': 2, '3rd': 3,
           '4th': 4, '5th': 5, '6th': 6, 'pehla': 1, 'pehle': 1, 'doosra': 2, 'dusra': 2, 'teesra': 3, 'tisra': 3}
SPEAKER_WORDS = r"(?:speaker|spiker|speakar|स्पीकर|స్పీకర్|ஸ்பீக்கர்|ಸ್ಪೀಕರ್)"


def speaker_digits(t: str) -> str:
    """'speaker two' / 'स्पीकर दो' / 'speaker to' -> 'speaker 2' (recognisers write either)."""
    def sub(m):
        w = m.group(2)
        n = w if w.isdigit() else str(NUM.get(w, w))
        return f" speaker {n} "
    t = re.sub(r" " + SPEAKER_WORDS + r" (?:number |no |#)?(\S+) ", lambda m: f" speaker {m.group(1)} ", t)
    # "the second speaker", "pehla speaker" -> "speaker 2", "speaker 1"
    t = re.sub(r" (?:the )?(first|second|third|fourth|fifth|sixth|1st|2nd|3rd|4th|5th|6th|pehla|pehle|doosra|dusra|"
               r"teesra|tisra) (?:speaker|voice|person) ", lambda m: f" speaker {ORDINAL[m.group(1)]} ", t)
    for _ in range(2):  # overlapping matches ("speaker two and speaker five")
        t = re.sub(r" (speaker) (\S+) ", lambda m: sub(m) if (m.group(2).isdigit() or m.group(2) in NUM)
                   else m.group(0), t)
    return t


# ---- script to Latin letters -------------------------------------------------
# The Brahmic scripts of India share one layout in Unicode (same offset from each block's start), so one table
# reads all nine. Rough on purpose: good enough to check a name against what was heard, and to write a name in
# Latin letters when no model is there.

_BLOCKS = {0x0900: "hi", 0x0980: "bn", 0x0A00: "pa", 0x0A80: "gu", 0x0B00: "or", 0x0B80: "ta", 0x0C00: "te",
           0x0C80: "kn", 0x0D00: "ml"}
_SCHWA_DROPPED = {"hi", "bn", "pa", "gu", "or"}   # these drop the last "a" of a word: रमेश = Ramesh
_V = {0x05: "a", 0x06: "a", 0x07: "i", 0x08: "i", 0x09: "u", 0x0A: "u", 0x0B: "ri", 0x0E: "e", 0x0F: "e",
      0x10: "ai", 0x12: "o", 0x13: "o", 0x14: "au"}
_C = {0x15: "k", 0x16: "kh", 0x17: "g", 0x18: "gh", 0x19: "n", 0x1A: "ch", 0x1B: "chh", 0x1C: "j", 0x1D: "jh",
      0x1E: "n", 0x1F: "t", 0x20: "th", 0x21: "d", 0x22: "dh", 0x23: "n", 0x24: "t", 0x25: "th", 0x26: "d",
      0x27: "dh", 0x28: "n", 0x29: "n", 0x2A: "p", 0x2B: "ph", 0x2C: "b", 0x2D: "bh", 0x2E: "m", 0x2F: "y",
      0x30: "r", 0x31: "r", 0x32: "l", 0x33: "l", 0x34: "zh", 0x35: "v", 0x36: "sh", 0x37: "sh", 0x38: "s",
      0x39: "h", 0x58: "q", 0x59: "kh", 0x5A: "g", 0x5B: "z", 0x5C: "r", 0x5D: "rh", 0x5E: "f", 0x5F: "y"}
_M = {0x3E: "a", 0x3F: "i", 0x40: "i", 0x41: "u", 0x42: "u", 0x43: "ri", 0x46: "e", 0x47: "e", 0x48: "ai",
      0x4A: "o", 0x4B: "o", 0x4C: "au", 0x57: "au"}
_NUKTA = {"j": "z", "ph": "f", "d": "r", "dh": "rh", "k": "k", "kh": "kh", "g": "g"}
_CHILLU = {0x0D7A: "n", 0x0D7B: "n", 0x0D7C: "r", 0x0D7D: "l", 0x0D7E: "l", 0x0D7F: "k", 0x0D54: "m"}


def _block(cp: int):
    for start, lang in _BLOCKS.items():
        if start <= cp < start + 0x80:
            return start, lang
    return None, None


def translit(text: str) -> str:
    """Indian scripts to rough Latin letters; Latin text is returned lower-cased."""
    out: list[str] = []
    pending = ""        # a consonant still carrying its inherent "a"
    lang = None
    word_has_indic = False

    def flush(end_of_word: bool):
        nonlocal pending
        if pending:
            out.append(pending + ("" if (end_of_word and lang in _SCHWA_DROPPED) else "a"))
            pending = ""

    for ch in text or "":
        cp = ord(ch)
        start, blang = _block(cp)
        if cp in _CHILLU:
            flush(False)
            out.append(_CHILLU[cp])
            continue
        if start is None:
            flush(True)
            word_has_indic = False
            out.append(ch.lower())
            continue
        lang = blang
        word_has_indic = True
        off = cp - start
        if off in _C:
            flush(False)
            pending = _C[off]
        elif off == 0x3C:                       # nukta: ज़ = z
            if pending:
                pending = _NUKTA.get(pending, pending)
        elif off in _M:
            if pending:
                out.append(pending)
                pending = ""
            out.append(_M[off])
        elif off == 0x4D:                       # virama: no vowel
            if pending:
                out.append(pending)
                pending = ""
        elif off in _V:
            flush(False)
            out.append(_V[off])
        elif off in (0x01, 0x02):               # candrabindu, anusvara
            flush(False)
            out.append("n")
        elif off == 0x03:
            flush(False)
            out.append("h")
        elif 0x66 <= off <= 0x6F:               # digits
            flush(True)
            out.append(str(off - 0x66))
        else:
            flush(False)
    flush(True)
    return "".join(out).lower().replace("jn", "gn")   # ज्ञ / జ్ఞ: Mokshagna, Pragna


def phon(word: str) -> str:
    """A rough sound key for comparing spellings: Shrinivas ~ Srinivas, Lakshmi ~ Laxmi, Rames ~ Ramesh."""
    w = translit(word).lower()
    w = re.sub(r"[^a-z]", "", w)
    for a, b in (("x", "ksh"), ("aa", "a"), ("ee", "i"), ("oo", "u"), ("ou", "u"), ("w", "v"), ("ph", "f"),
                 ("q", "k"), ("z", "j"), ("ck", "k"), ("y", "i")):
        w = w.replace(a, b)
    w = re.sub(r"([kgcjtdpbs])h", r"\1", w)   # aspirates: kh = k, sh = s, th = t
    w = re.sub(r"(.)\1+", r"\1", w)          # double letters
    if len(w) > 3 and w.endswith("a"):
        w = w[:-1]
    w = re.sub(r"avu?$", "ao", w)            # राव / రావు = Rao
    return w


def edit_distance(a: str, b: str) -> int:
    d = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(b) + 1):
            cur = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, prev + (a[i - 1] != b[j - 1]))
            prev = cur
    return d[len(b)]


TITLES = {"dr": "Dr", "doctor": "Dr", "dr.": "Dr", "mr": "Mr", "mrs": "Mrs", "ms": "Ms", "डॉक्टर": "Dr",
          "डॉ": "Dr", "డాక్టర్": "Dr", "డా": "Dr"}
HONORIFICS = {"ji", "garu", "gaaru", "sir", "madam", "aunty", "uncle", "bhai", "didi", "anna", "akka", "saab",
              "sahab", "जी", "గారు", "అండి", "andi"}


def clean_name(name: str) -> str:
    """'priya ji' -> 'Priya', 'doctor rao' -> 'Dr Rao', 'లక్ష్మి' -> 'Lakshmi'. At most three words."""
    parts = [p for p in re.split(r"[\s,.!?;:\"]+", (name or "").strip()) if p]
    out = []
    for i, p in enumerate(parts):
        low = p.lower()
        if low in TITLES and i < len(parts) - 1:
            out.append(TITLES[low])
            continue
        if low in HONORIFICS:
            continue
        if not is_latin(p):
            p = translit(p)
            if p in HONORIFICS or p in ("akka", "anna", "didi", "bhaiya", "chacha", "mama", "atta"):
                continue
        p = re.sub(r"[^A-Za-z'-]", "", p)
        if not p:
            continue
        out.append(p if any(c.isupper() for c in p[1:]) or p[0].isupper() else p[0].upper() + p[1:])
    return " ".join(out[:3])


def _key_words(name: str) -> list[str]:
    return [phon(w) for w in name.split() if w.lower() not in TITLES and w not in ("Dr", "Mr", "Mrs", "Ms")]


def snap_known(name: str, known: list[str], loose: bool = False) -> str:
    """The known spelling of a name, if it sounds the same (loose: up to 2 letters off, for voices already
    on screen; a new name only snaps when it sounds exactly the same, so Riya never becomes Priya)."""
    if not name:
        return name
    keys = "".join(_key_words(name)) or phon(name)
    best, best_d = None, 99
    for k in known:
        kk = "".join(_key_words(k)) or phon(k)
        if not kk:
            continue
        d = edit_distance(keys, kk)
        if d < best_d:
            best, best_d = k, d
    if best is not None and (best_d == 0 or (loose and best_d <= 2 and len(keys) >= 4)):
        return best
    return name


def supported(name: str, evidence: str) -> bool:
    """Is every word of the name (titles aside) found, in any script and close spelling, in what was heard?"""
    ev = [phon(w) for w in norm(evidence).split()]
    ev_joined = "".join(ev)
    for key in _key_words(name):
        if not key:
            continue
        tol = max(1, len(key) // 3)
        if not any(edit_distance(key, e) <= tol for e in ev) and key not in ev_joined:
            return False
    return True


# ---- request -------------------------------------------------------------------

def _clip(s, n=300) -> str:
    return str(s or "").strip()[:n]


def request(body: dict) -> dict:
    """The request with defaults. An old caller ({text, expect: command|name}) is marked `legacy`."""
    # An old caller sends only text and expect ("command" or "name"); any other field means the new contract.
    legacy = set(body) <= {"text", "expect"} and body.get("expect", "command") in ("command", "name")
    expect = body.get("expect") or "any"
    if expect == "command":
        expect = "any"
    if expect not in EXPECTS:
        expect = "any"
    screen = body.get("screen") or ""
    if screen not in SCREENS:
        screen = ""
    out = {
        "text": _clip(body.get("text")),
        "english": _clip(body.get("english")),
        "alternatives": [_clip(a) for a in (body.get("alternatives") or [])[:3] if _clip(a)],
        "screen": screen,
        "expect": expect,
        "asked": _clip(body.get("asked"), 200),
        "lang": _clip(body.get("lang"), 10),
        "speakers": [_clip(s, 60) for s in (body.get("speakers") or [])[:12] if _clip(s, 60)],
        "people": [_clip(s, 60) for s in (body.get("people") or [])[:40] if _clip(s, 60)],
        "legacy": legacy,
    }
    # Names a voice or person can be called by: saved people and named voices, without the "?" of a guess.
    names: list[str] = []
    for x in out["people"] + out["speakers"]:
        x = x.rstrip("?").strip()
        if x and not re.fullmatch(r"(?i)speaker \d+", x) and x not in names:
            names.append(x)
    out["names"] = names
    return out


def blank(intent: str = "unknown", **slots) -> dict:
    out = {"intent": intent, "name": "", "a": "", "b": "", "to": "", "question": "", "scope": "", "said": "",
           "denied": False, "wake": False, "source": "rules"}
    out.update(slots)
    return out


# ---- rules -----------------------------------------------------------------------

def _demisscript(t: str) -> str:
    return " " + " ".join(MISSCRIPT.get(w, w) for w in t.split()) + " "


def english_said(t: str) -> str:
    """English said but written in Indian letters ("దస్ వుడ్ బీ మోక్షగ్న"): the English, with the words that are
    not English (names) in Latin letters. '' when most of it is not English in disguise."""
    ws = t.split()
    indic = [w for w in ws if not is_latin(w)]
    mapped = [w for w in indic if w in MISSCRIPT]
    if not indic or len(mapped) < max(2, 0.6 * len(indic)) and not (len(ws) == 1 and mapped):
        return ""
    out = [MISSCRIPT.get(w) or clean_name(w) or w for w in ws]
    text = " ".join(out)
    return text[:1].upper() + text[1:]


def is_question(t: str, raw: str = "") -> bool:
    if POLITE.match(t):
        return False
    if re.match(r"^ (?:please )?(?:tell me|remind me|mujhe batao|batao|naaku cheppu) (?:what|who|when|where|why|how|"
                r"which|about|kya|kaun|kab) ", t):
        return True
    if QUESTION.match(t) or QUESTION_TAIL.search(t):
        return True
    if "?" in raw or "？" in raw:
        # Speech-to-text puts "?" on short commands ("Who said Start?"): 1-3 command words are not a question.
        ws = t.split()
        return not (len(ws) <= 3 and all(w in COMMAND_WORDS for w in ws))
    return False


def only_words(t: str, keys, extra=FILLER) -> bool:
    """Every word is one of the keys or a glue word, and at least one key is there."""
    multi = [k for k in keys if " " in k]
    s = t
    hit = False
    for k in sorted(multi, key=len, reverse=True):
        if f" {k} " in s:
            s = s.replace(f" {k} ", " ")
            hit = True
    single = {k for k in keys if " " not in k}
    ws = [w if w in single or w in extra else _near(w, single) for w in s.split()]
    hit = hit or any(w in single for w in ws)
    return hit and all(w in single or w in extra for w in ws)


def _near(w: str, keys) -> str:
    """A long keyword heard with one letter wrong ("prromises"): the keyword. Short words must be exact."""
    if len(w) < 6 or not is_latin(w):
        return w
    for k in keys:
        if len(k) >= 6 and abs(len(k) - len(w)) <= 1 and edit_distance(w, k) <= 1:
            return k
    return w


LEAD_WORDS = {'that', 'this', 'it', 'would', 'will', 'be', 'the', 'is', "that's", "it's", 'was', 'he', 'she'}


def extract_name(t: str) -> tuple[str, bool]:
    """lang.js extractName: naming words off the front and back. Returns (what is left, whether any came off)."""
    t = t.strip()
    stripped = False
    changed = True
    while changed and t:
        changed = False
        for p in PREFIXES_SORTED:
            if t == p:
                return "", True
            if t.startswith(p + " "):
                t = t[len(p) + 1:].strip()
                changed = stripped = True
                break
        ws = t.split()
        # a naming word in another script than its own ("ఇవరు" is Kannada ivaru in Telugu letters)
        if not changed and len(ws) > 1 and not is_latin(ws[0]) and translit(ws[0]) in PREFIX_SET:
            t, changed, stripped = " ".join(ws[1:]), True, True
        if not changed and len(ws) > 1 and not is_latin(ws[-1]) and translit(ws[-1]) in SUFFIX_SET:
            t, changed, stripped = " ".join(ws[:-1]), True, True
        for s in SUFFIXES:
            if t.endswith(" " + s):
                t = t[: -(len(s) + 1)].strip()
                changed = stripped = True
                break
    # "that would the Mokshagna", "it is the Ramesh": small words a short clip leaves in front of the name
    ws = t.split()
    while len(ws) > 1 and ws[0] in LEAD_WORDS:
        ws.pop(0)
        stripped = True
    t = " ".join(ws)
    t = re.sub(r"(\S{2,})ാണ്$", r"\1്", t)
    # "Anjali from the office", "Ravi in the blue shirt": the name is what comes before
    cut = re.sub(r"^(\S+(?: \S+)?) (?:from|at|in|of|who|and he|and she) .+$", r"\1", t)
    if cut != t and not any(w in NOT_NAME or w in COMMON_EN for w in cut.split()) and (stripped or is_latin(cut)):
        t, stripped = cut, True
    return " ".join(t.split()[:4]), stripped


def plausible_name(left: str, stripped: bool, n_words: int, known: list[str]) -> tuple[str, bool]:
    """(name, sure). Sure: a Latin name of 1-3 words with no sentence words, or a name in an Indian script that
    sounds exactly like a known one. A name in an Indian script is otherwise only a guess: the model spells it
    better in Latin letters than the table does."""
    ws = left.split()
    if not ws or len(ws) > 3 or n_words > (8 if stripped else 6):
        return "", False
    if any(w in NOT_NAME or w.isdigit() for w in ws):
        return "", False
    if len(ws) == 1 and ws[0] in TITLES:      # "doctor" alone is not a name
        return "", False
    if not stripped and n_words > 3:
        return "", False
    if is_latin(left):
        if not all(re.fullmatch(r"[a-z][a-z'.-]*", w) for w in ws):
            return "", False
        name = snap_known(clean_name(left), known)
        # three unknown words with no "this is" in front may be a sentence in a language the lists don't cover
        return name, stripped or len(ws) <= 2 or name in known
    if len(ws) > 2 or (not stripped and n_words > 2):
        # "ट वरू रमेश": stray sounds before a common first name are a naming word heard badly. Only a guess.
        tidy = tidy_name(clean_name(left), known)
        if n_words <= 3 and len(tidy.split()) == 1 and common_name(tidy):
            return snap_known(tidy, known), False
        return "", False
    name = clean_name(left)
    if not name:
        return "", False
    snapped = snap_known(name, known)
    return snapped, snapped in known


def _label(x: str, r: dict, loose: bool = True) -> str:
    """A voice or person said in words -> the label shown in the app ('speaker to' -> 'Speaker 2')."""
    t = speaker_digits(norm(x))
    if t.strip() in NUM or t.strip().isdigit():          # "speaker two and one": the one is a speaker too
        t = f" speaker {NUM.get(t.strip(), t.strip())} "
    m = re.search(r" speaker (\d+) ", t)
    if m:
        lab = f"Speaker {m.group(1)}"
        for s in r["speakers"]:
            if s.lower() == lab.lower():
                return s
        return lab
    name = clean_name(x)
    if not name:
        return ""
    return snap_known(name, r["names"], loose=loose)


def _scope(r: dict, text: str) -> str:
    t = norm(text)
    if OTHER_CONVERSATIONS.search(t) or OTHER_CONVERSATIONS_2.search(t):
        return "all"
    if r["screen"] in CONVERSATION_SCREENS and (r["speakers"] or r["screen"] == "results"):
        return "this"
    return "all"


def _cmd_rules(t: str, raw: str, r: dict) -> dict | None:
    """Commands that need no model: said in so many words."""
    screen, n = r["screen"], len(t.split())
    if has_any(t, HELP_PHRASES) or (t.startswith(" what can i ") and n <= 4):
        return blank("help")
    if screen == "results" and n <= 7:
        if re.match(r"^ (?:what is|what's|whats|give me|tell me|can i (?:hear|get|have)|let me hear) (?:the |a )?"
                    r"(?:summary|recap|gist)(?: of (?:this|it|the conversation))? $", t) \
                or re.match(r"^ (?:please )?(?:sum (?:it|this|that) up|summarise (?:it|this)|summarize (?:it|this)) $", t):
            return blank("summary")
        if re.match(r"^ (?:please )?(?:switch|change|go|turn)(?: it| this)? (?:to|into|in) english $", t):
            return blank("english")
        if re.match(r"^ (?:please )?(?:(?:switch|change|go)(?: it)? )?back to (?:the )?original $", t):
            return blank("original")
    if is_question(t, raw):
        # "Can I register my voice?" is a request to do it
        if re.match(r"^ (?:can|could|may) (?:i|we|you) (?:register|save|add) (?:my|a|our|his|her|your) (?:new )?voice", t):
            return blank("addPerson")
        return None
    on_conv = screen in ("results",) or (screen == "" and r["speakers"])
    if (n <= 9 and has_any(t, ADD_PHRASES)) or ADD_MISHEARD.match(t):
        return blank("addPerson")
    q = search_for(raw)
    if q:                                    # "search for sugar test", "find who promised to book the test"
        return blank("ask", question=q, scope="all")
    # "add me", "add Lakshmi", "add my mother" where people are added: the flow asks the name
    if screen in ("home", "people") and not r["asked"] and re.match(
            r"^ (?:(?:please|i want to|i'd like to|i would like to|let's|lets|let me|can you|could you) )*"
            r"(?:add|register) (?:me|myself|my \S+(?: \S+)?|a (?:new )?voice|\S+) $", t):
        return blank("addPerson")
    if has_any(t, ["register my voice", "save my voice", "add my voice", "remember my voice", "मेरी आवाज़ सेव",
                   "meri awaaz save", "నా గొంతు సేవ్", "नई आवाज़ जोड़ो", "కొత్త గొంతు జోడించు"]) and n <= 8:
        return blank("addPerson")
    # "Hindi mein baat karo", "Telugu lo matladu": the language is changed in Settings
    if n <= 6 and re.search(r" (?:hindi|telugu|english|tamil|kannada|marathi|bengali|bangla|gujarati|malayalam|हिंदी|"
                            r"हिन्दी|తెలుగు|अंग्रेज़ी) (?:mein|me|lo|में|లో|में ही) (?:baat|bolo|bol|matladu|maatladu|"
                            r"बात|बोलो|మాట్లాడు)", t):
        return blank("settings")
    if re.match(r"^ (?:(?:start|make|begin|do) )?(?:a |an )?new (?:recording|conversation|meeting) $", t) \
            and screen not in ("record", "processing"):
        return blank("start")
    # "start the demo", "load the sample", "show me an example": the sample conversation, never a recording
    if n <= 7 and has_any(t, DEMO + ["sample", "example"]) and re.match(
            r"^ (?:(?:please|okay|ok|now|can you|could you|let's|lets|i want to|let me) )*(?:start|load|show|open|play|"
            r"run|try|see|hear|give)(?: me| us)?(?: (?:the|a|an|your|that|one))* (?:demo|sample|example)"
            r"(?: (?:conversation|recording|one))?(?: please)? $", t):
        return blank("demo")
    if n <= 3 and re.match(r"^ (?:the |a )?(?:sample|example) (?:conversation|recording) $", t):
        return blank("demo")
    # Deleting is never done by voice, and never searched for either
    if re.match(r"^ (?:please )?(?:delete|remove|erase|clear) ", t):
        return blank("unknown")
    nav = NAV.match(t)
    if nav:
        where = f" {nav.group(1)} "
        for intent, keys in (("people", ["people", "voices", "profiles", "persons", "saved people"]),
                             ("promises", ["promises", "promise", "tasks"]),
                             ("settings", ["settings", "setting", "language"]),
                             ("home", ["home", "conversations", "recordings", "home screen", "main screen"]),
                             ("search", ["search"]), ("demo", ["demo", "sample", "sample conversation", "example"])):
            if only_words(where, keys, FILLER | {"page", "screen", "conversation", "list", "saved"}):
                return blank(intent)
    if n <= 10 and screen not in ("record", "processing") and not ({*t.split()} & THIRD_PERSON):
        w = WISH.match(t)
        if w:
            rest = f" {w.group(1)} "
            if re.match(r"^ (?:start|begin|record)(?: (?:recording|noting|taking|writing|a|an|the|this|our|my|new|"
                        r"meeting|conversation|down|notes|now|it|please|chat|talk|discussion))* $", rest):
                return blank("start")
            if re.match(r"^ (?:try|hear|see|play|open|load|run|listen to)(?: (?:the|a|an|your|out))* "
                        r"(?:sample|demo|example)(?: conversation| recording)? $", rest):
                return blank("demo")
        if re.match(r"^ (?:(?:please|can you|could you) )?(?:switch|change|set)(?: (?:the|my|app|app's|to|"
                    r"language|in))* (?:language|hindi|telugu|english|tamil|kannada|marathi|bengali|gujarati|"
                    r"malayalam)(?: (?:to|language|hindi|telugu|english|tamil|kannada|marathi|bengali|please))* $", t):
            return blank("settings")
    if n > 8:
        return None
    # "the record", "my home": a noun said alone is not a command (the model can still read it as one)
    noun_phrase = n >= 2 and t.split()[0] in ("the", "a", "my", "his", "her", "their", "our", "your")
    if only_words(t, BACK, FILLER - {"back"}) and n <= 3:
        return blank("back")
    if n <= 3 and only_words(t, HELP):
        return blank("help")
    if only_words(t, CANCEL) and n <= 3:
        return blank("cancel")
    if only_words(t, REPEAT) and n <= 5:
        return blank("repeat")
    # Stop and start depend on the screen.
    stop_keys = STOP + (STOP_LOOSE if screen in ("record", "processing") else [])
    said_stop = only_words(t, stop_keys, FILLER | RECORDING | {"playing"})
    if not said_stop and screen == "record" and n <= 9 and RECORD_STOP.search(t) \
            and not has_any(t, NEGATIVE) and not has_any(t, NO) and not ({*t.split()} & THIRD_PERSON):
        said_stop = True       # "we're finished, you can stop now": the sentence ends on the stop, or says done
    if said_stop:
        if screen in ("record", "processing"):
            return blank("stop")
        if on_conv and not r["asked"]:
            return blank("pause")
        if r["asked"] or r["expect"] in ("question", "yesno", "name", "consent"):
            return blank("cancel")
        if screen in ("home", "") and n <= 3:   # nothing to stop: a way out of whatever is going on
            return blank("cancel")
        return None
    if only_words(t, START_VERBS, FILLER | RECORDING) and not noun_phrase:
        if screen in ("record", "processing"):
            return blank("unknown")
        return blank("start")
    if only_words(t, ADD_WORDS):
        return blank("addPerson")
    ws = set(t.split())
    if ws & ADD_VERBS and (ws & PERSON_NOUNS or ("voice" in ws and ws & {"register", "save", "remember"})) \
            and not ws & THIRD_PERSON:
        return blank("addPerson")
    if only_words(t, DEMO, FILLER | {"chalao", "चलाओ", "play", "load", "try", "chalaao", "చూపించు", "run"}):
        return blank("demo")
    for intent, keys in (("demo", DEMO), ("people", PEOPLE), ("settings", SETTINGS), ("home", HOME),
                         ("promises", PROMISES), ("search", SEARCH)):
        if only_words(t, keys) and not noun_phrase:
            return blank(intent)
    if on_conv and n <= 7 and not set(t.split()) & THIRD_PERSON:
        ws = set(t.split())
        if ws & {'translate', 'translation', 'anuvad', 'अनुवाद', 'అనువాదం', 'anuvadam'}:
            return blank("english")
        if ws & {'summary', 'summarise', 'summarize', 'recap', 'saransh', 'saaransh', 'सारांश', 'సారాంశం'}:
            return blank("summary")
    if on_conv:
        if only_words(t, ['play', 'play it', 'chalao', 'चलाओ', 'ప్లే', 'chalaao', 'play karo', 'resume']):
            return blank("play")
        if only_words(t, ['pause', 'pause it', 'stop playing', 'ruko', 'रुको', 'hold on']):
            return blank("pause")
        if only_words(t, ['english', 'translate', 'translation', 'anuvad', 'अनुवाद', 'అనువాదం', 'in english',
                          'english mein', 'english lo', 'show english', 'angrezi', 'अंग्रेज़ी', 'अंग्रेजी', 'in'],
                      FILLER | {'chupinchu', 'చూపించు', 'dikhao', 'दिखाओ'}) and n <= 5:
            return blank("english")
        if only_words(t, ['original', 'asli', 'मूल', 'original words', 'show original']):
            return blank("original")
        if only_words(t, ['summary', 'summarise', 'summarize', 'recap', 'saransh', 'saaransh', 'सारांश', 'సారాంశం',
                          'read the summary', 'read summary', 'read out'],
                      FILLER | {'padho', 'पढ़ो', 'sunao', 'सुनाओ', 'chaduvu', 'చదువు', 'vinipinchu', 'వినిపించు',
                                'read', 'out'}):
            return blank("summary")
    return None


NOT_WORDS = ['nahi', 'nahin', 'नहीं', 'नही', 'kaadu', 'kadu', 'కాదు', 'illa', 'illai', 'இல்லை', 'ಅಲ್ಲ', 'नाही', 'নয়',
             'નથી', 'નહીં', 'അല്ല']


def fix_rule(t: str, r: dict) -> dict | None:
    """lang.js fixIntent: "It's Ramesh, not Rames" / "Rames nahi, Ramesh". Sure only when the wrong spelling is a
    name on screen and the two differ by a few letters (a spelling fix, not another person)."""
    frm = to = ""
    m = re.match(r"^ (.+?) not (.+?) $", t)
    if m:
        to, frm = extract_name(m.group(1))[0], extract_name(m.group(2))[0]
    else:
        for w in NOT_WORDS:
            i = t.find(f" {w} ")
            if i < 0:
                continue
            before, after = t[:i].strip(), t[i + len(w) + 2:].strip()
            if after:
                frm, to = extract_name(before)[0], extract_name(after)[0]
            else:
                ws = before.split()
                frm, to = (ws.pop() if ws else ""), extract_name(" ".join(ws))[0]
            break
    if not frm or not to or len(frm.split()) > 3 or len(to.split()) > 3:
        return None
    if set(frm.split()) & NOT_NAME or set(to.split()) & NOT_NAME:
        return None
    shown = r["names"]
    to_name, frm_name = clean_name(to), clean_name(frm)
    target = None
    for lab in shown:   # recognition may "correct" the wrong spelling back, so a label close to either counts
        k = lab.rstrip("?").lower()
        if k.startswith("speaker ") or k == to_name.lower():
            continue
        if edit_distance(k, frm_name.lower()) <= 2 or edit_distance(k, to_name.lower()) <= 2:
            target = lab.rstrip("?")
            break
    if not target or edit_distance(target.lower(), to_name.lower()) > 3:
        return None
    return blank("fixName", a=target, b=to_name)


def embedded_name(left: str, raw: str, r: dict) -> str:
    """A name inside a sentence ("Speaker 2 is Ramesh"), trusted only when the app knows it or speech-to-text
    wrote it with a capital: "speaker 1 is late" is not a name."""
    left = left.strip()
    name, sure = plausible_name(left, True, len(left.split()), r["names"])
    if not name or not sure:
        return ""
    if name in r["names"] or not is_latin(left):
        return name
    first = left.split()[0]
    return name if re.search(r"(?<!\w)" + re.escape(first[:1].upper() + first[1:]) + r"(?!\w)", raw) else ""


PRONOUN_VOICE = {"him", "her", "them", "this person", "that person", "his voice", "her voice", "the right person",
                 "the same person", "the right voice"}


def _conv_rules(t: str, raw: str, r: dict) -> dict | None:
    """Naming and fixing voices said in a fixed shape: 'Speaker 2 and Speaker 5 are the same person',
    'Speaker 2 is Ramesh', 'this isn't Ramesh', 'name the voices', 'send this to Ramesh'."""
    if is_question(t, raw) or re.match(r"^ (are|is|kya|क्या) ", t):
        return None
    n = len(t.split())
    sd = speaker_digits(t)
    m = re.match(r"^ (.+?) (?:and|aur|और|మరియు|,) (.+?) (?:(?:are|is|hai|hain|है|हैं) )?(?:the )?"
                 r"(?:same|ek hi|एक ही|ఒకరే|ఒకే|okkare|oke)(?: (?:person|voice|speaker|people|insaan|vyakti|"
                 r"व्यक्ति|aadmi|banda|manishi|మనిషి|vyakthi|వ్యక్తి|hai|hain|है|हैं))? $", sd)
    if not m:   # "Speaker 1 is the same as Dr Rao", "Speaker 1 and Dr Rao are one person"
        m = re.match(r"^ (.+?) (?:is|are) (?:actually )?(?:the )?same (?:(?:person|voice|speaker) )?as (.+?) $", sd) \
            or re.match(r"^ (.+?) (?:and|aur|और) (.+?) (?:are|is) (?:actually )?(?:one|a single) "
                        r"(?:person|voice|speaker) $", sd)
    if m:
        a, b = _label(m.group(1), r), _label(m.group(2), r)
        if a and b and a != b:
            return blank("merge", a=a, b=b)
    mg = re.match(r"^ (?:please )?(?:merge|combine|join) (.+?) (?:and|with|aur|और) (.+?)(?: together)? $", sd)
    if mg:
        a, b = _label(mg.group(1), r), _label(mg.group(2), r)
        if a and b and a != b:
            return blank("merge", a=a, b=b)
    # "rename Speaker 2 to Kavita", "call speaker 2 Kavita", "change Speaker 2's name to Kavita"
    rn = re.match(r"^ (?:please )?(?:rename|call|name|label|mark|make) (speaker \d+)(?: to| as)? (.+) $", sd) \
        or re.match(r"^ (?:please )?change (speaker \d+)(?:'s|s)? name to (.+) $", sd) \
        or re.match(r"^ (speaker \d+)(?:'s|s) name (?:is|should be) (.+) $", sd) \
        or re.match(r"^ (speaker \d+) (?:should be|must be|will be|would be) (.+) $", sd)
    if rn:
        sd = f" {rn.group(1)} is {rn.group(2)} "
    m = re.match(r"^ (speaker \d+) (?:is actually|is called|is|ka naam|का नाम|peru|పేరు) (.+) $", sd)
    if not m:   # "स्पीकर 2 रमेश है", "Speaker 2 Ramesh hai": the "is" comes last
        m = re.match(r"^ (speaker \d+) (\S+(?: \S+)?) (?:hai|hain|है|हैं) $", sd)
    bare = None if m else re.match(r"^ (speaker \d+) (\S+(?: \S+)?) $", sd)   # "स्पीकर दो रमेश"
    if m or bare:
        label, said = (m or bare).group(1), (m or bare).group(2)
        left, _ = extract_name(" " + said + " ")
        name = embedded_name(left, raw, r)
        if not name and m and left and not is_latin(left) and len(left.split()) <= 2 \
                and not any(w in NOT_NAME for w in left.split()):
            # said in Hindi or Telugu letters with an "is": a name the app doesn't know yet, in Latin letters
            # (it is spelt back and confirmed before it is used)
            name = snap_known(clean_name(left), r["names"])
        # with no "is" the name must be one the app knows: "speaker 2 spoke" is not a name
        if name and (m or name in r["names"]):
            return blank("speakerIs", a=_label(label, r), name=name)
        return None
    m = re.match(r"^ (?:this|that|it) (?:is not|isn't|isnt|was not|wasn't) (.+?) (?:it's|its|it is|that's|thats|"
                 r"this is|it was) (.+?) $", t)
    if m:   # "this isn't Dr Rao, it's Priya"
        wn = embedded_name(extract_name(m.group(1))[0], raw, r)
        rn = embedded_name(extract_name(m.group(2))[0], raw, r)
        if wn and rn:
            return blank("notThis", a=_label(wn, r), name=rn)
        return None
    fx = fix_rule(t, r)
    if fx:
        return fx
    if n <= 7 and (re.match(r"^ (this|that|it) (is not|isn't|isnt|was not|wasn't) ", t)
                   or re.search(r" wrong (speaker|person|name|voice) ", t)
                   or re.match(r"^ (ye|yeh|ये|यह) \S+(?: \S+){0,2} (nahi|nahin|नहीं)( hai| है)? $", t)
                   or re.match(r"^ (idi|ఇది) \S+(?: \S+){0,2} (kaadu|kadu|కాదు) $", t)):
        m = re.match(r"^ (?:this|that|it) (?:is not|isn't|isnt|was not|wasn't) (.+?) $", t) \
            or re.match(r"^ (?:ye|yeh|ये|यह|idi|ఇది) (.+?) (?:nahi|nahin|नहीं|kaadu|kadu|కాదు)(?: hai| है)? $", t)
        wrong = ""
        if m:
            said = m.group(1).strip()
            if said not in PRONOUN_VOICE:
                if "," in raw or len(said.split()) > 3:   # "this isn't Ramesh, it's Suresh": the model
                    return None
                name = embedded_name(extract_name(" " + said + " ")[0], raw, r)
                if not name:                             # "this isn't right", "this is not what I asked"
                    return None
                wrong = _label(name, r)
        return blank("notThis", a=wrong)
    if n <= 6 and (re.search(r" (name|naming|naam) (the |these |new |all |do )?(voices|voice|speakers|people|them|"
                             r"rakho|rakhte) ", t) or re.search(r" (carry on|continue|resume|go on|start) naming ", t)
                   or re.search(r" (put|give|add|set) (the |some )?names (on|to|for) (these |the |those |all )?"
                                r"(voices|speakers|people) ", t)):
        return blank("nameVoices")
    m = re.match(r"^ (?:please )?(?:send|share|forward|bhejo|bhej do|whatsapp)(?: (?:this|it|the summary|summary|"
                 r"on whatsapp))*(?: (?:to|ko|with) (\S+(?: \S+)?))?(?: on whatsapp)? $", t)
    if not m:   # "Ramesh ko bhejo", "रमेश को भेजो", "రమేష్ కి పంపు"
        m = re.match(r"^ (\S+(?: \S+)?) (?:ko|को|ki|కి|ku|కు|ke liye) (?:bhejo|भेजो|bhej do|भेज दो|pampu|పంపు|పంపండి|"
                     r"pampandi|send karo|share karo)(?: \S+)? $", t)
    if m and n <= 7:
        to = embedded_name(m.group(1), raw, r) if m.group(1) else ""
        if m.group(1) and not to:
            # "to my wife", "to the family": someone, not a name. "to check the report" is not a share.
            if not re.match(r"^(?:my|our|the|mere|meri|apne|apni|naa|maa) \S+$", m.group(1)):
                return None
        return blank("share", to=snap_known(to, r["names"]) if to else "")
    return None


def _rules_one(r: dict) -> tuple[dict | None, dict | None]:
    """(sure, guess). `sure` is returned without asking the model. `guess` is what to say when the model can't
    be asked or fails."""
    raw = r["text"]
    t0 = norm(raw)
    if not t0.strip():
        return blank("unknown"), None
    wake = False
    m = None if NOTE_VERB.match(t0) else WAKE.match(t0)
    if m:
        rest = " " + t0[m.end():].strip() + " "
        if not rest.strip():
            return blank("wake", wake=True, said=raw), None
        # one word after the name, as the small English model writes "start" and "stop" on a two-second clip
        if rest.strip() in WAKE_MISHEARD:
            rest = f" {WAKE_MISHEARD[rest.strip()]} "
            t0 = t0[:m.end()] + rest.strip() + " "
        # "who said" is also how a question starts ("Who said that?", "Who said they would book the test?"). It is
        # the app's name when an answer is awaited, when a command follows, or when a new question follows it
        # ("WhoSaid, who will book the test?"). Otherwise the sentence is kept whole.
        named = not re.match(r"^ (?:(?:hey|hi|ok|okay|hello|arre) )?(?:who|whose|who's|hu|hoo) ", t0)
        if named or r["expect"] != "any" or _cmd_rules(_demisscript(rest), rest, r) is not None \
                or (QUESTION.match(rest) and len(rest.split()) >= 3
                    and re.match(r"^\W*(?:\w+\s+)?who\S*\s+sa\w+\s*[,:;-]", raw, re.I)):
            t0, wake = rest, True
            skip = len(m.group(0).split())
            raw = re.sub(r"^[\s,.:;!?-]+", "", " ".join(raw.split()[skip:]))
    t = _demisscript(t0)
    n = len(t.split())
    expect = r["expect"]
    known = r["names"]

    english = english_said(t0)

    def done(res):
        if res is None:
            return None
        res["wake"] = wake
        res["said"] = res["said"] or english or r["text"]
        if english and res["intent"] == "ask":
            res["question"] = english
        return res

    neg = has_any(t, NO) or has_any(t, NEGATIVE)
    only_no = only_words(t, NO + ["not", "that's wrong", "thats wrong", "is wrong", "no no"],
                         FILLER - {"yes", "haan"} | {"not", "no"})
    only_yes = only_words(t, YES + ["that's right", "thats right", "absolutely", "exactly", "bilkul", "yes yes"],
                          FILLER) and not neg

    # Answers to the app's own question
    if expect in ("yesno", "consent", "name"):
        if only_words(t, CANCEL) and n <= 3:
            return done(blank("cancel")), None
        if only_words(t, REPEAT) and n <= 5:
            return done(blank("repeat")), None
    if expect == "consent":
        ws = set(t.split())
        if ws and ws <= MURMURS | LONE_NASAL:
            return done(blank("unknown")), None      # a murmur, or what a murmur is heard as, is never consent
        # "should I say I agree?", "is that okay?", "okay, what does that do?": asking is not agreeing. A yes word
        # without "I agree" counts only in a short answer.
        asking = "?" in raw or is_question(t, raw) or has_any(t, CONSENT_ASKING) or has_any(t, CONSENT_HEDGE)
        agree = (has_any(t, AGREE) or (has_any(t, CLEAR_YES) and (n <= 4 or has_any(t, CONSENT_SAVE)))) \
            and not neg and not asking
        # "I agree with the doctor", "he said I agree", "I agree to nothing": agreeing to something else, or
        # someone else's words. Every English word has to belong to an agreement.
        if agree and has_any(t, ["agree", "agreed"]):
            rest = t
            for k in sorted(AGREE + CLEAR_YES + CONSENT_SAVE, key=len, reverse=True):
                rest = rest.replace(f" {k} ", " ")
            if any(is_latin(w) and w not in CONSENT_WORDS for w in rest.split()):
                agree = False
        # Another reading of the same clip says no ("I don't agree" heard by one model, "I agree" by another):
        # never consent.
        if agree and any(_says_no(x) for x in [r["english"], *r["alternatives"]] if x):
            return done(blank("unknown")), None
        if agree and n <= 7:
            return done(blank("agree")), None
        if only_no or (neg and n <= 4 and (has_any(t, AGREE) or has_any(t, NO))):
            return done(blank("no")), None
        if neg and has_any(t, AGREE):
            return done(blank("no")), None
        guess = blank("agree") if agree else blank("no") if has_any(t, NO) else None
        return None, done(guess)
    if expect in ("yesno", "name"):
        if only_yes and n <= 5:
            return done(blank("yes")), None
        if only_no and n <= 4:
            return done(blank("no")), None
        if has_any(t, SKIP) and (n <= 4 or (expect == "name" and n <= 9 and has_any(t, UNSURE)
                                                 and not has_any(t, ["but", "maybe", "probably", "i think",
                                                                     "could be", "might be", "shayad", "शायद"]))):
            return done(blank("skip")), None
        # "no, that's Priya" / "nahi, ye Sunita hai": the no and the right name, both
        first = t.split()[0] if n else ""
        if first in NO or t.startswith(" no no ") or first in ("not", "nope"):
            left, _ = extract_name(t)
            name, sure = plausible_name(left, True, n, known)
            if name and sure:
                return done(blank("name", name=name, denied=True)), None
            if name:
                return None, done(blank("name", name=name, denied=True))
        if expect == "yesno" and neg and n <= 5:
            left = [w for w in extract_name(t)[0].split()
                    if w not in NOT_NAME and w not in COMMON_EN and w not in FILLER and not has_any(f" {w} ", NO)]
            if not left:                         # "don't send", "नहीं, रहने दो", "no they are different"
                return done(blank("no")), None
        # A bare name after "Is this Priya?": the same name is a yes, another one is the right name.
        if expect == "yesno" and n <= 3 and "?" not in raw:
            left, stripped = extract_name(t)
            name, sure = plausible_name(left, stripped, n, known)
            if name and sure and len(name.split()) <= 2 and not set(norm(name).split()) & COMMON_EN:
                if norm(name).strip() and f" {norm(name).strip()} " in norm(r["asked"]):
                    return done(blank("yes")), None      # the name they were asked about, said back
                return done(blank("name", name=name, denied=True)), None   # another name: a correction

    if expect == "name":
        cmd = _cmd_rules(t, raw, r) if n >= 2 or only_words(t, HELP + BACK + CANCEL) else None
        if cmd:
            return done(cmd), None
        conv = _conv_rules(t, raw, r)
        if conv and conv["intent"] in ("speakerIs", "merge", "nameVoices"):
            return done(conv), None
        if not is_question(t, raw) or (n <= 2 and "?" not in raw):
            # "Priya, the nurse" / "I think that's the doctor's assistant, Priya": the name sits next to a comma.
            # Only as speech-to-text wrote it, with a capital.
            cm = re.match(r"^\W*([A-Z][\w'-]+(?: [A-Z][\w'-]+)?),\s+(?:the|my|our|a|an|his|her)\b", raw) \
                or (n > 3 and re.search(r",\s*([A-Z][\w'-]+(?: [A-Z][\w'-]+)?)[.!]?\s*$", raw))
            if cm:
                cand = norm(cm.group(1)).strip()
                nm, ok = plausible_name(cand, True, len(cand.split()), known)
                if nm and ok and not set(cand.split()) & COMMON_EN:
                    return done(blank("name", name=nm)), None
            left, stripped = extract_name(t)
            name, sure = plausible_name(left, stripped, n, known)
            if name and sure:
                return done(blank("name", name=name)), None
            if name:
                return None, done(blank("name", name=name))
            # English said, written in Indian letters, with a middle word the table doesn't know ("ద్యాట్ వుల్ట్ ది
            # మోక్షాగ్నా"): it opens like "that / this / it's …", so the last word is the name. Spelt back, as always.
            raw_ws = t0.split()
            if 2 <= len(raw_ws) <= 6 and not is_latin(raw_ws[0]) and not is_latin(raw_ws[-1]) \
                    and MISSCRIPT.get(raw_ws[0]) in ("this", "that", "that's", "it's", "it", "he", "she") \
                    and raw_ws[-1] not in MISSCRIPT:
                last = clean_name(raw_ws[-1])
                if last and last.lower() not in NOT_NAME:
                    return None, done(blank("name", name=snap_known(last, known)))
        return None, None

    if expect == "yesno":
        cmd = _cmd_rules(t, raw, r)
        if cmd and cmd["intent"] not in ("unknown",):
            return done(cmd), None
        loose_yes = has_any(t, YES) and not has_any(t, NO)
        guess = blank("yes") if loose_yes and n <= 6 else blank("no") if has_any(t, NO) and n <= 6 else None
        return None, done(guess)

    # Commands and questions
    if (r["asked"] or expect == "question") and only_words(t, DONE + NO, FILLER | {"no", "that's", "all"}):
        return done(blank("cancel")), None       # "no, that's all" after "Anything else?"
    cmd = _cmd_rules(t, raw, r)
    if cmd:
        return done(cmd), None
    # On the naming screen with nothing asked (naming paused), "This is Ravi" or just "Ravi" carries on naming.
    if r["screen"] == "name" and n <= 6 and not is_question(t, raw):
        left, stripped = extract_name(t)
        name, sure = plausible_name(left, stripped, n, known)
        if name and sure and (stripped or n <= 2):
            return done(blank("name", name=name)), None
    if r["screen"] in ("results", "name") or r["speakers"]:
        conv = _conv_rules(t, raw, r)
        if conv:
            return done(conv), None
    # Asked for in so many words ("tell me what the doctor said", "what about the test", "tablets ke baare mein
    # batao"): a question, wherever it is said. After the commands, so "show me the demo" stays a command.
    q = asked_for(raw) if r["screen"] not in ("record", "processing") and not r["asked"] else ""
    if q:
        return done(blank("ask", question=q, scope=_scope(r, raw))), None
    guess = None
    if is_question(t, raw) and n >= 2:
        guess = blank("ask", question=raw, scope=_scope(r, raw))
    elif (r["screen"] == "results" and n >= 3) or (r["screen"] in ("search", "person") and n >= 1
                                                   and not only_words(t, YES + NO + SKIP + list(MURMURS))) \
            or (r["expect"] == "question" and n >= 2):
        # a told sentence where questions are asked ("tell me what Priya promised", a search)
        guess = blank("ask", question=raw, scope=_scope(r, raw))
    return None, done(guess)


# ---- several readings of one clip --------------------------------------------------
# On this computer three models hear the same clip (English, Hindi, Telugu) and send their readings as
# `alternatives`. The rules read each of them, and the Latin-letter version of each Indian-script one (హాన్ = haan).

YES_SIDE, NO_SIDE = {"yes", "agree"}, {"no"}
NAME_FIELDS = {"name": ("name",), "speakerIs": ("name",), "notThis": ("a", "name"), "share": ("to",)}


def _says_no(x: str) -> bool:
    """A reading that refuses: a no word, or a negation ("I don't agree"), in its own letters or put into Latin."""
    t = _demisscript(norm(x))
    if has_any(t, NO) or has_any(t, NEGATIVE):
        return True
    if not is_latin(x):
        tl = " " + translit(t.strip()) + " "
        return has_any(tl, NO) or has_any(tl, NEGATIVE)
    return False


def readings(r: dict) -> list[tuple[str, str]]:
    """Other readings of the clip, best first: (text, kind). kind: "latin", "indic" (an Indian script), or
    "translit" (an Indian-script reading put in Latin letters by the table: rough, so used for answers and
    commands, never for spelling a name)."""
    out: list[tuple[str, str]] = []
    seen = {norm(r["text"])}

    def add(x: str, kind: str):
        k = norm(x)
        if k.strip() and k not in seen:
            seen.add(k)
            out.append((x, kind))
    if r["english"]:
        add(r["english"], "latin")
    for a in r["alternatives"]:
        add(a, "latin" if is_latin(a) else "indic")
    for x in [r["text"], *r["alternatives"]]:
        if x and not is_latin(x):
            add(translit(" ".join(MISSCRIPT.get(w, w) for w in norm(x).split())), "translit")
    return out


def _side(res: dict | None) -> str:
    i = (res or {}).get("intent")
    return "yes" if i in YES_SIDE else "no" if i in NO_SIDE else ""


def known_loose(name: str, names: list[str]) -> str:
    """A known person or voice this name is a near miss of: exact sound for short names, about one letter in five
    for long ones (Mokhagna = Mokshagna; Riya is never Priya, Ramesh is never Rakesh)."""
    key = "".join(_key_words(name)) or phon(name)
    if not key:
        return ""
    for k in names:
        kk = "".join(_key_words(k)) or phon(k)
        if kk and edit_distance(key, kk) <= (0 if min(len(key), len(kk)) < 6 else len(kk) // 6):
            return k
    return ""


def _close(a: str, b: str) -> bool:
    ka, kb = "".join(_key_words(a)), "".join(_key_words(b))
    return bool(ka and kb) and edit_distance(ka, kb) <= (0 if min(len(ka), len(kb)) < 4 else 1 + len(kb) // 6)


# Common Indian first names. Used only to choose between readings of one clip that disagree (Kria or Priya?),
# to snap a name one letter short of one (Lakshm), and to drop a stray word heard before one (Yad Ramesh).
COMMON_NAMES = set("""
aarav aarti abhay abhishek aditi aditya ajay akash akhil alok aman amar amit amita amol amrita anand anil anita
anjali ankit ankita anu anuj anupam anuradha anusha anushka aparna archana arjun arun aruna arvind asha ashok
ashwin bharat bhavana bhavna chandra chetan deepa deepak deepika dev devi dinesh divya ganesh gauri geeta girish
gita gopal govind hari harish hema indira isha ishaan jaya jayant jyoti kabir kamal kamala karan karthik kavita
kavya keerthi kiran krishna kumar lakshmi lalita lata madhav madhu mahesh manish manoj meena meera mohan mokshagna
mukesh murali nandini naresh naveen neha nikhil nisha nitin padma pallavi pankaj pooja pradeep prakash pramod
pranav prasad prashant praveen preeti prem priya priyanka rahul raj raja rajesh rajiv rakesh ram rama ramesh
rani ravi rekha renu rishi ritu rohan rohit sachin sai sandeep sangeeta sanjay santosh sapna sarita satish seema
shankar shanti sharma shilpa shiva shreya shruti shyam sita sneha sonia srinivas subhash sudha sumit sunil sunita
suresh surendra sushma swati tara uma usha varun vasu venkat venkatesh vidya vijay vikas vikram vinay vinod vishal
vivek yash yogesh mounika lakshman rao reddy naidu gupta verma singh patel iyer nair menon das ghosh bose
raju kavitha teja ritesh hitesh nitesh lokesh rupesh umesh jayesh paresh kamlesh sohan tarun sahil kunal murthy chowdary mehta shah pillai roy sen dutta khan ali ahmed hussain fatima ayesha zara sana riya diya maya radha mala vimala swathi sravani sravya kirti harsha varsha sirisha sunitha anitha savitha savita lalitha vanitha geetha seetha latha srikanth sridhar srinu chandu bunny chinna pavan pawan kuldeep jagdeep hardeep gurpreet manpreet simran harpreet
""".split())
_COMMON_KEYS = {phon(n): n for n in COMMON_NAMES}


def common_name(w: str) -> str:
    """A common first name this word is: the same sound, or one letter off for long words (Lakshm)."""
    low = re.sub(r"[^a-z]", "", (w if is_latin(w) else translit(w)).lower())
    if not low:
        return ""
    if low in COMMON_NAMES:
        return low.capitalize()
    k = phon(low)
    if k in _COMMON_KEYS:
        return _COMMON_KEYS[k].capitalize()
    if len(low) >= 6:
        for n in COMMON_NAMES:
            if len(n) >= 6 and abs(len(n) - len(low)) <= 1 and edit_distance(low, n) <= 1:
                return n.capitalize()
    return ""


def _junk_word(w: str) -> bool:
    """A short stray word, or a naming word heard slightly wrong (Iidi for idi, Varu for ivaru)."""
    low = w.lower()
    if low in ("dr", "mr", "mrs", "ms") or common_name(w):
        return False
    return len(low) <= 3 or any(len(p) >= 3 and edit_distance(low, p) <= 1 for p in PREFIX_SET)


def tidy_name(name: str, names: list[str]) -> str:
    """Drop stray words before a common first name, and snap a word to a common name it is a near miss of.
    A known person or voice is left alone."""
    if not name or name in names:
        return name
    ws = name.split()
    first = next((i for i, w in enumerate(ws) if common_name(w)), -1)
    if first > 0 and all(_junk_word(w) for w in ws[:first]):
        ws = ws[first:]
    # "Kavitha", "Laxmi", "Sreya" sound exactly like a name on the list: that is the person's own spelling, kept.
    # Only a near miss (Lakshm) or a name read from Indian letters gets the list's spelling.
    def tidy(w: str) -> str:
        low = re.sub(r"[^a-z]", "", w.lower())
        # (not a spelling nobody uses: a doubled first letter, "Rrames", is the recogniser stuttering)
        if is_latin(w) and phon(low) in _COMMON_KEYS and not re.match(r"^(.)\1", low):
            return w
        return common_name(w) or w
    return " ".join(tidy(w) for w in ws)


def _near_name(a: str, b: str) -> bool:
    """Two readings of the same spoken name, loosely (Kria and Priya, Romish and Ramesh)."""
    ka, kb = phon(a.split()[-1]) if a else "", phon(b.split()[-1]) if b else ""
    return bool(ka and kb) and edit_distance(ka, kb) <= max(2, min(len(ka), len(kb)) // 2)


def _consonants(w: str) -> str:
    return re.sub(r"[aeiou]", "", phon(w))


def _same_sound(a: str, b: str) -> bool:
    return "".join(_key_words(a)) == "".join(_key_words(b))


def pick_name(main: str, cands: list[tuple[str, bool, bool]], texts: list[str], names: list[str]) -> str:
    """One name from all readings. cands: (name, from an Indian script, sure) found in the other readings.
    1. a known person or voice that any reading is a near miss of;
    2. readings that agree with the main one: the fullest spelling (Rames + रमेश = Ramesh);
    3. a name an Indian-language reading is sure of (those models know Indian names);
    4. a main name of ordinary English words that no other reading backs ("Mx enough"): nothing, ask again."""
    pool = [main] + [c for c, _, _ in cands]
    # A main reading that is a real name on its own (Rakesh) is not given up for a saved person another reading
    # heard (Ramesh): they are different people, and "No, it's Rakesh" must be able to win.
    main_is_name = bool(main) and all(common_name(w) and phon(common_name(w)) == phon(w) for w in main.split()
                                      if w not in ("Dr", "Mr", "Mrs", "Ms"))
    for c in pool:
        k = known_loose(c, names) if c else ""
        if k and (c == main or not main_is_name or _same_sound(main, k)):
            return k
    for t in texts:                              # a known name anywhere in another reading
        ws = [translit(w) for w in norm(t).split()]
        for i in range(len(ws)):
            for j in (1, 2):
                k = known_loose(" ".join(ws[i:i + j]), names) if i + j <= len(ws) else ""
                if k and main and _close(main.split()[-1], k.split()[-1]) \
                        and (not main_is_name or _same_sound(main, k)):
                    return k
    if not main:
        sure_indic = [c for c, ind, sure in cands if ind and sure]
        return sure_indic[0] if sure_indic else ""
    # readings disagree: a common first name heard by any of them beats a spelling that is not one
    if not any(common_name(w) for w in main.split()):
        for c, _, _ in sorted(cands, key=lambda x: not x[1]):
            t = tidy_name(c, names)
            if any(common_name(w) for w in t.split()) and _near_name(main, t) \
                    and (edit_distance(phon(main.split()[-1]), phon(t.split()[-1])) <= 1
                         or _consonants(main.split()[-1]) == _consonants(t.split()[-1])):
                # Kria / Priya (one sound off) and Romish / Ramesh (the same consonants), not Raju / Ravi
                return t
    # word by word: a word of the main name heard more fully by another reading
    words = main.split()
    for i, w in enumerate(words):
        best = w
        for t in texts:
            for v in norm(t).split():
                lv = clean_name(v)
                # "heard more fully" means longer (Rames -> Ramesh). A different name of the same length
                # (Rakesh / Ramesh, Raju / Ravi) is another person, and a common name is never swapped for one.
                fuller_spelling = len(lv) > len(best) or (
                    len(lv) == len(best) and lv.lower() in COMMON_NAMES and best.lower() not in COMMON_NAMES)
                if lv and _close(w, lv) and fuller_spelling and lv.lower() != best.lower() \
                        and not (common_name(w) and common_name(lv) and common_name(w) != common_name(lv)):
                    best = lv
        words[i] = best
    fuller = " ".join(words)
    if any(_close(main, c) for c, _, _ in cands) or fuller != main:
        return fuller
    sure_indic = [c for c, ind, sure in cands if ind and sure and c]
    if sure_indic:
        return sure_indic[0]
    backed = any(supported(main, t) for t in texts)
    ordinary = any(w.lower() in COMMON_EN or len(w) <= 2 for w in main.split() if w not in ("Dr", "Mr", "Mrs", "Ms"))
    if texts and not backed and ordinary:
        return ""
    return main


def rules(r: dict) -> tuple[dict | None, dict | None]:
    sure, guess = _rules_all(r)
    for res in (sure, guess):
        if res and res["intent"] in ("name", "speakerIs") and res.get("name"):
            res["name"] = tidy_name(res["name"], r["names"])
    return sure, guess


def _rules_all(r: dict) -> tuple[dict | None, dict | None]:
    """The rules on the text, then on every other reading of the same clip. A sure answer from another reading is
    taken when the text itself gave none and was not a question; a yes or a no only when no reading says the
    opposite. A murmur stays a murmur: the text's own answer comes first."""
    sure, guess = _rules_one(r)
    others = readings(r)
    if not others:
        return sure, guess
    # A yes from one reading and a no from another ("yes" by the browser, "no" by the server's model): nobody
    # knows which was said, so the app asks again rather than write a name or keep a voice on a guess.
    if sure and r["expect"] in ("yesno", "consent") and _side(sure) == "yes" and not sure.get("name") \
            and any(_says_no(x) for x, kind in others if kind != "translit"):
        return blank("unknown", said=sure.get("said", "")), None
    alt = []
    for text, kind in others:
        s, g = _rules_one(dict(r, text=text, english="", alternatives=[]))
        if kind == "translit":
            s = s if s and s["intent"] not in NAME_FIELDS else None
            g = None
        alt.append((text, kind == "indic", s, g))
    if sure is None and not is_question(norm(r["text"]), r["text"]):
        sides = {_side(x) for x in [guess] + [a[2] for a in alt] + [a[3] for a in alt]} - {""}
        for text, indic, s, g in alt:
            if not s or s["intent"] == "unknown":
                continue
            side = _side(s)
            if side and len(sides) > 1:          # one reading says yes, another no: don't guess
                continue
            sure = dict(s, said=s.get("said") or text)
            break
    own = guess if guess and sure is not guess else None
    if own and own["intent"] in NAME_FIELDS:
        alt.append((r["text"], not is_latin(r["text"]), None, own))
    for res in (sure, guess):
        if not res or res["intent"] not in NAME_FIELDS:
            continue
        texts = [t for t, _, _, _ in alt]
        for f in NAME_FIELDS[res["intent"]]:
            if f == "a" and not res.get("a"):
                continue
            cands = []
            for text, indic, s, g in alt:
                for x, is_sure in ((s, True), (g, False)):
                    if x and x["intent"] == res["intent"] and x.get(f):
                        cands.append((x[f], indic, is_sure))
            picked = pick_name(res.get(f, ""), cands, texts, r["names"])
            if picked != res.get(f, ""):
                res[f] = _label(picked, r) if f == "a" else picked
        if res["intent"] == "name" and not res["name"]:
            res["intent"] = "unknown"           # readings disagree on a name that looks like ordinary words
    return sure, guess


# ---- the model ----------------------------------------------------------------------

SYSTEM = """You read one thing a user said to WhoSaid, a voice app that records a conversation, tells the voices apart and puts names on them. Users in India speak English, Hindi, Telugu, Tamil, Kannada, Marathi, Bengali and mixes. Speech-to-text often uses the wrong script: English written in Telugu or Devanagari letters ("ఐ థింక్ దట్స్ సురేష్" is "I think that's Suresh"), Hindi or Telugu in Latin letters. It mishears words: "who said" is the app's name WhoSaid; "speaker to" is "Speaker 2".

Intents:
start, stop: start or stop recording a conversation
home, people, promises, search, settings, demo, back: go to that screen (promises = list of promises and tasks; demo = the sample conversation; back = previous screen)
addPerson: register a new person's voice
name: says who a voice is ("This is Ramesh", "ye Priya hai", "idi Lakshmi"), or just a name when the app asked who it is. name = the name
skip: does not know who it is, or skips this voice
nameVoices: wants to start naming the voices
speakerIs: "Speaker 2 is Ramesh". a = the voice, name = the person
merge: two voices are one person. a and b = the two voices
notThis: the line playing has the wrong person. a = the wrong name if said, name = the right one if said
fixName: a name is spelt wrong. a = wrong spelling, b = right spelling
yes, no; agree = clearly agrees to save their voice; cancel; repeat = say it again; help = what can I say
english = show the translation; original; play; pause; summary = read the summary; share = send it on WhatsApp, to = who
ask: a question about what people said or promised. question = the question without the app's name or filler words, in the words and script it was asked; scope = "all" if about other or all conversations, else "this"
unknown: not for the app, unclear, or none of these

Rules:
- Read Screen, Asked (the app's last question), Expecting (what the app waits for: name, yesno, consent = agreeing to save a voice, question), Voices and People.
- A command must be an instruction to the app. A sentence that only mentions a command word is not one: "when does the recording start?" is ask; "the blood sample" is unknown; "he said stop it" is unknown.
- A bare name is name only when the app asked who someone is; otherwise unknown.
- "no, that's Priya" after a yes/no question: name "Priya" with "denied": true.
- Names in Latin letters with normal capitals ("Dr Rao"). Never invent a name or a command. If unsure, unknown.

Reply with one JSON object. Write "said" first (the words as meant, in the right script), then "english" (the meaning in English), then "intent", then only the slots that intent uses.

Examples:
Screen: name | Asked: Who is this? | Heard: ఐ థింక్ దట్స్ సురేష్
{"said": "I think that's Suresh", "english": "I think that's Suresh", "intent": "name", "name": "Suresh"}
Screen: name | Asked: Is this Priya? | Heard: nahi ye Sunita hai
{"said": "नहीं, ये सुनीता है", "english": "No, this is Sunita", "intent": "name", "name": "Sunita", "denied": true}
Screen: results | Voices: Speaker 1, Dr Rao, Speaker 2 | Heard: speaker to aur speaker 1 ek hi hai
{"said": "Speaker 2 aur Speaker 1 ek hi hain", "english": "Speaker 2 and Speaker 1 are the same person", "intent": "merge", "a": "Speaker 2", "b": "Speaker 1"}
Screen: results | Voices: Speaker 1, Dr Rao | Heard: डॉक्टर राव ने कितनी गोलियां बोली
{"said": "डॉक्टर राव ने कितनी गोलियां बोलीं?", "english": "How many tablets did Dr Rao say?", "intent": "ask", "question": "डॉक्टर राव ने कितनी गोलियां बोलीं?", "scope": "this"}
Screen: results | Voices: Ramesh, Priya | Heard: is there anything about the rent in my other meetings
{"said": "Is there anything about the rent in my other meetings?", "english": "Is there anything about the rent in my other meetings?", "intent": "ask", "question": "Is there anything about the rent in my other meetings?", "scope": "all"}
Screen: home | Heard: चलो एक नया आदमी जोड़ते हैं
{"said": "चलो एक नया आदमी जोड़ते हैं", "english": "Let's add a new person", "intent": "addPerson"}
Screen: results | Voices: Ramesh, Speaker 2 | Heard: it's Ramesh not Rames
{"said": "It's Ramesh, not Rames", "english": "It's Ramesh, not Rames", "intent": "fixName", "a": "Rames", "b": "Ramesh"}
Screen: results | Heard: the blood sample
{"said": "The blood sample", "english": "The blood sample", "intent": "unknown"}"""

ALLOWED_KEYS = ("said", "english", "intent", "name", "a", "b", "to", "question", "scope", "denied")

CLAUDE_SCHEMA = {
    "type": "object",
    "properties": {
        "said": {"type": "string"}, "english": {"type": "string"},
        "intent": {"type": "string", "enum": [i for i in INTENTS if i != "wake"]},
        "name": {"type": "string"}, "a": {"type": "string"}, "b": {"type": "string"}, "to": {"type": "string"},
        "question": {"type": "string"}, "scope": {"type": "string", "enum": ["", "this", "all"]},
        "denied": {"type": "boolean"},
    },
    "required": list(ALLOWED_KEYS), "additionalProperties": False,
}


def user_message(r: dict) -> str:
    lines = [f"Screen: {r['screen'] or 'unknown'}"]
    if r["asked"]:
        lines.append(f"Asked: {r['asked']}")
    if r["expect"] not in ("any",):
        lines.append(f"Expecting: {r['expect']}")
    if r["lang"]:
        lines.append(f"App language: {LANGUAGE_NAMES.get(r['lang'], r['lang'])}")
    if r["speakers"]:
        lines.append("Voices: " + ", ".join(r["speakers"]))
    if r["people"]:
        lines.append("People: " + ", ".join(r["people"][:20]))
    lines.append(f"Heard: {r['text']}")
    if r["english"] and r["english"] != r["text"]:
        lines.append(f"Speech-to-text English: {r['english']}")
    for a in r["alternatives"]:
        lines.append(f"Or heard: {a}")
    return "\n".join(lines)


last_error: dict = {}   # the last model failure: {"status": int | None, "message": str}; nlu_test reads it
REFUSED_PAUSE = 600.0   # Claude only: seconds without asking after it turns the key down
_model_off_until = 0.0  # (Sarvam keeps its own state: see model_off)


def model_off(prov: str) -> bool:
    """Skip the model without asking it. Sarvam: while its last call (or the background check that /api/status
    starts) was refused for no credit or a wrong key; it resumes as soon as a call or check comes back "ok".
    Claude: for REFUSED_PAUSE seconds after a 401 or 403."""
    if prov == "sarvam":
        try:
            sarvam.probe_soon()
            return sarvam.state()[0] == "refused"
        except Exception:   # noqa: BLE001 - the state is a hint; never let it cost a command
            return False
    return time.monotonic() < _model_off_until


def model_once(system: str, user: str, timeout: float) -> dict | None:
    """One call to the configured model. None when its reply is not a JSON object."""
    if config.claude_enabled():
        from . import llm
        import anthropic
        try:
            resp = llm._claude().with_options(timeout=timeout, max_retries=0).messages.create(
                model=config.ANTHROPIC_MODEL, max_tokens=400, system=system,
                messages=[{"role": "user", "content": user}],
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": CLAUDE_SCHEMA}})
        except anthropic.APIStatusError as e:
            last_error.update(status=e.status_code, message=str(e.message)[:200])
            return None
        except anthropic.APIError as e:
            last_error.update(status=None, message=type(e).__name__)
            return None
        text = next((b.text for b in resp.content if b.type == "text"), "")
    else:
        headers = sarvam._headers()
        sarvam._fail_fast()
        try:
            r = sarvam._chat_post(headers, system, user, 300, timeout, "low")
        except Exception as e:  # timeouts and dropped connections
            last_error.update(status=None, message=type(e).__name__)
            return None
        try:
            body = sarvam._check(r)
        except sarvam.SarvamError as e:
            last_error.update(status=e.status, message=str(e)[:200])
            return None
        text = (body.get("choices") or [{}])[0].get("message", {}).get("content") or ""
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        out = json.loads(m.group(0)) if m else None
    except ValueError:
        out = None
    return out if isinstance(out, dict) else None


_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="nlu")


def model_call(system: str, user: str, timeout: float) -> dict | None:
    """model_once with a hard deadline: httpx limits each read, not the whole call (and connecting may take
    sarvam.CONNECT_TIMEOUT), so the wait is cut here. A late reply is dropped."""
    fut = _pool.submit(model_once, system, user, timeout)
    try:
        return fut.result(timeout=timeout)
    except FutureTimeout:
        last_error.update(status=None, message="timed out")
        return None


def provider() -> str | None:
    if config.claude_enabled():
        return "claude"
    if config.sarvam_enabled():
        return "sarvam"
    return None


def _evidence(r: dict) -> str:
    return " ".join([r["text"], r["english"], *r["alternatives"]])


def from_model(out: dict, r: dict) -> dict | None:
    """Check the model's reply and turn it into the response. None when it is unusable (ask again)."""
    intent = str(out.get("intent") or "").strip()
    if intent not in INTENTS or intent == "wake":
        return None
    said = _clip(out.get("said"))
    res = blank(intent, said=said or r["text"], source=provider() or "rules")
    ev = _evidence(r)
    known = r["names"]
    name = clean_name(str(out.get("name") or ""))
    if name:
        name = snap_known(name, known)
        if not supported(name, ev):
            log.info("model name %r not in what was heard; dropped", name)
            name = ""

    def voice(x):
        lab = _label(str(x or ""), r)
        if not lab:
            return ""
        if lab.lower().startswith("speaker ") or supported(lab, ev) or supported(str(x), ev):
            return lab
        return ""

    if intent == "name":
        if not name:
            return blank("unknown", said=res["said"], source=res["source"])
        res["name"] = name
        first = norm(r["text"]).split()[:1]
        res["denied"] = bool(out.get("denied")) or (bool(first) and first[0] in NO and r["expect"] in ("yesno", "name"))
    elif intent == "speakerIs":
        res["a"], res["name"] = voice(out.get("a")), name
        if not res["name"]:
            return blank("unknown", said=res["said"], source=res["source"])
    elif intent == "merge":
        res["a"], res["b"] = voice(out.get("a")), voice(out.get("b"))
        if not res["a"] and not res["b"]:
            return blank("unknown", said=res["said"], source=res["source"])
    elif intent == "notThis":
        res["a"] = voice(out.get("a"))
        res["name"] = name
    elif intent == "fixName":
        a, b = clean_name(str(out.get("a") or "")), clean_name(str(out.get("b") or ""))
        res["a"] = snap_known(a, known, loose=True) if a and supported(a, ev) else ""
        res["b"] = b if b and supported(b, ev) else ""
        if not res["b"]:
            return blank("unknown", said=res["said"], source=res["source"])
    elif intent == "share":
        to = clean_name(str(out.get("to") or ""))
        res["to"] = snap_known(to, known) if to and supported(to, ev) else ""
    elif intent == "ask":
        # The question is asked in the user's own words, never the model's version of them: live, the model
        # dropped the word that mattered ("what did the doctor tell her about food" came back without "food").
        # English said in Indian letters is asked in its English reading. The scope comes from the words too
        # ("other / all conversations"), not from the model, which said "all" for a question about this one.
        res["question"] = english_said(norm(r["text"])) or r["text"]
        res["scope"] = _scope(r, r["text"])
    return res


# The everyday ways people ask for something to be looked up, in English, Hindi and Telugu. What follows the opening
# words is the thing asked about. "search" / "find" / "look for" mean every conversation; the softer openings
# ("tell me", "what about", "I want to know") are about the open conversation when there is one.
_POLITE = r"(?:(?:please|hey|okay|ok|so|um|uh|well|actually|now) )*(?:(?:can|could|would|will) you (?:please |just )?)?"
SEARCH_FOR = re.compile(r"^ " + _POLITE + r"(?:search|find|look up|look for|khojo|dhoondo|dhundo|खोजो|ढूंढो|ढूँढो|"
                        r"వెతుకు|వెతకండి)(?: (?:for|about|up|out|me|karo|chey))* (.+?) $")
ASK_LEAD = re.compile(
    r"^ " + _POLITE + r"(?:tell me|tell us|show me|let me know|remind me|give me|get me|check if|check whether|"
    r"see if|see whether|do you know|i want to know|i wanna know|i need to know|i'd like to know|"
    r"i would like to know|i'm looking for|i am looking for|looking for|what about|how about|anything about|"
    r"anything on|any mention of|everything about|all about|details about|details of|details on|info about|"
    r"info on|information about|information on|mujhe batao|mujhe bataiye|batao|bataiye|naaku cheppu|cheppu|"
    r"मुझे बताओ|मुझे बताइए|बताओ|बताइए|నాకు చెప్పు|చెప్పు|చెప్పండి)(?: (?:about|if|whether|me|us|ki|कि))* (.+?) $")
# the thing first, then the asking word: "tablets ke baare mein batao", "టెస్ట్ గురించి చెప్పు", "sugar test dhoondo"
ASK_TAIL = re.compile(
    r"^ (.+?) (?:ke baare mein|ke bare mein|के बारे में|gurinchi|గురించి)(?: (?:batao|bataiye|bolo|kya kaha|kya bola|"
    r"बताओ|बताइए|बोलो|क्या कहा|क्या बोला|cheppu|cheppandi|emannaru|చెప్పు|చెప్పండి|ఏమన్నారు))? $"
    r"|^ (.+?) (?:dhoondo|dhundo|khojo|ढूंढो|ढूँढो|खोजो|వెతుకు|వెతకండి|search karo|find karo) $")
NOT_A_SEARCH = ["conversations", "people", "promises", "page", "screen", "settings", "demo", "sample", "example",
                "home", "search", "summary", "english", "original", "help", "translation", "recording", "voices",
                "tasks", "language"]


def _as_written(text: str, rest: str, tail: bool = False) -> str:
    """The same words as they were written (capitals, letters), not the normalised form."""
    raw_ws, n = text.strip().rstrip(".!?।").split(), len(rest.split())
    if len(raw_ws) < n:
        return rest
    return " ".join(raw_ws[:n] if tail else raw_ws[-n:])


def search_for(text: str) -> str:
    """'Search for who came with the patient' -> 'who came with the patient': the words after the verb, when there
    are at least two of them ('search' or 'search please' alone opens the Search screen)."""
    m = SEARCH_FOR.match(norm(text))
    if not m:
        return ""
    rest = m.group(1).strip()
    if len(rest.split()) < 2 or only_words(f" {rest} ", NOT_A_SEARCH, FILLER):
        return ""
    return _as_written(text, rest)


def asked_for(text: str) -> str:
    """The softer openings and the Hindi / Telugu word orders: what is being asked about, or ''. Never a command:
    'show me the demo', 'tell me what I can say' and 'show me people' are left to the rules for those."""
    t = norm(text)
    m = ASK_LEAD.match(t)
    if m:
        rest = m.group(1).strip()
        if re.match(r"^(?:what|how) (?:(?:can|do|should) )?(?:i|we|you) (?:can )?(?:say|do|ask|use)\b", rest) \
                or re.match(r"^how (?:this|it|the app|whosaid) works?\b", rest):
            return ""                    # "tell me what I can say": help, not a question about a conversation
        if len(rest.split()) >= 2 and not only_words(f" {rest} ", NOT_A_SEARCH, FILLER):
            return _as_written(text, rest)
        return ""
    m = ASK_TAIL.match(t)
    if m:
        rest = (m.group(1) or m.group(2) or "").strip()
        if rest and not only_words(f" {rest} ", NOT_A_SEARCH, FILLER):
            return text.strip()          # the whole sentence is the question: its word order carries the meaning
    return ""


def context_fix(res: dict, r: dict) -> dict:
    """What a meaning turns into on this screen, whoever worked it out."""
    # "Search for who was the guy that came with the patient": a question to answer, not the Search screen to
    # open (13 Dec: the model called it "search", and on the Search screen nothing happened at all).
    if res["intent"] in ("search", "unknown", "ask"):
        q = search_for(r["text"])
        if q:
            res["intent"], res["question"], res["scope"] = "ask", q, "all"
        elif res["intent"] == "unknown" and r["expect"] in ("any", "question", "command") and r["screen"] != "record":
            q = asked_for(r["text"])
            if q:
                res["intent"], res["question"], res["scope"] = "ask", q, _scope(r, r["text"])
    i, screen = res["intent"], r["screen"]
    if i == "start" and screen in ("record", "processing"):
        res["intent"] = "unknown"
    elif i == "stop" and screen == "results" and not r["asked"]:
        res["intent"] = "pause"
    elif i == "stop" and screen not in ("record", "processing", "results") and r["asked"]:
        res["intent"] = "cancel"
    elif i == "yes" and r["expect"] == "consent":
        # a clear yes is consent (lang.js isAgree), a murmur never is
        ws = set(norm(r["text"]).split())
        res["intent"] = "unknown" if ws <= MURMURS | LONE_NASAL else "agree"
    elif i == "agree" and r["expect"] not in ("consent", "yesno"):
        res["intent"] = "yes" if r["expect"] == "yesno" else "unknown"
    elif i == "name" and r["expect"] not in ("name", "yesno") and screen not in ("name",) and not r["asked"]:
        # a name with nothing asked: only when they said it as "this is X" about a voice
        if len(norm(r["text"]).split()) <= 2:
            res["intent"] = "unknown"
    if res["intent"] == "ask":
        if not res["question"]:
            res["question"] = r["text"]
        if screen not in CONVERSATION_SCREENS and not r["speakers"]:
            res["scope"] = "all"
        elif res["scope"] not in ("this", "all"):
            res["scope"] = _scope(r, r["text"])
    if res["intent"] != "name":
        res["denied"] = False
    if r["legacy"] and res["intent"] not in LEGACY_INTENTS:
        res["intent"] = "unknown"
    return res


def understand(body: dict) -> dict:
    """The meaning of one utterance. Never raises for a model failure: the rules answer instead."""
    started = time.monotonic()
    r = request(body)
    sure, guess = rules(r)
    if sure is not None:
        return _finish(sure, r, started)
    global _model_off_until
    # `model: false` (the always-on microphone with no wake word): the rules alone. Everything said in the room
    # arrives here, and a language model must not be asked, and paid, for each sentence of it.
    prov = provider() if body.get("model") is not False else None
    if prov and not model_off(prov):
        deadline = started + config.NLU_TIMEOUT
        user = user_message(r)
        for attempt in (1, 2):   # sarvam-105b now and then sends an empty or partial object: ask once more
            left = deadline - time.monotonic()
            if left < 0.6:
                break
            try:
                out = model_call(SYSTEM, user, left)
            except sarvam.KeyNotSet:
                break
            except sarvam.SarvamUnreachable as e:
                last_error.update(status=None, message=str(e)[:200])
                break
            except Exception as e:  # a failure here must never cost the user their command: the rules answer
                log.warning("understanding: model call failed: %s", type(e).__name__)
                break
            try:
                res = from_model(out, r) if out else None
            except Exception as e:
                log.warning("understanding: odd model reply (%s)", type(e).__name__)
                res = None
            if res is not None:
                return _finish(res, r, started)
            if last_error.get("status") in (401, 402, 403):
                # no credit or a wrong key: asking again on every utterance only adds a wait. Sarvam has noted
                # "refused" itself (model_off reads it); Claude gets a pause.
                if prov == "claude":
                    _model_off_until = time.monotonic() + REFUSED_PAUSE
                log.warning("language model refused the key (%s); rules only until it is accepted again",
                            last_error.get("status"))
                break
    res = guess or blank("unknown")
    res["source"] = "rules"
    return _finish(res, r, started)


def _finish(res: dict, r: dict, started: float) -> dict:
    res = context_fix(res, r)
    if res["intent"] == "ask" and not res["scope"]:
        res["scope"] = _scope(r, r["text"])
    res["said"] = res["said"] or r["text"]
    res["ms"] = int((time.monotonic() - started) * 1000)
    return res


def cache_key(system: str, user: str, attempt: int = 1) -> str:
    return hashlib.sha256(f"{system}\n\x00{user}\n\x00{attempt}".encode()).hexdigest()[:32]
