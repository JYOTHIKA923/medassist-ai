"""Rule-based urgency status. NOT a validated triage tool and it never produces risk percentages.

Levels
  NOT_ASSESSED      - informational question, nothing personal described
  ASSESSMENT_NEEDED - the user describes their own symptoms/condition; more details are needed
  EMERGENCY         - emergency warning sign present (always takes priority)
"""
import re

NOT_ASSESSED = "NOT_ASSESSED"
ASSESSMENT_NEEDED = "ASSESSMENT_NEEDED"
EMERGENCY = "EMERGENCY"

_INFO = re.compile(r"\b(what is|what are|whats|tell me about|explain|define|symptoms of|causes? of|meaning of|about)\b"
                   r"|ಏನು|ಬಗ್ಗೆ|क्या है|के लक्षण")
_PERSONAL = re.compile(r"\b(i|im|ive|my|mine|myself|mujhe|mera|meri|mere|mai|main|nanage|nanna)\b|ನನಗೆ|ನನ್ನ|मुझे|मेरा|मेरी|मेरे|मैं")
_SEVERITY = re.compile(r"\b(mild|moderate|severe|worse|worsening|unbearable)\b")

TEXT = {
    "en": {
        "label": {NOT_ASSESSED: "Not assessed (information only)",
                  ASSESSMENT_NEEDED: "Assessment needed - more details required",
                  EMERGENCY: "Emergency warning signs"},
        "action": {NOT_ASSESSED: "This is general information, not a personal assessment or diagnosis.",
                   ASSESSMENT_NEEDED: "To understand your situation better, please tell me your current symptoms, how long you have had them, how severe they are, and whether you have trouble breathing, chest pain, confusion or fainting. This is general information, not a diagnosis."},
        "note": "Rule-based status, not a validated medical triage tool.",
    },
    "kn": {
        "label": {NOT_ASSESSED: "ಮೌಲ್ಯಮಾಪನ ಮಾಡಿಲ್ಲ (ಮಾಹಿತಿ ಮಾತ್ರ)",
                  ASSESSMENT_NEEDED: "ಮೌಲ್ಯಮಾಪನ ಅಗತ್ಯ - ಹೆಚ್ಚಿನ ವಿವರಗಳು ಬೇಕು",
                  EMERGENCY: "ತುರ್ತು ಎಚ್ಚರಿಕೆ ಲಕ್ಷಣಗಳು"},
        "action": {NOT_ASSESSED: "ಇದು ಸಾಮಾನ್ಯ ಮಾಹಿತಿ; ವೈಯಕ್ತಿಕ ಮೌಲ್ಯಮಾಪನ ಅಥವಾ ರೋಗನಿರ್ಣಯವಲ್ಲ.",
                   ASSESSMENT_NEEDED: "ನಿಮ್ಮ ಪರಿಸ್ಥಿತಿಯನ್ನು ಉತ್ತಮವಾಗಿ ಅರ್ಥಮಾಡಿಕೊಳ್ಳಲು, ಈಗಿನ ಲಕ್ಷಣಗಳು, ಎಷ್ಟು ದಿನಗಳಿಂದ ಇವೆ, ಎಷ್ಟು ತೀವ್ರವಾಗಿವೆ ಮತ್ತು ಉಸಿರಾಟದ ತೊಂದರೆ, ಎದೆ ನೋವು, ಗೊಂದಲ ಅಥವಾ ಮೂರ್ಛೆ ಇದೆಯೇ ಎಂದು ತಿಳಿಸಿ. ಇದು ಸಾಮಾನ್ಯ ಮಾಹಿತಿ, ರೋಗನಿರ್ಣಯವಲ್ಲ."},
        "note": "ನಿಯಮ ಆಧಾರಿತ ಸ್ಥಿತಿ; ಮಾನ್ಯತೆ ಪಡೆದ ವೈದ್ಯಕೀಯ ಟ್ರಯಾಜ್ ಸಾಧನವಲ್ಲ.",
    },
    "hi": {
        "label": {NOT_ASSESSED: "आकलन नहीं किया गया (केवल जानकारी)",
                  ASSESSMENT_NEEDED: "आकलन आवश्यक - अधिक जानकारी चाहिए",
                  EMERGENCY: "आपातकालीन चेतावनी संकेत"},
        "action": {NOT_ASSESSED: "यह सामान्य जानकारी है, व्यक्तिगत आकलन या निदान नहीं।",
                   ASSESSMENT_NEEDED: "आपकी स्थिति बेहतर समझने के लिए कृपया वर्तमान लक्षण, वे कितने समय से हैं, कितने गंभीर हैं, और क्या साँस लेने में परेशानी, सीने में दर्द, भ्रम या बेहोशी है, यह बताएँ। यह सामान्य जानकारी है, निदान नहीं।"},
        "note": "नियम-आधारित स्थिति; यह प्रमाणित चिकित्सा ट्राइएज टूल नहीं है।",
    },
}


def is_informational(norm_text):
    return bool(_INFO.search(norm_text))


def is_personal(norm_text):
    return bool(_PERSONAL.search(norm_text))


def assess_urgency(norm_text, symptoms, diseases, emergency, emergency_reasons, duration, followup, lang, emergency_text):
    """norm_text: matcher.normalize(user text). Returns the dict sent to the frontend as `risk`."""
    t = TEXT[lang]
    personal = is_personal(norm_text) or followup
    info_only = is_informational(norm_text) and not personal
    missing = []
    if emergency:
        level, reasons = EMERGENCY, list(emergency_reasons)
        action = emergency_text
    elif symptoms and not info_only:
        level, reasons = ASSESSMENT_NEEDED, list(symptoms)
        if not duration:
            missing.append("duration")
        if not _SEVERITY.search(norm_text):
            missing.append("severity")
        action = t["action"][ASSESSMENT_NEEDED]
    elif diseases and personal and not info_only:
        level, reasons = ASSESSMENT_NEEDED, []
        missing = ["current symptoms", "severity"]
        action = t["action"][ASSESSMENT_NEEDED]
    else:
        level, reasons = NOT_ASSESSED, []
        action = t["action"][NOT_ASSESSED]
    return {"level": level, "label": t["label"][level], "confidence": None, "reasons": reasons,
            "missing_info": missing, "action": action, "validated": False, "note": t["note"]}
