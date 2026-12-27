"""Curated multilingual examples, not an offline natural-language interpreter."""
import unicodedata
from mission import validate

LANGS={"en-IN","ta-IN","hi-IN","kn-IN","te-IN","ml-IN"}
TTS_LANGS={"en-IN","hi-IN","bn-IN","ta-IN","te-IN","kn-IN","ml-IN","mr-IN","gu-IN","pa-IN","od-IN"}
LANG_NAMES={
    "en-IN":"English",
    "hi-IN":"Hindi",
    "bn-IN":"Bengali",
    "ta-IN":"Tamil",
    "te-IN":"Telugu",
    "kn-IN":"Kannada",
    "ml-IN":"Malayalam",
    "mr-IN":"Marathi",
    "gu-IN":"Gujarati",
    "pa-IN":"Punjabi",
    "od-IN":"Odia",
    "as-IN":"Assamese",
    "ur-IN":"Urdu",
    "ne-IN":"Nepali",
    "kok-IN":"Konkani",
    "ks-IN":"Kashmiri",
    "sd-IN":"Sindhi",
    "sa-IN":"Sanskrit",
    "sat-IN":"Santali",
    "mni-IN":"Manipuri",
    "brx-IN":"Bodo",
    "mai-IN":"Maithili",
    "doi-IN":"Dogri",
    "unknown":"Auto",
}
def lang_label(code):
    return LANG_NAMES.get(code, code or "Auto")
EXAMPLES={
    "en-IN":{
        "survey":"Survey the northern and southern zones.",
        "round_trip":"Visit the northern and southern zones, then return to your starting positions.",
        "return":"Return both robots to base.",
        "hold":"Hold both robots at their current positions.",
        "pause":"Pause the mission.",
        "return_origin":"Return to your starting positions.",
        "resume":"Resume the paused mission.",
        "replan":"Replan the route around the obstacle.",
    },
    "ta-IN":{
        "survey":"வடக்கு மற்றும் தெற்கு பகுதிகளை ஆய்வு செய்.",
        "round_trip":"வடக்கு மற்றும் தெற்கு பகுதிகளுக்குச் சென்று, பின்னர் தொடங்கிய இடங்களுக்குத் திரும்பி வா.",
        "return":"இரண்டு ரோபோக்களும் தளத்திற்குத் திரும்பி வரட்டும்.",
        "hold":"இரண்டு ரோபோக்களையும் தற்போதைய இடங்களில் நிறுத்து.",
        "pause":"பணியை இடைநிறுத்து.",
        "return_origin":"பணியின் தொடக்க இடங்களுக்குத் திரும்பு.",
        "resume":"இடைநிறுத்தப்பட்ட பணியைத் தொடரவும்.",
        "replan":"தடையைத் தவிர்த்து புதிய பாதையைத் திட்டமிடு.",
    },
    "hi-IN":{
        "survey":"उत्तर और दक्षिण क्षेत्रों का निरीक्षण करो।",
        "round_trip":"उत्तर और दक्षिण क्षेत्रों में जाओ, फिर अपनी शुरुआती जगहों पर वापस आओ।",
        "return":"दोनों रोबोट को बेस पर वापस लाओ।",
        "hold":"दोनों रोबोट को उनकी वर्तमान जगहों पर रोको।",
        "pause":"मिशन रोककर विराम दो।",
        "return_origin":"अपनी शुरुआती जगहों पर वापस आओ।",
        "resume":"रुके हुए मिशन को फिर से शुरू करो।",
        "replan":"बाधा से बचने के लिए नया रास्ता बनाओ।",
    },
    "kn-IN":{
        "survey":"ಉತ್ತರ ಮತ್ತು ದಕ್ಷಿಣ ಪ್ರದೇಶಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.",
        "round_trip":"ಉತ್ತರ ಮತ್ತು ದಕ್ಷಿಣ ಪ್ರದೇಶಗಳಿಗೆ ಹೋಗಿ, ನಂತರ ಪ್ರಾರಂಭಿಸಿದ ಸ್ಥಳಗಳಿಗೆ ಹಿಂತಿರುಗಿ.",
        "return":"ಎರಡೂ ರೋಬೋಟ್‌ಗಳನ್ನು ನೆಲೆಗೆ ಹಿಂತಿರುಗಿಸಿ.",
        "hold":"ಎರಡೂ ರೋಬೋಟ್‌ಗಳನ್ನು ಈಗಿರುವ ಸ್ಥಳಗಳಲ್ಲೇ ನಿಲ್ಲಿಸಿ.",
        "pause":"ಮಿಷನ್ ಅನ್ನು ತಾತ್ಕಾಲಿಕವಾಗಿ ವಿರಾಮಗೊಳಿಸಿ.",
        "return_origin":"ಮಿಷನ್ ಪ್ರಾರಂಭದ ಸ್ಥಾನಗಳಿಗೆ ಹಿಂತಿರುಗಿ.",
        "resume":"ವಿರಾಮಗೊಳಿಸಿದ ಕಾರ್ಯಾಚರಣೆಯನ್ನು ಮುಂದುವರಿಸಿ.",
        "replan":"ಅಡಚಣೆಯನ್ನು ತಪ್ಪಿಸಲು ಹೊಸ ಮಾರ್ಗವನ್ನು ಯೋಜಿಸಿ.",
    },
    "te-IN":{
        "survey":"ఉత్తర మరియు దక్షిణ ప్రాంతాలను పరిశీలించు.",
        "round_trip":"ఉత్తర మరియు దక్షిణ ప్రాంతాలకు వెళ్లి, తరువాత ప్రారంభించిన స్థానాలకు తిరిగి రండి.",
        "return":"రెండు రోబోలను బేస్‌కు తిరిగి తీసుకురా.",
        "hold":"రెండు రోబోలను ప్రస్తుత స్థానాలలో ఆపు.",
        "pause":"మిషన్‌ను తాత్కాలికంగా ఆపు.",
        "return_origin":"మిషన్ ప్రారంభ స్థానాలకు తిరిగి రండి.",
        "resume":"నిలిపివేసిన మిషన్‌ను మళ్లీ కొనసాగించు.",
        "replan":"అడ్డంకిని తప్పించుకునేలా కొత్త మార్గాన్ని ప్లాన్ చేయి.",
    },
    "ml-IN":{
        "survey":"വടക്കും തെക്കും പ്രദേശങ്ങൾ പരിശോധിക്കുക.",
        "round_trip":"വടക്കും തെക്കും പ്രദേശങ്ങളിലേക്ക് പോയി, പിന്നീട് തുടങ്ങിയ സ്ഥലങ്ങളിലേക്ക് മടങ്ങിവരിക.",
        "return":"രണ്ട് റോബോട്ടുകളെയും ബേസിലേക്ക് തിരികെ കൊണ്ടുവരിക.",
        "hold":"രണ്ട് റോബോട്ടുകളെയും ഇപ്പോഴുള്ള സ്ഥലങ്ങളിൽ നിർത്തുക.",
        "pause":"മിഷൻ താൽക്കാലികമായി നിർത്തുക.",
        "return_origin":"മിഷൻ ആരംഭിച്ച സ്ഥാനങ്ങളിലേക്ക് മടങ്ങുക.",
        "resume":"താൽക്കാലികമായി നിർത്തിയ ദൗത്യം തുടരുക.",
        "replan":"തടസ്സം ഒഴിവാക്കി പുതിയ പാത ആസൂത്രണം ചെയ്യുക.",
    },
}

# Exact-match curated phrases for single-zone, emergency hold, and code-mixed demos.
CURATED_PHRASES=[
    ("Send both robots to their assigned destinations and return.", "round_trip", "all", "en-IN"),
    ("Send one robot to the north zone and return.", "round_trip", "north", "en-IN"),
    ("Send the closest robot to the center.", "survey", "center", "en-IN"),
    ("Stop all robots immediately.", "hold", "all", "en-IN"),
    ("Replan when an obstacle appears.", "replan", "all", "en-IN"),
    ("North zone ku poi thirumbi va.", "round_trip", "north", "ta-IN"),
    ("வடக்கு பகுதிக்குச் சென்று திரும்பி வா.", "round_trip", "north", "ta-IN"),
    ("Closest robot ah center ku anuppu.", "survey", "center", "ta-IN"),
    ("North zone jaake wapas aao.", "round_trip", "north", "hi-IN"),
    ("Uttara zone ge hogi vaapas baa.", "round_trip", "north", "kn-IN"),
    ("North zone ki velli tirigi raa.", "round_trip", "north", "te-IN"),
    ("North zone il poyi thirichu varu.", "round_trip", "north", "ml-IN"),
]

# Phrases intentionally treated as ambiguous/unsupported (never auto-executed).
CLARIFICATION_RESPONSES={
    "come back":"Clarification needed: do you want both robots to return to base, or visit a zone and return to their starting positions?",
    "return":"Clarification needed: specify whether robots should return to base or perform a round trip to a named zone.",
    "go":"Clarification needed: please specify a supported destination zone (north, south, center, or all).",
}

def normalized(text):
    return " ".join(unicodedata.normalize("NFC",text).strip().rstrip(".।").split()).casefold()

def _preset_payload(kind, zone, summary, robot_selection=None):
    if kind == "none":
        rc, rs, rto = 0, "none", False
    elif kind in {"pause", "resume", "replan"}:
        rc, rs, rto = 0, "active", False
    elif kind == "return_origin":
        rc, rs, rto = (1, robot_selection, True) if robot_selection in {"r1", "r2"} else (0, "active", True)
    elif kind in {"return", "hold"}:
        rc, rs, rto = (1, robot_selection, False) if robot_selection in {"r1", "r2"} else (2, "both", False)
    elif zone == "all":
        rc, rs, rto = 2, "both", kind == "round_trip"
    else:
        rc, rs, rto = 1, (robot_selection if robot_selection in {"r1", "r2", "nearest"} else "nearest"), kind == "round_trip"
    return validate({"mission":kind,"zone":zone,"robot_count":rc,"robot_selection":rs,"return_to_origin":rto,"summary":summary})

def demo_plan_auto(request,lang="auto"):
    """Accept only entire known phrases across supported languages; returns (plan, detected_lang)."""
    auto=lang in (None,"auto","unknown")
    if not auto and (not isinstance(lang,str) or lang not in LANGS):
        raise ValueError("Unsupported language.")
    text=normalized(request)
    if text in CLARIFICATION_RESPONSES:
        return _preset_payload("none","all","Offline preset (not AI): "+CLARIFICATION_RESPONSES[text]),"en-IN"
    search_langs=list(EXAMPLES) if auto else [lang]
    for code in search_langs:
        for kind,example in EXAMPLES[code].items():
            if text==normalized(example) or text==f"demo {kind}":
                return _preset_payload(kind,"all","Offline preset (not AI): "+example),code
    for phrase,kind,zone,code in CURATED_PHRASES:
        if text==normalized(phrase):
            return _preset_payload(kind,zone,f"Offline preset (not AI): {kind}, {zone}."),code
    for kind in ("survey","round_trip"):
        for zone in ("all","north","south","center"):
            if text==f"demo {kind} {zone}":
                return _preset_payload(kind,zone,f"Offline preset (not AI): {kind}, {zone}."),("en-IN" if auto else lang)
    raise ValueError("Offline demo accepts only the example buttons or fixed demo commands. Use live Sarvam mode for free-form language.")

def demo_plan(request,lang="auto"):
    """Accept only entire known phrases; never guess from a keyword substring."""
    return demo_plan_auto(request,lang)[0]
