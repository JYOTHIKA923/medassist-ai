"""Understands short answers to "How long have you had these symptoms?" in English, Kannada and Hindi.

"from yesterday", "since morning", "few days", "very severe", "ನಿನ್ನೆಯಿಂದ", "दो दिन से", "2 din se"
Kannada/Hindi time words are first turned into English ones, so one set of rules reads all three languages."""
import re
from .matcher import normalize

# Start of a Kannada/Hindi word -> English time word (word endings such as -ದಿಂದ do not matter).
_LOCAL = [("ಮೊನ್ನೆ", "daybeforeyesterday"), ("ನಿನ್ನೆ", "yesterday"), ("ಇವತ್ತು", "today"), ("ಇವತ್ತಿ", "today"), ("ಇಂದು", "today"), ("ಇಂದಿ", "today"),
          ("ಬೆಳಿಗ್ಗೆ", "morning"), ("ಬೆಳಗ್ಗೆ", "morning"), ("ಮುಂಜಾನೆ", "morning"), ("ರಾತ್ರಿ", "night"), ("ಸಂಜೆ", "evening"), ("ಮಧ್ಯಾಹ್ನ", "afternoon"),
          ("ದಿನ", "days"), ("ವಾರ", "weeks"), ("ತಿಂಗಳ", "months"), ("ವರ್ಷ", "years"), ("ಗಂಟೆ", "hours"), ("ನಿಮಿಷ", "minutes"),
          ("ಒಂದು", "one"), ("ಎರಡು", "two"), ("ಮೂರು", "three"), ("ನಾಲ್ಕು", "four"), ("ಐದು", "five"), ("ಆರು", "six"), ("ಏಳು", "seven"), ("ಎಂಟು", "eight"), ("ಹತ್ತು", "ten"),
          ("ತುಂಬಾ", "very"), ("ಬಹಳ", "very"), ("ಹಲವು", "many"), ("ಕೆಲವು", "few"), ("ಈಗ", "now"), ("ಕಳೆದ", "last"), ("ತೀವ್ರ", "severe"), ("ಜಾಸ್ತಿ", "severe"), ("ಹೆಚ್ಚು", "severe"),
          ("ಸ್ವಲ್ಪ", "mild"), ("ಕಡಿಮೆ", "mild"), ("ಇದೆ", "is"), ("ಇಂದ", "from"), ("ಹಿಂದೆ", "ago"), ("ನೋವು", "pain"),
          ("परसों", "daybeforeyesterday"), ("कल", "yesterday"), ("आज", "today"), ("सुबह", "morning"), ("रात", "night"), ("शाम", "evening"), ("दोपहर", "afternoon"),
          ("दिन", "days"), ("हफ्त", "weeks"), ("हफ़्त", "weeks"), ("सप्ताह", "weeks"), ("महीन", "months"), ("साल", "years"), ("घंट", "hours"), ("मिनट", "minutes"),
          ("एक", "one"), ("दो", "two"), ("तीन", "three"), ("चार", "four"), ("पांच", "five"), ("पाँच", "five"), ("छह", "six"), ("सात", "seven"), ("आठ", "eight"), ("दस", "ten"),
          ("बहुत", "very"), ("कई", "many"), ("कुछ", "few"), ("अभी", "now"), ("पिछल", "last"), ("तेज", "severe"), ("तेज़", "severe"), ("ज्यादा", "severe"), ("ज़्यादा", "severe"), ("गंभीर", "severe"),
          ("हल्क", "mild"), ("थोड़", "mild"), ("कम", "mild"), ("से", "from"), ("है", "is"), ("हैं", "is"), ("हो", "is"), ("रहा", "is"), ("रही", "is"), ("पहले", "ago"), ("दर्द", "pain")]
# The same words typed in English letters. Used only when every word of the message is a time or severity word.
_ROMAN = {"ninne": "yesterday", "ninneyinda": "yesterday", "ninninda": "yesterday", "ninnyinda": "yesterday", "monne": "daybeforeyesterday", "monneyinda": "daybeforeyesterday",
          "ivattu": "today", "indu": "today", "ivattininda": "today", "beligge": "morning", "beliggeyinda": "morning", "belagge": "morning", "belaggeyinda": "morning", "ratri": "night",
          "dina": "days", "deena": "days", "dinadinda": "days", "dinagalu": "days", "dinagalinda": "days", "vara": "weeks", "varadinda": "weeks", "tingalu": "months", "tingalinda": "months",
          "ondu": "one", "eradu": "two", "yeradu": "two", "mooru": "three", "muru": "three", "nalku": "four", "aidu": "five", "aaru": "six", "tumba": "very", "swalpa": "mild", "jaasti": "severe", "jasti": "severe",
          "inda": "from", "ide": "is", "kal": "yesterday", "parso": "daybeforeyesterday", "parson": "daybeforeyesterday", "aaj": "today", "aj": "today", "subah": "morning", "raat": "night", "shaam": "evening",
          "din": "days", "dino": "days", "dinon": "days", "hafte": "weeks", "hafta": "weeks", "mahine": "months", "mahina": "months", "saal": "years", "ghante": "hours", "ghanta": "hours",
          "ek": "one", "do": "two", "teen": "three", "char": "four", "chaar": "four", "paanch": "five", "panch": "five", "bahut": "very", "kai": "many", "kuch": "few", "abhi": "now", "zyada": "severe", "jyada": "severe",
          "tez": "severe", "thoda": "mild", "kam": "mild", "se": "from", "hai": "is", "ho": "is", "raha": "is", "pichle": "last"}
_NUMBERS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
_WEEKDAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
_TIME = set("yesterday yday yesterdays daybeforeyesterday today morning afternoon noon evening night midnight tonight last past day days d week weeks wk wks month months "
            "year years hour hours hr hrs minute minutes min mins ago back before long now recently just few couple several many since from".split()) | set(_WEEKDAYS)
_MILD = set("mild slight slightly little bit light less tolerable bearable".split())
_MODERATE = set("moderate medium average normal".split())
_SEVERE = set("severe severely bad badly worse worst worsening unbearable intense heavy strong terrible horrible extreme extremely high increasing serious".split())
_FILL = set("it is its i im am have had has been being started start starts begin began only about around almost nearly approximately approx maybe may be of the a an and or to till until at in on my this these that "
            "they are was were very too so really much not time times half same also again feeling feel getting pain pains paining hurting hurts aching symptoms for with sir madam doctor yes ya yeah onwards then think probably like some lot more than over".split())


def _words(text, roman=True):
    out = []
    for w in normalize(text).replace("day before yesterday", "daybeforeyesterday").replace("day b4 yesterday", "daybeforeyesterday").split():
        if not w.isascii():
            w = next((en for start, en in sorted(_LOCAL, key=lambda x: -len(x[0])) if w.startswith(normalize(start))), w)
        elif roman:
            w = _ROMAN.get(w, w)
        m = re.fullmatch(r"(\d+)([a-z]+)", w)         # "2days"
        out += [m.group(1), m.group(2)] if m else [w]
    return out


def severity(text, answer=True):
    """mild / moderate / severe / "". "not much" and "not severe" are mild. In a full message only clear words count, so
    "high fever" is not called severe."""
    if re.match(r"\s*(?:is|are|will|can) (?:it|this|that|they)\b", str(text).lower()) \
            or re.search(r"ಕಡಿಮೆ\S*ಿಲ್ಲ|ಕಡಿಮೆ\S*\s+ಇಲ್ಲ|कम नहीं", str(text)):          # "is this serious?", "not reducing" give no severity
        return ""
    w = _words(text, roman=answer)
    if not answer:
        w = [x for x in w if x in ("not", "very", "so", "too", "severe", "severely", "unbearable", "intense", "terrible", "horrible", "worst", "mild", "slight", "slightly", "moderate")]
    if re.search(r"\bnot (?:so |very |too |that )?(?:much|bad|severe|heavy|serious)\b", " ".join(w)):
        return "mild"
    if set(w) & _SEVERE or re.search(r"\b(?:too|very|so) much\b|\ba lot\b", " ".join(w)):
        return "severe"
    return "moderate" if set(w) & _MODERATE else "mild" if set(w) & _MILD else ""


def is_time_or_severity_answer(text):
    """True when the WHOLE message is only about time or severity, so it must answer the question just asked."""
    w = _words(text)
    known = _TIME | _MILD | _MODERATE | _SEVERE
    return 0 < len(w) <= 14 and all(x in known or x in _FILL or x in _NUMBERS or x.isdigit() for x in w) \
        and (any(x in known or x.isdigit() for x in w) or bool(severity(text)))


def find_duration(text, answer):
    """Duration in English ("2 days", "since yesterday"). answer=True: the whole message answers "how long?"."""
    t = " ".join(_words(text, roman=answer))
    if re.search(r"\bhalf (?:an |a )?hours?\b", t):
        return "30 minutes"
    num = r"(\d+|" + "|".join(_NUMBERS) + r")"
    m = re.search(r"\b" + num + r" (minutes?|mins?|hours?|hrs?|days?|weeks?|wks?|months?|years?)\b", t)
    # "I am 45 years old" is an age, not a duration.
    if m and m.group(2).startswith("year") and not answer and not re.search(r"\b(?:for|since|from|past|last) (?:the )?(?:past |last )?" + re.escape(m.group(0)) + r"\b(?! old)", t):
        m = None
    if m:
        n = int(_NUMBERS.get(m.group(1), m.group(1)))
        unit = {"min": "minute", "hr": "hour", "wk": "week"}.get(m.group(2).rstrip("s"), m.group(2).rstrip("s"))
        return f"{n} {unit}{'' if n == 1 else 's'}" if n else ""
    m = re.search(r"\b(many|several|few|couple(?: of)?) (day|week|month|year|hour)s?\b", t)
    if m:
        return {"many": "many", "several": "several", "few": "a few"}.get(m.group(1), "about 2") + f" {m.group(2)}s"
    if re.search(r"\b(?:very days|very weeks|very months)\b", t):          # "ತುಂಬಾ ದಿನದಿಂದ" = many days
        return "many days"
    # A day named in a longer sentence counts only with since/from/started ("I ate outside yesterday" does not).
    lead = "" if answer else r"(?:since|from|started|starting|began)(?: \w+)? "
    local = "" if answer or t == normalize(text) else r"|"                # Kannada/Hindi time words always count
    for rx, value in ((r"daybeforeyesterday", "since the day before yesterday"), (r"last night|yesterday night|night", "since last night"), (r"yesterday|yday", "since yesterday"),
                      (r"morning", "since this morning"), (r"afternoon|noon", "since this afternoon"), (r"evening", "since this evening"), (r"(?:last|past) week", "since last week"),
                      (r"(?:last|past) month", "since last month"), (r"(?:last|past) year", "since last year"), (r"today|tonight", "since today"), (r"(?:a |very )?long(?: time| back)?", "a long time")):
        if re.search(r"\b(?:" + lead + local + r")(?:" + rx + r")\b", t):
            return value
    m = re.search(r"\b" + lead + r"(?:last )?(" + "|".join(_WEEKDAYS) + r")\b", t)
    if m:
        return "since " + m.group(1).capitalize()
    if answer and re.search(r"\b(?:now|recently)\b", t):
        return "just started"
    return ""


def lasted_several_days(duration):
    m = re.match(r"(\d+)(?:-(\d+))? day", duration)
    return bool(m and int(m.group(2) or m.group(1)) >= 3) or bool(re.search(r"week|month|year|many|several|long time", duration))


_UNITS = {"kn": {"minute": "ನಿಮಿಷ", "hour": "ಗಂಟೆ", "day": "ದಿನ", "week": "ವಾರ", "month": "ತಿಂಗಳು", "year": "ವರ್ಷ"},
          "hi": {"minute": "मिनट", "hour": "घंटे", "day": "दिन", "week": "हफ़्ते", "month": "महीने", "year": "साल"}}
_SINCE = {"since the day before yesterday": ("ಮೊನ್ನೆಯಿಂದ", "परसों से"), "since last night": ("ನಿನ್ನೆ ರಾತ್ರಿಯಿಂದ", "कल रात से"), "since yesterday": ("ನಿನ್ನೆಯಿಂದ", "कल से"),
          "since this morning": ("ಬೆಳಿಗ್ಗೆಯಿಂದ", "सुबह से"), "since morning": ("ಬೆಳಿಗ್ಗೆಯಿಂದ", "सुबह से"), "since this afternoon": ("ಮಧ್ಯಾಹ್ನದಿಂದ", "दोपहर से"), "since this evening": ("ಸಂಜೆಯಿಂದ", "शाम से"),
          "since last week": ("ಕಳೆದ ವಾರದಿಂದ", "पिछले हफ़्ते से"), "since last month": ("ಕಳೆದ ತಿಂಗಳಿನಿಂದ", "पिछले महीने से"), "since last year": ("ಕಳೆದ ವರ್ಷದಿಂದ", "पिछले साल से"),
          "since today": ("ಇಂದಿನಿಂದ", "आज से"), "a long time": ("ತುಂಬಾ ದಿನಗಳಿಂದ", "लंबे समय से"), "just started": ("ಈಗಷ್ಟೇ ಶುರುವಾಗಿದೆ", "अभी शुरू हुआ")}
SEVERITY_NAMES = {"kn": {"mild": "ಸೌಮ್ಯ", "moderate": "ಮಧ್ಯಮ", "severe": "ತೀವ್ರ"}, "hi": {"mild": "हल्का", "moderate": "मध्यम", "severe": "गंभीर"}}


def say_duration(duration, lang):
    """The duration in the reply language."""
    if lang not in _UNITS:
        return duration
    if duration in _SINCE:
        return _SINCE[duration][0 if lang == "kn" else 1]
    m = re.match(r"([\d\-]+|a few|several|many|about 2) (minute|hour|day|week|month|year)s?\b", duration)
    if not m:
        return duration
    amount = {"a few": ("ಕೆಲವು", "कुछ"), "several": ("ಹಲವು", "कई"), "many": ("ಹಲವು", "कई"), "about 2": ("ಸುಮಾರು 2", "लगभग 2")}.get(m.group(1))
    return (amount[0 if lang == "kn" else 1] if amount else m.group(1)) + " " + _UNITS[lang][m.group(2)]
