"""Emergency card (tap-to-call numbers + condition hint) and nearby-hospital search on OpenStreetMap.

Numbers and hints live in data/medassist_emergency_contacts.csv and data/medassist_emergency_hints.csv:
add or edit a row and restart, no Python change needed.
The numbers never depend on the network. The user's location is used for one search and is never stored.
"""
import csv
import json
import math
import re
import time
import urllib.parse
import urllib.request
from .matcher import normalize, is_negated

# Used if the CSV file is missing, so the card can never be empty.
DEFAULT_CONTACTS = [
    {"number": "112", "label_en": "Emergency Response Support System (ERSS)"},
    {"number": "108", "label_en": "Ambulance"},
    {"number": "102", "label_en": "Mother and child transport"},
]

TEXT = {
    "en": {
        "title": "Emergency help", "title_info": "Emergency numbers",
        "note_info": "Call now if the symptoms are severe or any warning sign appears.",
        "ask_signs": "Do you have any of these now? Tap it:",
        "call": "Call", "find": "Find nearby hospitals", "again": "Update my location",
        "locating": "Please allow location access...", "searching": "Searching hospitals near you...",
        "denied": "Location access was not allowed. Allow location for this site in your browser settings and try again, or search on the map. Call the emergency number now.",
        "no_location": "Your location could not be found. Turn on location (GPS) and try again. Call the emergency number now.",
        "insecure": "The browser gives location only on https:// or localhost. Start the app with run_mobile.py to use it on a phone.",
        "failed": "The map service is busy or offline. Call the emergency number now.",
        "none": "No hospital was found on the map within {km} km. Call the emergency number now.",
        "found": "Nearest hospitals (straight-line distance)",
        "caution": "From OpenStreetMap. Not confirmed emergency departments; call the hospital before you go if you can.",
        "rough": "Your device gave only a rough location (about {km} km), so distances may be wrong.",
        "directions": "Directions", "manual": "Search on Google Maps", "unnamed": "Hospital (name not on map)",
        "emergency": "Emergency dept. listed", "away": "km away",
        "pc_scan": "Scan with your phone camera. The dial pad opens with this number.",
        "pc_dial": "Or dial this number on any phone:",
        "copy": "Copy number",
        "copied": "Copied",
        "pc_app": "Call from this computer",
        "pc_note": "A computer needs a linked phone or calling app, and such apps may not reach emergency numbers. Use a phone if you can.",
        "close": "Close",
    },
    "kn": {
        "title": "ತುರ್ತು ಸಹಾಯ", "title_info": "ತುರ್ತು ಸಂಖ್ಯೆಗಳು",
        "note_info": "ಲಕ್ಷಣಗಳು ತೀವ್ರವಾಗಿದ್ದರೆ ಅಥವಾ ಯಾವುದೇ ಎಚ್ಚರಿಕೆ ಲಕ್ಷಣ ಕಂಡರೆ ಈಗಲೇ ಕರೆ ಮಾಡಿ.",
        "ask_signs": "ಈಗ ಇವುಗಳಲ್ಲಿ ಯಾವುದಾದರೂ ಇದೆಯೇ? ಅದನ್ನು ಒತ್ತಿ:",
        "call": "ಕರೆ", "find": "ಹತ್ತಿರದ ಆಸ್ಪತ್ರೆಗಳನ್ನು ಹುಡುಕಿ", "again": "ನನ್ನ ಸ್ಥಳವನ್ನು ನವೀಕರಿಸಿ",
        "locating": "ದಯವಿಟ್ಟು ಸ್ಥಳ ಪ್ರವೇಶಕ್ಕೆ ಅನುಮತಿ ನೀಡಿ...", "searching": "ನಿಮ್ಮ ಹತ್ತಿರದ ಆಸ್ಪತ್ರೆಗಳನ್ನು ಹುಡುಕಲಾಗುತ್ತಿದೆ...",
        "denied": "ಸ್ಥಳ ಪ್ರವೇಶಕ್ಕೆ ಅನುಮತಿ ಸಿಗಲಿಲ್ಲ. ಬ್ರೌಸರ್ ಸೆಟ್ಟಿಂಗ್‌ಗಳಲ್ಲಿ ಅನುಮತಿ ನೀಡಿ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ, ಅಥವಾ ನಕ್ಷೆಯಲ್ಲಿ ಹುಡುಕಿ. ಈಗಲೇ ತುರ್ತು ಸಂಖ್ಯೆಗೆ ಕರೆ ಮಾಡಿ.",
        "no_location": "ನಿಮ್ಮ ಸ್ಥಳ ಸಿಗಲಿಲ್ಲ. ಲೊಕೇಶನ್ (GPS) ಆನ್ ಮಾಡಿ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ. ಈಗಲೇ ತುರ್ತು ಸಂಖ್ಯೆಗೆ ಕರೆ ಮಾಡಿ.",
        "insecure": "ಬ್ರೌಸರ್ https:// ಅಥವಾ localhost ನಲ್ಲಿ ಮಾತ್ರ ಸ್ಥಳವನ್ನು ನೀಡುತ್ತದೆ. ಫೋನ್‌ನಲ್ಲಿ ಬಳಸಲು run_mobile.py ಮೂಲಕ ಆ್ಯಪ್ ಪ್ರಾರಂಭಿಸಿ.",
        "failed": "ನಕ್ಷೆ ಸೇವೆ ಕಾರ್ಯನಿರತವಾಗಿದೆ ಅಥವಾ ಆಫ್‌ಲೈನ್ ಆಗಿದೆ. ಈಗಲೇ ತುರ್ತು ಸಂಖ್ಯೆಗೆ ಕರೆ ಮಾಡಿ.",
        "none": "{km} ಕಿ.ಮೀ ಒಳಗೆ ನಕ್ಷೆಯಲ್ಲಿ ಆಸ್ಪತ್ರೆ ಸಿಗಲಿಲ್ಲ. ಈಗಲೇ ತುರ್ತು ಸಂಖ್ಯೆಗೆ ಕರೆ ಮಾಡಿ.",
        "found": "ಹತ್ತಿರದ ಆಸ್ಪತ್ರೆಗಳು (ನೇರ ದೂರ)",
        "caution": "OpenStreetMap ಮಾಹಿತಿ. ಇವು ದೃಢೀಕೃತ ತುರ್ತು ವಿಭಾಗಗಳಲ್ಲ; ಸಾಧ್ಯವಾದರೆ ಹೋಗುವ ಮೊದಲು ಆಸ್ಪತ್ರೆಗೆ ಕರೆ ಮಾಡಿ.",
        "rough": "ನಿಮ್ಮ ಸಾಧನ ಅಂದಾಜು ಸ್ಥಳವನ್ನು ಮಾತ್ರ ನೀಡಿದೆ (ಸುಮಾರು {km} ಕಿ.ಮೀ), ಆದ್ದರಿಂದ ದೂರ ತಪ್ಪಾಗಿರಬಹುದು.",
        "directions": "ದಾರಿ", "manual": "Google Maps ನಲ್ಲಿ ಹುಡುಕಿ", "unnamed": "ಆಸ್ಪತ್ರೆ (ನಕ್ಷೆಯಲ್ಲಿ ಹೆಸರಿಲ್ಲ)",
        "emergency": "ತುರ್ತು ವಿಭಾಗ ನಮೂದಿಸಲಾಗಿದೆ", "away": "ಕಿ.ಮೀ ದೂರ",
        "pc_scan": "ನಿಮ್ಮ ಫೋನ್ ಕ್ಯಾಮೆರಾದಿಂದ ಸ್ಕ್ಯಾನ್ ಮಾಡಿ. ಈ ಸಂಖ್ಯೆಯೊಂದಿಗೆ ಡಯಲ್ ಪ್ಯಾಡ್ ತೆರೆಯುತ್ತದೆ.",
        "pc_dial": "ಅಥವಾ ಯಾವುದೇ ಫೋನ್‌ನಿಂದ ಈ ಸಂಖ್ಯೆಗೆ ಕರೆ ಮಾಡಿ:",
        "copy": "ಸಂಖ್ಯೆ ನಕಲಿಸಿ",
        "copied": "ನಕಲಿಸಲಾಗಿದೆ",
        "pc_app": "ಈ ಕಂಪ್ಯೂಟರ್‌ನಿಂದ ಕರೆ ಮಾಡಿ",
        "pc_note": "ಕಂಪ್ಯೂಟರ್‌ನಿಂದ ಕರೆ ಮಾಡಲು ಫೋನ್ ಜೋಡಣೆ ಅಥವಾ ಕರೆ ಆ್ಯಪ್ ಬೇಕು; ಅವು ತುರ್ತು ಸಂಖ್ಯೆಗಳನ್ನು ತಲುಪದೇ ಇರಬಹುದು. ಸಾಧ್ಯವಾದರೆ ಫೋನ್ ಬಳಸಿ.",
        "close": "ಮುಚ್ಚಿ",
    },
    "hi": {
        "title": "आपातकालीन सहायता", "title_info": "आपातकालीन नंबर",
        "note_info": "लक्षण गंभीर हों या कोई चेतावनी संकेत दिखे तो अभी कॉल करें।",
        "ask_signs": "क्या अभी इनमें से कुछ है? उस पर दबाएँ:",
        "call": "कॉल करें", "find": "नज़दीकी अस्पताल खोजें", "again": "मेरा स्थान अपडेट करें",
        "locating": "कृपया स्थान की अनुमति दें...", "searching": "आपके पास के अस्पताल खोजे जा रहे हैं...",
        "denied": "स्थान की अनुमति नहीं मिली। ब्राउज़र सेटिंग में अनुमति देकर फिर कोशिश करें, या नक्शे पर खोजें। अभी आपातकालीन नंबर पर कॉल करें।",
        "no_location": "आपका स्थान नहीं मिला। लोकेशन (GPS) चालू करके फिर कोशिश करें। अभी आपातकालीन नंबर पर कॉल करें।",
        "insecure": "ब्राउज़र केवल https:// या localhost पर स्थान देता है। फ़ोन पर इस्तेमाल के लिए run_mobile.py से ऐप शुरू करें।",
        "failed": "नक्शा सेवा व्यस्त या ऑफ़लाइन है। अभी आपातकालीन नंबर पर कॉल करें।",
        "none": "{km} किमी के भीतर नक्शे पर कोई अस्पताल नहीं मिला। अभी आपातकालीन नंबर पर कॉल करें।",
        "found": "नज़दीकी अस्पताल (सीधी दूरी)",
        "caution": "OpenStreetMap से। ये पुष्ट आपातकालीन विभाग नहीं हैं; हो सके तो जाने से पहले अस्पताल को कॉल करें।",
        "rough": "आपके डिवाइस ने केवल अनुमानित स्थान दिया है (लगभग {km} किमी), इसलिए दूरी गलत हो सकती है।",
        "directions": "रास्ता", "manual": "Google Maps पर खोजें", "unnamed": "अस्पताल (नक्शे पर नाम नहीं)",
        "emergency": "आपातकालीन विभाग दर्ज है", "away": "किमी दूर",
        "pc_scan": "अपने फ़ोन के कैमरे से स्कैन करें। इस नंबर के साथ डायल पैड खुलेगा।",
        "pc_dial": "या किसी भी फ़ोन से यह नंबर डायल करें:",
        "copy": "नंबर कॉपी करें",
        "copied": "कॉपी हो गया",
        "pc_app": "इस कंप्यूटर से कॉल करें",
        "pc_note": "कंप्यूटर से कॉल के लिए जुड़ा हुआ फ़ोन या कॉलिंग ऐप चाहिए, और ऐसे ऐप आपातकालीन नंबर तक शायद न पहुँचें। हो सके तो फ़ोन इस्तेमाल करें।",
        "close": "बंद करें",
    },
}


def _read_csv(path):
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


def _mentions(norm_text, keyword):
    """True if keyword is in the text and is not negated ("no chest pain")."""
    k = normalize(keyword)
    if not k:
        return False
    if not k.isascii():
        return k in norm_text
    tokens, words = norm_text.split(), k.split()
    return any(tokens[i:i + len(words)] == words and not is_negated(tokens, i) for i in range(len(tokens)))


# Emergency words the user denies ("no chest pain", "ಎದೆ ನೋವು ಇಲ್ಲ") or that are clearly in the past are removed
# before the emergency check. Only these words are removed, so "no appetite" or "not breathing" is untouched.
_EN = (r"(?:breathing (?:problems?|difficult(?:y|ies)|trouble|issues?)|(?:trouble|difficulty|problems?) (?:in )?breathing"
       r"|shortness of breath|breathlessness|(?:chest|heart) (?:pains?|pressure|tightness|discomfort|heaviness)|pains? in (?:my |the |his |her )?(?:left |right )?(?:chest|heart)|fits|fainting(?: episodes?)?|seizures?"
       r"|convulsions?|(?:severe |heavy )?bleeding|heart attacks?|strokes?|sepsis|suicidal (?:thoughts?|feelings?))")
_KN = r"(?:ಉಸಿರಾಟದ ತೊಂದರೆ|ಉಸಿರಾಟದ ಸಮಸ್ಯೆ|ಎದೆ ?ನೋವು|ಹೃದಯ ನೋವು|ಮೂರ್ಛೆ|ಹೃದಯಾಘಾತ|ಪಾರ್ಶ್ವವಾಯು)"
_HI = r"(?:(?:सांस|साँस) लेने में (?:दिक्कत|कठिनाई|तकलीफ)|(?:सीने|छाती|दिल) में दर्द|(?:सांस|साँस) की दिक्कत|बेहोशी|दौरा|दिल का दौरा)"
_DENIED = [re.compile(x, re.I) for x in (
    r"\b(?:no|without|never had|(?:don'?t|do not|does not|doesn'?t|did not|didn'?t) (?:have|feel)|not having|not getting|not feeling|no longer have)\s+"
    r"(?:any |a |an |the )?(?:severe |serious |more )?(?:signs? of |(?:family )?history of )?" + _EN + r"(?:\s+(?:or|nor)\s+(?:any )?" + _EN + r")*(?!\s+(?:like (?:this|that)|this|that|so)\b)",
    r"\b(?:family )?history of (?:a )?" + _EN,
    r"\b(?:died|passed away|dead) (?:of|from|due to) (?:a )?" + _EN,
    r"\bhad (?:a |an )?(?:heart attack|stroke|seizure)s?\b[^.,;]{0,25}\b(?:years?|months?) (?:ago|back)",
    r"\b" + _EN + r"[^.;]{0,30}\b(?:years?|months?) ago\b[^.;]{0,15}\b(?:none|not|never)\b[^.;]{0,10}\b(?:recently|now|since|anymore)",
    r"\bfainted\b[^.;]{0,25}\b(?:years?|months?) (?:ago|back)",
    _KN + r"\s+ಇಲ್ಲ(?=\s|[.,!]|$)",
    _HI + r"\s+नहीं\s*(?=है|हैं|था|थी|हो रह|[।.,!]|$)")]


def drop_denied(text):
    text = str(text).replace("\u2019", "'")
    for rx in _DENIED:
        text = rx.sub(" ", text)
    return _add_plain_words(text)


# Flexible wordings: "I feel pain in my left chest", "he is not opening his eyes". When one matches, the plain phrase the
# rest of the app knows ("chest pain") is added to the text. _GAP allows a few words between, but not another clause.
_GAP = r"(?:\s+(?!(?:no|not|but|and|or|without|dont|isnt)\b)\S+){0,6}?\s+"
_HURT = r"(?:pain\w*|hurt\w*|ach(?:e|es|ing)|squeez\w*|tight\w*|crush\w*|stabbing)"
_PERSON = r"(?:my|his|her|the|their|a|an)"
_FLEXIBLE = [(re.compile(x), plain) for x, plain in (
    (r"\b(?:chest|heart)" + _GAP + _HURT + r"\b", "chest pain"),
    (r"\b" + _HURT + _GAP + r"(?:chest|heart)\b(?! (?:rate|beat))", "chest pain"),
    (r"\b(?:chest|heart) is \w+ and " + _HURT + r"\b", "chest pain"),
    (r"(?:ಎದೆ|ಹೃದಯ)\S*(?:\s+(?!ಇಲ್ಲ)\S+){0,3}?\s+ನೋ", "chest pain"),
    (r"(?:छाती|सीने|दिल)(?:\s+(?!नहीं)\S+){0,3}?\s+(?:दर्द|दबाव|जकड़न)(?!\s+नहीं\s*(?:है|हैं|$))", "chest pain"),
    (r"\b(?:cannot|cant|can not|unable|not able|struggling|hard|difficult|difficulty|trouble|problem)" + _GAP + r"breath(?:e|ing)?\b", "difficulty breathing"),
    (r"ಉಸಿರ\S*(?:\s+\S+){0,2}?\s+(?:ಕಷ್ಟ|ತೊಂದರೆ|ಸಮಸ್ಯೆ)(?!\s+ಇಲ್ಲ)", "difficulty breathing"),
    (r"(?:सांस|साँस)(?:\s+(?!नहीं)\S+){0,3}?\s+(?:दिक्कत|तकलीफ|परेशानी|मुश्किल|कठिनाई)(?!\s+नहीं\s*(?:है|हैं|$))", "difficulty breathing"),
    (r"\b(?:not conscious|not opening " + _PERSON + r" eyes|not moving or talking)\b", "unconscious"),
    (r"\bface\b" + _GAP + r"(?:droop\w*|numb)\b|\bface (?:is )?not moving\b", "face drooping"),
    (r"\bsuddenly\b(?:\s+\S+){0,3}?\s+(?:cannot|cant|can not|unable to|not able to) (?:lift|move|raise)\b(?:\s+\S+){0,3}?\s+(?:arms?|legs?|hands?)\b", "sudden stroke"),
    (r"\b(?:turned|turning|became|gone) blue\b", "difficulty breathing"),
    (r"\bbleeding (?:continuously|nonstop|non stop|heavily|badly)\b|\b(?:stabbed|gunshot|gun shot)\b", "heavy bleeding"),
    (r"\b(?:drank|drunk|swallowed|consumed)\b(?:\s+\S+){0,2}?\s+(?:cleaner|bleach|harpic|lizol|detergent|acid|kerosene|petrol|pesticide|insecticide|phenyl)\b", "drank poison"),
    (r"\bblood (?:is |was )?(?:coming|flowing|pouring|gushing)(?:\s+\S+){0,3}?\s+(?:mouth|ears?|continuously|nonstop|non stop)\b", "heavy bleeding"),
    (r"\b(?:cobra|viper|krait|snake|scorpion)\b(?:\s+\S+){0,3}?\s+(?:bite|bites|bit|bitten|sting|stung)\b|\b(?:bitten|bit|stung)\b(?:\s+\S+){0,3}?\s+(?:cobra|viper|krait|snake|scorpion)\b", "snake bite"),
    (r"\boverdos\w*|\b(?:took|taken|ate|swallowed|swallowing)\b(?:\s+\S+){0,2}?\s+too many(?:\s+\S+)?\s+(?:tablets?|pills?|medicines?|capsules?)\b", "drank poison"),
    (r"\bf(?:ell|allen)(?: down| off)? from (?:" + _PERSON + r" )?(?:building|roof|height|tree|balcony|terrace|stairs?|staircase|ladder|\w+ floor)\b"
     r"|\bhit " + _PERSON + r" head\b|\bhit by (?:" + _PERSON + r" )?(?:car|bus|bike|truck|lorry|auto|train|vehicle)\b", "serious injury"))]


def _add_plain_words(text):
    norm = normalize(text)
    extra = []
    for rx, plain in _FLEXIBLE:
        m = rx.search(norm)
        if m and not re.search(r"\b(?:no|not|without|never|dont|doesnt|didnt|isnt|avoid|prevent)\b(?:\s+\S+){0,2}\s*$", norm[:m.start()]):
            extra.append(plain)
    return text + "".join(f" . {x}" for x in dict.fromkeys(extra))


# "heat stroke" is not a brain stroke and "food poisoning" is not a poison emergency.
_JOIN = [(re.compile(r"\b(heat|sun) stroke\b"), r"\1stroke"), (re.compile(r"\bfood poisoning\b"), "foodpoisoning"),
         # One-word messages, and "fever is not responding to paracetamol", which is not an unconscious person.
         (re.compile(r"^(?:fits|fit)$"), "having fits"), (re.compile(r"^poison$"), "drank poison"), (re.compile(r"^accident$"), "had an accident"),
         (re.compile(r"\bnot responding to (?!me\b|us\b|anyone\b|voice\b|touch\b)"), "notresponding to ")]

# Safety net: the message was not understood but has one of these words, so the numbers are shown anyway.
_SERIOUS = re.compile(r"\b(?:heart(?! healthy)|chest|(?<!bad )breath\w*(?! (?:smell|exercise))|blood(?! (?:test|group|sugar|report|donat|bank|check))|bleed\w*|poison\w*|burn\w*|accident|injur\w*|stroke|collaps\w*|faint\w*|unconsc\w*)\b"
                      r"|ಹೃದಯ|ಎದೆ|ಉಸಿರ|ರಕ್ತ|दिल|सीने|छाती|सांस|साँस|खून", re.I)


# Knowledge-base signs that need a doctor soon but are not an emergency by themselves (they stay in the reply text).
_NOT_URGENT_SIGN = re.compile(r"lump|weight loss|difficulty swallowing", re.I)
_SMALL_WORDS = set("a an the at in of to is are that with and or very new other for as".split())


def _has_sign(norm_text, sign):
    """True if the user reports this warning sign, in any word order and word form ("confused" = "confusion")."""
    sign = re.sub(r"[-\u2010-\u2015]", " ", sign.lower())
    options = [sign] + re.split(r"\s+or\s+", sign) if all(len(x.split()) > 1 for x in re.split(r"\s+or\s+", sign)) else [sign]
    pair = re.search(r"(\w+)(?:/|\s+or\s+)(\w+)", sign)        # "tongue/throat", "stool or urine": either one is enough
    if pair:
        options += [sign[:pair.start()] + pair.group(i) + sign[pair.end():] for i in (1, 2)]
    tokens = norm_text.split()
    for option in options:
        words = [w[:5] for w in normalize(option).split() if w not in _SMALL_WORDS]
        places = [next((i for i, t in enumerate(tokens) if t[:5] == w), None) for w in words]
        if words and None not in places and not is_negated(tokens, min(places)):
            return True
    return False


class EmergencyCard:
    def __init__(self, data_dir, kb):
        self.contacts = [c for c in _read_csv(data_dir / "medassist_emergency_contacts.csv")
                         if re.fullmatch(r"\d{3,15}", (c.get("number") or "").strip())] or DEFAULT_CONTACTS
        self.hints = _read_csv(data_dir / "medassist_emergency_hints.csv")
        # From the knowledge base: diseases that are always an emergency (risk_level is just EMERGENCY, e.g. heart attack)
        # and diseases that can become one, with their warning signs.
        self.always, self.risky = set(), {}
        if kb is not None and not kb.empty and {"disease", "risk_level"} <= set(kb.columns):
            for _, row in kb.fillna("").iterrows():
                level, disease = str(row["risk_level"]).strip(), str(row["disease"]).strip()
                if level.upper() == "EMERGENCY":
                    self.always.add(disease)
                if re.search(r"emergency|high if severe|urgent medical care", level, re.I):
                    self.risky[disease] = str(row.get("red_flag_symptoms", ""))

    def _hits(self, parts):
        # Each part is checked separately so words from two parts never join into a false match.
        norm = []
        for part in parts:
            n = normalize(part)
            for rx, joined in _JOIN:
                n = rx.sub(joined, n)
            norm.append(n)
        return [h for h in self.hints if any(_mentions(p, k) for p in norm for k in (h.get("keywords") or "").split("|"))]

    def reasons(self, text, diseases):
        """Why this message is an emergency on its own: a named emergency disease or an emergency word group."""
        groups = [h["group"] for h in self._hits([text]) if (h.get("status") or "").strip().lower() == "emergency"]
        return [d for d in diseases if d in self.always] + groups

    def warning_signs(self, diseases):
        signs = [re.sub(r"\s+requires .*", "", x.strip()) for d in diseases for x in self.risky.get(d, "").split(";")]
        return list(dict.fromkeys(x for x in signs if x and not _NOT_URGENT_SIGN.search(x)))

    def reported_signs(self, text, diseases):
        """Warning signs of these diseases that the user says are present, e.g. high blood pressure + confusion."""
        n = normalize(text)
        for d in diseases:          # the disease name itself is not a sign ("Dengue warning signs")
            n = n.replace(normalize(d), " , ")
        return [s for s in self.warning_signs(diseases) if _has_sign(n, s)]

    def build(self, text, lang, emergency, reasons=(), diseases=(), unknown=False):
        """Card for the chat reply, or None when the message has nothing to do with an emergency."""
        hits = self._hits([drop_denied(text), *reasons, *diseases])
        if not (emergency or (unknown and _SERIOUS.search(drop_denied(text))) or set(self.risky) & set(diseases)
                or any((h.get("status") or "").strip() for h in hits)):
            return None
        groups = {h["group"] for h in hits}
        contacts = [{"number": c["number"].strip(), "label": c.get("label_" + lang) or c["label_en"]} for c in self.contacts
                    if not (c.get("show_for") or "").strip() or groups & set(c["show_for"].strip().split("|"))]
        return {"level": "emergency" if emergency else "info", "language": lang, "contacts": contacts,
                "hints": list(dict.fromkeys(h.get("hint_" + lang) or h["hint_en"] for h in hits))[:2], "text": TEXT[lang],
                "signs": [] if emergency else self.warning_signs(diseases), "disease": " and ".join(diseases)}


def qr_svg(number):
    """QR code of a phone number. Scanning it opens the phone's dial pad."""
    from reportlab.graphics.barcode.qrencoder import QRCode, QRErrorCorrectLevel
    qr = QRCode(None, QRErrorCorrectLevel.M)
    qr.addData("tel:" + number)
    qr.make()
    n = qr.getModuleCount()
    path = "".join(f"M{c + 4} {r + 4}h1v1h-1z" for r in range(n) for c in range(n) if qr.isDark(r, c))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n + 8} {n + 8}" shape-rendering="crispEdges">'
            f'<rect width="100%" height="100%" fill="#fff"/><path d="{path}"/></svg>')


# ------------------------------------------------------------------ nearby hospitals (OpenStreetMap / Overpass)
OVERPASS_URLS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]
USER_AGENT = "MedAssistAI/1.0 (student health-information project, RVITM Bengaluru)"
RADII_KM = [5, 15, 40]      # the search widens by itself when few hospitals are close
KEEP = 5                    # a short list is easier to use in a hurry
MAX_SECONDS = 25            # total time for the whole lookup

# Single-speciality places that normally cannot treat a general emergency.
_NOT_GENERAL = re.compile(r"\b(eye|netra\w*|nethra\w*|dental|dentist|skin|hair|cosmetic|ivf|fertility|ayurved\w*|ayush"
                          r"|homoeo\w*|homeo\w*|veterinary|pet|animal|physiotherapy)\b", re.I)


class MapServiceError(Exception):
    pass


def distance_km(lat1, lon1, lat2, lon2):
    """Haversine great-circle distance, Eqs. (6) and (7) of the paper."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371 * math.asin(min(1, math.sqrt(a)))


def _overpass(lat, lon, radius_km, deadline):
    """Ask each map server in turn; the first good answer wins."""
    query = f'[out:json][timeout:10];nwr["amenity"="hospital"](around:{radius_km * 1000},{lat:.5f},{lon:.5f});out center;'
    body = urllib.parse.urlencode({"data": query}).encode()
    for url in OVERPASS_URLS:
        left = deadline - time.monotonic()
        if left < 1:
            break
        try:
            req = urllib.request.Request(url, data=body, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=min(10, left)) as res:
                data = json.load(res)
            # Overpass can report a timeout inside a normal 200 reply; that is not "no hospitals".
            if data.get("remark") and not data.get("elements"):
                continue
            return data["elements"]
        except (OSError, ValueError, KeyError, AttributeError) as exc:
            print(f"Map server {urllib.parse.urlsplit(url).hostname} did not answer: {exc}", flush=True)     # no location in the log
            continue
    raise MapServiceError("map service unavailable")


def _phone(tags):
    raw = tags.get("emergency:phone") or tags.get("phone") or tags.get("contact:phone") or tags.get("contact:mobile") or ""
    first = re.split(r"[;,/]", raw)[0]
    digits = re.sub(r"\D", "", first)
    if not 3 <= len(digits) <= 15:
        return ""
    return ("+" if first.strip().startswith("+") else "") + digits


def _clean(elements, lat, lon, lang):
    out = []
    for el in elements:
        tags = el.get("tags") or {}
        pos = el.get("center") or el
        if "lat" not in pos or "lon" not in pos:
            continue
        name = tags.get("name:" + lang) or tags.get("name") or tags.get("name:en") or ""
        has_emergency = tags.get("emergency") == "yes"
        if not has_emergency and _NOT_GENERAL.search(" ".join([name, tags.get("name:en", ""), tags.get("name", "")])):
            continue
        out.append({"name": name, "lat": pos["lat"], "lon": pos["lon"], "phone": _phone(tags), "emergency": has_emergency,
                    "address": ", ".join(tags[k] for k in ("addr:street", "addr:suburb", "addr:city") if tags.get(k)),
                    "distance_km": round(distance_km(lat, lon, pos["lat"], pos["lon"]), 1)})
    out.sort(key=lambda h: (h["distance_km"]))
    unique = []
    for h in out:       # the same hospital is often mapped twice (a point and a building)
        if any(h["name"] == u["name"] and distance_km(h["lat"], h["lon"], u["lat"], u["lon"]) < 0.3 for u in unique):
            continue
        unique.append(h)
    return unique


def hospitals_from_browser(elements, lat, lon, radius_km, lang="en"):
    """The browser asked the map itself (see emergency.js); filter and sort its answer in the same way as ours."""
    return {"hospitals": _clean(elements, lat, lon, lang)[:KEEP], "radius_km": radius_km}


def find_hospitals(lat, lon, lang="en"):
    """Nearest hospitals to a position. Raises MapServiceError when the map cannot be reached."""
    deadline = time.monotonic() + MAX_SECONDS
    best, used = None, RADII_KM[0]
    for radius in RADII_KM:
        try:
            best, used = _clean(_overpass(lat, lon, radius, deadline), lat, lon, lang), radius
        except MapServiceError:
            if best:        # keep the few hospitals already found
                break
            raise
        if len(best) >= 3:
            break
    return {"hospitals": best[:KEEP], "radius_km": used}
