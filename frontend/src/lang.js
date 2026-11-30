// Languages, spoken prompts and the small "understanding" layer for voice commands.
// Recognition runs in the user's chosen language; replies are spoken in it too
// (English is used when the device has no voice for that language).

export const LANGUAGES = [
  { code: 'en-IN', name: 'English' },
  { code: 'hi-IN', name: 'हिन्दी (Hindi)' },
  { code: 'te-IN', name: 'తెలుగు (Telugu)' },
  { code: 'ta-IN', name: 'தமிழ் (Tamil)' },
  { code: 'kn-IN', name: 'ಕನ್ನಡ (Kannada)' },
  { code: 'mr-IN', name: 'मराठी (Marathi)' },
  { code: 'bn-IN', name: 'বাংলা (Bengali)' },
]

const list = (items) => items.join(', ')

const P = {
  'en-IN': {
    recording: 'Recording. Talk normally.',
    processing: 'Got it. Working out who said what.',
    found: (n, known, unknown) => {
      let s = `I found ${n} ${n === 1 ? 'voice' : 'voices'}.`
      if (known.length) s += ` I know ${known.length}: ${list(known)}.`
      if (unknown) s += ` ${unknown} ${unknown === 1 ? 'is' : 'are'} new. Let's name them.`
      return s
    },
    whoIsThis: 'Who is this?',
    isThis: (name) => `Is this ${name}?`,
    confirmName: (name, spelled) => `${name}${spelled ? `, ${spelled}` : ''}. Correct?`,
    sayAgain: "Sorry, I didn't catch that. Please say it again.",
    useKeyboard: "Let's type it instead.",
    saveVoice: (name) => `Save ${name}'s voice for next time? ${name}, please say "I agree".`,
    savedVoice: (name) => `Saved. I'll recognise ${name} from now on.`,
    notSaved: "Okay, I won't save it.",
    skipped: (label) => `Okay, keeping ${label}.`,
    merged: (name) => `Got it. That's also ${name}. I've joined them.`,
    allNamed: 'All done. Here is your conversation.',
    theirName: "What's their name?",
    consentEnrol: (name) => `${name}, please say "I agree" so I can remember your voice.`,
    readSentences: 'Now read these three sentences aloud. Tap done when finished.',
    noConsent: "No problem. I won't save a voice without permission.",
    cantHear: "I can't hear anyone. Move the phone closer.",
    tooNoisy: 'Too noisy. Move the phone to the centre.',
    notFound: "I couldn't find that in this conversation.",
    askHint: 'Ask anything about this conversation.',
    keyNotSet: 'That needs a Sarvam key, which is not set.',
    sent: 'Opening WhatsApp.',
    shareConfirm: (name) => `Send a summary${name ? ` to ${name}` : ''} on WhatsApp?`,
  },
  'hi-IN': {
    recording: 'रिकॉर्डिंग शुरू। आराम से बात कीजिए।',
    processing: 'ठीक है। अब देखता हूँ किसने क्या कहा।',
    found: (n, known, unknown) => {
      let s = `मुझे ${n} आवाज़ें मिलीं।`
      if (known.length) s += ` ${known.length} को मैं जानता हूँ: ${list(known)}।`
      if (unknown) s += ` ${unknown} नई हैं। चलिए उनके नाम रखते हैं।`
      return s
    },
    whoIsThis: 'ये कौन है?',
    isThis: (name) => `क्या ये ${name} हैं?`,
    confirmName: (name) => `${name}। सही है?`,
    sayAgain: 'माफ़ कीजिए, समझ नहीं आया। फिर से बोलिए।',
    useKeyboard: 'चलिए, टाइप कर लेते हैं।',
    saveVoice: (name) => `अगली बार के लिए ${name} की आवाज़ सेव करूँ? ${name}, कृपया "मैं सहमत हूँ" बोलिए।`,
    savedVoice: (name) => `सेव हो गया। अब से मैं ${name} को पहचान लूँगा।`,
    notSaved: 'ठीक है, सेव नहीं करूँगा।',
    skipped: (label) => `ठीक है, ${label} ही रहने देता हूँ।`,
    merged: (name) => `समझ गया। ये भी ${name} हैं। दोनों को जोड़ दिया।`,
    allNamed: 'हो गया। ये रही आपकी बातचीत।',
    theirName: 'उनका नाम क्या है?',
    consentEnrol: (name) => `${name}, आवाज़ याद रखने की अनुमति के लिए "मैं सहमत हूँ" बोलिए।`,
    readSentences: 'अब ये तीन वाक्य ज़ोर से पढ़िए। पूरा होने पर Done दबाइए।',
    noConsent: 'कोई बात नहीं। बिना अनुमति के आवाज़ सेव नहीं होगी।',
    cantHear: 'मुझे कोई सुनाई नहीं दे रहा। फ़ोन पास रखिए।',
    tooNoisy: 'बहुत शोर है। फ़ोन बीच में रखिए।',
    notFound: 'ये बात इस बातचीत में नहीं मिली।',
    askHint: 'इस बातचीत के बारे में कुछ भी पूछिए।',
    keyNotSet: 'इसके लिए Sarvam key चाहिए, जो सेट नहीं है।',
    sent: 'WhatsApp खोल रहा हूँ।',
    shareConfirm: (name) => `${name ? `${name} को ` : ''}WhatsApp पर सारांश भेजूँ?`,
  },
  'te-IN': {
    recording: 'రికార్డింగ్ మొదలైంది. మామూలుగా మాట్లాడండి.',
    processing: 'సరే. ఎవరు ఏం చెప్పారో చూస్తున్నాను.',
    found: (n, known, unknown) => {
      let s = `నాకు ${n} గొంతులు వినిపించాయి.`
      if (known.length) s += ` ${known.length} నాకు తెలుసు: ${list(known)}.`
      if (unknown) s += ` ${unknown} కొత్తవి. వారి పేర్లు పెడదాం.`
      return s
    },
    whoIsThis: 'ఇది ఎవరు?',
    isThis: (name) => `ఇది ${name} గారా?`,
    confirmName: (name) => `${name}. సరైనదేనా?`,
    sayAgain: 'క్షమించండి, అర్థం కాలేదు. మళ్ళీ చెప్పండి.',
    useKeyboard: 'టైప్ చేద్దాం.',
    saveVoice: (name) => `తదుపరి సారి కోసం ${name} గొంతు సేవ్ చేయనా? ${name}, దయచేసి "నేను ఒప్పుకుంటున్నాను" అని చెప్పండి.`,
    savedVoice: (name) => `సేవ్ అయింది. ఇకపై ${name}ని గుర్తిస్తాను.`,
    notSaved: 'సరే, సేవ్ చేయను.',
    skipped: (label) => `సరే, ${label} అలాగే ఉంచుతాను.`,
    merged: (name) => `అర్థమైంది. ఇది కూడా ${name}. రెండింటినీ కలిపాను.`,
    allNamed: 'అయిపోయింది. ఇదిగో మీ సంభాషణ.',
    theirName: 'వారి పేరు ఏమిటి?',
    consentEnrol: (name) => `${name}, మీ గొంతు గుర్తుంచుకోవడానికి "నేను ఒప్పుకుంటున్నాను" అని చెప్పండి.`,
    readSentences: 'ఇప్పుడు ఈ మూడు వాక్యాలు గట్టిగా చదవండి. అయ్యాక Done నొక్కండి.',
    noConsent: 'పర్వాలేదు. అనుమతి లేకుండా గొంతు సేవ్ చేయను.',
    cantHear: 'ఎవరూ వినిపించడం లేదు. ఫోన్ దగ్గరగా పెట్టండి.',
    tooNoisy: 'చాలా శబ్దం ఉంది. ఫోన్ మధ్యలో పెట్టండి.',
    notFound: 'ఈ సంభాషణలో అది దొరకలేదు.',
    askHint: 'ఈ సంభాషణ గురించి ఏదైనా అడగండి.',
    keyNotSet: 'దీనికి Sarvam key కావాలి, అది సెట్ కాలేదు.',
    sent: 'WhatsApp తెరుస్తున్నాను.',
    shareConfirm: (name) => `${name ? `${name}కి ` : ''}WhatsApp లో సారాంశం పంపనా?`,
  },
}

export function prompts(lang) {
  return P[lang] || P['en-IN']
}

export function hasPrompts(lang) {
  return !!P[lang]
}

export const ENROL_SENTENCES = {
  'en-IN': ['Today the weather is pleasant and the market is busy.',
    'Please call me tomorrow morning at nine o\'clock.',
    'I am registering my voice so WhoSaid can recognise me.'],
  'hi-IN': ['आज मौसम बहुत अच्छा है और बाज़ार में भीड़ है।',
    'कृपया मुझे कल सुबह नौ बजे फ़ोन कीजिए।',
    'मैं अपनी आवाज़ रजिस्टर कर रहा हूँ ताकि WhoSaid मुझे पहचान सके।'],
  'te-IN': ['ఈ రోజు వాతావరణం చాలా బాగుంది, మార్కెట్ రద్దీగా ఉంది.',
    'దయచేసి రేపు ఉదయం తొమ్మిది గంటలకు ఫోన్ చేయండి.',
    'WhoSaid నన్ను గుర్తించేలా నా గొంతును నమోదు చేస్తున్నాను.'],
}

// ---- understanding what was said -----------------------------------------

export function norm(text) {
  return ` ${(text || '').toLowerCase().replace(/[^\p{L}\p{M}\p{N}\s'-]/gu, ' ').replace(/\s+/g, ' ').trim()} `
}

const hasAny = (text, words) => {
  const t = norm(text)
  return words.some((w) => t.includes(` ${w} `))
}

const YES = ['yes', 'yeah', 'yep', 'yup', 'correct', 'right', 'sure', 'haan', 'han', 'haa', 'ha', 'hmm', 'sahi', 'theek', 'thik', 'ok', 'okay',
  'avunu', 'aunu', 'sare', 'aamaa', 'aama', 'houdu', 'ho', 'hya', 'हाँ', 'हां', 'हा', 'सही', 'ठीक', 'అవును', 'సరే', 'ஆமா', 'ஆம்', 'சரி', 'ಹೌದು', 'হ্যাঁ']
const NO = ['no', 'nope', 'wrong', 'nahi', 'nahin', 'nai', 'na', 'galat', 'kaadu', 'kadu', 'ledu', 'illa', 'illai', 'nako',
  'नहीं', 'नही', 'ना', 'ग़लत', 'गलत', 'కాదు', 'లేదు', 'இல்லை', 'ಇಲ್ಲ', 'না']
const AGREE = ['i agree', 'agree', 'agreed', 'sahmat', 'manzoor', 'मैं सहमत हूँ', 'सहमत', 'मंज़ूर', 'मंजूर', 'ఒప్పుకుంటున్నాను', 'ఒప్పుకుంటాను',
  'ஒப்புக்கொள்கிறேன்', 'ಒಪ್ಪುತ್ತೇನೆ', 'সম্মত']
const SKIP = ['skip', 'next', 'pass', 'pata nahi', 'pata nahin', 'maloom nahi', 'dont know', "don't know", 'not sure', 'chhodo', 'chodo',
  'पता नहीं', 'छोड़ो', 'తెలియదు', 'వదిలేయ్', 'தெரியாது', 'ಗೊತ್ತಿಲ್ಲ']
const START = ['start', 'record', 'recording', 'shuru', 'chalu', 'begin', 'शुरू', 'शुरु', 'चालू', 'ప్రారంభించు', 'మొదలుపెట్టు', 'మొదలు', 'தொடங்கு', 'ಪ್ರಾರಂಭಿಸು']
const STOP = ['stop', 'ruko', 'roko', 'band', 'khatam', 'bas', 'finish', 'aapu', 'apu', 'niruthu', 'रुको', 'रोको', 'बंद', 'बस', 'ఆపు', 'ఆపండి', 'நிறுத்து', 'ನಿಲ್ಲಿಸು']

export const isYes = (t) => hasAny(t, YES) && !hasAny(t, NO)
export const isNo = (t) => hasAny(t, NO)
export const isAgree = (t) => hasAny(t, AGREE) || isYes(t)
export const isSkip = (t) => hasAny(t, SKIP)
export const isStart = (t) => hasAny(t, START)
export const isStop = (t) => hasAny(t, STOP)

// Global navigation commands, available on every screen.
export function globalIntent(text) {
  if (hasAny(text, ['add a person', 'add person', 'register', 'new person', 'add someone', 'jodo', 'जोड़ो', 'జోడించు', 'కొత్త వ్యక్తి'])) return 'addPerson'
  if (hasAny(text, ['demo', 'sample', 'example', 'डेमो', 'డెమో'])) return 'demo'
  if (hasAny(text, ['people', 'voices', 'profiles', 'लोग', 'వ్యక్తులు'])) return 'people'
  if (hasAny(text, ['settings', 'language', 'bhasha', 'भाषा', 'భాష'])) return 'settings'
  if (hasAny(text, ['home', 'go back', 'main screen', 'होम', 'హోమ్'])) return 'home'
  if (isStart(text)) return 'start'
  return null
}

// "This is Ramesh" / "Idi Ramesh" / "Ye Ramesh hai" / "ये रमेश है" -> "Ramesh"
const PREFIXES = [
  "this is", "that is", "that's", "thats", "it's", "its", "it is", "he is", "she is", "he's", "she's", "his name is", "her name is",
  "their name is", "the name is", "name is", "my name is", "i am", "i'm", "call him", "call her", "this one is", "that one is",
  "ye to", "yeh to", "ye hai", "yeh hai", "ye", "yeh", "ya", "wo", "woh", "inka naam", "iska naam", "unka naam", "mera naam", "naam",
  "idi", "eeyana", "eeyana peru", "aame", "ame", "atanu", "ivaru", "ithu", "ivar", "peru", "naa peru",
  "ये तो", "ये", "यह", "वो", "इनका नाम", "इसका नाम", "उनका नाम", "मेरा नाम", "नाम",
  "ఇది", "ఈయన", "ఈమె", "ఈయన పేరు", "ఈమె పేరు", "పేరు", "నా పేరు", "இது", "இவர்", "இவர் பெயர்", "ಇವರು", "ಇದು",
]
const SUFFIXES = ["hai", "hain", "he", "h", "hu", "hoon", "here", "is", "speaking", "ji hai", "garu", "అండి", "है", "हैं", "హే", "గారు", "ಅವರು", "தான்"]

export function extractName(text) {
  let t = norm(text).trim()
  if (!t) return ''
  const sortedP = [...PREFIXES].sort((a, b) => b.length - a.length)
  let changed = true
  while (changed) {
    changed = false
    for (const p of sortedP) {
      if (t === p) return ''
      if (t.startsWith(p + ' ')) { t = t.slice(p.length + 1).trim(); changed = true; break }
    }
    for (const s of SUFFIXES) {
      if (t.endsWith(' ' + s)) { t = t.slice(0, -(s.length + 1)).trim(); changed = true; break }
    }
  }
  const words = t.split(' ').filter(Boolean).slice(0, 3)
  return words.map((w) => (/^[a-z]/.test(w) ? w[0].toUpperCase() + w.slice(1) : w)).join(' ')
}

export function spell(name) {
  return /^[A-Za-z ]+$/.test(name) && name.length <= 14 ? name.toUpperCase().replace(/ /g, '').split('').join('-') : ''
}

// "Send this to Ramesh" -> { share: true, to: 'Ramesh' }
export function shareIntent(text) {
  const t = norm(text)
  if (!/( send | share | bhej| whatsapp | पंप| भेज| పంపు| పంపండి| அனுப்பு)/.test(t)) return null
  const m = t.match(/(?:to|ko|ki|కి|को) ([\p{L}]+)/u)
  const to = m ? m[1] : ''
  return { to: to && /^[a-z]/.test(to) ? to[0].toUpperCase() + to.slice(1) : to }
}

export function fmtTime(s) {
  s = Math.max(0, Math.floor(s || 0))
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
}

// [S12] -> current name of speaker 12
export function fillTags(text, speakers) {
  if (!text) return ''
  const byId = Object.fromEntries((speakers || []).map((s) => [s.id, s.label]))
  // Summaries tag people as [S12]; some models drop the brackets, so accept a bare S12 for known speakers too.
  return text.replace(/\[S(\d+)\]|\bS(\d+)\b/g, (m, a, b) => (a ? byId[a] || 'someone' : byId[b] || m))
}

// Speaker colours are CSS variables (--spk-0..11 in styles.css) so they follow light/dark mode.
export const SPEAKER_COLORS = Array.from({ length: 12 }, (_, i) => `var(--spk-${i})`)
export const speakerColor = (i) => SPEAKER_COLORS[(i ?? 0) % SPEAKER_COLORS.length]
