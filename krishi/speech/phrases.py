"""Fixed phrases the bot speaks without asking Gemini, per language.

Keys are base language codes ("hi", "mr", ...). "hi-roman" is Hindi in Latin letters for TTS voices
that can't read Devanagari (Silk). Native speakers should review these before production use.
"""

from krishi import config

PHRASES = {
    "hi-roman": {
        "greet_new": "Namaste, main Kisan Sahayak hoon. Mandi bhav, mausam, fasal ki bimari aur sarkari yojana ke baare mein apni bhasha mein poochiye. Aap kis zile se bol rahe hain?",
        "greet_back": "Namaste{name}, Kisan Sahayak mein phir se swagat hai. Aaj {district} ke liye kya jaankari chahiye?",
        "fillers": ["Ek minute bhai, jaankari nikaal raha hoon.", "Thoda samay dijiye ji, abhi dekhta hoon."],
        "silence": "Kya aap line par hain? Aur kuch poochna hai?",
        "error": "Maaf kijiye, abhi jawab dene mein dikkat aa rahi hai. Kripya dobara poochiye.",
        "goodbye": "Dhanyavaad kisan bhai. Kabhi bhi dobara call kijiye. Namaste.",
    },
    "hi": {
        "greet_new": "नमस्ते, मैं किसान सहायक हूँ। मंडी भाव, मौसम, फसल की बीमारी या सरकारी योजना के बारे में अपनी भाषा में पूछिए। आप किस ज़िले से बोल रहे हैं?",
        "greet_back": "नमस्ते{name}, किसान सहायक में फिर से स्वागत है। आज {district} के लिए क्या जानकारी चाहिए?",
        "fillers": ["एक मिनट, जानकारी निकाल रहा हूँ।", "थोड़ा रुकिए जी, अभी देखता हूँ।"],
        "silence": "क्या आप लाइन पर हैं? और कुछ पूछना है?",
        "error": "माफ़ कीजिए, अभी जवाब देने में दिक्कत आ रही है। कृपया दोबारा पूछिए।",
        "goodbye": "धन्यवाद। कभी भी दोबारा कॉल कीजिए। नमस्ते।",
    },
    "en": {
        "greet_new": "Hello, I am Kisan Sahayak. Ask me about mandi prices, weather, crop diseases or government schemes, in your own language. Which district are you calling from?",
        "greet_back": "Hello{name}, welcome back to Kisan Sahayak. What would you like to know for {district} today?",
        "fillers": ["One moment, let me check.", "Please wait a moment, I am finding the information."],
        "silence": "Are you still there? Is there anything else you want to ask?",
        "error": "Sorry, I am having trouble answering right now. Please ask again.",
        "goodbye": "Thank you for calling. Call again any time. Goodbye.",
    },
    "mr": {
        "greet_back": "नमस्कार{name}, किसान सहायक मध्ये पुन्हा स्वागत आहे. आज {district} साठी कोणती माहिती हवी आहे?",
        "fillers": ["एक मिनिट, माहिती बघतो.", "थोडं थांबा, आत्ता सांगतो."],
        "silence": "तुम्ही लाइनवर आहात का? अजून काही विचारायचं आहे का?",
        "error": "माफ करा, आत्ता उत्तर देताना अडचण येत आहे. कृपया पुन्हा विचारा.",
        "goodbye": "धन्यवाद. कधीही पुन्हा फोन करा. नमस्कार.",
    },
    "gu": {
        "greet_back": "નમસ્તે{name}, કિસાન સહાયકમાં ફરી સ્વાગત છે. આજે {district} માટે શું માહિતી જોઈએ છે?",
        "fillers": ["એક મિનિટ, માહિતી જોઉં છું.", "થોડી વાર રાહ જુઓ, હમણાં કહું છું."],
        "silence": "તમે લાઇન પર છો? બીજું કંઈ પૂછવું છે?",
        "error": "માફ કરશો, અત્યારે જવાબ આપવામાં તકલીફ છે. કૃપા કરીને ફરી પૂછો.",
        "goodbye": "આભાર. ક્યારેય પણ ફરી ફોન કરજો. નમસ્તે.",
    },
    "pa": {
        "greet_back": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ{name}, ਕਿਸਾਨ ਸਹਾਇਕ ਵਿੱਚ ਫਿਰ ਸਵਾਗਤ ਹੈ। ਅੱਜ {district} ਲਈ ਕੀ ਜਾਣਕਾਰੀ ਚਾਹੀਦੀ ਹੈ?",
        "fillers": ["ਇੱਕ ਮਿੰਟ, ਜਾਣਕਾਰੀ ਵੇਖ ਰਿਹਾ ਹਾਂ।", "ਥੋੜ੍ਹਾ ਰੁਕੋ ਜੀ, ਹੁਣੇ ਦੱਸਦਾ ਹਾਂ।"],
        "silence": "ਕੀ ਤੁਸੀਂ ਲਾਈਨ ਤੇ ਹੋ? ਹੋਰ ਕੁਝ ਪੁੱਛਣਾ ਹੈ?",
        "error": "ਮਾਫ਼ ਕਰਨਾ, ਹੁਣ ਜਵਾਬ ਦੇਣ ਵਿੱਚ ਦਿੱਕਤ ਆ ਰਹੀ ਹੈ। ਕਿਰਪਾ ਕਰਕੇ ਦੁਬਾਰਾ ਪੁੱਛੋ।",
        "goodbye": "ਧੰਨਵਾਦ। ਕਦੇ ਵੀ ਦੁਬਾਰਾ ਫ਼ੋਨ ਕਰੋ। ਸਤ ਸ੍ਰੀ ਅਕਾਲ।",
    },
    "bn": {
        "greet_back": "নমস্কার{name}, কিষাণ সহায়কে আবার স্বাগতম। আজ {district} এর জন্য কী জানতে চান?",
        "fillers": ["এক মিনিট, তথ্য দেখছি।", "একটু অপেক্ষা করুন, এখনই বলছি।"],
        "silence": "আপনি কি লাইনে আছেন? আর কিছু জানতে চান?",
        "error": "দুঃখিত, এখন উত্তর দিতে সমস্যা হচ্ছে। দয়া করে আবার জিজ্ঞাসা করুন।",
        "goodbye": "ধন্যবাদ। যেকোনো সময় আবার ফোন করবেন। নমস্কার।",
    },
    "ta": {
        "greet_back": "வணக்கம்{name}, கிசான் சகாயக்கிற்கு மீண்டும் வரவேற்கிறோம். இன்று {district} பற்றி என்ன தகவல் வேண்டும்?",
        "fillers": ["ஒரு நிமிடம், தகவலைப் பார்க்கிறேன்.", "கொஞ்சம் காத்திருங்கள், இப்போது சொல்கிறேன்."],
        "silence": "நீங்கள் லைனில் இருக்கிறீர்களா? வேறு ஏதாவது கேட்க வேண்டுமா?",
        "error": "மன்னிக்கவும், இப்போது பதில் சொல்வதில் சிக்கல் உள்ளது. தயவுசெய்து மீண்டும் கேளுங்கள்.",
        "goodbye": "நன்றி. எப்போது வேண்டுமானாலும் மீண்டும் அழையுங்கள். வணக்கம்.",
    },
    "te": {
        "greet_back": "నమస్కారం{name}, కిసాన్ సహాయక్‌కు మళ్ళీ స్వాగతం. ఈరోజు {district} కోసం ఏ సమాచారం కావాలి?",
        "fillers": ["ఒక్క నిమిషం, సమాచారం చూస్తున్నాను.", "కొంచెం ఆగండి, ఇప్పుడే చెబుతాను."],
        "silence": "మీరు లైన్‌లో ఉన్నారా? ఇంకా ఏమైనా అడగాలా?",
        "error": "క్షమించండి, ఇప్పుడు సమాధానం ఇవ్వడంలో సమస్య ఉంది. దయచేసి మళ్ళీ అడగండి.",
        "goodbye": "ధన్యవాదాలు. ఎప్పుడైనా మళ్ళీ కాల్ చేయండి. నమస్కారం.",
    },
    "kn": {
        "greet_back": "ನಮಸ್ಕಾರ{name}, ಕಿಸಾನ್ ಸಹಾಯಕ್‌ಗೆ ಮತ್ತೆ ಸ್ವಾಗತ. ಇಂದು {district} ಗಾಗಿ ಯಾವ ಮಾಹಿತಿ ಬೇಕು?",
        "fillers": ["ಒಂದು ನಿಮಿಷ, ಮಾಹಿತಿ ನೋಡುತ್ತಿದ್ದೇನೆ.", "ಸ್ವಲ್ಪ ಕಾಯಿರಿ, ಈಗಲೇ ಹೇಳುತ್ತೇನೆ."],
        "silence": "ನೀವು ಲೈನ್‌ನಲ್ಲಿ ಇದ್ದೀರಾ? ಇನ್ನೇನಾದರೂ ಕೇಳಬೇಕೇ?",
        "error": "ಕ್ಷಮಿಸಿ, ಈಗ ಉತ್ತರಿಸಲು ತೊಂದರೆಯಾಗುತ್ತಿದೆ. ದಯವಿಟ್ಟು ಮತ್ತೊಮ್ಮೆ ಕೇಳಿ.",
        "goodbye": "ಧನ್ಯವಾದಗಳು. ಯಾವಾಗ ಬೇಕಾದರೂ ಮತ್ತೆ ಕರೆ ಮಾಡಿ. ನಮಸ್ಕಾರ.",
    },
    "ml": {
        "greet_back": "നമസ്കാരം{name}, കിസാൻ സഹായക്കിലേക്ക് വീണ്ടും സ്വാഗതം. ഇന്ന് {district} നായി എന്ത് വിവരമാണ് വേണ്ടത്?",
        "fillers": ["ഒരു മിനിറ്റ്, വിവരം നോക്കുന്നു.", "അൽപം കാത്തിരിക്കൂ, ഇപ്പോൾ പറയാം."],
        "silence": "നിങ്ങൾ ലൈനിൽ ഉണ്ടോ? മറ്റെന്തെങ്കിലും ചോദിക്കാനുണ്ടോ?",
        "error": "ക്ഷമിക്കണം, ഇപ്പോൾ മറുപടി നൽകാൻ പ്രശ്നമുണ്ട്. ദയവായി വീണ്ടും ചോദിക്കൂ.",
        "goodbye": "നന്ദി. എപ്പോൾ വേണമെങ്കിലും വീണ്ടും വിളിക്കൂ. നമസ്കാരം.",
    },
}

LANGUAGE_NAMES = {
    "hi": "Hindi",
    "en": "English",
    "mr": "Marathi",
    "gu": "Gujarati",
    "pa": "Punjabi",
    "bn": "Bengali",
    "ta": "Tamil",
    "te": "Telugu",
    "kn": "Kannada",
    "ml": "Malayalam",
    "or": "Odia",
    "ur": "Urdu",
}


def base(lang: str) -> str:
    """'mr-IN' / 'Marathi' / 'mr' -> 'mr'. Unknown -> 'hi'."""
    lang = (lang or "").strip()
    if not lang:
        return "hi"
    code = lang.split("-")[0].lower()
    if code in LANGUAGE_NAMES:
        return code
    for c, name in LANGUAGE_NAMES.items():
        if name.lower() == lang.lower():
            return c
    return "hi"


def get(key: str, lang: str = "hi"):
    """Phrase for a language, falling back to Hindi (in the script the TTS can read)."""
    if config.TTS_SCRIPT == "roman":
        return PHRASES["hi-roman"][key]
    table = PHRASES.get(base(lang), {})
    return table.get(key) or PHRASES["hi"][key]
