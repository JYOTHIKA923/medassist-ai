from pathlib import Path
import re
import difflib
import pandas as pd
from collections import defaultdict
from .data_loader import load_any
from .denied import Denied, denied_reply
from .matcher import AliasIndex, normalize, is_negated
from .emergency import EmergencyCard, drop_denied
from .small_talk import small_talk, SMALL_TALK
from .followup import is_time_or_severity_answer, find_duration, severity, say_duration, lasted_several_days, SEVERITY_NAMES
from .urgency import assess_urgency, is_informational, is_personal, ASSESSMENT_NEEDED, TEXT as URGENCY_TEXT
from .extras import (build_risk_rules, match_risk_rules, build_risk_triggers, add_trigger_hits, very_high_bp, build_entity_index, entity_hits,
                     MLBridge, ADMIN_REPLY, dataset_overview, NEED_SYMPTOMS_REPLY, REFERS_TO_SYMPTOMS)

# This local-first engine intentionally uses transparent symptom rules for replies.
# It does not diagnose or prescribe. It works without a paid API or internet connection.

def normalize_text(text):
    """Lowercase, strip punctuation/hyphens, collapse spaces (see matcher.normalize)."""
    return normalize(text)

def clean_display_text(value):
    if value is None or pd.isna(value):
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()

SYMPTOMS = {
    "fever": {
        "aliases": ["fever", "high temperature", "ಜ್ವರ", "ಜ್ವರ ಇದೆ", "ಕಾಯಿಲೆ ಜ್ವರ", "jwara", "jwara ide", "bukhar", "tez bukhar", "mujhe bukhar", "बुखार", "तेज बुखार", "मुझे बुखार"],
        "en": ["Rest and drink fluids regularly.", "Check your temperature if you have a thermometer.", "Arrange medical advice if fever persists, worsens, or you are at higher risk."],
        "kn": ["ವಿಶ್ರಾಂತಿ ತೆಗೆದುಕೊಳ್ಳಿ ಮತ್ತು ಸಾಕಷ್ಟು ದ್ರವಗಳನ್ನು ಕುಡಿಯಿರಿ.", "ಥರ್ಮಾಮೀಟರ್ ಇದ್ದರೆ ತಾಪಮಾನವನ್ನು ಪರಿಶೀಲಿಸಿ.", "ಜ್ವರ ಮುಂದುವರಿದರೆ, ಹೆಚ್ಚಾದರೆ ಅಥವಾ ಆರೋಗ್ಯದ ಅಪಾಯವಿದ್ದರೆ ವೈದ್ಯರನ್ನು ಸಂಪರ್ಕಿಸಿ."],
        "hi": ["आराम करें और पर्याप्त तरल पदार्थ पिएँ।", "थर्मामीटर हो तो तापमान जाँचें।", "बुखार बना रहे, बढ़े या जोखिम अधिक हो तो डॉक्टर से संपर्क करें।"]},
    "headache": {
        "aliases": ["headache", "head pain", "ತಲೆನೋವು", "ತಲೆ ನೋವು", "talenoovu", "tale novu", "sir dard", "sar dard", "mere sir me dard", "सिरदर्द", "सिर दर्द", "मेरे सिर में दर्द"],
        "en": ["Rest in a quiet place and drink water.", "Take a break from bright screens if they worsen the pain.", "Seek urgent care for a sudden extremely severe headache, confusion, weakness, fainting, stiff neck with fever, or after a head injury."],
        "kn": ["ಶಾಂತ ಸ್ಥಳದಲ್ಲಿ ವಿಶ್ರಾಂತಿ ತೆಗೆದುಕೊಂಡು ನೀರು ಕುಡಿಯಿರಿ.", "ಬೆಳಕಿನ ಪರದೆಗಳಿಂದ ನೋವು ಹೆಚ್ಚಾದರೆ ಅವುಗಳಿಂದ ವಿರಾಮ ತೆಗೆದುಕೊಳ್ಳಿ.", "ಹಠಾತ್ ತೀವ್ರ ತಲೆನೋವು, ಗೊಂದಲ, ದೌರ್ಬಲ್ಯ, ಮೂರ್ಛೆ, ಜ್ವರದೊಂದಿಗೆ ಕುತ್ತಿಗೆ ಬಿಗಿತ ಅಥವಾ ತಲೆಗೆ ಗಾಯವಾದರೆ ತುರ್ತು ಚಿಕಿತ್ಸೆ ಪಡೆಯಿರಿ."],
        "hi": ["शांत जगह पर आराम करें और पानी पिएँ।", "तेज़ स्क्रीन या रोशनी से दर्द बढ़े तो उनसे विराम लें।", "अचानक बहुत तेज़ सिरदर्द, भ्रम, कमजोरी, बेहोशी, बुखार के साथ गर्दन अकड़ना या सिर की चोट हो तो तुरंत चिकित्सा लें।"]},
    "cough": {
        "aliases": ["cough", "ಕೆಮ್ಮು", "ಕೆಮ್ಮು ಇದೆ", "kemmu", "khansi", "khaansi", "mujhe khansi", "खांसी", "खाँसी", "मुझे खांसी"],
        "en": ["Drink fluids and avoid smoke, dust, and other irritants.", "Cover coughs and wash your hands; consider a well-fitting mask around others if you may be infectious.", "Get medical advice for a persistent cough; seek urgent care for breathing difficulty, blue lips, or coughing blood."],
        "kn": ["ದ್ರವಗಳನ್ನು ಕುಡಿಯಿರಿ; ಹೊಗೆ, ಧೂಳು ಮತ್ತು ಕಿರಿಕಿರಿಯುಂಟುಮಾಡುವ ವಸ್ತುಗಳನ್ನು ತಪ್ಪಿಸಿ.", "ಕೆಮ್ಮುವಾಗ ಬಾಯಿ ಮುಚ್ಚಿ ಕೈ ತೊಳೆಯಿರಿ; ಸೋಂಕಿನ ಸಾಧ್ಯತೆ ಇದ್ದರೆ ಇತರರ ಬಳಿ ಮಾಸ್ಕ್ ಧರಿಸಿ.", "ಕೆಮ್ಮು ಮುಂದುವರಿದರೆ ವೈದ್ಯರನ್ನು ಸಂಪರ್ಕಿಸಿ; ಉಸಿರಾಟದ ತೊಂದರೆ, ತುಟಿಗಳು ನೀಲಿಯಾಗುವುದು ಅಥವಾ ರಕ್ತದ ಕೆಮ್ಮು ಇದ್ದರೆ ತುರ್ತು ಚಿಕಿತ್ಸೆ ಪಡೆಯಿರಿ."],
        "hi": ["तरल पदार्थ पिएँ और धुएँ, धूल व अन्य उत्तेजक चीज़ों से बचें।", "खाँसते समय मुँह ढकें और हाथ धोएँ; संक्रमण की आशंका हो तो दूसरों के पास मास्क पहनें।", "खाँसी बनी रहे तो डॉक्टर से संपर्क करें; साँस लेने में कठिनाई, होंठ नीले पड़ना या खून वाली खाँसी हो तो तुरंत मदद लें।"]},
    "vomiting": {
        "aliases": ["vomiting", "throwing up", "ಉಲ್ಟಿ", "ವಾಂತಿ", "ವಾಂತಿ ಆಗುತ್ತಿದೆ", "vanti", "ulti", "mujhe ulti", "उल्टी", "उल्टियाँ", "मुझे उल्टी"],
        "en": ["Take small, frequent sips of water or oral rehydration solution if available.", "Avoid large meals until you can keep fluids down.", "Seek urgent care for blood or green vomit, severe abdominal pain, confusion, fainting, or signs of dehydration; persistent vomiting needs medical advice."],
        "kn": ["ಸ್ವಲ್ಪಸ್ವಲ್ಪವಾಗಿ ಆಗಾಗ ನೀರು ಅಥವಾ ORS ಕುಡಿಯಿರಿ.", "ದ್ರವಗಳನ್ನು ಉಳಿಸಿಕೊಳ್ಳಲು ಸಾಧ್ಯವಾಗುವವರೆಗೆ ದೊಡ್ಡ ಊಟಗಳನ್ನು ತಪ್ಪಿಸಿ.", "ವಾಂತಿಯಲ್ಲಿ ರಕ್ತ/ಹಸಿರು ದ್ರವ, ತೀವ್ರ ಹೊಟ್ಟೆನೋವು, ಗೊಂದಲ, ಮೂರ್ಛೆ ಅಥವಾ ನೀರಿನ ಕೊರತೆಯ ಲಕ್ಷಣಗಳಿದ್ದರೆ ತುರ್ತು ಚಿಕಿತ್ಸೆ ಪಡೆಯಿರಿ; ವಾಂತಿ ಮುಂದುವರಿದರೆ ವೈದ್ಯರನ್ನು ಸಂಪರ್ಕಿಸಿ."],
        "hi": ["थोड़ा-थोड़ा करके बार-बार पानी या उपलब्ध हो तो ORS पिएँ।", "जब तक तरल पदार्थ पेट में न टिकें, भारी भोजन से बचें।", "उल्टी में खून/हरा पदार्थ, तेज़ पेट दर्द, भ्रम, बेहोशी या निर्जलीकरण के लक्षण हों तो तुरंत चिकित्सा लें; उल्टी जारी रहे तो डॉक्टर से संपर्क करें।"]},
    "nausea": {
        "aliases": ["nausea", "feel nauseous", "feeling nauseous", "queasy", "ಉಬ್ಬಸ ವಾಂತಿ ಭಾವ", "ವಾಕರಿಕೆ", "ವಾಂತಿ ಭಾವ", "vakrike", "matli", "ji michlana", "जी मिचलाना", "मतली", "मिचली", "उबकाई"],
        "en": ["Take small sips of water or oral rehydration solution if needed.", "Try small, bland meals when you feel able; avoid greasy foods and strong smells if they worsen nausea.", "Seek urgent care if nausea comes with severe abdominal pain, chest pain, confusion, blood in vomit, fainting, or inability to keep fluids down."],
        "kn": ["ಅಗತ್ಯವಿದ್ದರೆ ಸ್ವಲ್ಪಸ್ವಲ್ಪವಾಗಿ ನೀರು ಅಥವಾ ORS ಕುಡಿಯಿರಿ.", "ತಿನ್ನಲು ಸಾಧ್ಯವಾದಾಗ ಸ್ವಲ್ಪ ಪ್ರಮಾಣದಲ್ಲಿ ಸರಳ ಆಹಾರ ಸೇವಿಸಿ; ಎಣ್ಣೆಯುಕ್ತ ಆಹಾರ ಅಥವಾ ವಾಸನೆಯಿಂದ ತೊಂದರೆ ಹೆಚ್ಚಾದರೆ ತಪ್ಪಿಸಿ.", "ತೀವ್ರ ಹೊಟ್ಟೆನೋವು, ಎದೆನೋವು, ಗೊಂದಲ, ವಾಂತಿಯಲ್ಲಿ ರಕ್ತ, ಮೂರ್ಛೆ ಅಥವಾ ದ್ರವಗಳನ್ನು ಉಳಿಸಿಕೊಳ್ಳಲು ಆಗದಿದ್ದರೆ ತುರ್ತು ಚಿಕಿತ್ಸೆ ಪಡೆಯಿರಿ."],
        "hi": ["ज़रूरत हो तो थोड़ा-थोड़ा पानी या ORS पिएँ।", "जब खा सकें तो थोड़ा सादा भोजन लें; तैलीय भोजन या तेज़ गंध से परेशानी बढ़े तो उनसे बचें।", "तेज़ पेट दर्द, सीने में दर्द, भ्रम, उल्टी में खून, बेहोशी या तरल न टिक पाने पर तुरंत चिकित्सा लें."]},
    "diarrhea": {
        "aliases": ["diarrhea", "diarrhoea", "loose motion", "loose stools", "ಅತಿಸಾರ", "ಭೇದಿ", "atisara", "dast", "dast lagna", "दस्त", "डायरिया", "पतले दस्त"],
        "en": ["Use oral rehydration solution (ORS) as directed and drink safe fluids.", "Wash hands with soap and use safe food and drinking water.", "Seek medical care for blood in stool, severe dehydration, severe pain, high fever, or symptoms in a young child or frail person."],
        "kn": ["ಸೂಚನೆಯಂತೆ ORS ಬಳಸಿ ಮತ್ತು ಸುರಕ್ಷಿತ ದ್ರವಗಳನ್ನು ಕುಡಿಯಿರಿ.", "ಸಾಬೂನಿನಿಂದ ಕೈ ತೊಳೆಯಿರಿ; ಸುರಕ್ಷಿತ ಆಹಾರ ಮತ್ತು ಕುಡಿಯುವ ನೀರನ್ನು ಬಳಸಿ.", "ಮಲದಲ್ಲಿ ರಕ್ತ, ತೀವ್ರ ನೀರಿನ ಕೊರತೆ, ತೀವ್ರ ನೋವು ಅಥವಾ ಹೆಚ್ಚಿನ ಜ್ವರ ಇದ್ದರೆ ವೈದ್ಯಕೀಯ ಸಹಾಯ ಪಡೆಯಿರಿ."],
        "hi": ["निर्देशानुसार ORS लें और सुरक्षित तरल पदार्थ पिएँ।", "साबुन से हाथ धोएँ और सुरक्षित भोजन व पानी लें।", "मल में खून, गंभीर निर्जलीकरण, तेज़ दर्द या तेज़ बुखार हो तो चिकित्सा लें।"]},
    "abdominal pain": {
        "aliases": ["stomach pain", "stomach ache", "abdominal pain", "ಹೊಟ್ಟೆ ನೋವು", "ಹೊಟ್ಟೆನೋವು", "hotte novu", "pet dard", "pet me dard", "पेट दर्द", "पेट में दर्द"],
        "en": ["Rest and sip water if you can tolerate it.", "Avoid self-medicating with antibiotics or strong painkillers.", "Get urgent care for severe or worsening pain, a hard/swollen abdomen, blood in vomit/stool, fainting, or possible pregnancy with pain."],
        "kn": ["ವಿಶ್ರಾಂತಿ ತೆಗೆದುಕೊಳ್ಳಿ; ಸಾಧ್ಯವಾದರೆ ಸ್ವಲ್ಪಸ್ವಲ್ಪವಾಗಿ ನೀರು ಕುಡಿಯಿರಿ.", "ಸ್ವಯಂ ಆಂಟಿಬಯಾಟಿಕ್ ಅಥವಾ ಬಲವಾದ ನೋವು ನಿವಾರಕಗಳನ್ನು ತೆಗೆದುಕೊಳ್ಳಬೇಡಿ.", "ತೀವ್ರ/ಹೆಚ್ಚಾಗುವ ನೋವು, ಹೊಟ್ಟೆ ಗಟ್ಟಿಯಾಗುವುದು/ಊದಿಕೊಳ್ಳುವುದು, ವಾಂತಿ/ಮಲದಲ್ಲಿ ರಕ್ತ ಅಥವಾ ಮೂರ್ಛೆ ಇದ್ದರೆ ತುರ್ತು ಚಿಕಿತ್ಸೆ ಪಡೆಯಿರಿ."],
        "hi": ["आराम करें और सहन हो तो थोड़ा-थोड़ा पानी पिएँ।", "बिना सलाह एंटीबायोटिक या तेज़ दर्द की दवा न लें।", "तेज़/बढ़ता दर्द, पेट का सख्त या सूजा होना, उल्टी/मल में खून या बेहोशी हो तो तुरंत चिकित्सा लें।"]},
    "difficulty breathing": {
        "aliases": ["difficulty breathing", "shortness of breath", "breathlessness", "breathless", "cannot breathe", "can't breathe", "ಉಸಿರಾಟದ ತೊಂದರೆ", "ಉಸಿರಾಡಲು ಕಷ್ಟ", "ಸಾಸ ತೆಗೆದುಕೊಳ್ಳಲು ಕಷ್ಟ", "usirata tondare", "saans lene me dikkat", "saans phoolna", "सांस लेने में दिक्कत", "साँस लेने में कठिनाई", "सांस फूलना", "दम घुटना"],
        "en": ["This can be an emergency. Call your local emergency number or seek emergency medical care now.", "Sit upright and avoid exertion while help is arranged.", "Do not wait for a chatbot response if breathing is severe or worsening."],
        "kn": ["ಇದು ತುರ್ತು ಪರಿಸ್ಥಿತಿಯಾಗಿರಬಹುದು. ತಕ್ಷಣ ಸ್ಥಳೀಯ ತುರ್ತುಸೇವೆಗೆ ಕರೆ ಮಾಡಿ ಅಥವಾ ತುರ್ತು ವೈದ್ಯಕೀಯ ಸಹಾಯ ಪಡೆಯಿರಿ.", "ಸಹಾಯ ಬರುವವರೆಗೆ ನೇರವಾಗಿ ಕುಳಿತುಕೊಳ್ಳಿ ಮತ್ತು ಶ್ರಮಪಡಬೇಡಿ.", "ಉಸಿರಾಟದ ತೊಂದರೆ ತೀವ್ರವಾಗಿದ್ದರೆ ಅಥವಾ ಹೆಚ್ಚಾದರೆ ಕಾಯಬೇಡಿ."],
        "hi": ["यह आपातकाल हो सकता है। तुरंत स्थानीय आपातकालीन नंबर पर कॉल करें या आपात चिकित्सा लें।", "मदद आने तक सीधे बैठें और मेहनत न करें।", "साँस की तकलीफ़ गंभीर हो या बढ़ रही हो तो इंतज़ार न करें।"]},
    "chest pain": {
        "aliases": ["chest pain", "chest pressure", "tightness in chest", "ಎದೆ ನೋವು", "ಎದೆನೋವು", "ede novu", "seene me dard", "chhati me dard", "छाती में दर्द", "सीने में दर्द", "सीने में दबाव"],
        "en": ["New, severe, or unexplained chest pain needs emergency assessment, especially with sweating, nausea, or breathlessness.", "Call your local emergency number; do not drive yourself if a heart problem is possible.", "Stop exertion and follow the emergency operator's instructions."],
        "kn": ["ಹೊಸದು, ತೀವ್ರವಾದ ಅಥವಾ ಕಾರಣ ತಿಳಿಯದ ಎದೆನೋವಿಗೆ ತುರ್ತು ಪರಿಶೀಲನೆ ಅಗತ್ಯ; ಬೆವರು, ವಾಂತಿ ಭಾವ ಅಥವಾ ಉಸಿರಾಟದ ತೊಂದರೆ ಇದ್ದರೆ ವಿಶೇಷವಾಗಿ.", "ಸ್ಥಳೀಯ ತುರ್ತುಸೇವೆಗೆ ಕರೆ ಮಾಡಿ; ಹೃದಯದ ಸಮಸ್ಯೆಯ ಸಾಧ್ಯತೆ ಇದ್ದರೆ ನೀವೇ ವಾಹನ ಚಲಾಯಿಸಬೇಡಿ.", "ಶ್ರಮ ನಿಲ್ಲಿಸಿ ತುರ್ತುಸೇವೆಯ ಸೂಚನೆಗಳನ್ನು ಅನುಸರಿಸಿ."],
        "hi": ["नया, तेज़ या बिना कारण सीने का दर्द आपात जाँच की माँग करता है, खासकर पसीना, मतली या साँस की तकलीफ़ के साथ।", "स्थानीय आपातकालीन नंबर पर कॉल करें; हृदय समस्या की आशंका हो तो खुद गाड़ी न चलाएँ।", "शारीरिक मेहनत रोकें और आपात सेवा के निर्देश मानें।"]},
    "dizziness": {
        "aliases": ["dizziness", "dizzy", "lightheaded", "ತಲೆ ಸುತ್ತು", "ತಲೆಸುತ್ತು", "tale suttu", "chakkar", "chakkar aana", "चक्कर", "चक्कर आना"],
        "en": ["Sit or lie down to reduce the chance of falling.", "Drink water if you can safely swallow and avoid driving while dizzy.", "Seek urgent help if dizziness comes with chest pain, severe headache, weakness on one side, trouble speaking, or fainting."],
        "kn": ["ಬೀಳುವುದನ್ನು ತಪ್ಪಿಸಲು ಕುಳಿತುಕೊಳ್ಳಿ ಅಥವಾ ಮಲಗಿ.", "ಸುರಕ್ಷಿತವಾಗಿ ನುಂಗಲು ಸಾಧ್ಯವಿದ್ದರೆ ನೀರು ಕುಡಿಯಿರಿ; ತಲೆ ಸುತ್ತುವಾಗ ವಾಹನ ಚಲಾಯಿಸಬೇಡಿ.", "ಎದೆನೋವು, ತೀವ್ರ ತಲೆನೋವು, ಒಂದು ಬದಿಯ ದೌರ್ಬಲ್ಯ, ಮಾತಿನ ತೊಂದರೆ ಅಥವಾ ಮೂರ್ಛೆ ಇದ್ದರೆ ತುರ್ತು ಸಹಾಯ ಪಡೆಯಿರಿ."],
        "hi": ["गिरने से बचने के लिए बैठें या लेट जाएँ।", "सुरक्षित रूप से निगल सकते हों तो पानी पिएँ और चक्कर में गाड़ी न चलाएँ।", "सीने में दर्द, तेज़ सिरदर्द, एक तरफ कमजोरी, बोलने में परेशानी या बेहोशी हो तो तुरंत मदद लें।"]},
    "rash": {
        "aliases": ["rash", "skin rash", "ಕೆಂಪು ಚುಕ್ಕೆ", "ಚರ್ಮದ ದದ್ದು", "ದದ್ದು", "चकत्ते", "त्वचा पर दाने", "रैश"],
        "en": ["Avoid scratching and stop using any new product that seems to trigger irritation.", "Keep the area clean; do not apply unknown creams.", "Seek emergency care for a rash with breathing difficulty, facial/tongue swelling, or rapidly spreading purple spots with fever."],
        "kn": ["ಕೆರೆದುಕೊಳ್ಳಬೇಡಿ; ಕಿರಿಕಿರಿ ಉಂಟುಮಾಡಿದಂತೆ ಕಂಡ ಹೊಸ ಉತ್ಪನ್ನವನ್ನು ನಿಲ್ಲಿಸಿ.", "ಪ್ರದೇಶವನ್ನು ಸ್ವಚ್ಛವಾಗಿಡಿ; ತಿಳಿಯದ ಕ್ರೀಮ್ ಹಚ್ಚಬೇಡಿ.", "ದದ್ದಿನೊಂದಿಗೆ ಉಸಿರಾಟದ ತೊಂದರೆ, ಮುಖ/ನಾಲಿಗೆ ಊತ ಅಥವಾ ಜ್ವರದೊಂದಿಗೆ ವೇಗವಾಗಿ ಹರಡುವ ನೇರಳೆ ಚುಕ್ಕೆಗಳಿದ್ದರೆ ತುರ್ತು ಚಿಕಿತ್ಸೆ ಪಡೆಯಿರಿ."],
        "hi": ["खुजलाएँ नहीं और जलन पैदा करने वाले नए उत्पाद का उपयोग रोकें।", "जगह साफ रखें; अनजान क्रीम न लगाएँ।", "दाने के साथ साँस की तकलीफ़, चेहरे/जीभ में सूजन या बुखार के साथ तेजी से फैलते बैंगनी धब्बे हों तो तुरंत चिकित्सा लें।"]},
    "body pain": {
        "aliases": ["body pain", "muscle pain", "joint pain", "body ache", "ದೇಹ ನೋವು", "ಮೈ ನೋವು", "ಕೀಲು ನೋವು", "बदन दर्द", "शरीर में दर्द", "जोड़ों में दर्द"],
        "en": ["Rest, drink fluids, and avoid strenuous activity while unwell.", "Monitor for fever, rash, swelling, or worsening symptoms.", "Seek medical advice if pain is severe, persists, or occurs with high fever, confusion, or breathing problems."],
        "kn": ["ವಿಶ್ರಾಂತಿ ತೆಗೆದುಕೊಳ್ಳಿ, ದ್ರವಗಳನ್ನು ಕುಡಿಯಿರಿ ಮತ್ತು ಅಸ್ವಸ್ಥವಾಗಿರುವಾಗ ಹೆಚ್ಚು ಶ್ರಮಪಡಬೇಡಿ.", "ಜ್ವರ, ದದ್ದು, ಊತ ಅಥವಾ ಲಕ್ಷಣಗಳು ಹೆಚ್ಚಾಗುತ್ತಿವೆಯೇ ಗಮನಿಸಿ.", "ನೋವು ತೀವ್ರವಾಗಿದ್ದರೆ, ಮುಂದುವರಿದರೆ ಅಥವಾ ಹೆಚ್ಚಿನ ಜ್ವರ/ಗೊಂದಲ/ಉಸಿರಾಟದ ತೊಂದರೆಯೊಂದಿಗೆ ಇದ್ದರೆ ವೈದ್ಯರನ್ನು ಸಂಪರ್ಕಿಸಿ."],
        "hi": ["आराम करें, तरल पदार्थ पिएँ और अस्वस्थ होने पर अधिक मेहनत न करें।", "बुखार, दाने, सूजन या बढ़ते लक्षणों पर ध्यान दें।", "दर्द तेज़ हो, बना रहे या तेज़ बुखार/भ्रम/साँस की तकलीफ़ के साथ हो तो डॉक्टर से संपर्क करें।"]},
    "sore throat": {
        "aliases": ["sore throat", "throat pain", "ಗಂಟಲು ನೋವು", "ಗಂಟಲು ಕೆರೆತ", "गले में दर्द", "गले में खराश"],
        "en": ["Drink warm or cool fluids according to what feels comfortable.", "Avoid smoke and rest your voice.", "Seek urgent care for trouble breathing or swallowing saliva; consult a clinician for persistent or worsening symptoms."],
        "kn": ["ಆರಾಮವಾಗಿರುವಂತೆ ಬೆಚ್ಚಗಿನ ಅಥವಾ ತಣ್ಣನೆಯ ದ್ರವಗಳನ್ನು ಕುಡಿಯಿರಿ.", "ಹೊಗೆಯನ್ನು ತಪ್ಪಿಸಿ ಮತ್ತು ಧ್ವನಿಗೆ ವಿಶ್ರಾಂತಿ ನೀಡಿ.", "ಉಸಿರಾಟ ಅಥವಾ ಲಾಲಾರಸ ನುಂಗಲು ತೊಂದರೆ ಇದ್ದರೆ ತುರ್ತು ಚಿಕಿತ್ಸೆ ಪಡೆಯಿರಿ; ಲಕ್ಷಣಗಳು ಮುಂದುವರಿದರೆ ವೈದ್ಯರನ್ನು ಸಂಪರ್ಕಿಸಿ."],
        "hi": ["आरामदायक लगे तो गुनगुने या ठंडे तरल पदार्थ पिएँ।", "धुएँ से बचें और आवाज़ को आराम दें।", "साँस लेने या लार निगलने में परेशानी हो तो तुरंत चिकित्सा लें; लक्षण बने रहें तो डॉक्टर से संपर्क करें।"]},
}

EMERGENCY_TERMS = [
    "difficulty breathing", "shortness of breath", "cannot breathe", "can't breathe", "chest pain",
    "severe chest pain", "fainting", "unconscious", "seizure", "convulsions", "coughing blood", "blue lips",
    "ಉಸಿರಾಟದ ತೊಂದರೆ", "ಉಸಿರಾಡಲು ಕಷ್ಟ", "ಎದೆ ನೋವು", "ಮೂರ್ಛೆ", "ಪ್ರಜ್ಞೆ ತಪ್ಪಿದೆ",
    "सांस लेने में दिक्कत", "साँस लेने में कठिनाई", "छाती में दर्द", "सीने में दर्द", "बेहोशी", "दौरा"
]

STRINGS = {
    "en": {
        "greeting": "Hello! I am MedAssist AI. Tell me what symptoms you have, how long they have lasted, and how severe they are. I can share general precautions, but I cannot diagnose or prescribe.",
        "symptoms": "Symptoms I recognized", "precautions": "General precautions", "risk": "Urgency", "emergency": "EMERGENCY WARNING: Your message may describe a medical emergency. Call your local emergency number or seek emergency medical care now. Do not wait for a chatbot reply.",
        "no_symptom": "I couldn't confidently identify a symptom in that message. Please describe it in English, Kannada, or Hindi—for example, 'I have fever and headache for two days.'",
        "disclaimer": "This is general information, not a diagnosis. If symptoms persist, worsen, or concern you, contact a qualified healthcare professional.",
        "duration": "How long have you had these symptoms?", "severity": "How severe are they: mild, moderate, or severe?",
        "medicine": "I can provide general medicine information, but I cannot recommend a medicine or dose. Please tell me the medicine name and follow a clinician's or pharmacist's advice.",
        "prevention": "General prevention: wash hands, use safe food and water, keep vaccinations up to date as advised locally, sleep adequately, and seek routine care when needed.",
        "help": "I can help with symptom precautions, disease information, medicine safety, prevention, or report text. Please describe your concern."
    },
    "kn": {
        "greeting": "ನಮಸ್ಕಾರ! ನಾನು MedAssist AI. ನಿಮಗೆ ಯಾವ ಲಕ್ಷಣಗಳಿವೆ, ಎಷ್ಟು ದಿನಗಳಿಂದ ಇವೆ ಮತ್ತು ಅವು ಎಷ್ಟು ತೀವ್ರವಾಗಿವೆ ಎಂದು ತಿಳಿಸಿ. ನಾನು ಸಾಮಾನ್ಯ ಮುನ್ನೆಚ್ಚರಿಕೆಗಳನ್ನು ನೀಡಬಹುದು; ಆದರೆ ರೋಗನಿರ್ಣಯ ಅಥವಾ ಔಷಧಿ ಸೂಚನೆ ನೀಡುವುದಿಲ್ಲ.",
        "symptoms": "ಗುರುತಿಸಿದ ಲಕ್ಷಣಗಳು", "precautions": "ಸಾಮಾನ್ಯ ಮುನ್ನೆಚ್ಚರಿಕೆಗಳು", "risk": "ತುರ್ತು ಮಟ್ಟ", "emergency": "ತುರ್ತು ಎಚ್ಚರಿಕೆ: ನಿಮ್ಮ ಸಂದೇಶವು ತುರ್ತು ವೈದ್ಯಕೀಯ ಪರಿಸ್ಥಿತಿಯನ್ನು ಸೂಚಿಸಬಹುದು. ತಕ್ಷಣ ಸ್ಥಳೀಯ ತುರ್ತುಸೇವೆಗೆ ಕರೆ ಮಾಡಿ ಅಥವಾ ತುರ್ತು ಚಿಕಿತ್ಸೆ ಪಡೆಯಿರಿ. ಚಾಟ್‌ಬಾಟ್ ಉತ್ತರಕ್ಕಾಗಿ ಕಾಯಬೇಡಿ.",
        "no_symptom": "ನಿಮ್ಮ ಸಂದೇಶದಲ್ಲಿನ ಲಕ್ಷಣವನ್ನು ಖಚಿತವಾಗಿ ಗುರುತಿಸಲಾಗಲಿಲ್ಲ. ಕನ್ನಡ, ಹಿಂದಿ ಅಥವಾ ಇಂಗ್ಲಿಷ್‌ನಲ್ಲಿ ವಿವರಿಸಿ. ಉದಾಹರಣೆ: 'ನನಗೆ ಎರಡು ದಿನಗಳಿಂದ ಜ್ವರ ಮತ್ತು ತಲೆನೋವು ಇದೆ.'",
        "disclaimer": "ಇದು ಸಾಮಾನ್ಯ ಮಾಹಿತಿ ಮಾತ್ರ; ರೋಗನಿರ್ಣಯವಲ್ಲ. ಲಕ್ಷಣಗಳು ಮುಂದುವರಿದರೆ, ಹೆಚ್ಚಾದರೆ ಅಥವಾ ಚಿಂತೆ ಉಂಟುಮಾಡಿದರೆ ಅರ್ಹ ವೈದ್ಯರನ್ನು ಸಂಪರ್ಕಿಸಿ.",
        "duration": "ಈ ಲಕ್ಷಣಗಳು ಎಷ್ಟು ಸಮಯದಿಂದ ಇವೆ?", "severity": "ಲಕ್ಷಣಗಳು ಎಷ್ಟು ತೀವ್ರವಾಗಿವೆ: ಕಡಿಮೆ, ಮಧ್ಯಮ ಅಥವಾ ತೀವ್ರ?",
        "medicine": "ನಾನು ಔಷಧಿಯ ಬಗ್ಗೆ ಸಾಮಾನ್ಯ ಮಾಹಿತಿ ನೀಡಬಹುದು; ಆದರೆ ಔಷಧಿ ಅಥವಾ ಪ್ರಮಾಣ ಸೂಚಿಸುವುದಿಲ್ಲ. ಔಷಧಿಯ ಹೆಸರನ್ನು ತಿಳಿಸಿ ಮತ್ತು ವೈದ್ಯರು/ಔಷಧ ತಜ್ಞರ ಸಲಹೆ ಅನುಸರಿಸಿ.",
        "prevention": "ಸಾಮಾನ್ಯ ತಡೆಗಟ್ಟುವಿಕೆ: ಕೈ ತೊಳೆಯಿರಿ, ಸುರಕ್ಷಿತ ಆಹಾರ ಮತ್ತು ನೀರನ್ನು ಬಳಸಿ, ಸ್ಥಳೀಯ ಸಲಹೆಯಂತೆ ಲಸಿಕೆಗಳನ್ನು ಪಡೆಯಿರಿ, ಸಾಕಷ್ಟು ನಿದ್ರೆ ಮಾಡಿ ಮತ್ತು ಅಗತ್ಯವಿದ್ದಾಗ ವೈದ್ಯಕೀಯ ಸಹಾಯ ಪಡೆಯಿರಿ.",
        "help": "ಲಕ್ಷಣಗಳ ಮುನ್ನೆಚ್ಚರಿಕೆ, ರೋಗಗಳ ಮಾಹಿತಿ, ಔಷಧಿ ಸುರಕ್ಷತೆ, ತಡೆಗಟ್ಟುವಿಕೆ ಅಥವಾ ವರದಿ ಪಠ್ಯದಲ್ಲಿ ಸಹಾಯ ಮಾಡಬಹುದು. ನಿಮ್ಮ ಸಮಸ್ಯೆಯನ್ನು ವಿವರಿಸಿ."
    },
    "hi": {
        "greeting": "नमस्ते! मैं MedAssist AI हूँ। अपने लक्षण, वे कितने समय से हैं और कितने गंभीर हैं, बताइए। मैं सामान्य सावधानियाँ बता सकता हूँ, लेकिन निदान या दवा लिख नहीं सकता।",
        "symptoms": "पहचाने गए लक्षण", "precautions": "सामान्य सावधानियाँ", "risk": "तत्कालता", "emergency": "आपात चेतावनी: आपका संदेश किसी चिकित्सकीय आपात स्थिति का संकेत हो सकता है। अभी स्थानीय आपातकालीन नंबर पर कॉल करें या आपात चिकित्सा लें। चैटबॉट के उत्तर की प्रतीक्षा न करें।",
        "no_symptom": "मैं इस संदेश से लक्षण को भरोसे से पहचान नहीं पाया। कृपया हिंदी, कन्नड़ या अंग्रेज़ी में बताएँ। उदाहरण: 'मुझे दो दिनों से बुखार और सिरदर्द है।'",
        "disclaimer": "यह सामान्य जानकारी है, निदान नहीं। लक्षण बने रहें, बढ़ें या चिंता हो तो योग्य स्वास्थ्य पेशेवर से संपर्क करें।",
        "duration": "ये लक्षण कितने समय से हैं?", "severity": "लक्षण कितने गंभीर हैं: हल्के, मध्यम या गंभीर?",
        "medicine": "मैं दवा के बारे में सामान्य जानकारी दे सकता हूँ, लेकिन दवा या खुराक की सलाह नहीं दे सकता। दवा का नाम बताएँ और डॉक्टर/फार्मासिस्ट की सलाह मानें।",
        "prevention": "सामान्य बचाव: हाथ धोएँ, सुरक्षित भोजन और पानी लें, स्थानीय सलाह के अनुसार टीके लगवाएँ, पर्याप्त नींद लें और ज़रूरत पर चिकित्सा लें।",
        "help": "मैं लक्षणों की सावधानियों, बीमारी की जानकारी, दवा सुरक्षा, बचाव या रिपोर्ट के पाठ में मदद कर सकता हूँ। कृपया अपनी समस्या बताएँ।"
    }
}

_NUMWORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
             "ten": 10, "eleven": 11, "twelve": 12, "a": 1, "an": 1}
_NUM = r"(?:\d+(?:\s*(?:-|to)\s*\d+)?|" + "|".join(_NUMWORDS) + r")"
_UNIT = {"day": r"days?|d", "week": r"weeks?|wks?", "month": r"months?|mo", "hour": r"hours?|hrs?"}
_PARTS = {"head": "headache", "stomach": "abdominal pain", "belly": "abdominal pain", "abdomen": "abdominal pain",
          "tummy": "abdominal pain", "chest": "chest pain", "throat": "sore throat", "back": "back pain",
          "neck": "neck or shoulder pain", "shoulder": "neck or shoulder pain", "knee": "joint pain", "joint": "joint pain",
          "hip": "joint pain", "leg": "leg pain", "calf": "leg pain", "thigh": "leg pain", "foot": "leg pain", "feet": "leg pain",
          "heel": "leg pain", "ankle": "leg pain", "toe": "leg pain", "arm": "arm or hand pain", "hand": "arm or hand pain",
          "wrist": "arm or hand pain", "elbow": "arm or hand pain", "finger": "arm or hand pain", "thumb": "arm or hand pain",
          "tooth": "toothache", "teeth": "toothache", "gum": "toothache", "ear": "ear pain", "eye": "eye pain", "muscle": "body pain", "body": "body pain"}
_PARTS.update({p + "s": c for p, c in list(_PARTS.items()) if p not in ("feet", "teeth", "foot", "tooth", "body", "calf", "abdomen", "belly", "tummy")})   # legs, hands, knees
_P = "(?:" + "|".join(sorted(_PARTS, key=len, reverse=True)) + ")"
_PAIN = r"(?:pains?|aches?|aching|hurts?|hurting|paining|sore)"
_SIDE = r"(?:(?:my|the|his|her|both|left|right|lower|upper|whole|entire|of)\s+){0,4}"        # "pain in both my legs"
_BE = r"(?:(?:is|are|was|were|has|have|been|got|started|starts|keeps?|also|really|very|so|too|much|badly|a|lot|bit|little|constantly|still)\s+){0,5}"   # "legs are very much paining"
_ALSO = re.compile(r"\b(?:also|too|as well|along with|plus|in addition|even)\b|^(?:and|with)\b|ಕೂಡ|ಸಹ|ಜೊತೆ|भी|साथ|^और\b")
_LEAD_NEG = re.compile(r"(?:\bno|\bnot|\bwithout|n't have|\bnever)\s+(?:(?:any|have|has|had|a|the|my)\s+)*$")
_PART_PATTERNS = [
    re.compile(r"\b(" + _P + r"(?:\s*(?:,|and|&)\s*" + _P + r")*)\s+" + _PAIN + r"\b"),                      # stomach and head pain
    re.compile(r"\b(?:pains?|ache|aching|cramps?)\s+(?:in|on|at)\s+" + _SIDE + r"(" + _P + r"(?:\s*(?:,|and|&)\s*(?:my\s+|the\s+)?" + _P + r")*)\b"),   # pain in my stomach and head
    re.compile(r"\b(?:my\s+)?(" + _P + r"(?:\s*(?:,|and|&)\s*" + _SIDE + _P + r")*)\s+" + _BE + _PAIN + r"\b"),  # my head and chest hurt
]


# Extra emergency phrases (stroke signs, vomiting blood, uncontrolled bleeding, sudden severe headache).
EMERGENCY_TERMS.extend(["weakness on one side", "one sided weakness", "face drooping", "facial droop", "slurred speech",
                        "vomiting blood", "vomited blood", "blood in vomit", "severe bleeding", "bleeding that will not stop",
                        "worst headache", "sudden severe headache"])


BP_REPLY = {
    "en": "That is a very high blood pressure reading. Sit quietly for a few minutes and measure it again. If it is still 180/120 or higher, contact a doctor today. If you also have chest pain, difficulty breathing, severe headache, confusion, weakness or vision changes, call 112 now. Do not take extra blood pressure tablets unless your doctor has told you to.",
    "kn": "ಇದು ತುಂಬಾ ಹೆಚ್ಚಿನ ರಕ್ತದೊತ್ತಡ. ಕೆಲವು ನಿಮಿಷ ಶಾಂತವಾಗಿ ಕುಳಿತು ಮತ್ತೆ ಅಳೆಯಿರಿ. ಇನ್ನೂ 180/120 ಅಥವಾ ಹೆಚ್ಚು ಇದ್ದರೆ ಇಂದೇ ವೈದ್ಯರನ್ನು ಸಂಪರ್ಕಿಸಿ. ಎದೆ ನೋವು, ಉಸಿರಾಟದ ತೊಂದರೆ, ತೀವ್ರ ತಲೆನೋವು, ಗೊಂದಲ, ದೌರ್ಬಲ್ಯ ಅಥವಾ ದೃಷ್ಟಿ ಬದಲಾವಣೆ ಇದ್ದರೆ ಈಗಲೇ 112 ಗೆ ಕರೆ ಮಾಡಿ. ವೈದ್ಯರು ಹೇಳದೆ ಹೆಚ್ಚುವರಿ ಮಾತ್ರೆ ತೆಗೆದುಕೊಳ್ಳಬೇಡಿ.",
    "hi": "यह बहुत ज़्यादा ब्लड प्रेशर है। कुछ मिनट शांत बैठकर फिर से नापें। अगर अब भी 180/120 या उससे ज़्यादा हो तो आज ही डॉक्टर से संपर्क करें। अगर सीने में दर्द, साँस लेने में दिक्कत, तेज़ सिरदर्द, भ्रम, कमज़ोरी या नज़र में बदलाव हो तो अभी 112 पर कॉल करें। डॉक्टर के कहे बिना अतिरिक्त गोली न लें।",
}

CRISIS_REPLY = {
    "en": "I'm really sorry you are feeling this way. You deserve support, and you do not have to go through this alone. Please call Tele-MANAS on 14416 now, or stay with someone you trust and tell them how you feel. If you are in danger right now, call 112.",
    "kn": "ನಿಮಗೆ ಹೀಗೆ ಅನಿಸುತ್ತಿರುವುದಕ್ಕೆ ನನಗೆ ತುಂಬಾ ವಿಷಾದವಿದೆ. ನೀವು ಇದನ್ನು ಒಬ್ಬರೇ ಎದುರಿಸಬೇಕಾಗಿಲ್ಲ. ದಯವಿಟ್ಟು ಈಗಲೇ ಟೆಲಿ-ಮಾನಸ್ 14416 ಗೆ ಕರೆ ಮಾಡಿ, ಅಥವಾ ನಂಬಿಕೆಯ ವ್ಯಕ್ತಿಯ ಜೊತೆ ಇದ್ದು ನಿಮಗೆ ಹೇಗನಿಸುತ್ತಿದೆ ಎಂದು ಹೇಳಿ. ಈಗಲೇ ಅಪಾಯವಿದ್ದರೆ 112 ಗೆ ಕರೆ ಮಾಡಿ.",
    "hi": "मुझे बहुत दुख है कि आप ऐसा महसूस कर रहे हैं। आपको इसका सामना अकेले नहीं करना है। कृपया अभी टेली-मानस 14416 पर कॉल करें, या किसी भरोसेमंद व्यक्ति के साथ रहें और उन्हें बताएँ कि आप कैसा महसूस कर रहे हैं। अभी खतरा हो तो 112 पर कॉल करें।",
}


class MedAssistEngine:
    def __init__(self, data_dir: Path, model_dir: Path):
        self.data_dir = data_dir
        self.model_dir = model_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.model_dir.mkdir(parents=True, exist_ok=True)
        self.kb = self._load_named("medassist_medical_knowledge_base")
        self.rules = self._load_named("medassist_medical_entity_lexicon")
        self.medicines = self._load_named("medassist_medicine_knowledge_base")
        self.disease_aliases = self._load_named("medassist_disease_aliases")
        self.symptom_aliases = self._load_named("medassist_symptom_aliases")
        self.sessions = defaultdict(lambda: {"history": [], "slots": {}})
        self._merge_extra_symptoms(self._load_named("medassist_extra_symptoms"))
        self.aliases = []
        for canonical, item in SYMPTOMS.items():
            for alias in item["aliases"]:
                self.aliases.append((alias.lower(), canonical))
        # Extra symptom wording lives in data/medassist_symptom_aliases.csv (symptom, aliases split by |).
        for alias, canonical in self._pairs(self.symptom_aliases, "symptom", "aliases"):
            if canonical in SYMPTOMS:
                self.aliases.append((alias.lower(), canonical))
        # Entity lexicon (data/medassist_medical_entity_lexicon.csv): extra wording for symptoms we already support.
        known = {a: c for a, c in self.aliases}
        if self.rules is not None and not self.rules.empty and "entity_type" in self.rules.columns:
            for _, row in self.rules.fillna("").iterrows():
                if str(row["entity_type"]).upper() != "SYMPTOM":
                    continue
                names = [str(row["canonical_entity"])] + str(row.get("aliases", "")).split("|")
                names = [n.strip().lower() for n in names if n.strip()]
                canonical = next((known[n] for n in names if n in known), None)
                if canonical:
                    self.aliases.extend((n, canonical) for n in names)
        self.aliases.sort(key=lambda item: len(item[0]), reverse=True)
        self._alias_norm = {normalize(a): c for a, c in self.aliases}
        self.symptom_index = AliasIndex(self.aliases)
        self.disease_index = AliasIndex(self._disease_entries())
        self.denied = Denied(list(self.aliases) + list(self._disease_entries())
                             + [("ಮಧುಮೇಹ", "Diabetes"), ("मधुमेह", "Diabetes"), ("pain", "pain")])      # "no fever", see denied.py
        self.medicine_index = AliasIndex(self._pairs(self.medicines, "medicine", "aliases", include_name=True))
        # Previously unused datasets, now connected (see extras.py):
        self.otc = self._load_named("medassist_otc_guidance")
        self.ner = self._load_named("medassist_ner_dataset")
        self.risk_rules_df = self._load_named("medassist_risk_assessment_rules")
        self.risk_rules = build_risk_rules(self.risk_rules_df, self.disease_index)
        self.risk_triggers = build_risk_triggers(self._load_named("medassist_risk_triggers"))
        self.entity_index = build_entity_index(self.rules, self.ner)
        self.ml = MLBridge(data_dir, model_dir)
        self.emergency_card = EmergencyCard(data_dir, self.kb)      # call numbers + hints, see emergency.py

    @staticmethod
    def _merge_extra_symptoms(df):
        """Symptoms defined in data/medassist_extra_symptoms.csv (symptom, aliases, precautions_en/kn/hi; | separates items)."""
        if df is None or df.empty or "symptom" not in df.columns:
            return
        added = set()
        for _, row in df.fillna("").iterrows():
            name = str(row["symptom"]).strip().lower()
            if not name or name in SYMPTOMS:
                continue
            split = lambda col: [x.strip() for x in str(row.get(col, "")).split("|") if x.strip()]
            en = split("precautions_en")
            SYMPTOMS[name] = {"aliases": [name] + split("aliases"), "en": en,
                              "kn": split("precautions_kn") or en, "hi": split("precautions_hi") or en}
            added.add(name)
        # a wording now owned by a more specific symptom is removed from the older, broader ones (e.g. "knee pain")
        owned = {a.lower() for n in added for a in SYMPTOMS[n]["aliases"]}
        for name, item in SYMPTOMS.items():
            if name not in added:
                item["aliases"] = [a for a in item["aliases"] if a.lower() not in owned]

    @staticmethod
    def _pairs(df, name_col, alias_col, include_name=False):
        """Yield (alias, canonical_name) pairs from a dataframe with a name column and a |-separated alias column."""
        if df is None or df.empty or name_col not in df.columns:
            return
        for _, row in df.fillna("").iterrows():
            name = str(row[name_col]).strip()
            if not name:
                continue
            if include_name:
                yield name, name
            for alias in str(row.get(alias_col, "")).split("|"):
                if alias.strip():
                    yield alias.strip(), name

    def _disease_entries(self):
        """Names from the knowledge base (plus the text outside/inside brackets) and the alias CSV."""
        if self.kb.empty or "disease" not in self.kb.columns:
            return
        for name in self.kb["disease"].dropna().astype(str):
            name = name.strip()
            yield name, name
            base = re.sub(r"\s*\(.*?\)", "", name).strip()
            if base and base != name:
                yield base, name
            for inner in re.findall(r"\(([^)]+)\)", name):
                yield inner.strip(), name
        known = set(self.kb["disease"].dropna().astype(str).str.strip())
        for alias, canonical in self._pairs(self.disease_aliases, "disease", "aliases"):
            if canonical in known:
                yield alias, canonical
        # Disease rows of the entity lexicon (matched to knowledge-base names, ignoring case).
        by_lower = {k.lower(): k for k in known}
        if self.rules is not None and not self.rules.empty and "entity_type" in self.rules.columns:
            for alias, name in self._pairs(self.rules[self.rules["entity_type"].astype(str).str.upper() == "DISEASE"],
                                           "canonical_entity", "aliases", include_name=True):
                if name.lower() in by_lower:
                    yield alias, by_lower[name.lower()]

    def _load_named(self, needle):
        for p in self.data_dir.glob("*"):
            if p.is_file() and needle in p.stem.lower():
                try:
                    return load_any(p)
                except Exception:
                    continue
        return pd.DataFrame()

    def detect_language(self, text):
        if re.search(r"[\u0C80-\u0CFF]", text): return "kn"
        if re.search(r"[\u0900-\u097F]", text): return "hi"
        low = text.lower()
        if re.search(r"\b(nanage|jwara|talenoovu|kemmu|hotte novu|usirata tondare)\b", low): return "kn"
        if re.search(r"\b(mujhe|bukhar|sir dard|khansi|khaansi|ulti|pet dard|saans lene me dikkat|chakkar)\b", low): return "hi"
        return "en"

    def _lang(self, text, language):
        if language in ("en", "kn", "hi"):
            # Script detection should override a wrong dropdown choice for text typed in another script.
            detected = self.detect_language(text)
            if detected in ("kn", "hi"):
                return detected
            return language
        return self.detect_language(text)

    def _normalized(self, text):
        t = str(text).lower()
        # Translate symptom aliases to canonical English labels for consistent matching.
        for alias, canonical in self.aliases:
            if alias and (re.search(r"(?<![a-z])" + re.escape(alias) + r"(?![a-z])", t) if alias.isascii() else alias in t):   # not "ear pain" in "year pain"
                t += " " + canonical
        replacements = {
            "high temperature": "fever", "throwing up": "vomiting", "stomach ache": "abdominal pain", "tummy ache": "abdominal pain",
            "breathlessness": "difficulty breathing", "breathless": "difficulty breathing",
            "loose motion": "diarrhea", "loose motions": "diarrhea", "body ache": "body pain"
        }
        for old, new in replacements.items():
            t = t.replace(old, new)
        return t

    def _find_symptoms(self, text):
        text = self.denied.split(text)[0]
        text = drop_denied(text)          # "no chest pain", "ಎದೆ ನೋವು ಇಲ್ಲ"
        low = str(text).lower()
        normalized = self._normalized(text)
        found = []
        for alias, canonical in self.aliases:
            # Kannada/Hindi phrases are matched by substring; English uses boundaries where possible.
            if any(ord(ch) > 127 for ch in alias):
                matched = alias in low
            else:
                matched = bool(re.search(r"(?<![a-z])" + re.escape(alias) + r"(?![a-z])", low)) or bool(re.search(r"(?<![a-z])" + re.escape(alias) + r"(?![a-z])", normalized))
            if matched and canonical not in found:
                # Skip a symptom explicitly negated in common English phrasing.
                negated = re.search(r"(?:no|not|don't have|do not have|without)\s+(?:any\s+)?" + re.escape(alias) + r"\b", low) if alias.isascii() else None
                if not negated:
                    found.append(canonical)
        # Body parts sharing one pain word: "stomach and head pain", "pain in my stomach and head", "my head and chest hurt".
        for canonical in self._part_symptoms(low):
            if canonical not in found:
                found.append(canonical)
        # Extra pass: spacing/punctuation variants (stomachache) and conservative spelling mistakes.
        for hit in self.symptom_index.find(text, skip_negated=True):
            if hit["canonical"] not in found:
                found.append(hit["canonical"])
        return found

    @staticmethod
    def _fix_pain_typos(low):
        """Repair typos next to a body part: "head poain" -> "head pain", "stomch and hed pian" -> "stomach and head pain"."""
        pain_words = ["pain", "ache", "hurt"]
        not_pain = {"paid", "pair", "pay", "pad", "pan", "pat", "past", "pass", "part", "hurry"}
        letters = lambda w: re.sub(r"[^a-z]", "", w)
        close = lambda w, options, cut: next((h for h in difflib.get_close_matches(w, options, n=1, cutoff=cut) if h[0] == w[0]), None)
        words = low.split()
        painlike = lambda w: bool(w) and (bool(re.fullmatch(_PAIN, w)) or (w not in not_pain and 4 <= len(w) <= 6 and close(w, pain_words, 0.7)))
        # pass 1: body-part typos ("stomch", "hed") that sit before "and"/"or" or a pain word, or after "<part> and"
        for i, word in enumerate(words):
            w = letters(word)
            if not w or w in _PARTS or re.fullmatch(_PAIN, w) or len(w) < 3 or w in ("had", "has", "have", "hard", "feel", "felt", "here", "year", "years", "her"):
                continue
            nxt = letters(words[i + 1]) if i + 1 < len(words) else ""
            prev = letters(words[i - 1]) if i else ""
            prev2 = letters(words[i - 2]) if i > 1 else ""
            if nxt in ("and", "or") or painlike(nxt) or (prev in ("and", "or") and prev2 in _PARTS):
                hit = close(w, list(_PARTS), 0.8)
                if hit:
                    words[i] = hit
        # pass 2: pain-word typos right after a body part
        for i, word in enumerate(words):
            w = letters(word)
            prev = letters(words[i - 1]) if i else ""
            if w and w not in _PARTS and not re.fullmatch(_PAIN, w) and prev in _PARTS and w not in not_pain and 4 <= len(w) <= 6:
                hit = close(w, pain_words, 0.7)
                if hit:
                    words[i] = hit
        return " ".join(words)

    @staticmethod
    def _local_name(symptom, lang):
        """Kannada/Hindi name of a symptom from the CSV: its first wording in that script."""
        script = {"kn": "[\u0c80-\u0cff]", "hi": "[\u0900-\u097f]"}.get(lang)
        names = SYMPTOMS.get(symptom, {}).get("aliases", [])
        return next((x for x in names if script and re.search(script, x)), symptom)

    def _part_symptoms(self, low):
        out = []
        low = self._fix_pain_typos(low)
        for pattern in _PART_PATTERNS:
            for m in pattern.finditer(low):
                if _LEAD_NEG.search(low[:m.start()]):
                    continue                                   # "no stomach and head pain"
                for part in re.findall(r"\b" + _P + r"\b", m.group(1)):
                    canonical = _PARTS[part]
                    if canonical not in SYMPTOMS:
                        canonical = "body pain"                 # extra-symptom file missing: closest supported symptom
                    if canonical not in out:
                        out.append(canonical)
        return out

    def _emergency(self, text, symptoms):
        low = drop_denied(text).lower()
        emergency_canonical = {"difficulty breathing", "chest pain"}
        if emergency_canonical.intersection(symptoms):
            # Chest pain and breathing difficulty are always treated conservatively as urgent.
            return True
        low_n = normalize(low)
        for term in EMERGENCY_TERMS:
            t = normalize(term)
            if t and t in low_n:
                before = low_n[:low_n.index(t)].split()
                if t.isascii() and is_negated(before + [t], len(before)):
                    continue  # negated, e.g. "no chest pain"
                return True
        return bool(re.search(r"\b(having|think i am having|think im having|might be having)\s+a\s+(heart attack|stroke)\b", low_n))

    def _intent(self, text, symptoms):
        text = normalize_text(text)
        low = text
       
        if re.fullmatch(r"(hi|hello|hey|namaste|ನಮಸ್ಕಾರ|ನಮಸ್ತೆ|नमस्ते)(?:\s+(?:there|doctor|everyone|all|friend|bot))?[!. ]*", low) or re.fullmatch(r"good (?:morning|afternoon|evening)(?:\s+(?:doctor|there|all))?[!. ]*", low): return "greeting"
        talk = small_talk(low)
        if talk:
            return "greeting" if talk == "greeting" else "conversation"
        if any(x in low for x in ["how are you", "thank you", "thanks", "bye", "goodbye", "what can you do", "how can i use", "what is medassist", "ನೀವು ಹೇಗಿದ್ದೀರಿ", "ಧನ್ಯವಾದ", "ವಿದಾಯ", "आप कैसे हैं", "धन्यवाद", "अलविदा"]): return "conversation"
        if self.medicine_index.best(text) or any(x in low for x in ["medicine", "medication", "tablet", "drug", "side effects", "what can i take", "what should i take", "what to take", "something to take", "anything to take", "ಔಷಧ", "ದವಾ", "दवा", "गोली", "दुष्प्रभाव"]):
            return "medicine_information"
        if symptoms: return "symptom_check"
        if any(x in low for x in ["prevent", "prevention", "ತಡೆಗಟ್ಟ", "बचाव", "रोकथाम"]): return "preventive_care"
        if any(x in low for x in ["report", "lab result", "blood test", "ವರದಿ", "ರಿಪೋರ್ಟ್", "रिपोर्ट", "जाँच रिपोर्ट"]): return "report_analysis"
        if any(x in low for x in ["what is", "tell me about", "symptoms of", "common diseases", "uses of", "ಏನು", "ಬಗ್ಗೆ ತಿಳಿಸಿ", "ಮಧುಮೇಹ", "ಏನು ಮಾಡಬಹುದು", "क्या है", "के लक्षण", "मधुमेह"]): return "health_information"
        # Any disease in the knowledge base (name, bracket text or alias; spelling-tolerant).
        if self.disease_index.best(text): return "health_information"
        return "unknown"

    def _disease_reply(self, text, lang):
        hit = self.disease_index.best(text)
        if not hit or self.kb.empty:
            return None
        rows = self.kb[self.kb["disease"].astype(str).str.strip() == hit["canonical"]]
        if rows.empty:
            return None
        row = rows.iloc[0]
        disease = hit["canonical"]
        symptoms = clean_display_text(row.get("common_symptoms", ""))
        prevention = clean_display_text(row.get("prevention_or_self_care", ""))
        red_flags = clean_display_text(row.get("red_flag_symptoms", ""))
        if lang == "kn":
            out = f"{disease} ಬಗ್ಗೆ ಸಾಮಾನ್ಯ ಮಾಹಿತಿ:\n\nಸಾಮಾನ್ಯ ಲಕ್ಷಣಗಳು: {symptoms}\n\nಮುನ್ನೆಚ್ಚರಿಕೆ/ಸ್ವಯಂ ಆರೈಕೆ: {prevention}"
            if red_flags: out += f"\n\nತುರ್ತು ಎಚ್ಚರಿಕೆ ಚಿಹ್ನೆಗಳು: {red_flags}"
            return out + "\n\nಇದು ರೋಗನಿರ್ಣಯವಲ್ಲ. ವೈದ್ಯಕೀಯ ಸಲಹೆ ಪಡೆಯಿರಿ."
        if lang == "hi":
            out = f"{disease} के बारे में सामान्य जानकारी:\n\nआम लक्षण: {symptoms}\n\nसावधानियाँ/स्व-देखभाल: {prevention}"
            if red_flags: out += f"\n\nखतरे के संकेत: {red_flags}"
            return out + "\n\nयह निदान नहीं है। चिकित्सकीय सलाह लें।"
        out = f"**{disease} — general information**\n\nCommon symptoms: {symptoms}\n\nPrecautions/self-care: {prevention}"
        if red_flags: out += f"\n\nSeek urgent care if: {red_flags}"
        return out + "\n\nThis is not a diagnosis. Please seek professional medical advice when needed."

    def _did_you_mean(self, text):
        """Hint for a short unknown message that looks like a misspelt symptom / disease / medicine word."""
        words = normalize(text).split()
        if not words or len(words) > 4:
            return None
        for word in words:
            for index in (self.symptom_index, self.disease_index, self.medicine_index):
                suggestion = index.suggest(word)
                if suggestion:
                    return suggestion
        return None

    def _otc_guidance_reply(self, symptoms):
        """General over-the-counter options for the user's symptoms, from data/medassist_otc_guidance.csv.
        No doses, no prescriptions; a medicine marked avoid_if_symptom is left out and a caution is shown instead."""
        if not symptoms or self.otc is None or self.otc.empty:
            return None
        rows = self.otc[self.otc["symptom"].isin(symptoms)].fillna("")
        if rows.empty:
            return None
        listed, cautions, seen = [], [], set()
        for _, r in rows.iterrows():
            if r["avoid_if_symptom"] and r["avoid_if_symptom"] in symptoms:
                cautions.append(f"{r['medicine']} - {r['caution']}")
                continue
            if r["medicine"] in seen:
                continue
            seen.add(r["medicine"])
            listed.append(f"- {r['medicine']}: {r['role']} {r['caution']}".strip())
        parts = ["General information only - not a prescription or personal advice. For " + ", ".join(symptoms) +
                 ", these over-the-counter options are commonly used:"] if listed else ["General information only - not a prescription or personal advice."]
        parts += listed
        if cautions:
            parts.append("Be careful with: " + "; ".join(cautions))
        uncovered = [x for x in symptoms if x not in set(self.otc["symptom"])]
        if uncovered:
            parts.append("I do not have medicine guidance for " + ", ".join(uncovered) + "; please ask a clinician.")
        parts.append("See a doctor promptly if the problem is severe, getting worse, lasts more than a few days, or comes with "
                     "high fever, repeated vomiting, blood in stool, confusion or breathing difficulty. Ask a pharmacist first if "
                     "you are pregnant, giving it to a child, elderly, have liver, kidney or stomach problems, or take other "
                     "medicines. I cannot recommend a personal dose.")
        return "\n".join(parts)

    def _medicine_reply(self, text):
        """General medicine information from data/medassist_medicine_knowledge_base.csv (no doses, no prescribing)."""
        hit = self.medicine_index.best(text)
        if not hit or self.medicines.empty:
            return None
        rows = self.medicines[self.medicines["medicine"].astype(str).str.strip() == hit["canonical"]]
        if rows.empty:
            return None
        row = rows.iloc[0]
        parts = [f"{row['medicine']} ({clean_display_text(row.get('category', ''))})."]
        for label, col in (("Common uses", "common_uses"), ("Safety", "safety_warnings"), ("Guidance", "usage_guidance")):
            value = clean_display_text(row.get(col, ""))
            if value:
                parts.append(f"{label}: {value}")
        return " ".join(parts)

    def _extract_duration(self, text):
        low = str(text).lower().strip()
        patterns = [
            (r"\b(\d+)\s*(?:day|days|d)\b", "day"),
            (r"\b(\d+)\s*(?:week|weeks|wk|wks)\b", "week"),
            (r"\b(\d+)\s*(?:month|months|mo)\b", "month"),
            (r"\b(\d+)\s*(?:hour|hours|hr|hrs)\b", "hour"),
            (r"\b(\d+)\s*(?:deena|dina|dinagalu|dinagalinda|din|dinon)\b", "day"),   # typed in English letters
            (r"\b(\d+)\s*(?:ದಿನ|ದಿನಗಳು)\b", "day"),
            (r"(\d+)\s*(?:दिन|दिनों)", "day"),
        ]
        for unit, forms in _UNIT.items():
            full = forms.split("|")[0]                                   # "days?" - words need the full unit
            m = re.search(r"(?<![a-z0-9])(\d+(?:\s*(?:-|to)\s*\d+)?)\s*(?:" + forms + r")\b", low) \
                or re.search(r"(?<![a-z0-9])(" + "|".join(_NUMWORDS) + r")\s+" + full + r"\b", low)
            if m:
                n = re.sub(r"\s+", "", m.group(1)).replace("to", "-")
                n = str(_NUMWORDS.get(n, n))
                return f"{n} {unit}{'' if n == '1' else 's'}"
        m = re.search(r"\b(couple of|few|several)\s+(day|week|month|hour)s?\b", low)
        if m:
            return {"couple of": "about 2", "few": "a few", "several": "several"}[m.group(1)] + f" {m.group(2)}s"
        m = re.search(r"\b(?:since|from)\s+(yesterday|last night|this morning|morning|last week|last month|last year)\b", low)
        if m:
            return "since " + m.group(1)
        for pattern, unit in patterns:
            m = re.search(pattern, low)
            if m:
                return f"{m.group(1)} {unit}{'' if m.group(1) == '1' else 's'}"
        word_durations = [("ಮೂರು ದಿನ", "3 days"), ("ಎರಡು ದಿನ", "2 days"), ("ನಾಲ್ಕು ದಿನ", "4 days"), ("तीन दिन", "3 days"), ("दो दिन", "2 days"), ("चार दिन", "4 days")]
        for phrase, value in word_durations:
            if phrase in low: return value
        if re.search(r"\b(today|since today|ಇಂದಿನಿಂದ|आज से)\b", low):
            return "since today"
        return ""

    def _more_entities(self, text, symptoms):
        """Disease / medicine / dataset entities for the analysis panel (chips only; they never change the answer)."""
        out, seen = [], {("SYMPTOM", x.lower()) for x in symptoms}
        def add(name, etype, source):
            if (etype, name.lower()) not in seen:
                seen.add((etype, name.lower()))
                out.append({"text": name, "type": etype, "confidence": None, "source": source})
        for h in self.disease_index.find(text):
            if h["method"] == "exact":
                add(h["canonical"], "DISEASE", "disease knowledge base + aliases")
        for h in self.medicine_index.find(text):
            if h["method"] == "exact":
                add(h["canonical"], "MEDICATION", "medicine knowledge base")
        for etype, name, alias in entity_hits(self.entity_index, text):
            if etype == "SYMPTOM" and self._alias_norm.get(alias) in symptoms:
                continue
            add(name, etype, "entity lexicon / NER dataset")
        return out

    def _is_followup(self, text):
        if is_time_or_severity_answer(text):        # "from yesterday", "since morning", "very severe", "ನಿನ್ನೆಯಿಂದ"
            return True
        low = str(text).lower().strip()
        return bool(re.fullmatch(r"(?:" + _NUM + r"\s*(?:days?|weeks?|months?|hours?)|\d+|\d+\s*(?:deena|dina|dinagalu|dinagalinda|din|dinon)|\d+\s*(?:days?|d|weeks?|wks?|months?|hours?|hrs?)|since yesterday|since today|yesterday|today|mild|moderate|severe|for \d+.*|\d+ ದಿನ(?:ಗಳಿಂದ)?|\d+ दिन(?:ों)? से)[.! ]*", low))

    def chat(self, text, language="auto", session_id="default"):
        lang = self._lang(text, language)
        state = self.sessions[session_id]
        prev = state.get("slots", {})
        # A short follow-up such as "3" or "3 deena" keeps the language of the conversation.
        if language == "auto" and prev.get("language") and (prev.get("symptoms") or state.get("last")) \
                and self._is_followup(text) and not self._find_symptoms(text):
            lang = prev["language"]
        s = STRINGS[lang]
        only_denial, denied = self.denied.only_denial(text)
        for saved in (state.get("slots", {}), state.get("last", {})):        # "no fever" removes fever from what was told before
            if saved.get("symptoms"):
                saved["symptoms"] = [x for x in saved["symptoms"] if x not in denied and (denied or not only_denial)]
        if only_denial:
            return self._denial_answer(text, lang, session_id, denied)
        current_symptoms = self._find_symptoms(text)
        previous_slots = dict(state.get("slots", {}))
        if not previous_slots.get("symptoms"):        # "ok" or a question in between does not lose the symptoms
            previous_slots.update({k: v for k, v in state.get("last", {}).items() if v})
        followup = not current_symptoms and self._is_followup(text) and bool(previous_slots.get("symptoms"))
        duration = ("" if re.search(r"half", text, re.I) else self._extract_duration(text)) or find_duration(text, followup)
        # "I also have fever", "and headache": add to the symptoms already told
        if current_symptoms and previous_slots.get("symptoms") and _ALSO.search(normalize(text)):
            current_symptoms = list(dict.fromkeys(list(previous_slots["symptoms"]) + current_symptoms))
            duration = duration or previous_slots.get("duration", "")
        how_severe = severity(text, followup) if followup or current_symptoms else ""
        if current_symptoms and _ALSO.search(normalize(text)):
            how_severe = how_severe or previous_slots.get("severity", "")
        symptoms = current_symptoms or (previous_slots.get("symptoms", []) if followup else [])
        if followup and not duration and re.fullmatch(r"\d+\s*", str(text)):
            duration = f"{int(str(text))} days (assumed)"      # bare number answering "how long?"
        if followup:
            duration = duration or previous_slots.get("duration", "")
            how_severe = how_severe or previous_slots.get("severity", "")
            intent = "symptom_check"
        else:
            intent = self._intent(text, symptoms)
        # "tell me the tablets for this?": no medicine named -> use the symptoms from the previous message.
        remembered = previous_slots.get("symptoms") or state.get("last", {}).get("symptoms") or []
        if intent == "medicine_information" and not current_symptoms and not self.medicine_index.best(text) and remembered:
            symptoms, followup = list(remembered), True
            duration = duration or previous_slots.get("duration", "") or state.get("last", {}).get("duration", "")
        # Unknown message: the administrative-intent model (trained on healthcare_intent_train.csv) may recognise it.
        ml_intent = None
        if intent == "unknown" and not symptoms and not followup and len(normalize(text).split()) >= 3:   # not "hello there"
            ml_intent = self.ml.admin_intent(text)
            if ml_intent:
                intent = "administrative_request"
        diseases = [h["canonical"] for h in self.disease_index.find(text)]
        rule_hits = match_risk_rules(normalize(text), diseases, self.risk_rules)   # data/medassist_risk_assessment_rules.csv
        if intent not in ("preventive_care", "medicine_information"):
            rule_hits = add_trigger_hits(drop_denied(text), rule_hits, self.risk_rules, self.risk_triggers)   # medassist_risk_triggers.csv
        emergency_rules = [h for h in rule_hits if h["level"] == "EMERGENCY"]
        urgent_rules = [h for h in rule_hits if h["level"] != "EMERGENCY"]
        emergency = self._emergency(text, symptoms) or bool(emergency_rules)
        # Named emergencies: heart attack, sepsis, stroke, severe bleeding... (not "how to prevent a stroke" or medicine questions)
        named = []
        if intent not in ("preventive_care", "medicine_information"):
            clean = drop_denied(text)
            now = [h["canonical"] for h in self.disease_index.find(clean)]
            named = self.emergency_card.reasons(clean, now)
            # A disease plus one of its own warning signs (red_flag_symptoms in the knowledge base) is an emergency. The disease
            # may be in the message just before: "high blood pressure", then "I feel confused".
            if not is_informational(normalize(clean)) or is_personal(normalize(clean)):
                named += self.emergency_card.reported_signs(clean, now or state.get("diseases", []))
        elif intent == "medicine_information":          # "I took too many tablets" is not a medicine question
            named = [x for x in self.emergency_card.reasons(drop_denied(text), []) if x in ("poison", "crisis", "unconscious", "choking", "allergy")]
        crisis = "crisis" in named
        emergency = emergency or bool(named)
        emergency_reasons = [x for x in symptoms if x in {"difficulty breathing", "chest pain"}] + [h["condition"] for h in emergency_rules]
        emergency_reasons += [x for x in named if x not in ("heart", "crisis") and x.lower() not in " ".join(emergency_reasons)]
        if emergency and not emergency_reasons:
            emergency_reasons = ["emergency warning phrase"]
        risk = assess_urgency(normalize(text), symptoms, diseases, emergency, emergency_reasons,
                              duration, followup, lang, s["emergency"])
        if how_severe and "severity" in risk.get("missing_info", []):
            risk["missing_info"].remove("severity")
        high_bp = not emergency and any(h["rule_id"] == "R007" for h in urgent_rules) and very_high_bp(text)
        card_diseases = diseases or (["Hypertension"] if high_bp else [])
        if not emergency:
            risk["emergency_if"] = self.emergency_card.warning_signs(card_diseases)      # "becomes an emergency if ..."
        if rule_hits:
            risk["rules"] = [{"rule_id": h["rule_id"], "condition": h["condition"], "source": h["source"]} for h in rule_hits]
        if urgent_rules and not emergency:
            # URGENT rule: keep the 3-status contract, but advise prompt clinical advice.
            ut = URGENCY_TEXT[lang]
            risk["level"], risk["urgent"] = ASSESSMENT_NEEDED, True
            risk["label"] = ut["label"][ASSESSMENT_NEEDED] + " - " + {"en": "prompt clinical advice recommended", "kn": "ತ್ವರಿತ ವೈದ್ಯಕೀಯ ಸಲಹೆ ಶಿಫಾರಸು", "hi": "शीघ्र चिकित्सकीय सलाह उचित"}[lang]
            risk["reasons"] = list(dict.fromkeys(risk["reasons"] + [h["condition"] for h in urgent_rules]))
            risk["action"] = urgent_rules[0]["action"] + ". " + ut["action"][ASSESSMENT_NEEDED]
        entities = [{"text": symptom, "type": "SYMPTOM", "confidence": None, "source": "multilingual local symptom dictionary"} for symptom in symptoms]
        entities += self._more_entities(text, symptoms)

        if crisis:
            response = CRISIS_REPLY[lang]
        elif high_bp:
            response = BP_REPLY[lang]
        elif emergency:
            response = s["emergency"]
            about = self._disease_reply(text, lang) if set(named) & self.emergency_card.always else None
            if about:
                response += "\n\n" + about
            if emergency_rules:
                response += "\n\n" + "; ".join(f"{h['condition']} ({h['source']})" for h in emergency_rules)
        elif intent == "administrative_request":
            response = ADMIN_REPLY[lang].format(label=ml_intent[0])
        elif intent == "greeting":
            response = s["greeting"]
        elif intent == "conversation":
            low = text.lower()
            if small_talk(low) in SMALL_TALK:
                response = SMALL_TALK[small_talk(low)][lang]
            elif any(x in low for x in ["thank you", "thanks", "ಧನ್ಯವಾದ", "धन्यवाद"]):
                response = {"en":"You're welcome! You can ask me about symptoms, general health information, prevention, or medicine safety.","kn":"ಸ್ವಾಗತ! ಲಕ್ಷಣಗಳು, ಸಾಮಾನ್ಯ ಆರೋಗ್ಯ ಮಾಹಿತಿ, ತಡೆಗಟ್ಟುವಿಕೆ ಅಥವಾ ಔಷಧಿ ಸುರಕ್ಷತೆ ಬಗ್ಗೆ ಕೇಳಬಹುದು.","hi":"आपका स्वागत है! आप लक्षणों, सामान्य स्वास्थ्य जानकारी, बचाव या दवा सुरक्षा के बारे में पूछ सकते हैं।"}[lang]
            elif any(x in low for x in ["bye", "goodbye", "ವಿದಾಯ", "अलविदा"]):
                response = {"en":"Goodbye! Take care. If you have urgent symptoms, seek medical care.","kn":"ವಿದಾಯ! ಆರೋಗ್ಯದ ಕಾಳಜಿ ವಹಿಸಿ. ತುರ್ತು ಲಕ್ಷಣಗಳಿದ್ದರೆ ವೈದ್ಯಕೀಯ ಸಹಾಯ ಪಡೆಯಿರಿ.","hi":"अलविदा! अपना ध्यान रखें। आपात लक्षण हों तो चिकित्सा सहायता लें।"}[lang]
            elif any(x in low for x in ["how are you", "ನೀವು ಹೇಗಿದ್ದೀರಿ", "आप कैसे हैं"]):
                response = {"en":"I'm ready to help with general health information. What would you like to know?","kn":"ಸಾಮಾನ್ಯ ಆರೋಗ್ಯ ಮಾಹಿತಿಯಲ್ಲಿ ಸಹಾಯ ಮಾಡಲು ಸಿದ್ಧನಿದ್ದೇನೆ. ನಿಮಗೆ ಏನು ತಿಳಿಯಬೇಕು?","hi":"मैं सामान्य स्वास्थ्य जानकारी में मदद के लिए तैयार हूँ। आप क्या जानना चाहते हैं?"}[lang]
            else:
                response = s["help"]
        elif symptoms and intent != "medicine_information":
            labels = {
                "en": {"fever":"fever", "headache":"headache", "cough":"cough", "vomiting":"vomiting", "nausea":"nausea", "diarrhea":"diarrhea", "abdominal pain":"abdominal pain", "difficulty breathing":"difficulty breathing", "chest pain":"chest pain", "dizziness":"dizziness", "rash":"rash", "body pain":"body pain", "sore throat":"sore throat"},
                "kn": {"fever":"ಜ್ವರ", "headache":"ತಲೆನೋವು", "cough":"ಕೆಮ್ಮು", "vomiting":"ವಾಂತಿ", "nausea":"ವಾಕರಿಕೆ", "diarrhea":"ಅತಿಸಾರ", "abdominal pain":"ಹೊಟ್ಟೆ ನೋವು", "difficulty breathing":"ಉಸಿರಾಟದ ತೊಂದರೆ", "chest pain":"ಎದೆ ನೋವು", "dizziness":"ತಲೆ ಸುತ್ತು", "rash":"ಚರ್ಮದ ದದ್ದು", "body pain":"ದೇಹ ನೋವು", "sore throat":"ಗಂಟಲು ನೋವು"},
                "hi": {"fever":"बुखार", "headache":"सिरदर्द", "cough":"खाँसी", "vomiting":"उल्टी", "nausea":"मतली", "diarrhea":"दस्त", "abdominal pain":"पेट दर्द", "difficulty breathing":"साँस लेने में कठिनाई", "chest pain":"सीने में दर्द", "dizziness":"चक्कर", "rash":"त्वचा पर दाने", "body pain":"बदन दर्द", "sore throat":"गले में खराश"}
            }
            lines = [f"**{s['symptoms']}:** " + ", ".join(labels[lang].get(x) or self._local_name(x, lang) for x in symptoms)]
            if duration:
                if lang == "kn": lines.append(f"**ಅವಧಿ:** {say_duration(duration, lang)}.")
                elif lang == "hi": lines.append(f"**अवधि:** {say_duration(duration, lang)}।")
                else: lines.append(f"**Duration you reported:** {duration}.")
            elif followup:
                if lang == "kn": lines.append("ನಿಮ್ಮ ಹಿಂದಿನ ಸಂದೇಶದಲ್ಲಿನ ಲಕ್ಷಣಗಳ ಬಗ್ಗೆ ಮುಂದುವರಿಸುತ್ತಿದ್ದೇನೆ.")
                elif lang == "hi": lines.append("मैं आपके पिछले संदेश में बताए गए लक्षणों के बारे में ही आगे बता रहा हूँ।")
                else: lines.append("I’m continuing with the symptoms you mentioned earlier.")
            if how_severe:
                lines.append(f"**{ {'en': 'Severity you reported', 'kn': 'ತೀವ್ರತೆ', 'hi': 'गंभीरता'}[lang] }:** {SEVERITY_NAMES.get(lang, {}).get(how_severe, how_severe)}.")
            lines += ["", f"**{s['precautions']}:**"]
            for symptom in symptoms:
                item = SYMPTOMS[symptom]
                for precaution in item[lang]:
                    lines.append("• " + precaution)
            if duration and lasted_several_days(duration):
                if lang == "kn": lines.append("• ಲಕ್ಷಣಗಳು ಈಗಾಗಲೇ ಹಲವು ದಿನಗಳಿಂದ ಇದ್ದರೆ, ಇಂದು ವೈದ್ಯಕೀಯ ಸಲಹೆ ಪಡೆಯಿರಿ; ತೀವ್ರವಾಗಿದ್ದರೆ ತುರ್ತು ಚಿಕಿತ್ಸೆ ಪಡೆಯಿರಿ.")
                elif lang == "hi": lines.append("• यदि लक्षण कई दिनों से हैं, तो आज ही चिकित्सकीय सलाह लें; गंभीर होने पर आपात चिकित्सा लें।")
                else: lines.append("• Since symptoms have lasted several days, arrange medical advice today; seek urgent care sooner if they are severe or worsening.")
            elif how_severe == "severe":
                lines.append("• " + {"en": "Since it is severe, please see a doctor today. Call 112 if it becomes unbearable or you feel faint or breathless.",
                                     "kn": "ಇದು ತೀವ್ರವಾಗಿರುವುದರಿಂದ ಇಂದೇ ವೈದ್ಯರನ್ನು ಕಾಣಿ. ತಡೆಯಲಾಗದಷ್ಟು ಹೆಚ್ಚಾದರೆ, ಮೂರ್ಛೆ ಬಂದಂತಾದರೆ ಅಥವಾ ಉಸಿರಾಟ ಕಷ್ಟವಾದರೆ 112 ಗೆ ಕರೆ ಮಾಡಿ.",
                                     "hi": "यह गंभीर है, इसलिए आज ही डॉक्टर से मिलें। असहनीय हो जाए, बेहोशी लगे या साँस फूले तो 112 पर कॉल करें।"}[lang])
            if not duration:
                lines += ["", s["duration"]]
            lines += ["", s["disclaimer"]]
            response = "\n".join(lines)
        elif intent == "preventive_care":
            response = s["prevention"]
        elif intent == "medicine_information":
            detail = self._medicine_reply(text) or self._otc_guidance_reply(symptoms)
            if not detail and not symptoms and re.search(REFERS_TO_SYMPTOMS, normalize(text)):
                detail = None
                response = NEED_SYMPTOMS_REPLY[lang]
            elif detail:
                response = detail if lang == "en" else ("ಔಷಧಿಯ ಬಗ್ಗೆ ಸಾಮಾನ್ಯ ಮಾಹಿತಿ: " + detail + " ವೈಯಕ್ತಿಕ ಪ್ರಮಾಣವನ್ನು ಸೂಚಿಸುವುದಿಲ್ಲ; ವೈದ್ಯರು/ಔಷಧ ತಜ್ಞರನ್ನು ಸಂಪರ್ಕಿಸಿ.") if lang == "kn" else ("दवा के बारे में सामान्य जानकारी: " + detail + " मैं व्यक्तिगत खुराक नहीं बता सकता; डॉक्टर/फार्मासिस्ट से पूछें।")
            else:
                # The supplied project datasets do not contain a complete verified drug monograph for every tablet name.
                response = {"en":"I recognized this as a possible medicine query, but I do not have a verified medicine-specific entry for that name in the local knowledge base. Please check the exact generic name and ask a pharmacist/clinician about its uses, side effects, interactions, and suitability. Do not start, stop, or change a medicine based only on this chatbot.", "kn":"ಇದು ಔಷಧಿಗೆ ಸಂಬಂಧಿಸಿದ ಪ್ರಶ್ನೆಯೆಂದು ಗುರುತಿಸಿದ್ದೇನೆ; ಆದರೆ ಈ ಹೆಸರಿನ ಬಗ್ಗೆ ಪರಿಶೀಲಿತ ಔಷಧಿ-ನಿರ್ದಿಷ್ಟ ಮಾಹಿತಿ ಸ್ಥಳೀಯ ಜ್ಞಾನಕೋಶದಲ್ಲಿ ಇಲ್ಲ. ಸರಿಯಾದ ಔಷಧಿ ಹೆಸರನ್ನು ಪರಿಶೀಲಿಸಿ, ಬಳಕೆ, ಅಡ್ಡಪರಿಣಾಮಗಳು ಮತ್ತು ಪರಸ್ಪರ ಕ್ರಿಯೆಗಳ ಬಗ್ಗೆ ವೈದ್ಯರು/ಔಷಧ ತಜ್ಞರನ್ನು ಕೇಳಿ.", "hi":"मैंने इसे दवा से जुड़ा प्रश्न पहचाना है, लेकिन इस नाम के लिए स्थानीय ज्ञान-संग्रह में सत्यापित विशिष्ट जानकारी नहीं है। सही दवा का नाम जाँचें और उपयोग, दुष्प्रभाव व अन्य दवाओं के साथ प्रभाव के बारे में डॉक्टर/फार्मासिस्ट से पूछें।"}[lang]
        elif intent == "report_analysis":
            response = {"en": "Please upload a PDF/image or paste the report text. Text extraction can be wrong; have results interpreted by a qualified clinician.", "kn": "PDF/ಚಿತ್ರವನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ ಅಥವಾ ವರದಿ ಪಠ್ಯವನ್ನು ಅಂಟಿಸಿ. ಪಠ್ಯ ಹೊರತೆಗೆಯುವಲ್ಲಿ ತಪ್ಪುಗಳಿರಬಹುದು; ಫಲಿತಾಂಶಗಳನ್ನು ವೈದ್ಯರಿಂದ ಪರಿಶೀಲಿಸಿ.", "hi": "PDF/चित्र अपलोड करें या रिपोर्ट का पाठ भेजें। पाठ निकालने में गलती हो सकती है; परिणामों की जाँच योग्य चिकित्सक से कराएँ."}[lang]
        elif intent == "health_information":
            reply = self._disease_reply(text, lang)
            if reply:
                response = reply
                if risk["level"] == ASSESSMENT_NEEDED:
                    response += "\n\n" + risk["action"]
            elif any(x in text.lower() for x in ["diabetes", "ಮಧುಮೇಹ", "मधुमेह"]):
                response = {"en":"Diabetes is a long-term condition in which blood glucose is too high. Common types include type 1 and type 2. Symptoms can include increased thirst and urination, tiredness, and blurred vision, though some people have few symptoms. Diagnosis requires appropriate testing by a healthcare professional.","kn":"ಮಧುಮೇಹವು ರಕ್ತದಲ್ಲಿನ ಗ್ಲೂಕೋಸ್ ಮಟ್ಟ ಹೆಚ್ಚಾಗಿರುವ ದೀರ್ಘಕಾಲದ ಸ್ಥಿತಿ. ಸಾಮಾನ್ಯ ಲಕ್ಷಣಗಳಲ್ಲಿ ಹೆಚ್ಚು ದಾಹ, ಹೆಚ್ಚು ಮೂತ್ರ ವಿಸರ್ಜನೆ, ದಣಿವು ಮತ್ತು ದೃಷ್ಟಿ ಮಸುಕಾಗುವುದು ಸೇರಬಹುದು; ಕೆಲವರಿಗೆ ಲಕ್ಷಣಗಳು ಕಡಿಮೆ ಇರಬಹುದು. ವೈದ್ಯಕೀಯ ಪರೀಕ್ಷೆಯಿಂದಲೇ ರೋಗನಿರ್ಣಯ ಮಾಡಬೇಕು.","hi":"मधुमेह एक दीर्घकालिक स्थिति है जिसमें रक्त में ग्लूकोज़ अधिक होता है। लक्षणों में अधिक प्यास, बार-बार पेशाब, थकान और धुंधला दिखना शामिल हो सकते हैं, हालांकि कुछ लोगों में लक्षण कम होते हैं। निदान के लिए स्वास्थ्य पेशेवर द्वारा जाँच आवश्यक है।"}[lang]
            else:
                response = {"en":"I can share general health information, but my local verified knowledge base may not contain this topic. Tell me the disease or question more specifically, and confirm important decisions with a healthcare professional.","kn":"ಸಾಮಾನ್ಯ ಆರೋಗ್ಯ ಮಾಹಿತಿ ನೀಡಬಹುದು; ಆದರೆ ನನ್ನ ಸ್ಥಳೀಯ ಪರಿಶೀಲಿತ ಜ್ಞಾನಕೋಶದಲ್ಲಿ ಈ ವಿಷಯ ಇರದೇ ಇರಬಹುದು. ರೋಗದ ಹೆಸರು ಅಥವಾ ಪ್ರಶ್ನೆಯನ್ನು ಇನ್ನಷ್ಟು ಸ್ಪಷ್ಟವಾಗಿ ತಿಳಿಸಿ. ಪ್ರಮುಖ ನಿರ್ಧಾರಗಳಿಗೆ ವೈದ್ಯರನ್ನು ಸಂಪರ್ಕಿಸಿ.","hi":"मैं सामान्य स्वास्थ्य जानकारी दे सकता हूँ, लेकिन मेरे स्थानीय सत्यापित ज्ञान-संग्रह में यह विषय न भी हो सकता है। बीमारी या प्रश्न को स्पष्ट रूप से बताएँ और महत्वपूर्ण निर्णयों के लिए स्वास्थ्य पेशेवर से सलाह लें।"}[lang]
        else:
            response = s["no_symptom"] if intent == "unknown" else s["help"]
            if intent == "unknown":
                hint = self._did_you_mean(text)
                if hint:
                    response += "\n\n" + {"en": "Did you mean", "kn": "ನೀವು ಹೇಳಲು ಬಯಸಿದ್ದು", "hi": "क्या आपका मतलब है"}[lang] + f": {hint}?"

        # Keep the symptom context when the user replies with only duration/severity.
        if symptoms:
            combined = list(dict.fromkeys((previous_slots.get("symptoms", []) if followup else []) + symptoms))
        else:
            combined = previous_slots.get("symptoms", []) if followup else []
        saved_duration = duration or (previous_slots.get("duration", "") if followup else "")
        # Dataset symptom patterns (Symptom2Disease / Disease-and-symptoms models): only for personal symptom
        # descriptions with >= 2 recognised symptoms and a minimum model score. Not a diagnosis.
        predictions = []
        if intent == "symptom_check" and risk["level"] == ASSESSMENT_NEEDED and not emergency:
            predictions = self.ml.patterns(text, len(symptoms))
        state["diseases"] = card_diseases
        state["history"].append({"user": text, "assistant": response})
        if combined:
            state["last"] = {"symptoms": combined, "duration": saved_duration, "severity": how_severe}     # survives unrelated messages in between
        state["slots"] = {"language": lang, "intent": intent, "symptoms": combined, "risk": risk["level"], "duration": saved_duration, "severity": how_severe}
        return {
            "response": response, "language": lang, "intent": intent,
            "intent_confidence": round(ml_intent[1] * 100, 1) if ml_intent else None,
            "entities": entities, "predictions": predictions, "risk": risk,
            "entity_confidence": None,
            "emergency_card": self.emergency_card.build(text, lang, emergency, risk["reasons"], card_diseases,
                                                         unknown=intent == "unknown" and not symptoms),
            "summary": self.summary(session_id)
        }

    def _denial_answer(self, text, lang, session_id, denied):
        """Answer to a message that only says what the user does not have."""
        state = self.sessions[session_id]
        last = state.get("last", {})
        left = last.get("symptoms") or []
        def name(x):
            if lang != "en":
                return {"Diabetes": {"kn": "ಮಧುಮೇಹ", "hi": "मधुमेह"}, "pain": {"kn": "ನೋವು", "hi": "दर्द"}}.get(x, {}).get(lang) or self._local_name(x, lang)
            return x.lower() if x.istitle() else x
        response = denied_reply(lang, [name(x) for x in denied], [name(x) for x in left])
        risk = assess_urgency("", [], [], False, [], "", False, lang, STRINGS[lang]["emergency"])
        state["diseases"] = []
        state["history"].append({"user": text, "assistant": response})
        state["slots"] = {"language": lang, "intent": "conversation", "symptoms": left, "risk": risk["level"],
                          "duration": last.get("duration", "") if left else "", "severity": last.get("severity", "") if left else ""}
        return {"response": response, "language": lang, "intent": "conversation", "intent_confidence": None, "entities": [], "predictions": [],
                "risk": risk, "entity_confidence": None, "emergency_card": None, "summary": self.summary(session_id)}

    def card_for_saved(self, user_text, reply):
        """Emergency card for a saved chat message, so it is still there when an old chat is reopened."""
        if user_text.startswith("Uploaded file analysis:") or self.denied.only_denial(user_text)[0]:
            return None
        lang = next((k for k, v in STRINGS.items() if reply.startswith((v["emergency"], CRISIS_REPLY[k]))), None)
        diseases = [h["canonical"] for h in self.disease_index.find(user_text)] or (["Hypertension"] if reply in BP_REPLY.values() else [])
        return self.emergency_card.build(user_text, lang or self.detect_language(user_text), bool(lang),
                                         self._find_symptoms(user_text), diseases)

    def summary(self, session_id="default"):
        state = self.sessions[session_id]
        slots = state["slots"]
        return {"language": slots.get("language", "en"), "intent": slots.get("intent", ""),
                "symptoms": slots.get("symptoms", []), "duration": slots.get("duration", ""), "risk": slots.get("risk", ""), "turns": len(state["history"])}

    def _ocr_image(self, image):
        import os
        import pytesseract
        from PIL import Image, ImageOps, ImageEnhance, ImageFilter
        # Try the usual Windows install locations if tesseract.exe is not on PATH.
        candidates = [
            os.environ.get("TESSERACT_CMD", ""),
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        ]
        if not pytesseract.pytesseract.tesseract_cmd or pytesseract.pytesseract.tesseract_cmd == "tesseract":
            for candidate in candidates:
                if candidate and Path(candidate).is_file():
                    pytesseract.pytesseract.tesseract_cmd = candidate
                    break
        img = ImageOps.exif_transpose(image).convert("RGB")
        # Enlarge small report photos and improve contrast for printed text.
        if img.width < 1800:
            scale = min(3, max(1, 1800 // max(img.width, 1)))
            if scale > 1:
                img = img.resize((img.width * scale, img.height * scale))
        img = ImageOps.grayscale(img)
        img = ImageEnhance.Contrast(img).enhance(1.8)
        img = img.filter(ImageFilter.SHARPEN)
        return pytesseract.image_to_string(img, config="--oem 3 --psm 6")

    def _report_precautions(self, text):
        low = text.lower()
        precautions = []
        # Only report what the document itself explicitly marks as high/low/abnormal.
        abnormal_terms = re.findall(r"[^\n]{0,50}(?:high|low|abnormal|critical|positive|reactive|elevated|decreased|↑|↓)[^\n]{0,70}", text, flags=re.I)
        if abnormal_terms:
            precautions.append("The extracted report appears to mark these entries as high/low/abnormal: " + " | ".join(x.strip() for x in abnormal_terms[:6]))
            precautions.append("Ask your clinician to explain each flagged result in the context of your symptoms, age, medicines, and the lab's reference ranges.")
        else:
            # Show numeric result/reference-range lines without claiming that they are abnormal.
            value_lines = [line.strip() for line in text.splitlines() if re.search(r"\d", line) and re.search(r"(range|reference|result|\bmg|\bmmol|\bg\/|\bmmhg|\bcount|\b%|\bIU|\bU\/L|\bng)", line, re.I)]
            if value_lines:
                precautions.append("Review these extracted result lines with a clinician: " + " | ".join(value_lines[:6]))
                precautions.append("This prototype does not independently diagnose or classify lab values; reference ranges and units differ by laboratory.")
            else:
                precautions.append("No clear lab result/reference-range lines were recognized. Check the original report or upload a sharper, well-lit image/PDF.")
        urgent_words = ["critical", "urgent", "panic value", "immediate attention", "positive for", "severely low", "severely high"]
        if any(w in low for w in urgent_words):
            precautions.append("The extracted text may contain a critical/urgent flag. Contact the ordering clinician promptly; if you feel seriously unwell, seek urgent medical care.")
        precautions.extend([
            "OCR can misread digits, decimal points, units, and +/- signs; verify every value against the original report.",
            "Do not start, stop, or change medicines based only on this automated summary.",
            "A qualified healthcare professional should interpret concerning results."
        ])
        return precautions

    def analyze_upload(self, path: Path):
        ext = path.suffix.lower(); text = ""; warning = ""; ocr_missing = False
        if ext == ".pdf":
            try:
                from pypdf import PdfReader
                text = "\n".join((page.extract_text() or "") for page in PdfReader(str(path)).pages)
            except Exception as e:
                warning = f"PDF text extraction failed: {e}"
            if len(text.strip()) < 30:
                # Scanned PDFs need PyMuPDF plus Tesseract installed separately.
                try:
                    import fitz
                    doc = fitz.open(str(path))
                    chunks = []
                    for page in doc[:5]:
                        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                        from PIL import Image
                        import io
                        chunks.append(self._ocr_image(Image.open(io.BytesIO(pix.tobytes("png")))))
                    scanned_text = "\n".join(chunks)
                    if len(scanned_text.strip()) > len(text.strip()): text = scanned_text
                except Exception as e:
                    warning = (warning + " | " if warning else "") + "This may be a scanned PDF. Install PyMuPDF and Tesseract OCR to read scanned pages. " + str(e)
        elif ext in {".txt", ".csv"}:
            text = path.read_text(encoding="utf-8", errors="ignore")[:100000]
        else:
            try:
                from PIL import Image
                with Image.open(path) as img:
                    text = self._ocr_image(img)
            except Exception as e:
                ocr_missing = type(e).__name__ in ("TesseractNotFoundError", "ModuleNotFoundError")      # the page then reads the photo itself, see camera.js
                warning = "Could not OCR this image. Install Tesseract OCR for Windows, then restart the terminal. " + str(e)
        extracted = text.strip()[:20000]
        if not extracted:
            warning = (warning + " | " if warning else "") + "No readable text was extracted. Try a sharp, straight, well-lit photo or a text-based PDF."
            precautions = ["No report values could be safely reviewed because no text was extracted.", "Try uploading a sharper image or a PDF with selectable text.", "For a scanned PDF, install PyMuPDF in Python and Tesseract OCR for Windows.", "Do not change medicines based on this output; ask a clinician to review the original report."]
        else:
            precautions = self._report_precautions(extracted)
        return {"filename": path.name, "extracted_text": extracted or "No readable text was extracted.",
                "warning": warning, "precautions": precautions, "ocr_missing": ocr_missing}

    @property
    def dataset_report(self):
        """Used by /api/datasets (was referenced by routes.py but missing)."""
        return {"knowledge_base_rows": int(len(self.kb)), "medicine_rows": int(len(self.medicines)),
                "disease_alias_rows": int(len(self.disease_aliases)), "symptom_alias_rows": int(len(self.symptom_aliases)),
                "symptom_aliases_loaded": len(self.aliases), "risk_rules_loaded": len(self.risk_rules),
                "ml_models_ready": self.ml.ready, "ml_error": self.ml.error, "files": dataset_overview(self.data_dir)}

    def status(self):
        return {"knowledge_rows": int(len(self.kb)), "risk_rules": len(self.risk_rules), "ml_ready": self.ml.ready, "medicine_rows": int(len(self.medicines)), "disease_alias_rows": int(len(self.disease_aliases)), "lexicon_entries": len(self.aliases),
                "intent_classes": 4, "symptom_classes": len(SYMPTOMS), "mode": "multilingual local symptom rules"}
