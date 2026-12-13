// Languages, spoken prompts and the small "understanding" layer for voice commands.
// Recognition runs in the user's chosen language; replies are spoken in it too
// (any prompt a language lacks falls back to English).

export const LANGUAGES = [
  { code: 'en-IN', name: 'English' },
  { code: 'hi-IN', name: 'हिन्दी (Hindi)' },
  { code: 'te-IN', name: 'తెలుగు (Telugu)' },
  { code: 'ta-IN', name: 'தமிழ் (Tamil)' },
  { code: 'kn-IN', name: 'ಕನ್ನಡ (Kannada)' },
  { code: 'mr-IN', name: 'मराठी (Marathi)' },
  { code: 'bn-IN', name: 'বাংলা (Bengali)' },
  { code: 'gu-IN', name: 'ગુજરાતી (Gujarati)' },
  { code: 'ml-IN', name: 'മലയാളം (Malayalam)' },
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
    whoThen: 'Okay. Who is it, then?',
    demoNew: (n) => `${n} ${n === 1 ? 'is' : 'are'} new. Say "name the voices" to name them.`,
    listening: 'Listening…',
    langSet: 'Okay, English from now on.',
    useKeyboard: "Let's type it instead.",
    saveVoice: (name) => `Save ${name}'s voice for next time? ${name}, please say "I agree".`,
    savedVoice: (name) => `Saved. I'll recognise ${name} from now on.`,
    voiceDiffers: (name) => `There is already a ${name} with a saved voice, and this voice sounds different. The name is on these lines; their saved voice is left as it was.`,
    notSaved: "Okay, I won't save it.",
    skipped: (label) => `Okay, keeping ${label}.`,
    merged: (name) => `Got it. That's also ${name}. I've joined them.`,
    allNamed: 'All done. Here is your conversation.',
    theirName: "What's their name?",
    whoAreYou: 'Who are you? Say your name.',
    savedYou: (name) => `Saved. You are ${name}. Your promises can now go into your calendar.`,
    consentEnrol: (name) => `${name}, please say "I agree" so I can remember your voice.`,
    readSentences: 'Now read these three sentences aloud. I stop by myself after 15 seconds, or tap Done.',
    pausedNaming: 'I will wait. Tap the mic, or “Name them by voice”, when you are ready.',
    tapToSend: (name) => `Ready. Tap “Open WhatsApp” to send it${name ? ` to ${name}` : ''}.`,
    sameConfirm: (a, b) => `${a} and ${b} are the same person?`,
    whoSaidIt: 'Who said it?',
    moved: (name) => `Okay. That line is ${name}'s now.`,
    noLine: 'Play that line first, then tell me.',
    noSuchVoice: (name) => `I don't see ${name} in this conversation.`,
    noConsent: "No problem. I won't save a voice without permission.",
    cantHear: "I can't hear anyone. Come a little closer.",
    tooNoisy: 'Too noisy. Come closer, or find a quieter spot.',
    notSent: 'Not uploaded yet. Your recording is safe on this device.',
    notSentMemory: 'Not uploaded yet. Keep this page open, or save the recording as a file.',
    notFound: "I couldn't find that in this conversation.",
    notFoundAll: "I couldn't find that in your conversations.",
    noisyRoom: 'Noisy room. Names may be less reliable; check lines marked ?',
    offlineTranslation: 'Translated on this computer, without the internet. It may be rough; check names, days and numbers against the original.',
    offlineWords: 'These words were written on this computer, without the internet. They may be rough; play a line to check it.',
    tooNoisyEnrol: 'Too noisy to remember this voice. Move closer and try again.',
    notReadEnrol: "I couldn't hear you read the sentences, so I haven't saved a voice. Read them aloud, close to the microphone.",
    askHint: 'Ask anything about this conversation.',
    keyNotSet: 'That needs a Sarvam key, which is not set.',
    speakTest: 'This is how WhoSaid sounds. I will read out questions, confirmations and answers.',
    copied: 'Summary copied.',
    sent: 'Opening WhatsApp.',
    shareConfirm: (name) => `Send a summary${name ? ` to ${name}` : ''} on WhatsApp?`,
    fixConfirm: (from, to, spelled) => `Change ${from} to ${to}${spelled ? `, ${spelled}` : ''}, in every conversation?`,
    renamed: (to) => `Done. It says ${to} everywhere now.`,
    anythingElse: 'Anything else? Ask, or say "stop".',
    eyesDone: 'Okay. Done.',
    notUnderstood: "Sorry, I didn't understand that.",
    okStopped: 'Okay, stopped.',
    okWont: "Okay, I won't.",
    moreHelp: 'Say "help" for everything you can say here.',
    couldntHear: "I didn't hear anything. Tap the mic and try again.",
    sttDown: "I couldn't reach WhoSaid to hear that. Try again, or type.",
    notRecording: 'Nothing is being recorded right now.',
    promisesHere: 'Here are the promises from all your conversations.',
    help: {
      home: 'Say "start" to record, "demo" for a sample, "add a person", or "go to promises", "people", "search", "settings". Or ask about your conversations, like "Who said the demo was ready?"',
      record: 'Say "Note, stop" when you are done, or tap the mic and say "stop". Nothing else is listened to while recording.',
      processing: 'Working on it. I will tell you what I found. You can say "go home".',
      name: 'Say who it is, in any language: "This is Ramesh", "Ye Ramesh hai", "Idi Ramesh". Or say "skip", "name the voices", or "It\'s Ramesh, not Rames".',
      results: 'Ask about this conversation, like "Who said the demo was ready?", or about all of them. Or say "Speaker 1 is Ramesh", "Speaker 1 and Speaker 3 are the same person", "this isn\'t Ramesh" while a line plays, "It\'s Ramesh, not Rames", "English", "original", "play", "pause", "read the summary", "name the voices", "send this to Ramesh".',
      people: 'Say "add a person" to save a voice, or "go home", "promises", "search".',
      person: 'Ask about this person, like "What did they promise?". Or say "go to people".',
      search: 'Ask anything about your conversations, like "Who promised to send the report?". Or say "go home".',
      tasks: 'Ask about your conversations, or say "go home", "people", "search" or "settings".',
      settings: 'Say "go home", "people", "promises" or "search". Pick your language with the buttons.',
    },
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
    confirmName: (name, spelled) => `${name}${spelled ? `, ${spelled}` : ''}। सही है?`,
    sayAgain: 'माफ़ कीजिए, समझ नहीं आया। फिर से बोलिए।',
    whoThen: 'ठीक है। तो ये कौन है?',
    demoNew: (n) => `${n} नई ${n === 1 ? 'है' : 'हैं'}। नाम रखने के लिए "name the voices" बोलिए।`,
    listening: 'सुन रहा हूँ…',
    langSet: 'ठीक है, अब से हिंदी।',
    useKeyboard: 'चलिए, टाइप कर लेते हैं।',
    saveVoice: (name) => `अगली बार के लिए ${name} की आवाज़ सेव करूँ? ${name}, कृपया "मैं सहमत हूँ" बोलिए।`,
    savedVoice: (name) => `सेव हो गया। अब से मैं ${name} को पहचान लूँगा।`,
    voiceDiffers: (name) => `${name} नाम की एक आवाज़ पहले से सेव है, और यह आवाज़ उससे अलग लगती है। इन लाइनों पर नाम लग गया है; पहले से सेव आवाज़ वैसी ही रहेगी।`,
    notSaved: 'ठीक है, सेव नहीं करूँगा।',
    skipped: (label) => `ठीक है, ${label} ही रहने देता हूँ।`,
    merged: (name) => `समझ गया। ये भी ${name} हैं। दोनों को जोड़ दिया।`,
    allNamed: 'हो गया। ये रही आपकी बातचीत।',
    theirName: 'उनका नाम क्या है?',
    whoAreYou: 'आप कौन हैं? अपना नाम बोलिए।',
    savedYou: (name) => `सेव हो गया। आप ${name} हैं। अब आपके वादे आपके कैलेंडर में जा सकते हैं।`,
    consentEnrol: (name) => `${name}, आवाज़ याद रखने की अनुमति के लिए "मैं सहमत हूँ" बोलिए।`,
    readSentences: 'अब ये तीन वाक्य ज़ोर से पढ़िए। 15 सेकंड बाद मैं खुद रुक जाऊँगा, या Done दबाइए।',
    pausedNaming: 'मैं रुकता हूँ। तैयार हों तो माइक दबाइए, या “Name them by voice” दबाइए।',
    tapToSend: (name) => `तैयार है। ${name ? `${name} को ` : ''}भेजने के लिए “Open WhatsApp” दबाइए।`,
    sameConfirm: (a, b) => `${a} और ${b} एक ही व्यक्ति हैं?`,
    whoSaidIt: 'ये किसने कहा?',
    moved: (name) => `ठीक है। ये लाइन अब ${name} की है।`,
    noLine: 'पहले वो लाइन चलाइए, फिर बताइए।',
    noSuchVoice: (name) => `इस बातचीत में ${name} नहीं दिख रहे।`,
    noConsent: 'कोई बात नहीं। बिना अनुमति के आवाज़ सेव नहीं होगी।',
    cantHear: 'मुझे कोई सुनाई नहीं दे रहा। थोड़ा पास आइए।',
    tooNoisy: 'बहुत शोर है। पास आइए, या शांत जगह चुनिए।',
    notSent: 'अभी अपलोड नहीं हुआ। आपकी रिकॉर्डिंग इस डिवाइस पर सुरक्षित है।',
    notSentMemory: 'अभी अपलोड नहीं हुआ। ये पेज खुला रखिए, या रिकॉर्डिंग को फ़ाइल के रूप में सेव कीजिए।',
    notFound: 'ये बात इस बातचीत में नहीं मिली।',
    notFoundAll: 'ये बात आपकी किसी बातचीत में नहीं मिली।',
    noisyRoom: 'यहाँ शोर था। नाम कम भरोसेमंद हो सकते हैं; ? वाली लाइनें जाँच लीजिए।',
    offlineTranslation: 'यह अनुवाद इंटरनेट के बिना, इसी कंप्यूटर पर हुआ है। इसमें गलतियाँ हो सकती हैं; नाम, दिन और संख्याएँ मूल बात से मिला लीजिए।',
    offlineWords: 'ये शब्द इंटरनेट के बिना, इसी कंप्यूटर पर लिखे गए हैं। इनमें गलतियाँ हो सकती हैं; लाइन चलाकर जाँच लीजिए।',
    tooNoisyEnrol: 'बहुत शोर है, ये आवाज़ याद नहीं रख पाऊँगा। पास आकर फिर से कोशिश कीजिए।',
    notReadEnrol: 'मुझे वाक्य पढ़ते हुए सुनाई नहीं दिया, इसलिए आवाज़ सेव नहीं की। माइक के पास आकर ज़ोर से पढ़िए।',
    askHint: 'इस बातचीत के बारे में कुछ भी पूछिए।',
    keyNotSet: 'इसके लिए Sarvam key चाहिए, जो सेट नहीं है।',
    speakTest: 'WhoSaid ऐसे बोलता है। मैं सवाल, पुष्टि और जवाब पढ़कर सुनाऊँगा।',
    copied: 'सारांश कॉपी हो गया।',
    sent: 'WhatsApp खोल रहा हूँ।',
    shareConfirm: (name) => `${name ? `${name} को ` : ''}WhatsApp पर सारांश भेजूँ?`,
    fixConfirm: (from, to) => `हर बातचीत में ${from} को बदलकर ${to} कर दूँ?`,
    renamed: (to) => `हो गया। अब हर जगह ${to} लिखा है।`,
    anythingElse: 'और कुछ पूछना है? पूछिए, या "बस" बोलिए।',
    eyesDone: 'ठीक है। हो गया।',
    notUnderstood: 'माफ़ कीजिए, ये समझ नहीं आया।',
    okStopped: 'ठीक है, रोक दिया।',
    okWont: 'ठीक है, नहीं करूँगा।',
    moreHelp: 'यहाँ क्या-क्या बोल सकते हैं, सुनने के लिए "help" बोलिए।',
    couldntHear: 'मुझे कुछ सुनाई नहीं दिया। माइक दबाकर फिर से बोलिए।',
    sttDown: 'सुनने के लिए WhoSaid से संपर्क नहीं हो पाया। फिर से कोशिश कीजिए, या टाइप कीजिए।',
    notRecording: 'अभी कुछ रिकॉर्ड नहीं हो रहा।',
    promisesHere: 'ये रहे आपकी सभी बातचीत के वादे।',
    help: {
      home: 'रिकॉर्ड करने के लिए "शुरू करो" बोलिए, नमूने के लिए "डेमो", या "add a person", "promises", "people", "search", "settings"। या अपनी बातचीत के बारे में पूछिए, जैसे "डेमो तैयार है, यह किसने कहा?"',
      record: 'बात पूरी हो जाए तो "Note, stop" बोलिए, या माइक दबाकर "रुको" बोलिए। रिकॉर्डिंग के दौरान और कुछ नहीं सुना जाता।',
      processing: 'काम चल रहा है। जो मिलेगा, बताऊँगा। आप "go home" बोल सकते हैं।',
      name: 'किसी भी भाषा में बताइए कि ये कौन है: "ये रमेश है", "This is Ramesh", "Idi Ramesh"। या "skip", "name the voices", या "Rames नहीं, Ramesh" बोलिए।',
      results: 'इस बातचीत के बारे में पूछिए, जैसे "डेमो तैयार है, यह किसने कहा?", या सभी बातचीत के बारे में। या बोलिए: "Speaker 1 रमेश है", "Speaker 1 और Speaker 3 एक ही हैं", लाइन चलते समय "ये रमेश नहीं है", "Rames नहीं, Ramesh", "English", "original", "play", "pause", "सारांश सुनाओ", "name the voices", "रमेश को भेजो"।',
      people: 'आवाज़ सेव करने के लिए "add a person" बोलिए, या "go home", "promises", "search"।',
      person: 'इस व्यक्ति के बारे में पूछिए, जैसे "इन्होंने क्या वादा किया?"। या "go to people" बोलिए।',
      search: 'अपनी बातचीत के बारे में कुछ भी पूछिए, जैसे "रिपोर्ट भेजने का वादा किसने किया?"। या "go home" बोलिए।',
      tasks: 'अपनी बातचीत के बारे में पूछिए, या "go home", "people", "search", "settings" बोलिए।',
      settings: '"go home", "people", "promises" या "search" बोलिए। भाषा बटन से चुनिए।',
    },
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
    confirmName: (name, spelled) => `${name}${spelled ? `, ${spelled}` : ''}. సరైనదేనా?`,
    sayAgain: 'క్షమించండి, అర్థం కాలేదు. మళ్ళీ చెప్పండి.',
    whoThen: 'సరే. అయితే ఇది ఎవరు?',
    demoNew: (n) => `${n} కొత్తవి. పేర్లు పెట్టడానికి "name the voices" అనండి.`,
    listening: 'వింటున్నాను…',
    langSet: 'సరే, ఇకపై తెలుగు.',
    useKeyboard: 'టైప్ చేద్దాం.',
    saveVoice: (name) => `తదుపరి సారి కోసం ${name} గొంతు సేవ్ చేయనా? ${name}, దయచేసి "నేను ఒప్పుకుంటున్నాను" అని చెప్పండి.`,
    savedVoice: (name) => `సేవ్ అయింది. ఇకపై ${name}ని గుర్తిస్తాను.`,
    voiceDiffers: (name) => `${name} పేరుతో ఒక స్వరం ఇప్పటికే సేవ్ అయి ఉంది, ఈ స్వరం దానికి భిన్నంగా ఉంది. ఈ లైన్లకు పేరు పెట్టాను; ముందు సేవ్ అయిన స్వరం అలాగే ఉంటుంది.`,
    notSaved: 'సరే, సేవ్ చేయను.',
    skipped: (label) => `సరే, ${label} అలాగే ఉంచుతాను.`,
    merged: (name) => `అర్థమైంది. ఇది కూడా ${name}. రెండింటినీ కలిపాను.`,
    allNamed: 'అయిపోయింది. ఇదిగో మీ సంభాషణ.',
    theirName: 'వారి పేరు ఏమిటి?',
    whoAreYou: 'మీరు ఎవరు? మీ పేరు చెప్పండి.',
    savedYou: (name) => `సేవ్ అయింది. మీరు ${name}. ఇకపై మీ వాగ్దానాలు మీ క్యాలెండర్‌లోకి వెళ్ళగలవు.`,
    consentEnrol: (name) => `${name}, మీ గొంతు గుర్తుంచుకోవడానికి "నేను ఒప్పుకుంటున్నాను" అని చెప్పండి.`,
    readSentences: 'ఇప్పుడు ఈ మూడు వాక్యాలు గట్టిగా చదవండి. 15 సెకన్ల తర్వాత నేనే ఆపేస్తాను, లేదా Done నొక్కండి.',
    pausedNaming: 'నేను ఆగుతాను. సిద్ధమైనప్పుడు మైక్ నొక్కండి, లేదా “Name them by voice” నొక్కండి.',
    tapToSend: (name) => `సిద్ధం. ${name ? `${name}కి ` : ''}పంపడానికి “Open WhatsApp” నొక్కండి.`,
    sameConfirm: (a, b) => `${a}, ${b} ఒకే వ్యక్తా?`,
    whoSaidIt: 'ఇది ఎవరు అన్నారు?',
    moved: (name) => `సరే. ఈ లైన్ ఇప్పుడు ${name}ది.`,
    noLine: 'ముందు ఆ లైన్ ప్లే చేయండి, తర్వాత చెప్పండి.',
    noSuchVoice: (name) => `ఈ సంభాషణలో ${name} కనిపించడం లేదు.`,
    noConsent: 'పర్వాలేదు. అనుమతి లేకుండా గొంతు సేవ్ చేయను.',
    cantHear: 'ఎవరూ వినిపించడం లేదు. కొంచెం దగ్గరగా రండి.',
    tooNoisy: 'చాలా శబ్దం ఉంది. దగ్గరగా రండి, లేదా నిశ్శబ్దంగా ఉన్న చోటు చూడండి.',
    notSent: 'ఇంకా అప్‌లోడ్ కాలేదు. మీ రికార్డింగ్ ఈ పరికరంలో సురక్షితంగా ఉంది.',
    notSentMemory: 'ఇంకా అప్‌లోడ్ కాలేదు. ఈ పేజీ తెరిచే ఉంచండి, లేదా రికార్డింగ్‌ను ఫైల్‌గా సేవ్ చేయండి.',
    notFound: 'ఈ సంభాషణలో అది దొరకలేదు.',
    notFoundAll: 'మీ సంభాషణల్లో అది దొరకలేదు.',
    noisyRoom: 'గదిలో శబ్దం ఎక్కువగా ఉంది. పేర్లు అంత నమ్మదగినవి కాకపోవచ్చు; ? గుర్తు ఉన్న లైన్లు చూసుకోండి.',
    offlineTranslation: 'ఈ అనువాదం ఇంటర్నెట్ లేకుండా, ఈ కంప్యూటర్‌లోనే జరిగింది. తప్పులు ఉండవచ్చు; పేర్లు, రోజులు, సంఖ్యలను అసలు మాటలతో సరిచూసుకోండి.',
    offlineWords: 'ఈ మాటలు ఇంటర్నెట్ లేకుండా, ఈ కంప్యూటర్‌లోనే రాయబడ్డాయి. తప్పులు ఉండవచ్చు; లైన్ ప్లే చేసి సరిచూసుకోండి.',
    tooNoisyEnrol: 'చాలా శబ్దం ఉంది, ఈ గొంతు గుర్తుంచుకోలేను. దగ్గరకు వచ్చి మళ్ళీ ప్రయత్నించండి.',
    notReadEnrol: 'మీరు వాక్యాలు చదవడం నాకు వినిపించలేదు, అందుకే గొంతు సేవ్ చేయలేదు. మైక్ దగ్గరగా గట్టిగా చదవండి.',
    askHint: 'ఈ సంభాషణ గురించి ఏదైనా అడగండి.',
    keyNotSet: 'దీనికి Sarvam key కావాలి, అది సెట్ కాలేదు.',
    speakTest: 'WhoSaid ఇలా మాట్లాడుతుంది. ప్రశ్నలు, నిర్ధారణలు, సమాధానాలు చదివి వినిపిస్తాను.',
    copied: 'సారాంశం కాపీ అయింది.',
    sent: 'WhatsApp తెరుస్తున్నాను.',
    shareConfirm: (name) => `${name ? `${name}కి ` : ''}WhatsApp లో సారాంశం పంపనా?`,
    fixConfirm: (from, to) => `అన్ని సంభాషణల్లో ${from} ని ${to} గా మార్చనా?`,
    renamed: (to) => `అయింది. ఇప్పుడు అన్నిచోట్లా ${to} అని ఉంది.`,
    anythingElse: 'ఇంకేమైనా అడగాలా? అడగండి, లేదా "ఆపు" అని చెప్పండి.',
    eyesDone: 'సరే. అయిపోయింది.',
    notUnderstood: 'క్షమించండి, అది అర్థం కాలేదు.',
    okStopped: 'సరే, ఆపేశాను.',
    okWont: 'సరే, చేయను.',
    moreHelp: 'ఇక్కడ ఏమేం చెప్పవచ్చో వినడానికి "help" అనండి.',
    couldntHear: 'నాకు ఏమీ వినిపించలేదు. మైక్ నొక్కి మళ్ళీ చెప్పండి.',
    sttDown: 'వినడానికి WhoSaid అందుబాటులో లేదు. మళ్ళీ ప్రయత్నించండి, లేదా టైప్ చేయండి.',
    notRecording: 'ఇప్పుడు ఏదీ రికార్డ్ అవ్వడం లేదు.',
    promisesHere: 'ఇవిగో మీ అన్ని సంభాషణల్లోని వాగ్దానాలు.',
    help: {
      home: 'రికార్డ్ చేయడానికి "ప్రారంభించు" లేదా "start" అనండి, నమూనా కోసం "డెమో", లేదా "add a person", "promises", "people", "search", "settings". లేదా మీ సంభాషణల గురించి అడగండి, ఉదా: "డెమో రెడీ అని ఎవరు అన్నారు?"',
      record: 'అయిపోయాక "Note, stop" అనండి, లేదా మైక్ నొక్కి "ఆపు" అనండి. రికార్డింగ్ జరుగుతున్నప్పుడు ఇంకేమీ వినను.',
      processing: 'పని జరుగుతోంది. ఏం దొరికిందో చెబుతాను. "go home" అనవచ్చు.',
      name: 'ఇది ఎవరో ఏ భాషలోనైనా చెప్పండి: "ఇది రమేష్", "This is Ramesh", "Ye Ramesh hai". లేదా "skip", "name the voices", లేదా "Rames కాదు, Ramesh" అనండి.',
      results: 'ఈ సంభాషణ గురించి అడగండి, ఉదా: "డెమో రెడీ అని ఎవరు అన్నారు?", లేదా అన్ని సంభాషణల గురించి. లేదా ఇలా అనండి: "Speaker 1 పేరు రమేష్", "Speaker 1 మరియు Speaker 3 ఒకరే", లైన్ ప్లే అవుతున్నప్పుడు "ఇది రమేష్ కాదు", "Rames కాదు, Ramesh", "English", "original", "play", "pause", "సారాంశం చదువు", "name the voices", "రమేష్‌కి పంపు".',
      people: 'గొంతు సేవ్ చేయడానికి "add a person" అనండి, లేదా "go home", "promises", "search".',
      person: 'ఈ వ్యక్తి గురించి అడగండి, ఉదా: "వాళ్ళు ఏం మాట ఇచ్చారు?". లేదా "go to people" అనండి.',
      search: 'మీ సంభాషణల గురించి ఏదైనా అడగండి, ఉదా: "రిపోర్ట్ పంపిస్తానని ఎవరు అన్నారు?". లేదా "go home" అనండి.',
      tasks: 'మీ సంభాషణల గురించి అడగండి, లేదా "go home", "people", "search", "settings" అనండి.',
      settings: '"go home", "people", "promises" లేదా "search" అనండి. భాషను బటన్లతో ఎంచుకోండి.',
    },
  },
  'ta-IN': {
    recording: 'பதிவு தொடங்கியது. இயல்பாகப் பேசுங்கள்.',
    processing: 'சரி. யார் என்ன சொன்னார்கள் என்று பார்க்கிறேன்.',
    found: (n, known, unknown) => {
      let s = `${n} குரல்கள் கிடைத்தன.`
      if (known.length) s += ` ${known.length} பேரை எனக்குத் தெரியும்: ${list(known)}.`
      if (unknown) s += ` ${unknown} புதியவை. அவர்களுக்குப் பெயர் வைப்போம்.`
      return s
    },
    whoIsThis: 'இது யார்?',
    isThis: (name) => `இது ${name} தானா?`,
    confirmName: (name) => `${name}. சரியா?`,
    sayAgain: 'மன்னிக்கவும், புரியவில்லை. மறுபடியும் சொல்லுங்கள்.',
    useKeyboard: 'சரி, தட்டச்சு செய்வோம்.',
    saveVoice: (name) => `அடுத்த முறைக்காக ${name} குரலைச் சேமிக்கட்டுமா? ${name}, தயவுசெய்து "நான் ஒப்புக்கொள்கிறேன்" என்று சொல்லுங்கள்.`,
    savedVoice: (name) => `சேமித்துவிட்டேன். இனி ${name} குரலை அடையாளம் காண்பேன்.`,
    notSaved: 'சரி, சேமிக்க மாட்டேன்.',
    skipped: (label) => `சரி, ${label} என்றே வைக்கிறேன்.`,
    merged: (name) => `புரிந்தது. இதுவும் ${name} தான். இரண்டையும் இணைத்துவிட்டேன்.`,
    allNamed: 'முடிந்தது. இதோ உங்கள் உரையாடல்.',
    theirName: 'அவர்களின் பெயர் என்ன?',
    whoAreYou: 'நீங்கள் யார்? உங்கள் பெயரைச் சொல்லுங்கள்.',
    savedYou: (name) => `சேமித்துவிட்டேன். நீங்கள் ${name}. இனி உங்கள் வாக்குறுதிகள் உங்கள் காலெண்டரில் சேரலாம்.`,
    consentEnrol: (name) => `${name}, உங்கள் குரலை நினைவில் வைக்க "நான் ஒப்புக்கொள்கிறேன்" என்று சொல்லுங்கள்.`,
    readSentences: 'இப்போது இந்த மூன்று வாக்கியங்களைச் சத்தமாகப் படியுங்கள். முடிந்ததும் Done அழுத்துங்கள்.',
    noConsent: 'பரவாயில்லை. அனுமதி இல்லாமல் குரலைச் சேமிக்க மாட்டேன்.',
    cantHear: 'யாருடைய குரலும் கேட்கவில்லை. கொஞ்சம் அருகில் வாருங்கள்.',
    tooNoisy: 'சத்தம் அதிகமாக உள்ளது. அருகில் வாருங்கள், அல்லது அமைதியான இடத்தைத் தேடுங்கள்.',
    notSent: 'இன்னும் பதிவேற்றப்படவில்லை. உங்கள் பதிவு இந்தச் சாதனத்தில் பாதுகாப்பாக உள்ளது.',
    notSentMemory: 'இன்னும் பதிவேற்றப்படவில்லை. இந்தப் பக்கத்தைத் திறந்தே வையுங்கள், அல்லது பதிவை ஒரு கோப்பாகச் சேமியுங்கள்.',
    notFound: 'இந்த உரையாடலில் அது கிடைக்கவில்லை.',
    notFoundAll: 'உங்கள் உரையாடல்களில் அது கிடைக்கவில்லை.',
    noisyRoom: 'அறையில் சத்தம் இருந்தது. பெயர்கள் அவ்வளவு நம்பகமாக இருக்காது; ? உள்ள வரிகளைச் சரிபாருங்கள்.',
    tooNoisyEnrol: 'சத்தம் அதிகம், இந்தக் குரலை நினைவில் வைக்க முடியவில்லை. அருகில் வந்து மறுபடியும் முயலுங்கள்.',
    askHint: 'இந்த உரையாடலைப் பற்றி எதையும் கேளுங்கள்.',
    keyNotSet: 'இதற்கு Sarvam key தேவை, அது அமைக்கப்படவில்லை.',
    speakTest: 'WhoSaid இப்படித்தான் பேசும். கேள்விகள், உறுதிப்படுத்தல்கள், பதில்களைப் படித்துக் காட்டுவேன்.',
    copied: 'சுருக்கம் நகலெடுக்கப்பட்டது.',
    sent: 'WhatsApp திறக்கிறேன்.',
    shareConfirm: (name) => `${name ? `${name}க்கு ` : ''}WhatsApp இல் சுருக்கத்தை அனுப்பட்டுமா?`,
    fixConfirm: (from, to) => `எல்லா உரையாடல்களிலும் ${from} என்பதை ${to} என மாற்றட்டுமா?`,
    renamed: (to) => `முடிந்தது. இப்போது எல்லா இடத்திலும் ${to} என்று உள்ளது.`,
    anythingElse: 'வேறு ஏதாவது கேட்க வேண்டுமா? கேளுங்கள், அல்லது "நிறுத்து" என்று சொல்லுங்கள்.',
    eyesDone: 'சரி. முடித்துவிட்டேன்.',
  },
  'kn-IN': {
    recording: 'ರೆಕಾರ್ಡಿಂಗ್ ಶುರುವಾಗಿದೆ. ಸಹಜವಾಗಿ ಮಾತನಾಡಿ.',
    processing: 'ಸರಿ. ಯಾರು ಏನು ಹೇಳಿದರು ಎಂದು ನೋಡುತ್ತಿದ್ದೇನೆ.',
    found: (n, known, unknown) => {
      let s = `ನನಗೆ ${n} ಧ್ವನಿಗಳು ಸಿಕ್ಕಿವೆ.`
      if (known.length) s += ` ${known.length} ನನಗೆ ಗೊತ್ತು: ${list(known)}.`
      if (unknown) s += ` ${unknown} ಹೊಸವು. ಅವರಿಗೆ ಹೆಸರು ಇಡೋಣ.`
      return s
    },
    whoIsThis: 'ಇದು ಯಾರು?',
    isThis: (name) => `ಇದು ${name} ಅವರಾ?`,
    confirmName: (name) => `${name}. ಸರಿಯೇ?`,
    sayAgain: 'ಕ್ಷಮಿಸಿ, ಅರ್ಥವಾಗಲಿಲ್ಲ. ಮತ್ತೊಮ್ಮೆ ಹೇಳಿ.',
    useKeyboard: 'ಸರಿ, ಟೈಪ್ ಮಾಡೋಣ.',
    saveVoice: (name) => `ಮುಂದಿನ ಸಲಕ್ಕಾಗಿ ${name} ಅವರ ಧ್ವನಿಯನ್ನು ಉಳಿಸಲೇ? ${name}, ದಯವಿಟ್ಟು "ನಾನು ಒಪ್ಪುತ್ತೇನೆ" ಎಂದು ಹೇಳಿ.`,
    savedVoice: (name) => `ಉಳಿಸಿದ್ದೇನೆ. ಇನ್ನು ಮುಂದೆ ${name} ಅವರನ್ನು ಗುರುತಿಸುತ್ತೇನೆ.`,
    notSaved: 'ಸರಿ, ಉಳಿಸುವುದಿಲ್ಲ.',
    skipped: (label) => `ಸರಿ, ${label} ಎಂದೇ ಇಡುತ್ತೇನೆ.`,
    merged: (name) => `ಗೊತ್ತಾಯಿತು. ಇದೂ ${name} ಅವರೇ. ಎರಡನ್ನೂ ಸೇರಿಸಿದ್ದೇನೆ.`,
    allNamed: 'ಮುಗಿಯಿತು. ಇಲ್ಲಿದೆ ನಿಮ್ಮ ಸಂಭಾಷಣೆ.',
    theirName: 'ಅವರ ಹೆಸರು ಏನು?',
    whoAreYou: 'ನೀವು ಯಾರು? ನಿಮ್ಮ ಹೆಸರು ಹೇಳಿ.',
    savedYou: (name) => `ಉಳಿಸಿದ್ದೇನೆ. ನೀವು ${name}. ಇನ್ನು ನಿಮ್ಮ ಭರವಸೆಗಳು ನಿಮ್ಮ ಕ್ಯಾಲೆಂಡರ್‌ಗೆ ಹೋಗಬಹುದು.`,
    consentEnrol: (name) => `${name}, ನಿಮ್ಮ ಧ್ವನಿಯನ್ನು ನೆನಪಿಡಲು "ನಾನು ಒಪ್ಪುತ್ತೇನೆ" ಎಂದು ಹೇಳಿ.`,
    readSentences: 'ಈಗ ಈ ಮೂರು ವಾಕ್ಯಗಳನ್ನು ಜೋರಾಗಿ ಓದಿ. ಮುಗಿದ ಮೇಲೆ Done ಒತ್ತಿ.',
    noConsent: 'ಪರವಾಗಿಲ್ಲ. ಅನುಮತಿ ಇಲ್ಲದೆ ಧ್ವನಿಯನ್ನು ಉಳಿಸುವುದಿಲ್ಲ.',
    cantHear: 'ಯಾರ ಧ್ವನಿಯೂ ಕೇಳಿಸುತ್ತಿಲ್ಲ. ಸ್ವಲ್ಪ ಹತ್ತಿರ ಬನ್ನಿ.',
    tooNoisy: 'ತುಂಬಾ ಗದ್ದಲ ಇದೆ. ಹತ್ತಿರ ಬನ್ನಿ, ಅಥವಾ ಶಾಂತವಾದ ಜಾಗ ನೋಡಿ.',
    notSent: 'ಇನ್ನೂ ಅಪ್‌ಲೋಡ್ ಆಗಿಲ್ಲ. ನಿಮ್ಮ ರೆಕಾರ್ಡಿಂಗ್ ಈ ಸಾಧನದಲ್ಲಿ ಸುರಕ್ಷಿತವಾಗಿದೆ.',
    notSentMemory: 'ಇನ್ನೂ ಅಪ್‌ಲೋಡ್ ಆಗಿಲ್ಲ. ಈ ಪುಟವನ್ನು ತೆರೆದೇ ಇಡಿ, ಅಥವಾ ರೆಕಾರ್ಡಿಂಗ್ ಅನ್ನು ಫೈಲ್ ಆಗಿ ಉಳಿಸಿ.',
    notFound: 'ಈ ಸಂಭಾಷಣೆಯಲ್ಲಿ ಅದು ಸಿಗಲಿಲ್ಲ.',
    notFoundAll: 'ನಿಮ್ಮ ಸಂಭಾಷಣೆಗಳಲ್ಲಿ ಅದು ಸಿಗಲಿಲ್ಲ.',
    noisyRoom: 'ಕೋಣೆಯಲ್ಲಿ ಗದ್ದಲ ಇತ್ತು. ಹೆಸರುಗಳು ಅಷ್ಟು ನಂಬಲರ್ಹ ಇರದಿರಬಹುದು; ? ಇರುವ ಸಾಲುಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.',
    tooNoisyEnrol: 'ತುಂಬಾ ಗದ್ದಲ ಇದೆ, ಈ ಧ್ವನಿಯನ್ನು ನೆನಪಿಡಲು ಆಗುತ್ತಿಲ್ಲ. ಹತ್ತಿರ ಬಂದು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.',
    askHint: 'ಈ ಸಂಭಾಷಣೆಯ ಬಗ್ಗೆ ಏನು ಬೇಕಾದರೂ ಕೇಳಿ.',
    keyNotSet: 'ಇದಕ್ಕೆ Sarvam key ಬೇಕು, ಅದು ಸೆಟ್ ಆಗಿಲ್ಲ.',
    speakTest: 'WhoSaid ಹೀಗೆ ಮಾತನಾಡುತ್ತದೆ. ಪ್ರಶ್ನೆಗಳು, ದೃಢೀಕರಣಗಳು ಮತ್ತು ಉತ್ತರಗಳನ್ನು ಓದಿ ಹೇಳುತ್ತೇನೆ.',
    copied: 'ಸಾರಾಂಶ ಕಾಪಿ ಆಗಿದೆ.',
    sent: 'WhatsApp ತೆರೆಯುತ್ತಿದ್ದೇನೆ.',
    shareConfirm: (name) => `${name ? `${name} ಅವರಿಗೆ ` : ''}WhatsApp ನಲ್ಲಿ ಸಾರಾಂಶ ಕಳುಹಿಸಲೇ?`,
    fixConfirm: (from, to) => `ಎಲ್ಲಾ ಸಂಭಾಷಣೆಗಳಲ್ಲಿ ${from} ಅನ್ನು ${to} ಎಂದು ಬದಲಿಸಲೇ?`,
    renamed: (to) => `ಆಯಿತು. ಈಗ ಎಲ್ಲೆಡೆ ${to} ಎಂದಿದೆ.`,
    anythingElse: 'ಇನ್ನೇನಾದರೂ ಕೇಳಬೇಕೇ? ಕೇಳಿ, ಅಥವಾ "ನಿಲ್ಲಿಸಿ" ಎಂದು ಹೇಳಿ.',
    eyesDone: 'ಸರಿ. ಮುಗಿಸಿದ್ದೇನೆ.',
  },
  'mr-IN': {
    recording: 'रेकॉर्डिंग सुरू झाले. नेहमीसारखे बोला.',
    processing: 'ठीक आहे. कोण काय म्हणाले ते पाहतो.',
    found: (n, known, unknown) => {
      let s = `मला ${n} आवाज सापडले.`
      if (known.length) s += ` ${known.length} मला माहीत आहेत: ${list(known)}.`
      if (unknown) s += ` ${unknown} नवीन आहेत. चला, त्यांना नावे देऊ.`
      return s
    },
    whoIsThis: 'हे कोण आहे?',
    isThis: (name) => `हे ${name} आहेत का?`,
    confirmName: (name) => `${name}. बरोबर आहे का?`,
    sayAgain: 'माफ करा, समजले नाही. पुन्हा सांगा.',
    useKeyboard: 'चला, टाइप करूया.',
    saveVoice: (name) => `पुढच्या वेळेसाठी ${name} यांचा आवाज सेव्ह करू का? ${name}, कृपया "मी सहमत आहे" असे म्हणा.`,
    savedVoice: (name) => `सेव्ह झाले. आता मी ${name} यांना ओळखेन.`,
    notSaved: 'ठीक आहे, सेव्ह करत नाही.',
    skipped: (label) => `ठीक आहे, ${label} असेच ठेवतो.`,
    merged: (name) => `समजले. हेही ${name} आहेत. दोन्ही जोडले.`,
    allNamed: 'झाले. हे तुमचे संभाषण.',
    theirName: 'त्यांचे नाव काय आहे?',
    whoAreYou: 'तुम्ही कोण आहात? तुमचे नाव सांगा.',
    savedYou: (name) => `सेव्ह झाले. तुम्ही ${name} आहात. आता तुमची आश्वासने तुमच्या कॅलेंडरमध्ये जाऊ शकतात.`,
    consentEnrol: (name) => `${name}, तुमचा आवाज लक्षात ठेवण्यासाठी "मी सहमत आहे" असे म्हणा.`,
    readSentences: 'आता ही तीन वाक्ये मोठ्याने वाचा. झाल्यावर Done दाबा.',
    noConsent: 'हरकत नाही. परवानगीशिवाय आवाज सेव्ह करणार नाही.',
    cantHear: 'मला कोणी ऐकू येत नाही. थोडे जवळ या.',
    tooNoisy: 'खूप गोंगाट आहे. जवळ या, किंवा शांत जागा शोधा.',
    notSent: 'अजून अपलोड झाले नाही. तुमचे रेकॉर्डिंग या डिव्हाइसवर सुरक्षित आहे.',
    notSentMemory: 'अजून अपलोड झाले नाही. हे पान उघडे ठेवा, किंवा रेकॉर्डिंग फाइल म्हणून सेव्ह करा.',
    notFound: 'या संभाषणात ते सापडले नाही.',
    notFoundAll: 'तुमच्या संभाषणांमध्ये ते सापडले नाही.',
    noisyRoom: 'खोलीत गोंगाट होता. नावे तितकी खात्रीशीर नसतील; ? असलेल्या ओळी तपासा.',
    tooNoisyEnrol: 'खूप गोंगाट आहे, हा आवाज लक्षात ठेवता येत नाही. जवळ येऊन पुन्हा प्रयत्न करा.',
    askHint: 'या संभाषणाबद्दल काहीही विचारा.',
    keyNotSet: 'यासाठी Sarvam key लागते, ती सेट केलेली नाही.',
    speakTest: 'WhoSaid असे बोलतो. मी प्रश्न, खात्री आणि उत्तरे वाचून दाखवेन.',
    copied: 'सारांश कॉपी झाला.',
    sent: 'WhatsApp उघडत आहे.',
    shareConfirm: (name) => `${name ? `${name} यांना ` : ''}WhatsApp वर सारांश पाठवू का?`,
    fixConfirm: (from, to) => `प्रत्येक संभाषणात ${from} बदलून ${to} करू का?`,
    renamed: (to) => `झाले. आता सगळीकडे ${to} असे आहे.`,
    anythingElse: 'आणखी काही विचारायचे आहे का? विचारा, किंवा "थांबा" म्हणा.',
    eyesDone: 'ठीक आहे. झाले.',
  },
  'bn-IN': {
    recording: 'রেকর্ডিং শুরু হয়েছে। স্বাভাবিকভাবে কথা বলুন।',
    processing: 'ঠিক আছে। কে কী বলেছেন দেখছি।',
    found: (n, known, unknown) => {
      let s = `আমি ${n}টি কণ্ঠ পেয়েছি।`
      if (known.length) s += ` ${known.length} জনকে আমি চিনি: ${list(known)}।`
      if (unknown) s += ` ${unknown}টি নতুন। চলুন, ওঁদের নাম দিই।`
      return s
    },
    whoIsThis: 'ইনি কে?',
    isThis: (name) => `ইনি কি ${name}?`,
    confirmName: (name) => `${name}। ঠিক আছে?`,
    sayAgain: 'দুঃখিত, বুঝতে পারিনি। আবার বলুন।',
    useKeyboard: 'চলুন, টাইপ করে নিই।',
    saveVoice: (name) => `পরের বারের জন্য ${name}-এর কণ্ঠ সেভ করব? ${name}, দয়া করে "আমি সম্মত" বলুন।`,
    savedVoice: (name) => `সেভ হয়েছে। এখন থেকে আমি ${name}-কে চিনতে পারব।`,
    notSaved: 'ঠিক আছে, সেভ করছি না।',
    skipped: (label) => `ঠিক আছে, ${label} নামই থাকল।`,
    merged: (name) => `বুঝেছি। ইনিও ${name}। দুটো জুড়ে দিয়েছি।`,
    allNamed: 'হয়ে গেছে। এই নিন আপনার কথোপকথন।',
    theirName: 'ওঁর নাম কী?',
    whoAreYou: 'আপনি কে? আপনার নাম বলুন।',
    savedYou: (name) => `সেভ হয়েছে। আপনি ${name}। এখন আপনার প্রতিশ্রুতিগুলো আপনার ক্যালেন্ডারে যেতে পারবে।`,
    consentEnrol: (name) => `${name}, আপনার কণ্ঠ মনে রাখার জন্য "আমি সম্মত" বলুন।`,
    readSentences: 'এবার এই তিনটি বাক্য জোরে পড়ুন। শেষ হলে Done টিপুন।',
    noConsent: 'কোনো অসুবিধা নেই। অনুমতি ছাড়া কণ্ঠ সেভ করব না।',
    cantHear: 'কাউকে শুনতে পাচ্ছি না। একটু কাছে আসুন।',
    tooNoisy: 'খুব আওয়াজ হচ্ছে। কাছে আসুন, অথবা একটা শান্ত জায়গা খুঁজুন।',
    notSent: 'এখনও আপলোড হয়নি। আপনার রেকর্ডিং এই ডিভাইসে নিরাপদ আছে।',
    notSentMemory: 'এখনও আপলোড হয়নি। এই পাতাটি খোলা রাখুন, অথবা রেকর্ডিংটি ফাইল হিসেবে সেভ করুন।',
    notFound: 'এই কথোপকথনে সেটা পাইনি।',
    notFoundAll: 'আপনার কথোপকথনগুলোতে সেটা পাইনি।',
    noisyRoom: 'ঘরে আওয়াজ ছিল। নামগুলো ততটা নির্ভরযোগ্য না-ও হতে পারে; ? চিহ্নের লাইনগুলো দেখে নিন।',
    tooNoisyEnrol: 'খুব আওয়াজ, এই কণ্ঠ মনে রাখতে পারছি না। কাছে এসে আবার চেষ্টা করুন।',
    askHint: 'এই কথোপকথন নিয়ে যা খুশি জিজ্ঞাসা করুন।',
    keyNotSet: 'এর জন্য Sarvam key দরকার, সেটা সেট করা নেই।',
    speakTest: 'WhoSaid এভাবে কথা বলে। আমি প্রশ্ন, নিশ্চিতকরণ আর উত্তর পড়ে শোনাব।',
    copied: 'সারাংশ কপি হয়েছে।',
    sent: 'WhatsApp খুলছি।',
    shareConfirm: (name) => `${name ? `${name}-কে ` : ''}WhatsApp-এ সারাংশ পাঠাব?`,
    fixConfirm: (from, to) => `সব কথোপকথনে ${from} বদলে ${to} করব?`,
    renamed: (to) => `হয়ে গেছে। এখন সব জায়গায় ${to} লেখা আছে।`,
    anythingElse: 'আর কিছু জানতে চান? জিজ্ঞাসা করুন, অথবা "থামুন" বলুন।',
    eyesDone: 'ঠিক আছে। শেষ করলাম।',
  },
  'gu-IN': {
    recording: 'રેકોર્ડિંગ શરૂ થયું. સહજ રીતે વાત કરો.',
    processing: 'સારું. કોણે શું કહ્યું તે જોઉં છું.',
    found: (n, known, unknown) => {
      let s = `મને ${n} અવાજ મળ્યા.`
      if (known.length) s += ` ${known.length} ને હું ઓળખું છું: ${list(known)}.`
      if (unknown) s += ` ${unknown} નવા છે. ચાલો, તેમનાં નામ રાખીએ.`
      return s
    },
    whoIsThis: 'આ કોણ છે?',
    isThis: (name) => `શું આ ${name} છે?`,
    confirmName: (name) => `${name}. બરાબર છે?`,
    sayAgain: 'માફ કરજો, સમજાયું નહીં. ફરીથી કહો.',
    useKeyboard: 'ચાલો, ટાઇપ કરી લઈએ.',
    saveVoice: (name) => `આગલી વખત માટે ${name} નો અવાજ સેવ કરું? ${name}, કૃપા કરીને "હું સહમત છું" કહો.`,
    savedVoice: (name) => `સેવ થઈ ગયું. હવેથી હું ${name} ને ઓળખી લઈશ.`,
    notSaved: 'સારું, સેવ નહીં કરું.',
    skipped: (label) => `સારું, ${label} જ રાખું છું.`,
    merged: (name) => `સમજાયું. આ પણ ${name} છે. બંનેને જોડી દીધા.`,
    allNamed: 'થઈ ગયું. આ રહી તમારી વાતચીત.',
    theirName: 'તેમનું નામ શું છે?',
    whoAreYou: 'તમે કોણ છો? તમારું નામ કહો.',
    savedYou: (name) => `સેવ થઈ ગયું. તમે ${name} છો. હવે તમારા વાયદા તમારા કેલેન્ડરમાં જઈ શકે છે.`,
    consentEnrol: (name) => `${name}, તમારો અવાજ યાદ રાખવા માટે "હું સહમત છું" કહો.`,
    readSentences: 'હવે આ ત્રણ વાક્યો મોટેથી વાંચો. પૂરું થાય ત્યારે Done દબાવો.',
    noConsent: 'કંઈ વાંધો નહીં. પરવાનગી વગર અવાજ સેવ નહીં કરું.',
    cantHear: 'મને કોઈ સંભળાતું નથી. થોડા નજીક આવો.',
    tooNoisy: 'બહુ ઘોંઘાટ છે. નજીક આવો, અથવા શાંત જગ્યા શોધો.',
    notSent: 'હજી અપલોડ થયું નથી. તમારું રેકોર્ડિંગ આ ડિવાઇસ પર સલામત છે.',
    notSentMemory: 'હજી અપલોડ થયું નથી. આ પેજ ખુલ્લું રાખો, અથવા રેકોર્ડિંગને ફાઇલ તરીકે સેવ કરો.',
    notFound: 'આ વાતચીતમાં તે મળ્યું નહીં.',
    notFoundAll: 'તમારી વાતચીતોમાં તે મળ્યું નહીં.',
    noisyRoom: 'રૂમમાં ઘોંઘાટ હતો. નામ એટલાં ભરોસાપાત્ર ન પણ હોય; ? વાળી લાઇનો તપાસી લો.',
    tooNoisyEnrol: 'બહુ ઘોંઘાટ છે, આ અવાજ યાદ રાખી શકતો નથી. નજીક આવીને ફરી પ્રયત્ન કરો.',
    askHint: 'આ વાતચીત વિશે કંઈ પણ પૂછો.',
    keyNotSet: 'આ માટે Sarvam key જોઈએ, જે સેટ નથી.',
    speakTest: 'WhoSaid આવી રીતે બોલે છે. હું સવાલ, ખાતરી અને જવાબ વાંચી સંભળાવીશ.',
    copied: 'સારાંશ કોપી થયો.',
    sent: 'WhatsApp ખોલું છું.',
    shareConfirm: (name) => `${name ? `${name} ને ` : ''}WhatsApp પર સારાંશ મોકલું?`,
    fixConfirm: (from, to) => `દરેક વાતચીતમાં ${from} બદલીને ${to} કરું?`,
    renamed: (to) => `થઈ ગયું. હવે બધે ${to} લખેલું છે.`,
    anythingElse: 'બીજું કંઈ પૂછવું છે? પૂછો, અથવા "બંધ કરો" કહો.',
    eyesDone: 'સારું. પૂરું કર્યું.',
  },
  'ml-IN': {
    recording: 'റെക്കോർഡിംഗ് തുടങ്ങി. സാധാരണ പോലെ സംസാരിക്കൂ.',
    processing: 'ശരി. ആര് എന്ത് പറഞ്ഞു എന്ന് നോക്കുന്നു.',
    found: (n, known, unknown) => {
      let s = `എനിക്ക് ${n} ശബ്ദങ്ങൾ കിട്ടി.`
      if (known.length) s += ` ${known.length} പേരെ എനിക്കറിയാം: ${list(known)}.`
      if (unknown) s += ` ${unknown} പുതിയതാണ്. അവർക്ക് പേരിടാം.`
      return s
    },
    whoIsThis: 'ഇത് ആരാണ്?',
    isThis: (name) => `ഇത് ${name} ആണോ?`,
    confirmName: (name) => `${name}. ശരിയാണോ?`,
    sayAgain: 'ക്ഷമിക്കണം, മനസ്സിലായില്ല. ഒന്നുകൂടി പറയൂ.',
    useKeyboard: 'ശരി, ടൈപ്പ് ചെയ്യാം.',
    saveVoice: (name) => `അടുത്ത തവണയ്ക്കായി ${name} എന്നയാളുടെ ശബ്ദം സേവ് ചെയ്യട്ടെ? ${name}, ദയവായി "ഞാൻ സമ്മതിക്കുന്നു" എന്ന് പറയൂ.`,
    savedVoice: (name) => `സേവ് ചെയ്തു. ഇനി മുതൽ ${name} സംസാരിച്ചാൽ ഞാൻ തിരിച്ചറിയും.`,
    notSaved: 'ശരി, സേവ് ചെയ്യുന്നില്ല.',
    skipped: (label) => `ശരി, ${label} എന്ന് തന്നെ വെക്കാം.`,
    merged: (name) => `മനസ്സിലായി. ഇതും ${name} തന്നെ. രണ്ടും ചേർത്തു.`,
    allNamed: 'കഴിഞ്ഞു. ഇതാ നിങ്ങളുടെ സംഭാഷണം.',
    theirName: 'അവരുടെ പേര് എന്താണ്?',
    whoAreYou: 'നിങ്ങൾ ആരാണ്? നിങ്ങളുടെ പേര് പറയൂ.',
    savedYou: (name) => `സേവ് ചെയ്തു. നിങ്ങൾ ${name}. ഇനി നിങ്ങളുടെ വാഗ്ദാനങ്ങൾ നിങ്ങളുടെ കലണ്ടറിലേക്ക് ചേർക്കാം.`,
    consentEnrol: (name) => `${name}, നിങ്ങളുടെ ശബ്ദം ഓർത്തുവെക്കാൻ "ഞാൻ സമ്മതിക്കുന്നു" എന്ന് പറയൂ.`,
    readSentences: 'ഇനി ഈ മൂന്ന് വാക്യങ്ങൾ ഉറക്കെ വായിക്കൂ. കഴിഞ്ഞാൽ Done അമർത്തൂ.',
    noConsent: 'സാരമില്ല. അനുവാദമില്ലാതെ ശബ്ദം സേവ് ചെയ്യില്ല.',
    cantHear: 'ആരെയും കേൾക്കുന്നില്ല. കുറച്ചുകൂടി അടുത്ത് വരൂ.',
    tooNoisy: 'വളരെ ഒച്ചയുണ്ട്. അടുത്ത് വരൂ, അല്ലെങ്കിൽ ശാന്തമായ ഒരിടം നോക്കൂ.',
    notSent: 'ഇതുവരെ അപ്‌ലോഡ് ആയിട്ടില്ല. നിങ്ങളുടെ റെക്കോർഡിംഗ് ഈ ഉപകരണത്തിൽ സുരക്ഷിതമാണ്.',
    notSentMemory: 'ഇതുവരെ അപ്‌ലോഡ് ആയിട്ടില്ല. ഈ പേജ് തുറന്നു വെക്കൂ, അല്ലെങ്കിൽ റെക്കോർഡിംഗ് ഒരു ഫയലായി സേവ് ചെയ്യൂ.',
    notFound: 'ഈ സംഭാഷണത്തിൽ അത് കണ്ടില്ല.',
    notFoundAll: 'നിങ്ങളുടെ സംഭാഷണങ്ങളിൽ അത് കണ്ടില്ല.',
    noisyRoom: 'മുറിയിൽ ഒച്ചയുണ്ടായിരുന്നു. പേരുകൾ അത്ര വിശ്വസനീയമാകണമെന്നില്ല; ? ഉള്ള വരികൾ പരിശോധിക്കൂ.',
    tooNoisyEnrol: 'വളരെ ഒച്ചയുണ്ട്, ഈ ശബ്ദം ഓർത്തുവെക്കാൻ പറ്റുന്നില്ല. അടുത്ത് വന്ന് വീണ്ടും ശ്രമിക്കൂ.',
    askHint: 'ഈ സംഭാഷണത്തെക്കുറിച്ച് എന്തും ചോദിക്കൂ.',
    keyNotSet: 'ഇതിന് Sarvam key വേണം, അത് സെറ്റ് ചെയ്തിട്ടില്ല.',
    speakTest: 'WhoSaid ഇങ്ങനെയാണ് സംസാരിക്കുന്നത്. ചോദ്യങ്ങളും സ്ഥിരീകരണങ്ങളും ഉത്തരങ്ങളും ഞാൻ വായിച്ചു കേൾപ്പിക്കും.',
    copied: 'സംഗ്രഹം കോപ്പി ചെയ്തു.',
    sent: 'WhatsApp തുറക്കുന്നു.',
    shareConfirm: (name) => `${name ? `${name} എന്നയാൾക്ക് ` : ''}WhatsApp-ൽ സംഗ്രഹം അയക്കട്ടെ?`,
    fixConfirm: (from, to) => `എല്ലാ സംഭാഷണങ്ങളിലും ${from} എന്നത് ${to} എന്നാക്കട്ടെ?`,
    renamed: (to) => `കഴിഞ്ഞു. ഇപ്പോൾ എല്ലായിടത്തും ${to} എന്നാണ്.`,
    anythingElse: 'വേറെ എന്തെങ്കിലും ചോദിക്കാനുണ്ടോ? ചോദിക്കൂ, അല്ലെങ്കിൽ "നിർത്തൂ" എന്ന് പറയൂ.',
    eyesDone: 'ശരി. കഴിഞ്ഞു.',
  },
}

export function prompts(lang) {
  return P[lang] ? { ...P['en-IN'], ...P[lang] } : P['en-IN']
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
  'ta-IN': ['இன்று வானிலை நன்றாக உள்ளது, சந்தையில் கூட்டம் அதிகம்.',
    'தயவுசெய்து நாளை காலை ஒன்பது மணிக்கு என்னை அழையுங்கள்.',
    'WhoSaid என்னை அடையாளம் காண என் குரலைப் பதிவு செய்கிறேன்.'],
  'kn-IN': ['ಇಂದು ಹವಾಮಾನ ಚೆನ್ನಾಗಿದೆ, ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ಜನಜಂಗುಳಿ ಇದೆ.',
    'ದಯವಿಟ್ಟು ನಾಳೆ ಬೆಳಿಗ್ಗೆ ಒಂಬತ್ತು ಗಂಟೆಗೆ ನನಗೆ ಕರೆ ಮಾಡಿ.',
    'WhoSaid ನನ್ನನ್ನು ಗುರುತಿಸಲು ನನ್ನ ಧ್ವನಿಯನ್ನು ನೋಂದಾಯಿಸುತ್ತಿದ್ದೇನೆ.'],
  'mr-IN': ['आज हवामान छान आहे आणि बाजारात गर्दी आहे.',
    'कृपया मला उद्या सकाळी नऊ वाजता फोन करा.',
    'WhoSaid ने मला ओळखावे म्हणून मी माझा आवाज नोंदवत आहे.'],
  'bn-IN': ['আজ আবহাওয়া খুব ভালো, আর বাজারে বেশ ভিড়।',
    'দয়া করে কাল সকাল নয়টায় আমাকে ফোন করবেন।',
    'WhoSaid যাতে আমাকে চিনতে পারে, তাই আমি আমার কণ্ঠ নথিভুক্ত করছি।'],
  'gu-IN': ['આજે હવામાન સરસ છે અને બજારમાં ભીડ છે.',
    'કૃપા કરીને મને કાલે સવારે નવ વાગ્યે ફોન કરજો.',
    'WhoSaid મને ઓળખી શકે તે માટે હું મારો અવાજ નોંધાવું છું.'],
  'ml-IN': ['ഇന്ന് കാലാവസ്ഥ നല്ലതാണ്, ചന്തയിൽ നല്ല തിരക്കുണ്ട്.',
    'ദയവായി നാളെ രാവിലെ ഒമ്പത് മണിക്ക് എന്നെ വിളിക്കൂ.',
    'WhoSaid എന്നെ തിരിച്ചറിയാനായി ഞാൻ എന്റെ ശബ്ദം രജിസ്റ്റർ ചെയ്യുന്നു.'],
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
  'avunu', 'aunu', 'sare', 'aamaa', 'aama', 'houdu', 'ho', 'hya', 'हाँ', 'हां', 'हा', 'सही', 'ठीक', 'అవును', 'సరే', 'ஆமா', 'ஆம்', 'சரி', 'ಹೌದು', 'হ্যাঁ',
  'होय', 'हो', 'बरोबर', 'ಸರಿ', 'হ্যা', 'ঠিক', 'હા', 'બરાબર', 'athe', 'അതെ', 'ശരി']
const NO = ['no', 'nope', 'wrong', 'nahi', 'nahin', 'nai', 'na', 'galat', 'kaadu', 'kadu', 'ledu', 'illa', 'illai', 'nako',
  'नहीं', 'नही', 'ना', 'ग़लत', 'गलत', 'కాదు', 'లేదు', 'இல்லை', 'ಇಲ್ಲ', 'না',
  'नाही', 'नको', 'ಬೇಡ', 'ಅಲ್ಲ', 'নয়', 'ના', 'નહીં', 'નથી', 'alla', 'venda', 'അല്ല', 'വേണ്ട', 'ഇല്ല', 'வேண்டாம்']
const AGREE = ['i agree', 'agree', 'agreed', 'sahmat', 'manzoor', 'मैं सहमत हूँ', 'सहमत', 'मंज़ूर', 'मंजूर', 'ఒప్పుకుంటున్నాను', 'ఒప్పుకుంటాను',
  'ஒப்புக்கொள்கிறேன்', 'ಒಪ್ಪುತ್ತೇನೆ', 'সম্মত', 'சம்மதம்', 'ಒಪ್ಪಿಗೆ', 'मान्य', 'রাজি', 'સહમત', 'મંજૂર', 'സമ്മതിക്കുന്നു', 'സമ്മതം']
const SKIP = ['skip', 'next', 'pass', 'pata nahi', 'pata nahin', 'maloom nahi', 'dont know', "don't know", 'not sure', 'chhodo', 'chodo',
  'पता नहीं', 'छोड़ो', 'తెలియదు', 'వదిలేయ్', 'தெரியாது', 'ಗೊತ್ತಿಲ್ಲ',
  'माहीत नाही', 'জানি না', 'ખબર નથી', 'അറിയില്ല']
const START = ['start', 'record', 'recording', 'shuru', 'chalu', 'begin', 'शुरू', 'शुरु', 'चालू', 'ప్రారంభించు', 'మొదలుపెట్టు', 'మొదలు', 'தொடங்கு', 'ಪ್ರಾರಂಭಿಸು',
  'ஆரம்பி', 'ಶುರು', 'सुरू', 'শুরু', 'શરૂ', 'തുടങ്ങൂ', 'തുടങ്ങുക']
const STOP = ['stop', 'स्टॉप', 'स्टाप', 'స్టాప్', 'ruko', 'roko', 'band', 'khatam', 'bas', 'finish', 'aapu', 'apu', 'niruthu', 'रुको', 'रोको', 'बंद', 'बस', 'ఆపు', 'ఆపండి', 'நிறுத்து', 'ನಿಲ್ಲಿಸು',
  'చాలు', 'நிறுத்துங்கள்', 'போதும்', 'ನಿಲ್ಲಿಸಿ', 'ಸಾಕು', 'थांबा', 'थांब', 'থামো', 'থামুন', 'বন্ধ', 'બંધ', 'રોકો', 'നിർത്തൂ', 'നിർത്തുക', 'മതി',
  // the same words as auto-detect writes a single spoken word: in Latin letters, spelt by ear
  'nillisi', 'nellisi', 'nillisu', 'saaku', 'saku', 'thamo', 'thamun', 'thamon', 'tamo', 'bondho', 'bandh', 'thamba', 'thamb',
  'nirthu', 'nirthoo', 'nertu', 'nirutu', 'mathi', 'niruthungal', 'podhum', 'chaalu', 'chalu aapu', 'ನೆಲ್ಲಿಸಿ']

export const isYes = (t) => hasAny(t, YES) && !hasAny(t, NO)
export const isNo = (t) => hasAny(t, NO)
// Consent: "I agree" or a plain yes. Anything negative ("I don't agree", "sahmat nahi") is a no, and so is a
// sound that is only a murmur ("hmm"): it is a yes when confirming a name, but not enough to keep someone's voice.
const MURMURS = ['hmm', 'hm', 'mm', 'mhm', 'uh', 'um']
const CLEAR_YES = YES.filter((w) => !MURMURS.includes(w))
export const isAgree = (t) => (hasAny(t, AGREE) || hasAny(t, CLEAR_YES)) && !isNo(t) && !hasAny(t, ['not', "don't", 'dont', 'do not', 'disagree', 'never'])
export const isSkip = (t) => hasAny(t, SKIP)
export const isStart = (t) => hasAny(t, START)
export const isStop = (t) => hasAny(t, STOP)
// After a mic tap on the recording screen the user is clearly talking to the app, so looser words count too.
// (Not used for the always-on captions: "done" and "end" turn up in ordinary conversation.)
export const isStopLoose = (t) => isStop(t) || hasAny(t, ['end', 'done', 'finished', "that's it", 'thats it', "that's all", 'thats all',
  'ho gaya', 'हो गया', 'ayipoyindi', 'అయిపోయింది', 'ముగిసింది'])

// Only stop words (and "please", "now", "recording"…): "stop the tablets" and "to stop the medicine" are not.
const STOP_GLUE = ['please', 'now', 'it', 'the', 'recording', 'this', 'karo', 'kar', 'do', 'kijiye', "we're", 'we', 'are', "i'm", 'i', 'am',
  'okay', 'ok', 'रिकॉर्डिंग', 'करो', 'కరో', 'రికార్డింగ్', 'చేయి', 'చేయండి', 'all', "that's", 'thats', 'is']
const STOP_LOOSE_WORDS = ['end', 'done', 'finished', "that's it", 'thats it', "that's all", 'thats all', 'ho gaya', 'हो गया', 'ayipoyindi', 'అయిపోయింది', 'ముగిసింది']
export function isStopOnly(text) {
  let t = norm(text)
  if (!t.trim() || t.trim().split(' ').length > 5) return false
  let hit = false
  for (const k of [...STOP, ...STOP_LOOSE_WORDS].filter((w) => w.includes(' ')).sort((a, b) => b.length - a.length)) {
    if (t.includes(` ${k} `)) { t = t.replace(` ${k} `, ' '); hit = true }
  }
  const single = new Set([...STOP, ...STOP_LOOSE_WORDS].filter((w) => !w.includes(' ')))
  const ws = t.trim().split(' ').filter(Boolean)
  hit = hit || ws.some((w) => single.has(w))
  return hit && ws.every((w) => single.has(w) || STOP_GLUE.includes(w))
}

// A language named in what was said ("switch to Telugu", "Hindi mein baat karo"): its code, or ''.
const LANG_WORDS = [['en-IN', /english|अंग्रेज़ी|अंग्रेजी|ఇంగ్లీష్|ఇంగ్లిష్|angrezi/], ['hi-IN', /hindi|हिंदी|हिन्दी|హిందీ/], ['te-IN', /telugu|తెలుగు|तेलुगु|तेलुगू/],
  ['ta-IN', /tamil|தமிழ்/], ['kn-IN', /kannada|ಕನ್ನಡ/], ['mr-IN', /marathi|मराठी/], ['bn-IN', /bengali|bangla|বাংলা/], ['gu-IN', /gujarati|ગુજરાતી/],
  ['ml-IN', /malayalam|മലയാളം/]]
export function languageNamed(text) {
  const t = (text || '').toLowerCase()
  const hits = LANG_WORDS.filter(([, re]) => re.test(t))
  return hits.length === 1 ? hits[0][0] : ''
}

// "How many people spoke?" is a question, not the command "people". "Can you start recording?" is a request.
const POLITE = /^ (can|could|will|would) you /
const isQuestion = (t) => QUESTION.test(t) && !POLITE.test(t)
const wordCount = (t) => t.trim().split(' ').filter(Boolean).length
// A short command, not a sentence that happens to contain a command word.
export function isShortCommand(text, max = 4) {
  const t = norm(text)
  return !isQuestion(t) && wordCount(t) <= max
}
// "start", "WhoSaid, start", "start recording": not "let's start with the report" or "when does the recording start".
export function isStartCommand(text) {
  const t = norm(text)
  return isStart(t) && !isQuestion(t) && (wakeCommand(text) !== null || wordCount(t) <= 4)
}

// Hands-free: the word said first to speak to the app, optionally after hey / ok / hi. 13 Dec: "Note" is the one
// the app teaches (one syllable, and recognisers write it far more reliably than the app's name; see
// backend/app/nlu.py WAKE). "WhoSaid" still works, as recognisers write it ("who said", "hu said", "हू सेड",
// "హూ సెడ్"). Returns what was said after it ('' for the word alone), or null when the words don't start with
// it: then they were not meant for the app. "Note down the medicines" is the verb, not the word: null.
const WAKE = /^ (?:(?:hey|hi|ok|okay|hello|arre) )?(?:whosaid|who said|who's said|whose said|hu said|hoo said|who say|हू सेड|हु सेड|हूसेड|హూ సెడ్|హు సెడ్|హూసెడ్|note|नोट|నోట్) /
const NOTE_VERB = /^ (?:(?:hey|hi|ok|okay|hello|arre) )?(?:note|नोट|నోట్) (?:down|that|this|it|kar|karo|karna|kijiye|kiya|book|pad|कर|करो|करना|कीजिए|किया|చేయి|చేయండి|చెయ్యి) /
export function wakeCommand(text) {
  const t = norm(text)
  const m = NOTE_VERB.test(t) ? null : t.match(WAKE)
  if (!m) return null
  const skip = m[0].trim().split(' ').length
  return (text || '').trim().split(/\s+/).slice(skip).join(' ').replace(/^[\s,.:;!?-]+/, '')
}

// A question about the list of promises ("are there any promises in other conversations?", "what are my tasks?"):
// the Promises screen answers it better than a search through the lines.
export const aboutPromises = (text) => / (promises|tasks|vaade|vade|वादे|హామీలు|వాగ్దానాలు) /.test(norm(text))
// Asked on a conversation's page, but about the others ("in any other conversation", "across all my recordings").
export const aboutOtherConversations = (text) =>
  / (other|others|all|every|across|baaki|sab|sabhi|saari|ఇతర|అన్ని|अन्य|सभी|सारी|बाकी|दूसरी|दूसरे) (?:\S+ ){0,2}(conversation|conversations|recording|recordings|meeting|meetings|baat|baatcheet|बातचीत|సంభాషణ|సంభాషణల్లో) /.test(norm(text))
  || / (anywhere else|everything i recorded|ever) /.test(norm(text))

// "Go to …", "open …", "show me …", "take me to …": where to, in the words that follow.
const NAV = /^ (?:(?:please|ok|okay|now) )*(?:go to|go back to|back to|open|show me|show|take me to|let's go to|lets go to|let's open|lets open|switch to) (?:(?:the|my|all|our) )*(.+?) $/
// Is this asked, not told? ("who will book the test?", "kya doctor ne…") Used to decide between a command and a question.
export const isAsking = (text) => /[?？]/.test(text || '') || isQuestion(norm(text))

// Global navigation commands, available on every screen. A question is never one. With `strict` (an LLM is there to
// understand longer sentences) only short utterances are matched by keyword, so "the blood sample" doesn't load
// the demo; without an LLM, longer sentences still match, since nothing else could understand them.
export function globalIntent(text, { strict = false } = {}) {
  const t = norm(text)
  if (hasAny(text, ['what can i say', 'what can you do', 'what can i ask', 'what do i say'])) return 'help'
  const words = wordCount(t)
  if (isQuestion(t)) return null
  // Said in so many words, whatever the length: "let's add a new person", "okay, open the promises page please".
  if (words <= 9 && hasAny(text, ['add a person', 'add person', 'add a new person', 'add new person', 'new person', 'add someone',
    'add somebody', 'register a voice', 'register a new voice', 'save a voice', 'save a new voice'])) return 'addPerson'
  const nav = t.match(NAV)
  if (nav) {
    const where = ` ${nav[1]} `
    if (/ (people|voices|profiles|persons) /.test(where)) return 'people'
    if (/ (promises|promise|tasks) /.test(where)) return 'promises'
    if (/ (settings|language) /.test(where)) return 'settings'
    if (/ (home|conversations|recordings) /.test(where)) return 'home'
    if (/ (search) /.test(where)) return 'search'
    if (/ (demo|sample) /.test(where)) return 'demo'
  }
  if (strict && words > 4) return null
  if (words <= 3 && hasAny(text, ['help', 'madad', 'मदद', 'సహాయం', 'உதவி', 'ಸಹಾಯ', 'সাহায্য', 'મદદ', 'സഹായം'])) return 'help'
  if (words <= 2 && hasAny(text, ['back', 'wapas', 'वापस', 'వెనక్కి'])) return 'home'
  if (hasAny(text, ['add a person', 'add person', 'register', 'new person', 'add someone', 'jodo', 'जोड़ो', 'జోడించు', 'కొత్త వ్యక్తి',
    'புதிய நபர்', 'ಹೊಸ ವ್ಯಕ್ತಿ', 'नवीन व्यक्ती', 'নতুন লোক', 'નવી વ્યક્તિ', 'പുതിയ ആൾ'])) return 'addPerson'
  if (hasAny(text, ['demo', 'sample', 'example', 'डेमो', 'డెమో', 'டெமோ', 'ಡೆಮೊ', 'ডেমো', 'ડેમો', 'ഡെമോ'])) return 'demo'
  if (hasAny(text, ['people', 'voices', 'profiles', 'लोग', 'వ్యక్తులు', 'மக்கள்', 'ಜನರು', 'लोक', 'লোকজন', 'લોકો', 'ആളുകൾ'])) return 'people'
  if (hasAny(text, ['settings', 'language', 'bhasha', 'भाषा', 'భాష', 'மொழி', 'ಭಾಷೆ', 'ভাষা', 'ભાષા', 'ഭാഷ'])) return 'settings'
  if (hasAny(text, ['home', 'go back', 'main screen', 'होम', 'హోమ్', 'ஹோம்', 'ಹೋಮ್', 'হোম', 'હોમ', 'ഹോം'])) return 'home'
  if (words <= 5 && hasAny(text, ['promises', 'promise list', 'tasks', 'vaade', 'vade', 'वादे', 'హామీలు', 'వాగ్దానాలు'])) return 'promises'
  if (words <= 3 && hasAny(text, ['search', 'khojo', 'खोजो', 'వెతుకు'])) return 'search'
  if (words <= 4 && hasAny(text, ['conversations', 'recordings', 'बातचीत', 'సంభాషణలు'])) return 'home'
  if (isStart(text)) return 'start'
  return null
}

// "This is Ramesh" / "Idi Ramesh" / "Ye Ramesh hai" / "ये रमेश है" -> "Ramesh"
const PREFIXES = [
  "no no", "no", "nahi", "nahin", "kaadu", "नहीं", "కాదు", // "no, that's Priya": the name is what follows
  "okay", "ok", "um", "uh", "so", "well", "yes", "yeah", "haan", "हाँ", "అవును", "i think", "i guess", "maybe", "probably",
  "that would be", "this would be", "it would be", "that will be", "that'll be", "it should be", "that must be", "must be",
  "he's called", "she's called", "they're called", "he is called", "she is called", "it's called", "they are", "they're",
  "his name's", "her name's", "the person is", "this person is", "that person is", "meet", "say hi to",
  "my uncle", "my aunt", "my aunty", "my friend", "my brother", "my sister", "my father", "my mother", "my dad", "my mom", "my mum",
  "my wife", "my husband", "my son", "my daughter", "my boss", "my colleague", "my cousin", "my neighbour", "my neighbor", "my teacher",
  "my classmate", "my roommate", "my teammate", "my manager", "oh", "ah", "and",
  "mera bhai", "meri behen", "meri behan", "mera dost", "meri dost", "मेरा भाई", "मेरी बहन", "मेरा दोस्त", "मेरी दोस्त", "मेरे पापा", "मेरी मम्मी",
  "maa anna", "maa akka", "maa tammudu", "maa chelli", "naa friend", "మా అన్న", "మా అక్క", "మా తమ్ముడు", "మా చెల్లి", "మా నాన్న", "మా అమ్మ", "నా ఫ్రెండ్",
  "ye wala", "yeh wala", "ye hain", "yeh hain", "ये हैं", "इनका नाम है", "ఇతను", "ఈవిడ", "ఆమె", "అతను", "itanu", "eevida",
  "this is", "that is", "that's", "thats", "it's", "its", "it is", "he is", "she is", "he's", "she's", "his name is", "her name is",
  "their name is", "the name is", "name is", "my name is", "i am", "i'm", "call him", "call her", "this one is", "that one is",
  "ye to", "yeh to", "ye hai", "yeh hai", "ye", "yeh", "ya", "wo", "woh", "inka naam", "iska naam", "unka naam", "mera naam", "naam",
  "idi", "eeyana", "eeyana peru", "aame", "ame", "atanu", "ivaru", "ithu", "ivar", "peru", "naa peru",
  "ये तो", "ये", "यह", "वो", "इनका नाम", "इसका नाम", "उनका नाम", "मेरा नाम", "नाम",
  "ఇది", "ఈయన", "ఈమె", "ఈయన పేరు", "ఈమె పేరు", "పేరు", "నా పేరు", "இது", "இவர்", "இவர் பெயர்", "ಇವರು", "ಇದು",
  "பெயர்", "என் பெயர்", "ಇವರ ಹೆಸರು", "ಹೆಸರು", "ನನ್ನ ಹೆಸರು", "हे", "यांचे नाव", "त्यांचे नाव", "माझे नाव",
  "ইনি", "উনি", "তিনি", "এটা", "এর নাম", "ওর নাম", "ওঁর নাম", "ওনার নাম", "আমার নাম", "নাম", "આ", "આમનું નામ", "તેમનું નામ", "મારું નામ", "નામ",
  "ഇത്", "ഇവർ", "ഇദ്ദേഹം", "പേര്", "എന്റെ പേര്",
]
const SUFFIXES = ["hai", "hain", "he", "h", "hu", "hoon", "here", "is", "speaking", "ji hai", "garu", "అండి", "है", "हैं", "హే", "గారు", "ಅವರು", "தான்", "आहे", "आहेत", "છે", "ആണ്"]

// `loose`: when no naming phrase was found around a sentence of three or more words ("I reckon Ramesh",
// a phrase written in the wrong script), the name is taken from its end, where names usually come: the last
// run of capitalised words, or the last word. Only for answers to "Who is this?"; the name is always spelt back.
const SORTED_PREFIXES = [...PREFIXES].sort((a, b) => b.length - a.length)
export function extractName(text, { loose = false } = {}) {
  let t = norm(text).trim()
  if (!t) return ''
  const before = t
  let changed = true
  while (changed) {
    changed = false
    for (const p of SORTED_PREFIXES) {
      if (t === p) return ''
      if (t.startsWith(p + ' ')) { t = t.slice(p.length + 1).trim(); changed = true; break }
    }
    for (const s of SUFFIXES) {
      if (t.endsWith(' ' + s)) { t = t.slice(0, -(s.length + 1)).trim(); changed = true; break }
    }
  }
  // "Anjali from the office": the name is what comes before.
  if (t !== before) t = t.replace(/^(\S+(?: \S+)?) (?:from|at|in|of|who) .+$/u, '$1')
  if (loose && t === before && t.split(' ').length >= 3) {
    const raw = (text || '').replace(/[.,!?।;:"“”]+/g, ' ').trim().split(/\s+/).filter(Boolean)
    const latin = raw.every((w) => /^[A-Za-z'-]+$/.test(w))
    const caps = (w) => /^[A-Z]/.test(w)
    if (latin && raw.every(caps)) t = raw.slice(0, 3).join(' ').toLowerCase() // "Ramesh Kumar Sharma": all of it
    else if (latin && raw.slice(1).some(caps)) {
      let i = raw.length
      while (i > 1 && caps(raw[i - 1]) && raw.length - i < 3) i--
      t = raw.slice(i).join(' ').toLowerCase()
    } else t = norm(raw[raw.length - 1]).trim()
  }
  t = t.replace(/(\S{2,})ാണ്$/u, '$1്') // Malayalam joins "is" to the name: രമേശാണ് -> രമേശ്
  const words = t.split(' ').filter(Boolean).slice(0, 3)
  return words.map((w) => (/^[a-z]/.test(w) ? w[0].toUpperCase() + w.slice(1) : w)).join(' ')
}

// Said on the naming screen outside the guided questions: is this somebody's name ("Ye Ravi hai", "This is
// Ravi", or just "Ravi") and not a question or a longer sentence?
export function looksLikeNaming(text) {
  const t = norm(text)
  const words = t.trim().split(' ').filter(Boolean)
  if (!words.length || words.length > 6 || QUESTION.test(t) || /[?？]/.test(text || '')) return false
  const name = extractName(text)
  if (!name || name.split(' ').length > 3 || isYes(name) || isNo(name)) return false
  const phrased = name.split(' ').length < words.length // a naming phrase was wrapped around it
  return phrased || words.length <= 2
}

export function spell(name) {
  if (!/^[A-Za-z ]+$/.test(name) || name.length > 18) return ''
  return name.trim().toUpperCase().split(/\s+/).map((w) => w.split('').join('-')).join(', ') // "R-A-V-I, K-U-M-A-R"
}

// Fixing a misheard name by voice: "It's Ramesh, not Rames" / "Rames nahi, Ramesh" / "Rames kaadu, Ramesh"
// -> { from: 'Rames', to: 'Ramesh' }. Only a guess: the caller must find `from` among the names shown.
const NOT_WORDS = ['nahi', 'nahin', 'नहीं', 'नही', 'kaadu', 'kadu', 'కాదు', 'illa', 'illai', 'இல்லை', 'ಅಲ್ಲ', 'नाही', 'নয়', 'નથી', 'નહીં', 'അല്ല']
const QUESTION = /^ (why|what|when|who|whom|whose|how|where|which|did|does|do|was|were|will|can|kya|kab|kaun|kyun|kyon|kaise|kahan|kitn\S*|enduku|eppudu|evaru|ela|ekkada|क्या|कब|कौन|क्यों|कैसे|कहाँ|ఎందుకు|ఎప్పుడు|ఎవరు) /
export function fixIntent(text) {
  const t = norm(text)
  if (QUESTION.test(t)) return null // "Why did he not come" is a question, not a name fix
  let from = ''
  let to = ''
  const en = t.match(/^ (.+?) not (.+?) $/)
  if (en) { to = extractName(en[1]); from = extractName(en[2]) } else {
    for (const w of NOT_WORDS) {
      const i = t.indexOf(` ${w} `)
      if (i < 0) continue
      const before = t.slice(0, i).trim()
      const after = t.slice(i + w.length + 2).trim()
      if (after) { from = extractName(before); to = extractName(after) } // "Rames nahi, Ramesh"
      else { const ws = before.split(' '); from = extractName(ws.pop()); to = extractName(ws.join(' ')) } // "Ramesh hai, Rames nahi"
      break
    }
  }
  if (!from || !to || from.split(' ').length > 3 || to.split(' ').length > 3) return null
  return { from, to }
}

function editDistance(a, b) {
  const d = Array.from({ length: b.length + 1 }, (_, j) => j)
  for (let i = 1; i <= a.length; i++) {
    let prev = d[0]
    d[0] = i
    for (let j = 1; j <= b.length; j++) {
      const cur = d[j]
      d[j] = Math.min(d[j] + 1, d[j - 1] + 1, prev + (a[i - 1] === b[j - 1] ? 0 : 1))
      prev = cur
    }
  }
  return d[b.length]
}

// Which shown name did they mean? Recognition may "correct" the wrong spelling back to the right one
// ("not Ramesh" for a label "Rames"), so a name close to either word counts. At most 2 letters off.
export function closestName(items, label, { from, to }) {
  const key = (s) => String(s || '').replace(/\?$/, '').toLowerCase().trim()
  let best = null
  let bestD = 3
  for (const it of items) {
    const k = key(label(it))
    if (!k || /^speaker \d+$/.test(k) || k === key(to)) continue
    const dist = Math.min(editDistance(k, key(from)), editDistance(k, key(to)) + 0.5) // ties go to `from`
    if (dist < bestD) { best = it; bestD = dist }
  }
  return best
}

const NUM = { one: 1, two: 2, to: 2, too: 2, three: 3, four: 4, for: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12,
  'एक': 1, 'दो': 2, 'तीन': 3, 'चार': 4, 'पांच': 5, 'पाँच': 5, 'छह': 6, 'ఒకటి': 1, 'ఒకటో': 1, 'రెండు': 2, 'మూడు': 3, 'నాలుగు': 4, 'ఐదు': 5, 'ఆరు': 6 }
// "speaker two" / "स्पीकर दो" / "స్పీకర్ రెండు" -> "speaker 2" (recognisers write any of them)
const speakerDigits = (t) => t.replace(/ (?:स्पीकर|స్పీకర్|spikar) /g, ' speaker ')
  .replace(/ speaker (one|two|to|too|three|four|for|five|six|seven|eight|nine|ten|eleven|twelve|एक|दो|तीन|चार|पांच|पाँच|छह|ఒకటి|ఒకటో|రెండు|మూడు|నాలుగు|ఐదు|ఆరు) /g, (_, w) => ` speaker ${NUM[w]} `)

// "Speaker 2 and Speaker 5 are the same person" / "Speaker 2 aur Ramesh ek hi hain" -> { a: 'speaker 2', b: 'speaker 5' }
export function mergeIntent(text) {
  const t = speakerDigits(norm(text))
  if (isQuestion(t) || /^ (are|is|kya|क्या) /.test(t)) return null // "Are Speaker 2 and 5 the same?" is a question
  const m = t.match(/^ (.+?) (?:and|aur|और|మరియు) (.+?) (?:(?:are|is) )?(?:the )?(?:same|ek hi|एक ही|ఒకరే|ఒకే)(?: .*)? $/u)
  return m ? { a: m[1].trim(), b: m[2].trim() } : null
}

// "Speaker 2 is Ramesh" / "Speaker 2 ka naam Ramesh hai" -> { label: 'speaker 2', name: 'Ramesh' }
export function speakerNameIntent(text) {
  const t = speakerDigits(norm(text))
  const m = t.match(/^ (speaker \d+) (?:is|ka naam|का नाम|peru|పేరు|ante|అంటే) (.+) $/u)
    || t.match(/^ (speaker \d+) (\S+(?: \S+)?) (?:hai|hain|है|हैं) $/u) // "Speaker 1 रमेश है"
  if (!m) return null
  const name = extractName(m[2])
  return name && !QUESTION.test(` ${name.toLowerCase()} `) ? { label: m[1], name } : null
}

// "This isn't Ramesh" / "That's not him" / "Ye Ramesh nahi hai" / "wrong speaker": the line being played has the wrong name.
export function notThisIntent(text) {
  const t = norm(text)
  if (isQuestion(t)) return false
  if (/^ (this|that|it) (is not|isn't|isnt|was not|wasn't) /.test(t) || / wrong (speaker|person|name|voice) /.test(t)) return true
  if (/^ (ye|yeh|ये|यह) \S+ (nahi|nahin|नहीं)( hai| है)? $/u.test(t) || /^ (idi|ఇది) \S+ (kaadu|kadu|కాదు) $/u.test(t)) return true
  // "That's not him", but not "It's not Rames, it's Ramesh" (a spelling fix, handled by fixIntent)
  return /^ (that's|thats|it's|its) not /.test(t) && !fixIntent(text)
}

// "Send this to Ramesh" -> { share: true, to: 'Ramesh' }
export function shareIntent(text) {
  const t = norm(text)
  if (isQuestion(t)) return null // "Who will send the reports?" is a question about the conversation
  if (!/( send | share | bhej| whatsapp | पंप| भेज| పంపు| పంపండి| அனுப்பு| ಕಳುಹಿಸ| पाठव| পাঠা| મોકલ| അയക്ക)/.test(t)) return null
  // "send this to Ramesh"; "ये Ramesh को भेजो", "Ramesh ko bhejo", "ఇది రమేష్ కి పంపు" (the name comes first).
  const en = t.match(/ to ([\p{L}\p{M}]+)/u)
  const ind = t.match(/([\p{L}\p{M}]+) (?:ko|को|ki|కి|కు|ku) /u)
  const SKIP = /^(ye|yeh|ise|isko|इसे|इसको|ये|यह|idi|ఇది|దీన్ని|this|it|whatsapp|me|mujhe|मुझे|my|our|the|a|his|her|their|everyone|all|mere|meri|apne|apni|naa|maa)$/
  const to = en && !SKIP.test(en[1]) ? en[1] : ind && !SKIP.test(ind[1]) ? ind[1] : ''
  return { to: to && /^[a-z]/.test(to) ? to[0].toUpperCase() + to.slice(1) : to }
}

export function fmtTime(s) {
  s = Math.max(0, Math.floor(s || 0))
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
}

// [S12] -> current name of speaker 12
// "52 seconds", "3 min 4 s"
export function fmtLong(secs) {
  secs = Math.round(secs || 0)
  if (secs < 60) return `${secs} second${secs === 1 ? '' : 's'}`
  const m = Math.floor(secs / 60)
  const s = secs % 60
  return `${m} min${s ? ` ${s} s` : ''}`
}

// "Today, 6:10 pm", "Yesterday, 9:02 am", "3 Dec"
export function fmtDay(ts) {
  const d = new Date(ts * 1000)
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 86400000)
  const time = d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })
  if (days === 0) return `Today, ${time}`
  if (days === 1) return `Yesterday, ${time}`
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: days > 300 ? 'numeric' : undefined })
}

export function fillTags(text, speakers) {
  if (!text) return ''
  const byId = Object.fromEntries((speakers || []).map((s) => [s.id, s.label]))
  return text.replace(/\[S(\d+)\]/g, (m, id) => byId[id] || 'someone')
}

// Speaker colours are CSS variables (--spk-0..11 in styles.css) so they follow light/dark mode.
export const SPEAKER_COLORS = Array.from({ length: 12 }, (_, i) => `var(--spk-${i})`)
export const speakerColor = (i) => SPEAKER_COLORS[(i ?? 0) % SPEAKER_COLORS.length]
