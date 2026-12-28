"""Replies to everyday chat that is not a health question: "who are you", "are you a doctor", "ok", "I am sick"...
Every pattern must match the WHOLE message, so "I am sick with fever" is still handled as a symptom."""
import re
from .matcher import normalize

_YOU = r"(?:you|u|ya)"
_END = r"(?: (?:please|bro|sir|madam|mam|dear|bot|then|now|exactly|actually|really|medassist|ai))*"
_PATTERNS = [(name, re.compile("(?:" + rx + ")" + _END)) for name, rx in (
    ("greeting", r"h+i+|h+e+y+|hell+o+|hlo|helo|hai|yo|good (?:morning|afternoon|evening)|gm|namaste|namaskara|namaskar|vanakkam"),
    ("who", r"(?:hi |hello |hey )?(?:who|what|hu) (?:are|r|is) (?:" + _YOU + r"|this|medassist(?: ai)?)|who (?:is )?(?:this|there)|(?:what is|whats|what|tell me|may i know) " + r"(?:your|ur) name"
            r"|(?:tell me |tell )?(?:about|introduce) (?:yourself|you|u|urself)|your name|(?:are|r) " + _YOU + r" (?:an? )?(?:ai|bot|chatbot|robot|machine|human|person|real|a real person)"
            r"|(?:ನೀವು|ನೀನು) ಯಾರು|ನಿಮ್ಮ ಹೆಸರು(?: ಏನು| ಏನಿದೆ)?|ನಿನ್ನ ಹೆಸರು(?: ಏನು)?|(?:आप|तुम|तू) कौन (?:हैं|हो|है)|(?:आपका|तुम्हारा) नाम(?: क्या है)?"
            r"|(?:aap|tum) kaun (?:ho|hai|hain)|(?:aapka|tumhara) naam kya hai|n(?:ee|i)vu yaa?ru|nimma hesaru(?: enu)?"),
    ("doctor", r"(?:are|r) " + _YOU + r" (?:an? )?(?:real )?(?:doctor|dr|nurse|physician)|(?:ನೀವು) (?:ಡಾಕ್ಟರ್|ವೈದ್ಯರಾ|ವೈದ್ಯರೇ)|(?:क्या )?आप (?:डॉक्टर|डाक्टर) हैं"),
    ("maker", r"who (?:made|created|built|developed|designed|invented) (?:" + _YOU + r"|this|this app|medassist)|who is your (?:creator|developer|owner|maker)|ನಿಮ್ಮನ್ನು ಯಾರು (?:ಮಾಡಿದರು|ತಯಾರಿಸಿದರು)|(?:आपको|तुम्हें) किसने बनाया"),
    ("can", r"help|help me|i need help|(?:how|what) can " + _YOU + r" (?:help(?: me)?|do(?: for me)?)|what do " + _YOU + r" do|can " + _YOU + r" help(?: me)?|how (?:do|to) i? ?use (?:this|" + _YOU + r")(?: app)?"
            r"|ಸಹಾಯ(?: ಮಾಡಿ)?|ನೀವು ಏನು ಮಾಡಬಹುದು|मदद(?: करो| करें| चाहिए)?|आप क्या कर सकते हैं"),
    ("sick", r"(?:i am|im|i m|i feel|i am feeling|im feeling|feeling|my (?:mother|father|mom|dad|child|son|daughter|friend) is)? ?(?:not (?:feeling )?(?:well|good|ok|okay|fine)|sick|ill|unwell|feeling (?:sick|ill|unwell|bad))"
             r"|i dont feel (?:well|good)|ನನಗೆ ಹುಷಾರಿಲ್ಲ|ಹುಷಾರಿಲ್ಲ|(?:मेरी )?तबीयत (?:ठीक नहीं|खराब)(?: है)?|मैं बीमार हूँ|मैं बीमार हूं"),
    ("pain", r"(?:i have |i am having |im having |i am in |im in |having |i got |i had |severe |some |a lot of |too much |much )*pains?|it (?:is paining|hurts)|ನೋವು(?: ಇದೆ)?|ನನಗೆ ನೋವು ಇದೆ|(?:मुझे )?दर्द(?: है| हो रहा है)?"),
    ("dontknow", r"(?:i )?(?:dont|do not|not) (?:know|remember|sure)(?: exactly)?|(?:i am |im )?not sure|no idea|ಗೊತ್ತಿಲ್ಲ|पता नहीं|मालूम नहीं|gottilla|pata nahi"),
    ("better", r"(?:i am |im |i feel |it is |its |feeling |getting |now |much |a little |little |ok |okay )*(?:better|improving|cured|reduced|gone)(?: now)?|ಈಗ ಪರವಾಗಿಲ್ಲ|ಕಡಿಮೆಯಾಗಿದೆ|अब ठीक है|अब ठीक हूँ"),
    ("nomore", r"no (?:fever|cough|cold|vomiting|headache|swelling|rash|injury|chest pain|breathing (?:problem|difficulty|issue)s?)|(?:no|there are no|i have no) other (?:symptoms?|problems?|issues?)|nothing else|nothing|none|only (?:this|that)|thats (?:all|it)|no more|ಬೇರೆ ಏನೂ ಇಲ್ಲ|और कुछ नहीं"),
    ("night", r"good ?night|gn|ಶುಭ ರಾತ್ರಿ|शुभ रात्रि"),
    ("ok", r"o+k+(?:ay|ey|ie)?|k|kk|fine|alright|all right|cool|great|nice|good|super|got it|understood|i see|hmm+|ಸರಿ|ಆಯ್ತು|ठीक है|अच्छा"),
    ("yesno", r"yes|yeah|yep|ya|yup|no|nope|nah|not now|ಹೌದು|ಇಲ್ಲ|हाँ|हां|नहीं"),
)]


def small_talk(text):
    """Name of the small-talk type, or "" when the message is something else."""
    n = normalize(text)
    return next((name for name, rx in _PATTERNS if rx.fullmatch(n)), "")


SMALL_TALK = {
    "who": {
        "en": "I am MedAssist AI, a health information chatbot. I am a computer program, not a doctor. Tell me your symptoms (for example, 'my legs are paining from 2 days'), or ask about a disease, a medicine or prevention. I can reply in English, Kannada and Hindi.",
        "kn": "ನಾನು MedAssist AI, ಆರೋಗ್ಯ ಮಾಹಿತಿ ನೀಡುವ ಚಾಟ್‌ಬಾಟ್. ನಾನು ಕಂಪ್ಯೂಟರ್ ಪ್ರೋಗ್ರಾಂ, ವೈದ್ಯನಲ್ಲ. ನಿಮ್ಮ ಲಕ್ಷಣಗಳನ್ನು ತಿಳಿಸಿ, ಅಥವಾ ರೋಗ, ಔಷಧಿ ಅಥವಾ ತಡೆಗಟ್ಟುವಿಕೆ ಬಗ್ಗೆ ಕೇಳಿ. ನಾನು ಇಂಗ್ಲಿಷ್, ಕನ್ನಡ ಮತ್ತು ಹಿಂದಿಯಲ್ಲಿ ಉತ್ತರಿಸುತ್ತೇನೆ.",
        "hi": "मैं MedAssist AI हूँ, स्वास्थ्य जानकारी देने वाला चैटबॉट। मैं कंप्यूटर प्रोग्राम हूँ, डॉक्टर नहीं। अपने लक्षण बताएँ, या बीमारी, दवा या बचाव के बारे में पूछें। मैं अंग्रेज़ी, कन्नड़ और हिंदी में जवाब देता हूँ।"},
    "doctor": {
        "en": "No, I am not a doctor. I am a chatbot that shares general health information. I cannot diagnose or prescribe, so please see a doctor for that. In an emergency, call 112.",
        "kn": "ಇಲ್ಲ, ನಾನು ವೈದ್ಯನಲ್ಲ. ನಾನು ಸಾಮಾನ್ಯ ಆರೋಗ್ಯ ಮಾಹಿತಿ ನೀಡುವ ಚಾಟ್‌ಬಾಟ್. ರೋಗನಿರ್ಣಯ ಮಾಡಲು ಅಥವಾ ಔಷಧಿ ಬರೆಯಲು ನನಗೆ ಸಾಧ್ಯವಿಲ್ಲ; ಅದಕ್ಕಾಗಿ ವೈದ್ಯರನ್ನು ಕಾಣಿ. ತುರ್ತು ಪರಿಸ್ಥಿತಿಯಲ್ಲಿ 112 ಗೆ ಕರೆ ಮಾಡಿ.",
        "hi": "नहीं, मैं डॉक्टर नहीं हूँ। मैं सामान्य स्वास्थ्य जानकारी देने वाला चैटबॉट हूँ। मैं निदान नहीं कर सकता और दवा नहीं लिख सकता; इसके लिए डॉक्टर से मिलें। आपात स्थिति में 112 पर कॉल करें।"},
    "maker": {
        "en": "I am MedAssist AI, a student project built with Python and Flask. I give general health information, not a diagnosis.",
        "kn": "ನಾನು MedAssist AI, Python ಮತ್ತು Flask ಬಳಸಿ ನಿರ್ಮಿಸಿದ ವಿದ್ಯಾರ್ಥಿ ಯೋಜನೆ. ನಾನು ಸಾಮಾನ್ಯ ಆರೋಗ್ಯ ಮಾಹಿತಿ ನೀಡುತ್ತೇನೆ, ರೋಗನಿರ್ಣಯವಲ್ಲ.",
        "hi": "मैं MedAssist AI हूँ, Python और Flask से बना एक छात्र प्रोजेक्ट। मैं सामान्य स्वास्थ्य जानकारी देता हूँ, निदान नहीं।"},
    "can": {
        "en": "I can help you with:\n• Symptoms and general precautions\n• Information about diseases\n• Medicine safety\n• Prevention tips\n• Emergency numbers and nearby hospitals\n\nTry: 'I have fever for 2 days' or 'what is dengue'.",
        "kn": "ನಾನು ಸಹಾಯ ಮಾಡಬಹುದಾದ ವಿಷಯಗಳು:\n• ಲಕ್ಷಣಗಳು ಮತ್ತು ಸಾಮಾನ್ಯ ಮುನ್ನೆಚ್ಚರಿಕೆಗಳು\n• ರೋಗಗಳ ಮಾಹಿತಿ\n• ಔಷಧಿ ಸುರಕ್ಷತೆ\n• ತಡೆಗಟ್ಟುವಿಕೆ\n• ತುರ್ತು ಸಂಖ್ಯೆಗಳು ಮತ್ತು ಹತ್ತಿರದ ಆಸ್ಪತ್ರೆಗಳು\n\nಉದಾಹರಣೆ: 'ನನಗೆ ಎರಡು ದಿನದಿಂದ ಜ್ವರ ಇದೆ'.",
        "hi": "मैं इनमें मदद कर सकता हूँ:\n• लक्षण और सामान्य सावधानियाँ\n• बीमारियों की जानकारी\n• दवा सुरक्षा\n• बचाव के उपाय\n• आपातकालीन नंबर और नज़दीकी अस्पताल\n\nउदाहरण: 'मुझे दो दिन से बुखार है'।"},
    "sick": {
        "en": "I'm sorry to hear that. What symptoms are there, and since when? For example: fever, cough, vomiting, or pain in some part of the body. If there is chest pain, trouble breathing or fainting, call 112 now.",
        "kn": "ಇದನ್ನು ಕೇಳಿ ಬೇಸರವಾಯಿತು. ಯಾವ ಲಕ್ಷಣಗಳಿವೆ ಮತ್ತು ಯಾವಾಗಿನಿಂದ? ಉದಾಹರಣೆಗೆ: ಜ್ವರ, ಕೆಮ್ಮು, ವಾಂತಿ ಅಥವಾ ದೇಹದ ಯಾವುದಾದರೂ ಭಾಗದಲ್ಲಿ ನೋವು. ಎದೆ ನೋವು, ಉಸಿರಾಟದ ತೊಂದರೆ ಅಥವಾ ಮೂರ್ಛೆ ಇದ್ದರೆ ಈಗಲೇ 112 ಗೆ ಕರೆ ಮಾಡಿ.",
        "hi": "यह सुनकर दुख हुआ। क्या लक्षण हैं और कब से? जैसे: बुखार, खाँसी, उल्टी या शरीर के किसी हिस्से में दर्द। सीने में दर्द, साँस लेने में दिक्कत या बेहोशी हो तो अभी 112 पर कॉल करें।"},
    "pain": {
        "en": "Where is the pain, and since when? For example: 'my legs are paining from 2 days' or 'stomach pain since morning'. If the pain is in your chest, or it is sudden and very severe, call 112 now.",
        "kn": "ನೋವು ಎಲ್ಲಿದೆ ಮತ್ತು ಯಾವಾಗಿನಿಂದ? ಉದಾಹರಣೆ: 'ಎರಡು ದಿನದಿಂದ ಕಾಲು ನೋವು'. ಎದೆಯಲ್ಲಿ ನೋವಿದ್ದರೆ, ಅಥವಾ ಇದ್ದಕ್ಕಿದ್ದಂತೆ ತುಂಬಾ ತೀವ್ರ ನೋವು ಬಂದಿದ್ದರೆ ಈಗಲೇ 112 ಗೆ ಕರೆ ಮಾಡಿ.",
        "hi": "दर्द कहाँ है और कब से? जैसे: 'दो दिन से पैर में दर्द'। दर्द सीने में हो, या अचानक और बहुत तेज़ हो तो अभी 112 पर कॉल करें।"},
    "dontknow": {
        "en": "That's okay. If it has lasted more than 2 or 3 days, or is getting worse, please see a doctor. If there is chest pain, trouble breathing, fainting or confusion, call 112 now.",
        "kn": "ಪರವಾಗಿಲ್ಲ. 2-3 ದಿನಕ್ಕಿಂತ ಹೆಚ್ಚು ಇದ್ದರೆ ಅಥವಾ ಹೆಚ್ಚಾಗುತ್ತಿದ್ದರೆ ವೈದ್ಯರನ್ನು ಕಾಣಿ. ಎದೆ ನೋವು, ಉಸಿರಾಟದ ತೊಂದರೆ, ಮೂರ್ಛೆ ಅಥವಾ ಗೊಂದಲ ಇದ್ದರೆ ಈಗಲೇ 112 ಗೆ ಕರೆ ಮಾಡಿ.",
        "hi": "कोई बात नहीं। 2-3 दिन से ज़्यादा हो गया हो या बढ़ रहा हो तो डॉक्टर से मिलें। सीने में दर्द, साँस लेने में दिक्कत, बेहोशी या भ्रम हो तो अभी 112 पर कॉल करें।"},
    "better": {"en": "Glad to hear that! Keep resting and drink enough fluids. If it comes back or gets worse, please see a doctor.", "kn": "ಕೇಳಿ ಸಂತೋಷವಾಯಿತು! ವಿಶ್ರಾಂತಿ ಮುಂದುವರಿಸಿ ಮತ್ತು ಸಾಕಷ್ಟು ದ್ರವ ಕುಡಿಯಿರಿ. ಮತ್ತೆ ಬಂದರೆ ಅಥವಾ ಹೆಚ್ಚಾದರೆ ವೈದ್ಯರನ್ನು ಕಾಣಿ.", "hi": "यह जानकर अच्छा लगा! आराम करते रहें और पर्याप्त तरल पिएँ। फिर से हो या बढ़ जाए तो डॉक्टर से मिलें।"},
    "nomore": {
        "en": "Okay, noted. Follow the precautions above, and see a doctor if it gets worse or does not improve in 2 or 3 days.",
        "kn": "ಸರಿ, ಗಮನಿಸಿದ್ದೇನೆ. ಮೇಲಿನ ಮುನ್ನೆಚ್ಚರಿಕೆಗಳನ್ನು ಪಾಲಿಸಿ. ಹೆಚ್ಚಾದರೆ ಅಥವಾ 2-3 ದಿನಗಳಲ್ಲಿ ಕಡಿಮೆಯಾಗದಿದ್ದರೆ ವೈದ್ಯರನ್ನು ಕಾಣಿ.",
        "hi": "ठीक है। ऊपर दी गई सावधानियाँ अपनाएँ। बढ़ जाए या 2-3 दिन में आराम न मिले तो डॉक्टर से मिलें।"},
    "night": {"en": "Good night! Take care and rest well.", "kn": "ಶುಭ ರಾತ್ರಿ! ಆರೋಗ್ಯ ನೋಡಿಕೊಳ್ಳಿ.", "hi": "शुभ रात्रि! अपना ध्यान रखें।"},
    "ok": {"en": "Okay. If you have any other symptom or health question, tell me.", "kn": "ಸರಿ. ಬೇರೆ ಯಾವುದೇ ಲಕ್ಷಣ ಅಥವಾ ಆರೋಗ್ಯದ ಪ್ರಶ್ನೆ ಇದ್ದರೆ ತಿಳಿಸಿ.", "hi": "ठीक है। कोई और लक्षण या स्वास्थ्य से जुड़ा सवाल हो तो बताएँ।"},
    "yesno": {"en": "Please tell me a little more in words, for example 'yes, I have chest pain' or 'no fever, only cough'.", "kn": "ದಯವಿಟ್ಟು ಸ್ವಲ್ಪ ವಿವರವಾಗಿ ತಿಳಿಸಿ. ಉದಾಹರಣೆ: 'ಹೌದು, ಎದೆ ನೋವು ಇದೆ' ಅಥವಾ 'ಜ್ವರ ಇಲ್ಲ, ಕೆಮ್ಮು ಮಾತ್ರ'.", "hi": "कृपया थोड़ा और बताएँ, जैसे 'हाँ, सीने में दर्द है' या 'बुखार नहीं, सिर्फ खाँसी'।"},
}
