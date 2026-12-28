/** Deterministic grid simulation only. No network, timers, hardware or hidden execution. */
const freeze = value => {
  if (value && typeof value === 'object') {
    Object.values(value).forEach(freeze);
    Object.freeze(value);
  }
  return value;
};
const clone = value => structuredClone(value);
const key = cell => cell.join(',');
const equal = (a, b) => Boolean(a && b && a[0] === b[0] && a[1] === b[1]);
export const WIDTH = 12;
export const HEIGHT = 8;
export const WALLS = freeze([[4,0],[4,1],[4,2],[4,4],[4,5],[4,6],[7,1],[7,2],[7,3],[7,5],[7,6]]);
export const BASES = freeze([[1,1],[1,6]]);
export const ZONES = freeze({north:[10,1], south:[10,6], center:[6,4]});
const IDS = ['R1', 'R2'];
const KINDS = ['survey','round_trip','return','return_origin','pause','hold','resume','replan','none'];
const DESTINATIONS = ['survey','round_trip','return','return_origin'];
const LANGUAGES = new Set(['en-IN','hi-IN','bn-IN','ta-IN','te-IN','kn-IN','ml-IN','mr-IN','gu-IN','pa-IN','od-IN','as-IN','ur-IN','ne-IN','kok-IN','ks-IN','sd-IN','sa-IN','sat-IN','mni-IN','brx-IN','mai-IN','doi-IN','unknown']);
const FIELDS = ['mission','zone','robot_count','robot_selection','return_to_origin','summary','detected_language'];

/** Reject missing fields, unknown fields and contradictory selection semantics. */
export function validatePlan(input) {
  if (!input || typeof input !== 'object' || Array.isArray(input) ||
      Object.keys(input).length !== FIELDS.length || !FIELDS.every(k => Object.hasOwn(input, k))) {
    throw new Error('Invalid mission structure: supply exactly the seven required plan fields.');
  }
  const {mission:m, zone:z, robot_count:n, robot_selection:s, return_to_origin:r, summary, detected_language:lang} = input;
  if (!KINDS.includes(m)) throw new Error('Unsupported mission.');
  if (!['all', ...Object.keys(ZONES)].includes(z)) throw new Error('Unsupported zone.');
  if (!['survey','round_trip'].includes(m) && z !== 'all') throw new Error('This mission requires zone all.');
  if (typeof summary !== 'string' || !summary.trim() || summary.length > 1000 || summary.includes('\0')) throw new Error('Invalid mission summary.');
  if (!LANGUAGES.has(lang)) throw new Error('Unsupported detected_language.');
  if (!Number.isInteger(n) || ![0,1,2].includes(n)) throw new Error('Invalid robot_count.');
  if (!['nearest','r1','r2','both','active','none'].includes(s)) throw new Error('Invalid robot_selection.');
  if (typeof r !== 'boolean') throw new Error('Invalid return_to_origin flag.');
  if (m === 'none') {
    if (n !== 0 || s !== 'none' || r) throw new Error('Clarification requires zero robots, selection none, and no return.');
  } else {
    if (s === 'none') throw new Error('Executable missions cannot select none.');
    if (r !== ['round_trip','return_origin'].includes(m)) throw new Error('Only round_trip and return_origin require return_to_origin=true.');
    if (['r1','r2','nearest'].includes(s) && n !== 1) throw new Error('Single-robot selection requires robot_count=1.');
    if (s === 'both' && n !== 2) throw new Error('Both-robot selection requires robot_count=2.');
    if (s === 'active' && (n !== 0 || !['pause','resume','replan','return_origin'].includes(m))) throw new Error('Active selection requires zero count and a control or return_origin mission.');
    if (['survey','round_trip'].includes(m)) {
      if (n === 0) throw new Error('Destination missions require one or two robots.');
      if (n === 1 && z === 'all') throw new Error('Specify north, south, or center for a single robot.');
      if (n === 2 && z !== 'all') throw new Error('Both robots cannot share a single zone; select one robot or zone all.');
    }
    if (['return','return_origin','hold','pause','resume','replan'].includes(m) && s === 'nearest') throw new Error('Specify r1, r2, both, or an eligible active selection for this control.');
  }
  return clone(input);
}

export function makePlan(mission = 'round_trip', zone = 'all', selection = 'both') {
  return validatePlan({mission, zone, robot_count: selection === 'both' ? 2 : ['r1','r2','nearest'].includes(selection) ? 1 : 0,
    robot_selection: selection, return_to_origin: ['round_trip','return_origin'].includes(mission),
    summary: `Simulation only: ${mission.replaceAll('_', ' ')} / ${zone} / ${selection}.`, detected_language: 'en-IN'});
}

// BEGIN GENERATED PRESETS
const PRESET_DATA = [
  {"text":"Survey the northern and southern zones.","label":"English · survey","language":"en-IN","example":true,"plan":{"mission":"survey","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): Survey the northern and southern zones.","detected_language":"en-IN"}},
  {"text":"Visit the northern and southern zones, then return to your starting positions.","label":"English · round trip","language":"en-IN","example":true,"plan":{"mission":"round_trip","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":true,"summary":"Offline preset (not AI): Visit the northern and southern zones, then return to your starting positions.","detected_language":"en-IN"}},
  {"text":"Return both robots to base.","label":"English · return","language":"en-IN","example":true,"plan":{"mission":"return","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): Return both robots to base.","detected_language":"en-IN"}},
  {"text":"Hold both robots at their current positions.","label":"English · hold","language":"en-IN","example":true,"plan":{"mission":"hold","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): Hold both robots at their current positions.","detected_language":"en-IN"}},
  {"text":"Pause the mission.","label":"English · pause","language":"en-IN","example":true,"plan":{"mission":"pause","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): Pause the mission.","detected_language":"en-IN"}},
  {"text":"Return to your starting positions.","label":"English · return origin","language":"en-IN","example":true,"plan":{"mission":"return_origin","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":true,"summary":"Offline preset (not AI): Return to your starting positions.","detected_language":"en-IN"}},
  {"text":"Resume the paused mission.","label":"English · resume","language":"en-IN","example":true,"plan":{"mission":"resume","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): Resume the paused mission.","detected_language":"en-IN"}},
  {"text":"Replan the route around the obstacle.","label":"English · replan","language":"en-IN","example":true,"plan":{"mission":"replan","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): Replan the route around the obstacle.","detected_language":"en-IN"}},
  {"text":"வடக்கு மற்றும் தெற்கு பகுதிகளை ஆய்வு செய்.","label":"Tamil · survey","language":"ta-IN","example":true,"plan":{"mission":"survey","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): வடக்கு மற்றும் தெற்கு பகுதிகளை ஆய்வு செய்.","detected_language":"ta-IN"}},
  {"text":"வடக்கு மற்றும் தெற்கு பகுதிகளுக்குச் சென்று, பின்னர் தொடங்கிய இடங்களுக்குத் திரும்பி வா.","label":"Tamil · round trip","language":"ta-IN","example":true,"plan":{"mission":"round_trip","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":true,"summary":"Offline preset (not AI): வடக்கு மற்றும் தெற்கு பகுதிகளுக்குச் சென்று, பின்னர் தொடங்கிய இடங்களுக்குத் திரும்பி வா.","detected_language":"ta-IN"}},
  {"text":"இரண்டு ரோபோக்களும் தளத்திற்குத் திரும்பி வரட்டும்.","label":"Tamil · return","language":"ta-IN","example":true,"plan":{"mission":"return","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): இரண்டு ரோபோக்களும் தளத்திற்குத் திரும்பி வரட்டும்.","detected_language":"ta-IN"}},
  {"text":"இரண்டு ரோபோக்களையும் தற்போதைய இடங்களில் நிறுத்து.","label":"Tamil · hold","language":"ta-IN","example":true,"plan":{"mission":"hold","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): இரண்டு ரோபோக்களையும் தற்போதைய இடங்களில் நிறுத்து.","detected_language":"ta-IN"}},
  {"text":"பணியை இடைநிறுத்து.","label":"Tamil · pause","language":"ta-IN","example":true,"plan":{"mission":"pause","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): பணியை இடைநிறுத்து.","detected_language":"ta-IN"}},
  {"text":"பணியின் தொடக்க இடங்களுக்குத் திரும்பு.","label":"Tamil · return origin","language":"ta-IN","example":true,"plan":{"mission":"return_origin","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":true,"summary":"Offline preset (not AI): பணியின் தொடக்க இடங்களுக்குத் திரும்பு.","detected_language":"ta-IN"}},
  {"text":"இடைநிறுத்தப்பட்ட பணியைத் தொடரவும்.","label":"Tamil · resume","language":"ta-IN","example":true,"plan":{"mission":"resume","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): இடைநிறுத்தப்பட்ட பணியைத் தொடரவும்.","detected_language":"ta-IN"}},
  {"text":"தடையைத் தவிர்த்து புதிய பாதையைத் திட்டமிடு.","label":"Tamil · replan","language":"ta-IN","example":true,"plan":{"mission":"replan","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): தடையைத் தவிர்த்து புதிய பாதையைத் திட்டமிடு.","detected_language":"ta-IN"}},
  {"text":"उत्तर और दक्षिण क्षेत्रों का निरीक्षण करो।","label":"Hindi · survey","language":"hi-IN","example":true,"plan":{"mission":"survey","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): उत्तर और दक्षिण क्षेत्रों का निरीक्षण करो।","detected_language":"hi-IN"}},
  {"text":"उत्तर और दक्षिण क्षेत्रों में जाओ, फिर अपनी शुरुआती जगहों पर वापस आओ।","label":"Hindi · round trip","language":"hi-IN","example":true,"plan":{"mission":"round_trip","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":true,"summary":"Offline preset (not AI): उत्तर और दक्षिण क्षेत्रों में जाओ, फिर अपनी शुरुआती जगहों पर वापस आओ।","detected_language":"hi-IN"}},
  {"text":"दोनों रोबोट को बेस पर वापस लाओ।","label":"Hindi · return","language":"hi-IN","example":true,"plan":{"mission":"return","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): दोनों रोबोट को बेस पर वापस लाओ।","detected_language":"hi-IN"}},
  {"text":"दोनों रोबोट को उनकी वर्तमान जगहों पर रोको।","label":"Hindi · hold","language":"hi-IN","example":true,"plan":{"mission":"hold","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): दोनों रोबोट को उनकी वर्तमान जगहों पर रोको।","detected_language":"hi-IN"}},
  {"text":"मिशन रोककर विराम दो।","label":"Hindi · pause","language":"hi-IN","example":true,"plan":{"mission":"pause","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): मिशन रोककर विराम दो।","detected_language":"hi-IN"}},
  {"text":"अपनी शुरुआती जगहों पर वापस आओ।","label":"Hindi · return origin","language":"hi-IN","example":true,"plan":{"mission":"return_origin","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":true,"summary":"Offline preset (not AI): अपनी शुरुआती जगहों पर वापस आओ।","detected_language":"hi-IN"}},
  {"text":"रुके हुए मिशन को फिर से शुरू करो।","label":"Hindi · resume","language":"hi-IN","example":true,"plan":{"mission":"resume","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): रुके हुए मिशन को फिर से शुरू करो।","detected_language":"hi-IN"}},
  {"text":"बाधा से बचने के लिए नया रास्ता बनाओ।","label":"Hindi · replan","language":"hi-IN","example":true,"plan":{"mission":"replan","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): बाधा से बचने के लिए नया रास्ता बनाओ।","detected_language":"hi-IN"}},
  {"text":"ಉತ್ತರ ಮತ್ತು ದಕ್ಷಿಣ ಪ್ರದೇಶಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.","label":"Kannada · survey","language":"kn-IN","example":true,"plan":{"mission":"survey","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): ಉತ್ತರ ಮತ್ತು ದಕ್ಷಿಣ ಪ್ರದೇಶಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.","detected_language":"kn-IN"}},
  {"text":"ಉತ್ತರ ಮತ್ತು ದಕ್ಷಿಣ ಪ್ರದೇಶಗಳಿಗೆ ಹೋಗಿ, ನಂತರ ಪ್ರಾರಂಭಿಸಿದ ಸ್ಥಳಗಳಿಗೆ ಹಿಂತಿರುಗಿ.","label":"Kannada · round trip","language":"kn-IN","example":true,"plan":{"mission":"round_trip","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":true,"summary":"Offline preset (not AI): ಉತ್ತರ ಮತ್ತು ದಕ್ಷಿಣ ಪ್ರದೇಶಗಳಿಗೆ ಹೋಗಿ, ನಂತರ ಪ್ರಾರಂಭಿಸಿದ ಸ್ಥಳಗಳಿಗೆ ಹಿಂತಿರುಗಿ.","detected_language":"kn-IN"}},
  {"text":"ಎರಡೂ ರೋಬೋಟ್‌ಗಳನ್ನು ನೆಲೆಗೆ ಹಿಂತಿರುಗಿಸಿ.","label":"Kannada · return","language":"kn-IN","example":true,"plan":{"mission":"return","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): ಎರಡೂ ರೋಬೋಟ್‌ಗಳನ್ನು ನೆಲೆಗೆ ಹಿಂತಿರುಗಿಸಿ.","detected_language":"kn-IN"}},
  {"text":"ಎರಡೂ ರೋಬೋಟ್‌ಗಳನ್ನು ಈಗಿರುವ ಸ್ಥಳಗಳಲ್ಲೇ ನಿಲ್ಲಿಸಿ.","label":"Kannada · hold","language":"kn-IN","example":true,"plan":{"mission":"hold","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): ಎರಡೂ ರೋಬೋಟ್‌ಗಳನ್ನು ಈಗಿರುವ ಸ್ಥಳಗಳಲ್ಲೇ ನಿಲ್ಲಿಸಿ.","detected_language":"kn-IN"}},
  {"text":"ಮಿಷನ್ ಅನ್ನು ತಾತ್ಕಾಲಿಕವಾಗಿ ವಿರಾಮಗೊಳಿಸಿ.","label":"Kannada · pause","language":"kn-IN","example":true,"plan":{"mission":"pause","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): ಮಿಷನ್ ಅನ್ನು ತಾತ್ಕಾಲಿಕವಾಗಿ ವಿರಾಮಗೊಳಿಸಿ.","detected_language":"kn-IN"}},
  {"text":"ಮಿಷನ್ ಪ್ರಾರಂಭದ ಸ್ಥಾನಗಳಿಗೆ ಹಿಂತಿರುಗಿ.","label":"Kannada · return origin","language":"kn-IN","example":true,"plan":{"mission":"return_origin","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":true,"summary":"Offline preset (not AI): ಮಿಷನ್ ಪ್ರಾರಂಭದ ಸ್ಥಾನಗಳಿಗೆ ಹಿಂತಿರುಗಿ.","detected_language":"kn-IN"}},
  {"text":"ವಿರಾಮಗೊಳಿಸಿದ ಕಾರ್ಯಾಚರಣೆಯನ್ನು ಮುಂದುವರಿಸಿ.","label":"Kannada · resume","language":"kn-IN","example":true,"plan":{"mission":"resume","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): ವಿರಾಮಗೊಳಿಸಿದ ಕಾರ್ಯಾಚರಣೆಯನ್ನು ಮುಂದುವರಿಸಿ.","detected_language":"kn-IN"}},
  {"text":"ಅಡಚಣೆಯನ್ನು ತಪ್ಪಿಸಲು ಹೊಸ ಮಾರ್ಗವನ್ನು ಯೋಜಿಸಿ.","label":"Kannada · replan","language":"kn-IN","example":true,"plan":{"mission":"replan","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): ಅಡಚಣೆಯನ್ನು ತಪ್ಪಿಸಲು ಹೊಸ ಮಾರ್ಗವನ್ನು ಯೋಜಿಸಿ.","detected_language":"kn-IN"}},
  {"text":"ఉత్తర మరియు దక్షిణ ప్రాంతాలను పరిశీలించు.","label":"Telugu · survey","language":"te-IN","example":true,"plan":{"mission":"survey","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): ఉత్తర మరియు దక్షిణ ప్రాంతాలను పరిశీలించు.","detected_language":"te-IN"}},
  {"text":"ఉత్తర మరియు దక్షిణ ప్రాంతాలకు వెళ్లి, తరువాత ప్రారంభించిన స్థానాలకు తిరిగి రండి.","label":"Telugu · round trip","language":"te-IN","example":true,"plan":{"mission":"round_trip","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":true,"summary":"Offline preset (not AI): ఉత్తర మరియు దక్షిణ ప్రాంతాలకు వెళ్లి, తరువాత ప్రారంభించిన స్థానాలకు తిరిగి రండి.","detected_language":"te-IN"}},
  {"text":"రెండు రోబోలను బేస్‌కు తిరిగి తీసుకురా.","label":"Telugu · return","language":"te-IN","example":true,"plan":{"mission":"return","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): రెండు రోబోలను బేస్‌కు తిరిగి తీసుకురా.","detected_language":"te-IN"}},
  {"text":"రెండు రోబోలను ప్రస్తుత స్థానాలలో ఆపు.","label":"Telugu · hold","language":"te-IN","example":true,"plan":{"mission":"hold","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): రెండు రోబోలను ప్రస్తుత స్థానాలలో ఆపు.","detected_language":"te-IN"}},
  {"text":"మిషన్‌ను తాత్కాలికంగా ఆపు.","label":"Telugu · pause","language":"te-IN","example":true,"plan":{"mission":"pause","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): మిషన్‌ను తాత్కాలికంగా ఆపు.","detected_language":"te-IN"}},
  {"text":"మిషన్ ప్రారంభ స్థానాలకు తిరిగి రండి.","label":"Telugu · return origin","language":"te-IN","example":true,"plan":{"mission":"return_origin","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":true,"summary":"Offline preset (not AI): మిషన్ ప్రారంభ స్థానాలకు తిరిగి రండి.","detected_language":"te-IN"}},
  {"text":"నిలిపివేసిన మిషన్‌ను మళ్లీ కొనసాగించు.","label":"Telugu · resume","language":"te-IN","example":true,"plan":{"mission":"resume","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): నిలిపివేసిన మిషన్‌ను మళ్లీ కొనసాగించు.","detected_language":"te-IN"}},
  {"text":"అడ్డంకిని తప్పించుకునేలా కొత్త మార్గాన్ని ప్లాన్ చేయి.","label":"Telugu · replan","language":"te-IN","example":true,"plan":{"mission":"replan","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): అడ్డంకిని తప్పించుకునేలా కొత్త మార్గాన్ని ప్లాన్ చేయి.","detected_language":"te-IN"}},
  {"text":"വടക്കും തെക്കും പ്രദേശങ്ങൾ പരിശോധിക്കുക.","label":"Malayalam · survey","language":"ml-IN","example":true,"plan":{"mission":"survey","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): വടക്കും തെക്കും പ്രദേശങ്ങൾ പരിശോധിക്കുക.","detected_language":"ml-IN"}},
  {"text":"വടക്കും തെക്കും പ്രദേശങ്ങളിലേക്ക് പോയി, പിന്നീട് തുടങ്ങിയ സ്ഥലങ്ങളിലേക്ക് മടങ്ങിവരിക.","label":"Malayalam · round trip","language":"ml-IN","example":true,"plan":{"mission":"round_trip","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":true,"summary":"Offline preset (not AI): വടക്കും തെക്കും പ്രദേശങ്ങളിലേക്ക് പോയി, പിന്നീട് തുടങ്ങിയ സ്ഥലങ്ങളിലേക്ക് മടങ്ങിവരിക.","detected_language":"ml-IN"}},
  {"text":"രണ്ട് റോബോട്ടുകളെയും ബേസിലേക്ക് തിരികെ കൊണ്ടുവരിക.","label":"Malayalam · return","language":"ml-IN","example":true,"plan":{"mission":"return","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): രണ്ട് റോബോട്ടുകളെയും ബേസിലേക്ക് തിരികെ കൊണ്ടുവരിക.","detected_language":"ml-IN"}},
  {"text":"രണ്ട് റോബോട്ടുകളെയും ഇപ്പോഴുള്ള സ്ഥലങ്ങളിൽ നിർത്തുക.","label":"Malayalam · hold","language":"ml-IN","example":true,"plan":{"mission":"hold","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): രണ്ട് റോബോട്ടുകളെയും ഇപ്പോഴുള്ള സ്ഥലങ്ങളിൽ നിർത്തുക.","detected_language":"ml-IN"}},
  {"text":"മിഷൻ താൽക്കാലികമായി നിർത്തുക.","label":"Malayalam · pause","language":"ml-IN","example":true,"plan":{"mission":"pause","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): മിഷൻ താൽക്കാലികമായി നിർത്തുക.","detected_language":"ml-IN"}},
  {"text":"മിഷൻ ആരംഭിച്ച സ്ഥാനങ്ങളിലേക്ക് മടങ്ങുക.","label":"Malayalam · return origin","language":"ml-IN","example":true,"plan":{"mission":"return_origin","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":true,"summary":"Offline preset (not AI): മിഷൻ ആരംഭിച്ച സ്ഥാനങ്ങളിലേക്ക് മടങ്ങുക.","detected_language":"ml-IN"}},
  {"text":"താൽക്കാലികമായി നിർത്തിയ ദൗത്യം തുടരുക.","label":"Malayalam · resume","language":"ml-IN","example":true,"plan":{"mission":"resume","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): താൽക്കാലികമായി നിർത്തിയ ദൗത്യം തുടരുക.","detected_language":"ml-IN"}},
  {"text":"തടസ്സം ഒഴിവാക്കി പുതിയ പാത ആസൂത്രണം ചെയ്യുക.","label":"Malayalam · replan","language":"ml-IN","example":true,"plan":{"mission":"replan","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): തടസ്സം ഒഴിവാക്കി പുതിയ പാത ആസൂത്രണം ചെയ്യുക.","detected_language":"ml-IN"}},
  {"text":"Send both robots to their assigned destinations and return.","label":"English · round trip · all","language":"en-IN","example":true,"plan":{"mission":"round_trip","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":true,"summary":"Offline preset (not AI): round_trip, all.","detected_language":"en-IN"}},
  {"text":"Send one robot to the north zone and return.","label":"English · round trip · north","language":"en-IN","example":true,"plan":{"mission":"round_trip","zone":"north","robot_count":1,"robot_selection":"nearest","return_to_origin":true,"summary":"Offline preset (not AI): round_trip, north.","detected_language":"en-IN"}},
  {"text":"Send the closest robot to the center.","label":"English · survey · center","language":"en-IN","example":true,"plan":{"mission":"survey","zone":"center","robot_count":1,"robot_selection":"nearest","return_to_origin":false,"summary":"Offline preset (not AI): survey, center.","detected_language":"en-IN"}},
  {"text":"Stop all robots immediately.","label":"English · hold · all","language":"en-IN","example":true,"plan":{"mission":"hold","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): hold, all.","detected_language":"en-IN"}},
  {"text":"Replan when an obstacle appears.","label":"English · replan · all","language":"en-IN","example":true,"plan":{"mission":"replan","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): replan, all.","detected_language":"en-IN"}},
  {"text":"North zone ku poi thirumbi va.","label":"Tamil · round trip · north","language":"ta-IN","example":true,"plan":{"mission":"round_trip","zone":"north","robot_count":1,"robot_selection":"nearest","return_to_origin":true,"summary":"Offline preset (not AI): round_trip, north.","detected_language":"ta-IN"}},
  {"text":"வடக்கு பகுதிக்குச் சென்று திரும்பி வா.","label":"Tamil · round trip · north","language":"ta-IN","example":true,"plan":{"mission":"round_trip","zone":"north","robot_count":1,"robot_selection":"nearest","return_to_origin":true,"summary":"Offline preset (not AI): round_trip, north.","detected_language":"ta-IN"}},
  {"text":"Closest robot ah center ku anuppu.","label":"Tamil · survey · center","language":"ta-IN","example":true,"plan":{"mission":"survey","zone":"center","robot_count":1,"robot_selection":"nearest","return_to_origin":false,"summary":"Offline preset (not AI): survey, center.","detected_language":"ta-IN"}},
  {"text":"North zone jaake wapas aao.","label":"Hindi · round trip · north","language":"hi-IN","example":true,"plan":{"mission":"round_trip","zone":"north","robot_count":1,"robot_selection":"nearest","return_to_origin":true,"summary":"Offline preset (not AI): round_trip, north.","detected_language":"hi-IN"}},
  {"text":"Uttara zone ge hogi vaapas baa.","label":"Kannada · round trip · north","language":"kn-IN","example":true,"plan":{"mission":"round_trip","zone":"north","robot_count":1,"robot_selection":"nearest","return_to_origin":true,"summary":"Offline preset (not AI): round_trip, north.","detected_language":"kn-IN"}},
  {"text":"North zone ki velli tirigi raa.","label":"Telugu · round trip · north","language":"te-IN","example":true,"plan":{"mission":"round_trip","zone":"north","robot_count":1,"robot_selection":"nearest","return_to_origin":true,"summary":"Offline preset (not AI): round_trip, north.","detected_language":"te-IN"}},
  {"text":"North zone il poyi thirichu varu.","label":"Malayalam · round trip · north","language":"ml-IN","example":true,"plan":{"mission":"round_trip","zone":"north","robot_count":1,"robot_selection":"nearest","return_to_origin":true,"summary":"Offline preset (not AI): round_trip, north.","detected_language":"ml-IN"}},
  {"text":"demo survey","label":"Demo survey","language":"en-IN","example":false,"plan":{"mission":"survey","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): Survey the northern and southern zones.","detected_language":"en-IN"}},
  {"text":"demo round_trip","label":"Demo round_trip","language":"en-IN","example":false,"plan":{"mission":"round_trip","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":true,"summary":"Offline preset (not AI): Visit the northern and southern zones, then return to your starting positions.","detected_language":"en-IN"}},
  {"text":"demo return","label":"Demo return","language":"en-IN","example":false,"plan":{"mission":"return","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): Return both robots to base.","detected_language":"en-IN"}},
  {"text":"demo hold","label":"Demo hold","language":"en-IN","example":false,"plan":{"mission":"hold","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): Hold both robots at their current positions.","detected_language":"en-IN"}},
  {"text":"demo pause","label":"Demo pause","language":"en-IN","example":false,"plan":{"mission":"pause","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): Pause the mission.","detected_language":"en-IN"}},
  {"text":"demo return_origin","label":"Demo return_origin","language":"en-IN","example":false,"plan":{"mission":"return_origin","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":true,"summary":"Offline preset (not AI): Return to your starting positions.","detected_language":"en-IN"}},
  {"text":"demo resume","label":"Demo resume","language":"en-IN","example":false,"plan":{"mission":"resume","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): Resume the paused mission.","detected_language":"en-IN"}},
  {"text":"demo replan","label":"Demo replan","language":"en-IN","example":false,"plan":{"mission":"replan","zone":"all","robot_count":0,"robot_selection":"active","return_to_origin":false,"summary":"Offline preset (not AI): Replan the route around the obstacle.","detected_language":"en-IN"}},
  {"text":"demo survey all","label":"Demo survey all","language":"en-IN","example":false,"plan":{"mission":"survey","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":false,"summary":"Offline preset (not AI): survey, all.","detected_language":"en-IN"}},
  {"text":"demo survey north","label":"Demo survey north","language":"en-IN","example":false,"plan":{"mission":"survey","zone":"north","robot_count":1,"robot_selection":"nearest","return_to_origin":false,"summary":"Offline preset (not AI): survey, north.","detected_language":"en-IN"}},
  {"text":"demo survey south","label":"Demo survey south","language":"en-IN","example":false,"plan":{"mission":"survey","zone":"south","robot_count":1,"robot_selection":"nearest","return_to_origin":false,"summary":"Offline preset (not AI): survey, south.","detected_language":"en-IN"}},
  {"text":"demo survey center","label":"Demo survey center","language":"en-IN","example":false,"plan":{"mission":"survey","zone":"center","robot_count":1,"robot_selection":"nearest","return_to_origin":false,"summary":"Offline preset (not AI): survey, center.","detected_language":"en-IN"}},
  {"text":"demo round_trip all","label":"Demo round_trip all","language":"en-IN","example":false,"plan":{"mission":"round_trip","zone":"all","robot_count":2,"robot_selection":"both","return_to_origin":true,"summary":"Offline preset (not AI): round_trip, all.","detected_language":"en-IN"}},
  {"text":"demo round_trip north","label":"Demo round_trip north","language":"en-IN","example":false,"plan":{"mission":"round_trip","zone":"north","robot_count":1,"robot_selection":"nearest","return_to_origin":true,"summary":"Offline preset (not AI): round_trip, north.","detected_language":"en-IN"}},
  {"text":"demo round_trip south","label":"Demo round_trip south","language":"en-IN","example":false,"plan":{"mission":"round_trip","zone":"south","robot_count":1,"robot_selection":"nearest","return_to_origin":true,"summary":"Offline preset (not AI): round_trip, south.","detected_language":"en-IN"}},
  {"text":"demo round_trip center","label":"Demo round_trip center","language":"en-IN","example":false,"plan":{"mission":"round_trip","zone":"center","robot_count":1,"robot_selection":"nearest","return_to_origin":true,"summary":"Offline preset (not AI): round_trip, center.","detected_language":"en-IN"}},
  {"text":"come back","label":"Clarification needed","language":"en-IN","example":false,"plan":{"mission":"none","zone":"all","robot_count":0,"robot_selection":"none","return_to_origin":false,"summary":"Offline preset (not AI): Clarification needed: do you want both robots to return to base, or visit a zone and return to their starting positions?","detected_language":"en-IN"}},
  {"text":"return","label":"Clarification needed","language":"en-IN","example":false,"plan":{"mission":"none","zone":"all","robot_count":0,"robot_selection":"none","return_to_origin":false,"summary":"Offline preset (not AI): Clarification needed: specify whether robots should return to base or perform a round trip to a named zone.","detected_language":"en-IN"}},
  {"text":"go","label":"Clarification needed","language":"en-IN","example":false,"plan":{"mission":"none","zone":"all","robot_count":0,"robot_selection":"none","return_to_origin":false,"summary":"Offline preset (not AI): Clarification needed: please specify a supported destination zone (north, south, center, or all).","detected_language":"en-IN"}}
];
// END GENERATED PRESETS
freeze(PRESET_DATA);
export const EXAMPLES = freeze(PRESET_DATA.filter(p => p.example).map(({text, label, language}) => ({text, label, language})));
const normalized = text => text.normalize('NFC').trim().replace(/[.।]+$/u, '').split(/\s+/u).join(' ').toLowerCase();
const PRESETS = new Map(PRESET_DATA.map(p => [normalized(p.text), p.plan]));
export function parseCommand(text) {
  if (typeof text !== 'string' || !text.trim() || text.length > 4000) throw new Error('Enter a supported preset command (up to 4000 characters).');
  const plan = PRESETS.get(normalized(text));
  if (!plan) throw new Error('Offline presets accept only exact example phrases or fixed demo commands. No keyword guessing; choose an example or use live interpretation.');
  return validatePlan(plan);
}

/** A* matches Python heap ordering (f, g, x, y), including deterministic ties. */
export function astar(start, goal, blocks = WALLS) {
  const blocked = new Set(Array.from(blocks, p => typeof p === 'string' ? p : key(p)));
  blocked.delete(key(start));
  if (blocked.has(key(goal))) return [];
  const queue = [{p: [...start], g: 0, f: 0}];
  const costs = new Map([[key(start), 0]]), parents = new Map();
  while (queue.length) {
    queue.sort((a,b) => a.f-b.f || a.g-b.g || a.p[0]-b.p[0] || a.p[1]-b.p[1]);
    const {p, g} = queue.shift();
    if (costs.get(key(p)) !== g) continue;
    if (equal(p, goal)) {
      const path = [p];
      while (parents.has(key(path[0]))) path.unshift(parents.get(key(path[0])));
      return path;
    }
    for (const [dx,dy] of [[1,0],[0,1],[-1,0],[0,-1]]) {
      const n = [p[0]+dx, p[1]+dy], k = key(n);
      if (n[0]<0 || n[0]>=WIDTH || n[1]<0 || n[1]>=HEIGHT || blocked.has(k)) continue;
      if (g+1 < (costs.get(k) ?? Infinity)) {
        costs.set(k, g+1); parents.set(k, p);
        queue.push({p:n, g:g+1, f:g+1+Math.abs(goal[0]-n[0])+Math.abs(goal[1]-n[1])});
      }
    }
  }
  return [];
}

export class Fleet {
  #robots; #blocks; #events; #seq; #status; #mission; #pending; #estopped;
  #originIds; #paused; #replans; #progress; #stepStart;
  constructor() { this.reset(); }
  reset() {
    this.#blocks = new Set(WALLS.map(key));
    this.#robots = BASES.map((pos, i) => ({id:IDS[i], role:i ? 'Support' : 'Scout', pos:[...pos], origin:[...pos], goal:null, path:[], status:'Standby', phase:'idle', steps:0}));
    this.#events = []; this.#seq = 0; this.#status = 'Ready'; this.#mission = null;
    this.#pending = null; this.#estopped = false; this.#originIds = new Set();
    this.#paused = new Set(); this.#replans = 0; this.#progress = 0; this.#stepStart = 0;
    this.#log('Fleet initialized. Simulation only. Human approval required for movement.');
    return this.snapshot();
  }
  #log(message) {
    this.#events.push({id:++this.#seq, message});
    this.#events = this.#events.slice(-100);
  }
  #guard() { if (this.#estopped) throw new Error('Emergency stop is latched. Reset the simulation before continuing.'); }
  #active() { return this.#robots.filter(r => r.goal && r.phase !== 'done'); }
  #route(robot, goal = robot.goal) {
    const blocks = new Set(this.#blocks);
    for (const peer of this.#robots) if (peer !== robot) blocks.add(key(peer.pos));
    return astar(robot.pos, goal, blocks);
  }
  #select(plan) {
    const selection = plan.robot_selection;
    if (selection === 'none') return [];
    if (selection === 'both') return [...IDS];
    if (selection === 'r1' || selection === 'r2') return [selection.toUpperCase()];
    if (selection === 'active') return plan.mission === 'return_origin' ? IDS.filter(id => this.#originIds.has(id)) : this.#active().map(r => r.id);
    const goal = ZONES[plan.zone];
    // Selection uses terrain-only paths, as in mission.resolve_robot_ids.
    const choices = this.#robots.map(r => ({id:r.id, path:astar(r.pos, goal, this.#blocks), distance:Math.abs(r.pos[0]-goal[0])+Math.abs(r.pos[1]-goal[1])}));
    const reachable = choices.filter(r => r.path.length).sort((a,b) => a.path.length-b.path.length || a.id.localeCompare(b.id));
    return [(reachable[0] ?? choices.sort((a,b) => a.distance-b.distance || a.id.localeCompare(b.id))[0]).id];
  }
  #goal(plan, robot) {
    if (plan.mission === 'return_origin') return robot.origin;
    if (plan.mission === 'return') return BASES[IDS.indexOf(robot.id)];
    return plan.zone === 'all' ? ZONES[robot.id === 'R1' ? 'north' : 'south'] : ZONES[plan.zone];
  }
  preview(input) {
    this.#pending = null;
    this.#guard();
    const plan = validatePlan(input), kind = plan.mission;
    if (kind === 'none') throw new Error(plan.summary);
    if (DESTINATIONS.includes(kind) && this.#status === 'Running') throw new Error('Pause the running mission before previewing a new destination or return.');
    const selected = this.#select(plan);
    if (!selected.length) throw new Error(kind === 'return_origin' ? 'No captured mission origin; approve a destination mission first.' : 'No active robots for this command.');
    if (kind === 'return_origin' && selected.some(id => !this.#originIds.has(id))) throw new Error('A selected robot has no captured origin from the previous mission.');
    if (['pause','resume','replan'].includes(kind) && !this.#active().some(r => selected.includes(r.id))) throw new Error('No active mission for the selected robots.');
    if (kind === 'resume' && this.#status !== 'Blocked' && !selected.some(id => this.#paused.has(id))) throw new Error('No paused or blocked mission to resume.');
    const assignments = DESTINATIONS.includes(kind) ? this.#robots.filter(r => selected.includes(r.id)).map(r => {
      const goal = this.#goal(plan, r);
      return {id:r.id, goal:[...goal], path:this.#route(r, goal)};
    }) : [];
    const details = assignments.length ? assignments.map(a => `${a.id} → (${a.goal.join(', ')})${a.path.length ? '' : ' — currently unreachable'}`).join('; ') : `${kind.replaceAll('_', ' ')}: ${selected.join(', ')}`;
    const stationary = DESTINATIONS.includes(kind) ? IDS.filter(id => !selected.includes(id)) : [];
    const summary = `${details}.${stationary.length ? ` ${stationary.join(', ')} stays stationary.` : ''}${kind === 'round_trip' ? ' Then return each assigned robot to its position captured at approval.' : ''}${kind === 'return_origin' ? ' Captured mission origins, not fixed bases.' : ''}`;
    this.#pending = clone({plan, selected_robots:selected, assignments, summary});
    this.#log(`Preview only; no movement. ${summary}`);
    return clone(this.#pending);
  }
  approve() {
    this.#guard();
    if (arguments.length) throw new Error('Approve takes no plan argument; approve the internally stored preview.');
    if (!this.#pending) throw new Error('No valid preview to approve. Preview the command again.');
    const {plan, selected_robots:selected, assignments} = this.#pending;
    this.#pending = null;
    const kind = plan.mission;
    if (kind === 'hold') return this.hold(plan.robot_selection);
    if (kind === 'pause') return this.#pause(selected);
    if (kind === 'resume') return this.#resume(selected);
    if (kind === 'replan') return this.#replan(selected);
    this.#mission = clone(plan); this.#paused.clear(); this.#progress = 0;
    this.#stepStart = this.#robots.reduce((sum, r) => sum+r.steps, 0);
    if (kind !== 'return_origin') this.#originIds = new Set(selected);
    for (const robot of this.#robots) {
      robot.goal = null; robot.path = []; robot.status = 'Standby'; robot.phase = 'idle';
      const assignment = assignments.find(a => a.id === robot.id);
      if (!assignment) continue;
      if (kind !== 'return_origin') robot.origin = [...robot.pos];
      robot.goal = [...assignment.goal]; robot.path = clone(assignment.path);
      robot.status = 'Assigned'; robot.phase = ['return','return_origin'].includes(kind) ? 'returning' : 'outbound';
    }
    this.#status = 'Running';
    this.#log(`Human-approved ${kind.replaceAll('_', ' ')} started for ${selected.join(', ')}.`);
    return this.snapshot();
  }
  reject() {
    if (this.#pending) this.#log('Preview rejected. No movement authorized.');
    this.#pending = null;
    return this.snapshot();
  }
  #pause(ids) {
    this.#guard();
    const selected = this.#active().filter(r => ids.includes(r.id));
    if (!selected.length) throw new Error('No active mission to pause.');
    this.#pending = null;
    for (const r of selected) { this.#paused.add(r.id); r.status = 'Paused'; }
    this.#status = this.#active().every(r => this.#paused.has(r.id)) ? 'Paused' : 'Running';
    this.#log(`Operator paused ${selected.map(r => r.id).join(', ')}; goals and origins preserved.`);
    return this.snapshot();
  }
  pause() { return this.#pause(IDS); }
  #resume(ids) {
    this.#guard();
    const selected = this.#active().filter(r => ids.includes(r.id));
    if (!selected.length || (this.#status !== 'Blocked' && !selected.some(r => this.#paused.has(r.id)))) throw new Error('No paused or blocked mission to resume.');
    this.#pending = null;
    for (const r of selected) { this.#paused.delete(r.id); r.status = 'Assigned'; }
    this.#status = 'Running'; this.#log(`Operator resumed ${selected.map(r => r.id).join(', ')}.`);
    return this.snapshot();
  }
  resume() { return this.#resume(IDS); }
  hold(selection = 'both') {
    this.#guard();
    const plan = makePlan('hold', 'all', selection), ids = this.#select(plan);
    this.#pending = null;
    for (const r of this.#robots) if (ids.includes(r.id)) {
      r.goal = null; r.path = []; r.phase = 'idle'; r.status = 'Standby'; this.#paused.delete(r.id);
    }
    if (!this.#active().length) this.#status = 'Held';
    else if (this.#active().every(r => this.#paused.has(r.id))) this.#status = 'Paused';
    this.#log(`${ids.join(', ')} holding position; selected assignments cleared.`);
    return this.snapshot();
  }
  estop() {
    this.#pending = null; this.#estopped = true; this.#paused.clear();
    for (const r of this.#robots) { r.goal = null; r.path = []; r.phase = 'idle'; r.status = 'Emergency stop'; }
    this.#status = 'Emergency stop';
    this.#log('EMERGENCY STOP latched. All assignments cleared. Reset required.');
    return this.snapshot();
  }
  #replan(ids) {
    this.#guard();
    const selected = this.#active().filter(r => ids.includes(r.id));
    if (!selected.length) throw new Error('No active mission to replan.');
    this.#pending = null; this.#replans += 1;
    for (const r of selected) {
      r.path = this.#route(r);
      r.status = this.#paused.has(r.id) ? 'Paused' : r.path.length ? 'Assigned' : 'Waiting: blocked';
    }
    if (this.#active().every(r => this.#paused.has(r.id))) this.#status = 'Paused';
    else this.#status = this.#active().some(r => !this.#paused.has(r.id) && this.#route(r).length) ? 'Running' : 'Blocked';
    this.#log('Operator recomputed obstacle-aware A* routes; paused robots stay paused.');
    return this.snapshot();
  }
  replan() { return this.#replan(IDS); }
  #protected() {
    return new Set([...BASES, ...Object.values(ZONES), ...this.#robots.flatMap(r => [r.pos, r.origin, ...(r.goal ? [r.goal] : [])])].map(key));
  }
  #obstacleChanged(message) {
    const invalidated = Boolean(this.#pending);
    this.#pending = null; this.#replans += 1;
    for (const r of this.#robots) r.path = [];
    this.#log(`${message} Routes recompute before movement.${invalidated ? ' Previous preview invalidated; preview again before approval.' : ''}`);
  }
  toggleObstacle(x, y) {
    this.#guard();
    if (!Number.isInteger(x) || !Number.isInteger(y) || x<0 || x>=WIDTH || y<0 || y>=HEIGHT) throw new Error('Choose an integer grid cell inside the map.');
    const cell = [x,y], k = key(cell);
    if (WALLS.some(p => equal(p, cell))) throw new Error('Static walls cannot be removed.');
    if (this.#protected().has(k)) throw new Error('Cannot block a robot, base, zone, mission origin, or current goal.');
    const remove = this.#blocks.has(k);
    if (remove) this.#blocks.delete(k); else this.#blocks.add(k);
    this.#obstacleChanged(`Simulated obstacle ${remove ? 'removed' : 'added'} at (${x}, ${y}).`);
    return this.snapshot();
  }
  blockAhead() {
    this.#guard();
    if (!['Running', 'Paused', 'Blocked'].includes(this.#status) || !this.#active().length) throw new Error('Start a mission before injecting an obstacle ahead.');
    const protectedCells = this.#protected();
    for (const r of this.#active()) {
      for (const cell of this.#route(r).slice(1, -1)) {
        if (!protectedCells.has(key(cell)) && !this.#blocks.has(key(cell))) return this.toggleObstacle(...cell);
      }
    }
    throw new Error('No safe route cell is available for obstacle injection.');
  }
  #arrive(robot) {
    robot.path = [];
    this.#log(`${robot.id} reached (${robot.goal.join(', ')}) — simulated waypoint only.`);
    if (this.#mission.mission === 'round_trip' && robot.phase === 'outbound') {
      robot.goal = [...robot.origin]; robot.phase = 'returning'; robot.status = 'Returning to origin';
      this.#log(`${robot.id} destination visited; returning to captured mission origin (${robot.origin.join(', ')}).`);
    } else { robot.phase = 'done'; robot.status = 'Arrived'; }
  }
  #updateProgress() {
    if (this.#status === 'Completed') { this.#progress = 100; return; }
    const distance = (start, goal) => {
      const path = astar(start, goal, this.#blocks);
      return path.length ? path.length-1 : Math.max(1, Math.abs(start[0]-goal[0])+Math.abs(start[1]-goal[1]));
    };
    let remaining = 0;
    for (const r of this.#active()) {
      remaining += distance(r.pos, r.goal);
      if (this.#mission.mission === 'round_trip' && r.phase === 'outbound') remaining += distance(r.goal, r.origin);
    }
    const spent = this.#robots.reduce((sum, r) => sum+r.steps, 0)-this.#stepStart;
    this.#progress = Math.min(99, Math.max(0, Math.round(100*spent/Math.max(1, spent+remaining))));
  }
  tick() {
    if (this.#status !== 'Running' || this.#estopped) return this.snapshot();
    // Every executable tick invalidates control previews as well as pinned coordinates.
    if (this.#pending) { this.#pending = null; this.#log('Fleet advanced; previous preview invalidated. Preview again before approval.'); }
    let advanced = false;
    for (const r of this.#robots) {
      if (!r.goal || r.phase === 'done' || this.#paused.has(r.id)) continue;
      if (equal(r.pos, r.goal)) { this.#arrive(r); advanced = true; continue; }
      const path = this.#route(r); r.path = path;
      if (path.length < 2) { r.status = 'Waiting: blocked'; continue; }
      // Sequential occupancy reservation prevents both collisions and edge swaps.
      r.pos = [...path[1]]; r.path = path.slice(1); r.steps += 1; r.status = 'Moving'; advanced = true;
      if (equal(r.pos, r.goal)) this.#arrive(r);
    }
    const pending = this.#active();
    if (!pending.length) {
      this.#status = 'Completed';
      this.#log(this.#mission.mission === 'round_trip' ? 'Round trip completed for remaining assigned robots: destinations visited and captured origins reached.' : 'Mission completed. All remaining assigned waypoints reached.');
    } else if (pending.every(r => this.#paused.has(r.id))) this.#status = 'Paused';
    else if (!advanced) { this.#status = 'Blocked'; this.#log('No collision-free movement; fleet stopped. Remove obstacles, then resume or replan.'); }
    this.#updateProgress();
    return this.snapshot();
  }
  snapshot() {
    const cells = keys => [...keys].map(k => k.split(',').map(Number)).sort((a,b) => a[0]-b[0] || a[1]-b[1]);
    const fixed = new Set(WALLS.map(key));
    return clone({width:WIDTH, height:HEIGHT, blocks:cells(this.#blocks), walls:cells(this.#blocks), static_walls:WALLS,
      dynamic_obstacles:cells([...this.#blocks].filter(k => !fixed.has(k))), bases:BASES, zones:ZONES,
      status:this.#status, robots:this.#robots, events:this.#events, replans:this.#replans,
      progress:this.#progress, pending:this.#pending, estopped:this.#estopped, mission:this.#mission});
  }
}
