"""Curated multilingual examples, not an offline natural-language interpreter."""
import unicodedata
from mission import validate

LANGS={"en-IN","ta-IN","hi-IN","kn-IN","te-IN","ml-IN"}
EXAMPLES={
    "en-IN":{
        "survey":"Survey the northern and southern zones.",
        "round_trip":"Visit the northern and southern zones, then return to your starting positions.",
        "return":"Return both robots to base.",
        "hold":"Hold both robots at their current positions.",
    },
    "ta-IN":{
        "survey":"வடக்கு மற்றும் தெற்கு பகுதிகளை ஆய்வு செய்.",
        "round_trip":"வடக்கு மற்றும் தெற்கு பகுதிகளுக்குச் சென்று, பின்னர் தொடங்கிய இடங்களுக்குத் திரும்பி வா.",
        "return":"இரண்டு ரோபோக்களும் தளத்திற்குத் திரும்பி வரட்டும்.",
        "hold":"இரண்டு ரோபோக்களையும் தற்போதைய இடங்களில் நிறுத்து.",
    },
    "hi-IN":{
        "survey":"उत्तर और दक्षिण क्षेत्रों का निरीक्षण करो।",
        "round_trip":"उत्तर और दक्षिण क्षेत्रों में जाओ, फिर अपनी शुरुआती जगहों पर वापस आओ।",
        "return":"दोनों रोबोट को बेस पर वापस लाओ।",
        "hold":"दोनों रोबोट को उनकी वर्तमान जगहों पर रोको।",
    },
    "kn-IN":{
        "survey":"ಉತ್ತರ ಮತ್ತು ದಕ್ಷಿಣ ಪ್ರದೇಶಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.",
        "round_trip":"ಉತ್ತರ ಮತ್ತು ದಕ್ಷಿಣ ಪ್ರದೇಶಗಳಿಗೆ ಹೋಗಿ, ನಂತರ ಪ್ರಾರಂಭಿಸಿದ ಸ್ಥಳಗಳಿಗೆ ಹಿಂತಿರುಗಿ.",
        "return":"ಎರಡೂ ರೋಬೋಟ್‌ಗಳನ್ನು ನೆಲೆಗೆ ಹಿಂತಿರುಗಿಸಿ.",
        "hold":"ಎರಡೂ ರೋಬೋಟ್‌ಗಳನ್ನು ಈಗಿರುವ ಸ್ಥಳಗಳಲ್ಲೇ ನಿಲ್ಲಿಸಿ.",
    },
    "te-IN":{
        "survey":"ఉత్తర మరియు దక్షిణ ప్రాంతాలను పరిశీలించు.",
        "round_trip":"ఉత్తర మరియు దక్షిణ ప్రాంతాలకు వెళ్లి, తరువాత ప్రారంభించిన స్థానాలకు తిరిగి రండి.",
        "return":"రెండు రోబోలను బేస్‌కు తిరిగి తీసుకురా.",
        "hold":"రెండు రోబోలను ప్రస్తుత స్థానాలలో ఆపు.",
    },
    "ml-IN":{
        "survey":"വടക്കും തെക്കും പ്രദേശങ്ങൾ പരിശോധിക്കുക.",
        "round_trip":"വടക്കും തെക്കും പ്രദേശങ്ങളിലേക്ക് പോയി, പിന്നീട് തുടങ്ങിയ സ്ഥലങ്ങളിലേക്ക് മടങ്ങിവരിക.",
        "return":"രണ്ട് റോബോട്ടുകളെയും ബേസിലേക്ക് തിരികെ കൊണ്ടുവരിക.",
        "hold":"രണ്ട് റോബോട്ടുകളെയും ഇപ്പോഴുള്ള സ്ഥലങ്ങളിൽ നിർത്തുക.",
    },
}

def normalized(text):
    return " ".join(unicodedata.normalize("NFC",text).strip().rstrip(".।").split()).casefold()

def demo_plan(request,lang):
    """Accept only entire known phrases; never guess from a keyword substring."""
    if not isinstance(lang,str) or lang not in LANGS:
        raise ValueError("Unsupported language.")
    text=normalized(request)
    for kind,example in EXAMPLES[lang].items():
        if text==normalized(example) or text==f"demo {kind}":
            return validate({"mission":kind,"zone":"all","summary":"Offline preset (not AI): "+example})
    for kind in ("survey","round_trip"):
        for zone in ("all","north","south","center"):
            if text==f"demo {kind} {zone}":
                return validate({"mission":kind,"zone":zone,"summary":f"Offline preset (not AI): {kind}, {zone}."})
    raise ValueError("Offline demo accepts only the example buttons or fixed demo commands. Use live Sarvam mode for free-form language.")
