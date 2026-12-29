"""Symptoms and diseases that the user says they do NOT have: "no fever", "fever is gone", "ಜ್ವರ ಇಲ್ಲ", "बुखार नहीं है".

Only the denied words are taken out of the message, so "no fever but cough" still means cough, and
"fever is not going away" or "no relief from fever" still mean fever.
"""
import re

from .matcher import normalize

_NO = (r"(?:no more|no|without|never had|never have|have never had|(?:do not|don'?t|does not|doesn'?t|did not|didn'?t) (?:have|get|feel|had)"
       r"|not having|not getting|not suffering from|no longer have|no longer having|(?:it is|it'?s|this is) not|have not got|haven'?t got|^not)")
_BETWEEN = r"\s+(?:(?:any|a|an|the|more|signs? of|symptoms? of|problems? of)\s+)*"
_NOT_AFTER = r"(?!\s*(?:like (?:this|that)|this|that|so) ?)(?!\s*(?:medicine|medication|tablets?|syrup|doctor|report|relief|test)s?\b)"
_GONE = (r"(?:\s+(?:is|has|have|was|are|had|now|already|completely|totally|also))*\s+(?:gone(?! up)|over|stopped|went away|going away|subsided|disappeared|cured|not there|no more)\b")
# Pain in the chest or trouble breathing that "went away" can still be serious, so those stay in the message.
# A quick look first: most messages deny nothing.
_CUE = re.compile(r"\b(?:no|not|without|never|nor|gone|over|stopped|went|going|subsided|disappeared|cured|recovered|illa|ilva|nahi|nahin|nai)\b|n'?t\b"
                  r"|ಇಲ್ಲ|ಿಲ್ಲ|ಇರಲಿಲ್ಲ|ಹೋಗಿದೆ|ಹೋಯಿತು|ಹೋಯ್ತು|ನಿಂತಿದೆ|नहीं|हो गया|हो गई|चला गया|चली गई|उतर गया")
_SERIOUS = {"chest pain", "difficulty breathing"}
_REST = re.compile(r"\b(?:i|im|am|me|my|we|he|she|they|it|is|has|have|had|now|but|and|or|nor|so|also|anymore|any more|today|currently|right|at|all|the|just|yes|no|ok|okay|sorry"
                   r"|sir|madam|doctor|nanage|nange|iga|eega|mujhe|muje|ab|abhi|hai|he|really|actually|anyway|you|know|see|think|dont|do|not)\b"
                   r"|ನನಗೆ|ನನ್ನ|ಈಗ|ಇಲ್ಲ|ಆದರೆ|ಮತ್ತು|ಯಾವುದೇ|मुझे|मेरे|मेरा|अब|अभी|तो|और|कोई|नहीं|है|हैं|जी")
_NOTHING = re.compile(r"(?:i |we |he |she )?(?:have no|has no|no|do not have|dont have|does not have|not having|am not having)(?: any| other| more)*"
                      r" (?:symptoms?|problems?|issues?|disease|illness|health (?:problems?|issues?))(?: now| at all| anymore| today)?"
                      r"|(?:ನನಗೆ )?(?:ಯಾವುದೇ|ಯಾವ) (?:ಲಕ್ಷಣ|ಲಕ್ಷಣಗಳು|ಸಮಸ್ಯೆ|ತೊಂದರೆ)(?:ಗಳು|ಯೂ)? ಇಲ್ಲ|(?:मुझे )?कोई (?:लक्षण|समस्या|परेशानी|तकलीफ|बीमारी) नहीं(?: है| हैं)?")


class Denied:
    def __init__(self, names):
        """names: (wording, symptom or disease name) pairs."""
        self.name, english, local = {}, set(), set()
        for wording, name in names:
            w = wording.lower().strip()
            if len(w) > 2 and not re.search(r"^(?:no|not|cannot|can't|cant|unable)\b", w):
                self.name.setdefault(w, name)
                (english if w.isascii() else local).add(w)
        one = lambda words: "(?:" + "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True)) + ")"
        en, loc = one(english), one(local)
        more = r"(?:\s*(?:,|or|nor|,\s*or)\s+(?:any\s+|a\s+)?" + en + r"\b)*"
        self.word = re.compile(r"(?<![a-z])" + en + r"(?![a-z])|" + loc)
        self.rules = [re.compile(x) for x in (
            r"\b" + _NO + _BETWEEN + en + r"\b" + more + _NOT_AFTER,
            r"\b" + en + r"(?:\s+(?:iga|eega|ab|abhi|bhi))?\s+(?:illa|ilva|(?:nahi|nahin|nai)(?=\s+(?:hai|he|tha|thi|hain)\b|\s*(?:[.,!]|$)))(?:\s+(?:hai|he|tha|thi|hain)\b)?",
            loc + r"(?:ವೂ|ವು|ಯೂ|ನೂ)?\s*(?:ಈಗ\s+)?(?:ವಿಲ್ಲ|ಯಿಲ್ಲ|ಇಲ್ಲ|ಇರಲಿಲ್ಲ|ಹೋಗಿದೆ|ಹೋಯಿತು|ಹೋಯ್ತು|ನಿಂತಿದೆ)(?=\s|[.,!]|$)",
            loc + r"\s+(?:(?:अब|अभी|भी)\s+)*नहीं(?:\s+(?:है|हैं|था|थी|थे)(?=\s|[।.,!]|$)|\s*(?=[।.,!]|$))",
            loc + r"\s+(?:(?:अब|अभी|भी)\s+)*(?:ठीक हो गया|ठीक हो गई|चला गया|चली गई|उतर गया)(?=\s|[।.,!]|$)")]
        self.gone = re.compile(r"\b" + en + _GONE + r"|\b(?:recovered|cured) from\s+(?:the\s+|my\s+)?" + en + r"\b")

    def split(self, text):
        """(message without the denied words, denied names)"""
        names = []

        def take(m, past=False):
            found = [self.name[w] for w in self.word.findall(m.group(0)) if w in self.name]
            if past and (_SERIOUS & set(found) or re.search(r"\b(?:not|never|hasnt|isnt)\s*$", text[:m.start()])):
                return m.group(0)
            names.extend(x for x in found if x not in names)
            return " , "

        text = str(text).lower().replace("\u2019", "'")
        if not _CUE.search(text):
            return text, names
        for rx in self.rules:
            text = rx.sub(take, text)
        return self.gone.sub(lambda m: take(m, True), text), names

    def only_denial(self, text):
        """(True, names) when the message says nothing else: "no fever", "I don't have any symptoms"."""
        if _NOTHING.fullmatch(normalize(text)):
            return True, []
        left, names = self.split(text)
        return bool(names) and "?" not in left and not re.search(r"\w", _REST.sub(" ", normalize(left))), names


REPLY = {
    "en": {"none": "Okay, noted: you have no {names}.", "nothing": "Good to hear that you have no symptoms. If something starts, tell me what it is and since when.",
           "ask": "Do you have any other symptom? If yes, tell me what it is and since when. If you feel fine, you do not need to do anything now.",
           "left": "You also told me about: {names}. Is that still there? The precautions I gave for it still apply.",
           "care": "If chest pain, trouble breathing or fainting starts, call 112."},
    "kn": {"none": "ಸರಿ, ಗಮನಿಸಿದ್ದೇನೆ: ನಿಮಗೆ {names} ಇಲ್ಲ.", "nothing": "ನಿಮಗೆ ಯಾವುದೇ ಲಕ್ಷಣಗಳಿಲ್ಲ ಎಂದು ಕೇಳಿ ಸಂತೋಷವಾಯಿತು. ಏನಾದರೂ ಪ್ರಾರಂಭವಾದರೆ, ಏನು ಮತ್ತು ಯಾವಾಗಿನಿಂದ ಎಂದು ತಿಳಿಸಿ.",
           "ask": "ಬೇರೆ ಯಾವುದಾದರೂ ಲಕ್ಷಣ ಇದೆಯೇ? ಇದ್ದರೆ, ಏನು ಮತ್ತು ಯಾವಾಗಿನಿಂದ ಎಂದು ತಿಳಿಸಿ. ನೀವು ಚೆನ್ನಾಗಿದ್ದರೆ ಈಗ ಏನೂ ಮಾಡಬೇಕಾಗಿಲ್ಲ.",
           "left": "ನೀವು ಇದನ್ನೂ ಹೇಳಿದ್ದೀರಿ: {names}. ಅದು ಇನ್ನೂ ಇದೆಯೇ? ಅದಕ್ಕೆ ನೀಡಿದ ಮುನ್ನೆಚ್ಚರಿಕೆಗಳನ್ನು ಪಾಲಿಸಿ.",
           "care": "ಎದೆ ನೋವು, ಉಸಿರಾಟದ ತೊಂದರೆ ಅಥವಾ ಮೂರ್ಛೆ ಬಂದರೆ 112 ಗೆ ಕರೆ ಮಾಡಿ."},
    "hi": {"none": "ठीक है, समझ गया: आपको {names} नहीं है।", "nothing": "अच्छी बात है कि आपको कोई लक्षण नहीं है। कुछ शुरू हो तो बताएँ कि क्या है और कब से है।",
           "ask": "क्या कोई और लक्षण है? अगर हाँ, तो बताएँ कि क्या है और कब से है। अगर आप ठीक हैं, तो अभी कुछ करने की ज़रूरत नहीं है।",
           "left": "आपने यह भी बताया था: {names}। क्या वह अभी भी है? उसके लिए बताई गई सावधानियाँ अपनाते रहें।",
           "care": "सीने में दर्द, साँस लेने में दिक्कत या बेहोशी हो तो 112 पर कॉल करें।"},
}


def denied_reply(lang, denied, left):
    t = REPLY[lang]
    if not denied:
        return t["nothing"] + "\n\n" + t["care"]
    first = t["none"].format(names=(" or " if lang == "en" else ", ").join(denied))
    return first + " " + (t["left"].format(names=", ".join(left)) if left else t["ask"]) + "\n\n" + t["care"]
