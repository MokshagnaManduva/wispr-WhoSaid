// What people say, per spoken language, as each part of the system hears it:
//   s      what the server's speech-to-text returns with a Sarvam key (Sarvam punctuates, writes Hindi in
//          Devanagari and Telugu in Telugu letters, and sometimes English in Telugu letters)
//   local  what the models on the WhoSaid computer return with no key (no punctuation); default: s
//   b      what the browser's recogniser writes, by the app's Settings language (it hears only that language;
//          null: nothing useful)
//   nlu    what /api/understand answers (the contract), for the runs with a language model
// Speech language codes: en, hi, te.

const B = (en, hi, te) => ({ 'en-IN': en, 'hi-IN': hi, 'te-IN': te })

export const U = {
  start: {
    en: { s: 'Start.', local: 'start', b: B('start', 'स्टार्ट', 'స్టార్ట్'), nlu: { intent: 'start' } },
    hi: { s: 'शुरू करो।', b: B('shuru karo', 'शुरू करो', null), nlu: { intent: 'start' } },
    te: { s: 'ప్రారంభించు.', b: B(null, null, 'ప్రారంభించు'), nlu: { intent: 'start' } },
  },
  whosaidStart: {
    en: { s: 'WhoSaid, start.', local: 'who said start', b: B('who said start', 'हू सेड स्टार्ट', 'హూ సెడ్ స్టార్ట్'), nlu: { intent: 'start' } },
    hi: { s: 'WhoSaid, शुरू करो।', b: B('who said shuru karo', 'हू सेड शुरू करो', null), nlu: { intent: 'start' } },
    te: { s: 'WhoSaid, ప్రారంభించు.', b: B(null, null, 'హూ సెడ్ ప్రారంభించు'), nlu: { intent: 'start' } },
  },
  demo: {
    en: { s: 'Open the demo.', local: 'open the demo', b: B('open the demo', 'ओपन द डेमो', 'ఓపెన్ ద డెమో'), nlu: { intent: 'demo' } },
    hi: { s: 'डेमो दिखाओ।', b: B('demo dikhao', 'डेमो दिखाओ', null), nlu: { intent: 'demo' } },
    te: { s: 'డెమో చూపించు.', b: B(null, null, 'డెమో చూపించు'), nlu: { intent: 'demo' } },
  },
  addPerson: {
    en: { s: "Let's add a new person.", local: 'lets add a new person', b: B("let's add a new person", 'लेट्स ऐड अ न्यू पर्सन', null), nlu: { intent: 'addPerson' } },
    hi: { s: 'नया व्यक्ति जोड़ो।', b: B('naya vyakti jodo', 'नया व्यक्ति जोड़ो', null), nlu: { intent: 'addPerson' } },
    te: { s: 'కొత్త వ్యక్తిని జోడించు.', b: B(null, null, 'కొత్త వ్యక్తిని జోడించు'), nlu: { intent: 'addPerson' } },
  },
  promises: {
    en: { s: 'Go to promises.', local: 'go to promises', b: B('go to promises', 'गो टू प्रॉमिसेस', 'గో టు ప్రామిసెస్'), nlu: { intent: 'promises' } },
    hi: { s: 'वादे दिखाओ।', b: B('vaade dikhao', 'वादे दिखाओ', null), nlu: { intent: 'promises' } },
    te: { s: 'వాగ్దానాలు చూపించు.', b: B(null, null, 'వాగ్దానాలు చూపించు'), nlu: { intent: 'promises' } },
  },
  people: {
    en: { s: 'Open people.', local: 'open people', b: B('open people', 'ओपन पीपल', 'ఓపెన్ పీపుల్'), nlu: { intent: 'people' } },
    hi: { s: 'लोग दिखाओ।', b: B('log dikhao', 'लोग दिखाओ', null), nlu: { intent: 'people' } },
    te: { s: 'వ్యక్తులు చూపించు.', b: B(null, null, 'వ్యక్తులు చూపించు'), nlu: { intent: 'people' } },
  },
  settings: {
    en: { s: 'Go to settings.', local: 'go to settings', b: B('go to settings', 'गो टू सेटिंग्स', 'గో టు సెట్టింగ్స్'), nlu: { intent: 'settings' } },
    hi: { s: 'सेटिंग्स खोलो।', b: B('settings kholo', 'सेटिंग्स खोलो', null), nlu: { intent: 'settings' } },
    te: { s: 'సెట్టింగ్స్ తెరువు.', b: B(null, null, 'సెట్టింగ్స్ తెరువు'), nlu: { intent: 'settings' } },
  },
  search: {
    en: { s: 'Search.', local: 'search', b: B('search', 'सर्च', 'సెర్చ్'), nlu: { intent: 'search' } },
    hi: { s: 'खोजो।', b: B('khojo', 'खोजो', null), nlu: { intent: 'search' } },
    te: { s: 'వెతుకు.', b: B(null, null, 'వెతుకు'), nlu: { intent: 'search' } },
  },
  home: {
    en: { s: 'Go home.', local: 'go home', b: B('go home', 'गो होम', 'గో హోమ్'), nlu: { intent: 'home' } },
    hi: { s: 'होम पर जाओ।', b: B('home par jao', 'होम पर जाओ', null), nlu: { intent: 'home' } },
    te: { s: 'హోమ్ కి వెళ్ళు.', b: B(null, null, 'హోమ్ కి వెళ్ళు'), nlu: { intent: 'home' } },
  },
  back: {
    en: { s: 'Go back.', local: 'go back', b: B('go back', 'गो बैक', 'గో బ్యాక్'), nlu: { intent: 'back' } },
    hi: { s: 'वापस जाओ।', b: B('wapas jao', 'वापस जाओ', null), nlu: { intent: 'back' } },
    te: { s: 'వెనక్కి వెళ్ళు.', b: B(null, null, 'వెనక్కి వెళ్ళు'), nlu: { intent: 'back' } },
  },
  help: {
    en: { s: 'Help.', local: 'help', b: B('help', 'हेल्प', 'హెల్ప్'), nlu: { intent: 'help' } },
    hi: { s: 'मदद।', b: B('madad', 'मदद', null), nlu: { intent: 'help' } },
    te: { s: 'సహాయం.', b: B(null, null, 'సహాయం'), nlu: { intent: 'help' } },
  },
  askAll: {
    en: { s: 'Who will book the sugar test?', local: 'who will book the sugar test', b: B('who will book the sugar test', null, null), nlu: { intent: 'ask', scope: 'all', question: 'Who will book the sugar test?' } },
    hi: { s: 'शुगर टेस्ट कौन बुक करेगा?', b: B('sugar test kaun book karega', 'शुगर टेस्ट कौन बुक करेगा', null), nlu: { intent: 'ask', scope: 'all', question: 'शुगर टेस्ट कौन बुक करेगा?' } },
    te: { s: 'షుగర్ టెస్ట్ ఎవరు బుక్ చేస్తారు?', b: B(null, null, 'షుగర్ టెస్ట్ ఎవరు బుక్ చేస్తారు'), nlu: { intent: 'ask', scope: 'all', question: 'షుగర్ టెస్ట్ ఎవరు బుక్ చేస్తారు?' } },
  },
  askThis: {
    en: { s: 'How many tablets did the doctor say?', local: 'how many tablets did the doctor say', b: B('how many tablets did the doctor say', null, null), nlu: { intent: 'ask', scope: 'this', question: 'How many tablets did the doctor say?' } },
    hi: { s: 'डॉक्टर ने कितनी गोलियाँ बोलीं?', b: B('doctor ne kitni goliyan boli', 'डॉक्टर ने कितनी गोलियाँ बोलीं', null), nlu: { intent: 'ask', scope: 'this', question: 'डॉक्टर ने कितनी गोलियाँ बोलीं?' } },
    te: { s: 'డాక్టర్ ఎన్ని మాత్రలు చెప్పారు?', b: B(null, null, 'డాక్టర్ ఎన్ని మాత్రలు చెప్పారు'), nlu: { intent: 'ask', scope: 'this', question: 'డాక్టర్ ఎన్ని మాత్రలు చెప్పారు?' } },
  },
  none: { // a sentence that is none of the commands and not a question
    en: { s: 'The weather is nice today.', local: 'the weather is nice today', b: B('the weather is nice today', null, null), nlu: { intent: 'unknown' } },
    hi: { s: 'आज मौसम अच्छा है।', b: B('aaj mausam accha hai', 'आज मौसम अच्छा है', null), nlu: { intent: 'unknown' } },
    te: { s: 'ఈ రోజు వాతావరణం బాగుంది.', b: B(null, null, 'ఈ రోజు వాతావరణం బాగుంది'), nlu: { intent: 'unknown' } },
  },
  // ---- answers ----
  nameRahul: {
    en: { s: 'This is Rahul.', local: 'this is rahul', b: B('this is Rahul', 'दिस इज़ राहुल', null), nlu: { intent: 'name', name: 'Rahul' } },
    hi: { s: 'ये राहुल है।', b: B('ye Rahul hai', 'ये राहुल है', null), nlu: { intent: 'name', name: 'Rahul' } },
    te: { s: 'ఇది రాహుల్.', b: B(null, null, 'ఇది రాహుల్'), nlu: { intent: 'name', name: 'Rahul' } },
  },
  nameMokshagnaWrongScript: { // the 12 Dec failure: English said, Telugu letters written
    en: { s: 'దస్ వుడ్ బీ మోక్షగ్న', b: B('that would be Mokshagna', null, null), nlu: { intent: 'name', name: 'Mokshagna' } },
  },
  nameMokshagna: {
    en: { s: 'That would be Mokshagna.', local: 'that would be mokshagna', b: B('that would be Mokshagna', null, null), nlu: { intent: 'name', name: 'Mokshagna' } },
  },
  nameLakshmi: {
    en: { s: 'Lakshmi.', local: 'lakshmi', b: B('Lakshmi', 'लक्ष्मी', 'లక్ష్మి'), nlu: { intent: 'name', name: 'Lakshmi' } },
    hi: { s: 'ये लक्ष्मी है।', b: B('ye Lakshmi hai', 'ये लक्ष्मी है', null), nlu: { intent: 'name', name: 'Lakshmi' } },
    te: { s: 'ఇది లక్ష్మి.', b: B(null, null, 'ఇది లక్ష్మి'), nlu: { intent: 'name', name: 'Lakshmi' } },
  },
  yes: {
    en: { s: 'Yes.', local: 'yes', b: B('yes', 'यस', 'యెస్'), nlu: { intent: 'yes' } },
    hi: { s: 'हाँ।', b: B('haan', 'हाँ', null), nlu: { intent: 'yes' } },
    te: { s: 'అవును.', b: B(null, null, 'అవును'), nlu: { intent: 'yes' } },
  },
  no: {
    en: { s: 'No.', local: 'no', b: B('no', 'नो', 'నో'), nlu: { intent: 'no' } },
    hi: { s: 'नहीं।', b: B('nahin', 'नहीं', null), nlu: { intent: 'no' } },
    te: { s: 'కాదు.', b: B(null, null, 'కాదు'), nlu: { intent: 'no' } },
  },
  noThatsPriya: {
    en: { s: "No, that's Priya.", local: 'no thats priya', b: B("no that's Priya", null, null), nlu: { intent: 'no', denied: true, name: 'Priya' } },
    hi: { s: 'नहीं, ये प्रिया है।', b: B('nahin ye Priya hai', 'नहीं ये प्रिया है', null), nlu: { intent: 'no', denied: true, name: 'Priya' } },
    te: { s: 'కాదు, ఇది ప్రియ.', b: B(null, null, 'కాదు ఇది ప్రియ'), nlu: { intent: 'no', denied: true, name: 'Priya' } },
  },
  agree: {
    en: { s: 'I agree.', local: 'i agree', b: B('I agree', 'आई एग्री', 'ఐ అగ్రీ'), nlu: { intent: 'agree' } },
    hi: { s: 'मैं सहमत हूँ।', b: B('main sahmat hoon', 'मैं सहमत हूँ', null), nlu: { intent: 'agree' } },
    te: { s: 'నేను ఒప్పుకుంటున్నాను.', b: B(null, null, 'నేను ఒప్పుకుంటున్నాను'), nlu: { intent: 'agree' } },
  },
  hmm: {
    en: { s: 'Hmm.', local: 'hmm', b: B('hmm', 'हम्म', null), nlu: { intent: 'agree' } }, // a model that says "agree" to a murmur must not save a voice
  },
  skip: {
    en: { s: 'Skip.', local: 'skip', b: B('skip', 'स्किप', 'స్కిప్'), nlu: { intent: 'skip' } },
    hi: { s: 'पता नहीं।', b: B('pata nahin', 'पता नहीं', null), nlu: { intent: 'skip' } },
    te: { s: 'తెలియదు.', b: B(null, null, 'తెలియదు'), nlu: { intent: 'skip' } },
  },
  stop: {
    en: { s: 'Stop.', local: 'stop', b: B('stop', 'स्टॉप', 'స్టాప్'), nlu: { intent: 'stop' } },
    hi: { s: 'रुको।', b: B('ruko', 'रुको', null), nlu: { intent: 'stop' } },
    te: { s: 'ఆపు.', b: B(null, null, 'ఆపు'), nlu: { intent: 'stop' } },
  },
  weAreDone: {
    en: { s: "We're done.", local: 'were done', b: B("we're done", null, null), nlu: { intent: 'stop' } },
  },
  cancel: {
    en: { s: 'Cancel.', local: 'cancel', b: B('cancel', 'कैंसल', null), nlu: { intent: 'cancel' } },
  },
  // ---- the conversation page ----
  speakerIsRamesh: {
    en: { s: 'Speaker 2 is Ramesh.', local: 'speaker two is ramesh', b: B('speaker 2 is Ramesh', null, null), nlu: { intent: 'speakerIs', a: 'Speaker 2', name: 'Ramesh' } },
    hi: { s: 'स्पीकर 2 रमेश है।', b: B('speaker 2 Ramesh hai', 'स्पीकर 2 रमेश है', null), nlu: { intent: 'speakerIs', a: 'Speaker 2', name: 'Ramesh' } },
    te: { s: 'స్పీకర్ 2 పేరు రమేష్.', b: B(null, null, 'స్పీకర్ 2 పేరు రమేష్'), nlu: { intent: 'speakerIs', a: 'Speaker 2', name: 'Ramesh' } },
  },
  mergeSame: {
    en: { s: 'Speaker 1 and Speaker 2 are the same person.', local: 'speaker one and speaker two are the same person', b: B('speaker 1 and speaker 2 are the same person', null, null), nlu: { intent: 'merge', a: 'Speaker 1', b: 'Speaker 2' } },
    hi: { s: 'स्पीकर 1 और स्पीकर 2 एक ही हैं।', b: B(null, 'स्पीकर 1 और स्पीकर 2 एक ही हैं', null), nlu: { intent: 'merge', a: 'Speaker 1', b: 'Speaker 2' } },
    te: { s: 'స్పీకర్ 1 మరియు స్పీకర్ 2 ఒకరే.', b: B(null, null, 'స్పీకర్ 1 మరియు స్పీకర్ 2 ఒకరే'), nlu: { intent: 'merge', a: 'Speaker 1', b: 'Speaker 2' } },
  },
  notThisDrRao: {
    en: { s: "This isn't the doctor.", local: 'this isnt the doctor', b: B("this isn't the doctor", null, null), nlu: { intent: 'notThis', name: 'The doctor' } },
    hi: { s: 'ये डॉक्टर नहीं है।', b: B(null, 'ये डॉक्टर नहीं है', null), nlu: { intent: 'notThis', name: 'The doctor' } },
  },
  speaker2: {
    en: { s: 'Speaker 2.', local: 'speaker two', b: B('speaker 2', null, null), nlu: { intent: 'name', name: 'Speaker 2' } },
  },
  fixRames: {
    en: { s: "It's Ramesh, not Rames.", local: 'its ramesh not rames', b: B("it's Ramesh not Rames", null, null), nlu: { intent: 'fixName', a: 'Rames', b: 'Ramesh' } },
    hi: { s: 'Rames नहीं, Ramesh.', b: B('Rames nahin Ramesh', null, null), nlu: { intent: 'fixName', a: 'Rames', b: 'Ramesh' } },
  },
  english: {
    en: { s: 'English.', local: 'english', b: B('English', 'इंग्लिश', 'ఇంగ్లీష్'), nlu: { intent: 'english' } },
    hi: { s: 'अंग्रेज़ी में दिखाओ।', b: B(null, 'अंग्रेज़ी में दिखाओ', null), nlu: { intent: 'english' } },
    te: { s: 'ఇంగ్లీష్ లో చూపించు.', b: B(null, null, 'ఇంగ్లీష్ లో చూపించు'), nlu: { intent: 'english' } },
  },
  original: { en: { s: 'Original.', local: 'original', b: B('original', null, null), nlu: { intent: 'original' } } },
  play: { en: { s: 'Play.', local: 'play', b: B('play', 'प्ले', 'ప్లే'), nlu: { intent: 'play' } } },
  pause: { en: { s: 'Pause.', local: 'pause', b: B('pause', 'पॉज़', null), nlu: { intent: 'pause' } } },
  summary: {
    en: { s: 'Read the summary.', local: 'read the summary', b: B('read the summary', null, null), nlu: { intent: 'summary' } },
    hi: { s: 'सारांश सुनाओ।', b: B(null, 'सारांश सुनाओ', null), nlu: { intent: 'summary' } },
    te: { s: 'సారాంశం చదువు.', b: B(null, null, 'సారాంశం చదువు'), nlu: { intent: 'summary' } },
  },
  share: {
    en: { s: 'Send this to Ramesh.', local: 'send this to ramesh', b: B('send this to Ramesh', null, null), nlu: { intent: 'share', to: 'Ramesh' } },
    hi: { s: 'ये रमेश को भेजो।', b: B('ye Ramesh ko bhejo', 'ये रमेश को भेजो', null), nlu: { intent: 'share', to: 'Ramesh' } },
  },
  nameVoices: { en: { s: 'Name the voices.', local: 'name the voices', b: B('name the voices', null, null), nlu: { intent: 'nameVoices' } } },
  otherPromises: { // the 12 Dec failure
    en: { s: 'Are there any promises in any other conversations than this?', local: 'are there any promises in any other conversations than this', b: B('are there any promises in any other conversations than this', null, null), nlu: { intent: 'ask', scope: 'all', question: 'Are there any promises in any other conversations than this?' } },
  },
  askOther: {
    en: { s: 'What did Rahul say in the other conversations?', local: 'what did rahul say in the other conversations', b: B('what did Rahul say in the other conversations', null, null), nlu: { intent: 'ask', scope: 'all', question: 'What did Rahul say in the other conversations?' } },
    hi: { s: 'बाकी बातचीत में राहुल ने क्या कहा?', b: B(null, 'बाकी बातचीत में राहुल ने क्या कहा', null), nlu: { intent: 'ask', scope: 'all', question: 'बाकी बातचीत में राहुल ने क्या कहा?' } },
    te: { s: 'ఇతర సంభాషణల్లో రాహుల్ ఏమన్నారు?', b: B(null, null, 'ఇతర సంభాషణల్లో రాహుల్ ఏమన్నారు'), nlu: { intent: 'ask', scope: 'all', question: 'ఇతర సంభాషణల్లో రాహుల్ ఏమన్నారు?' } },
  },
}

// One utterance as the runner needs it, for a mode and an app language.
export function resolve(spec, { mode, ui }) {
  const server = mode === 'nokey' && spec.local !== undefined ? spec.local : spec.s
  const b = spec.b && typeof spec.b === 'object' ? spec.b[ui] : spec.b
  return { server: { text: server, language: '' }, browser: b || null, nlu: spec.nlu }
}
