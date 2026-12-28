"""Connectors for the datasets that used to sit unused: risk rules, entity lexicon, NER examples, ML models.
All knowledge stays in data/*.csv; this module only reads it. Everything here is additive: if a file or model
is missing, the chatbot simply behaves as before."""
import re
from pathlib import Path
from .matcher import AliasIndex, normalize, is_negated
from .emergency import _mentions
from .urgency import is_informational, is_personal

# ---------------------------------------------------------------- risk rules (medassist_risk_assessment_rules.csv)
_SPLIT = re.compile(r";|,|(?<!\d)/(?!\d)|\bor\b|\bplus\b", re.I)


def build_risk_rules(df, disease_index):
    """Turn each CSV rule into clauses. A rule that names a disease only fires when that disease is mentioned."""
    rules = []
    if df is None or df.empty or "red_flag_indicators" not in df.columns:
        return rules
    for _, row in df.fillna("").iterrows():
        condition = str(row.get("risk_condition", ""))
        level = "EMERGENCY" if str(row.get("risk_level", "")).strip().upper() == "EMERGENCY" else "URGENT"
        context = {h["canonical"] for h in disease_index.find(condition) if h["method"] == "exact"}
        raw = str(row["red_flag_indicators"])
        clauses = [normalize(c) for c in _SPLIT.split(raw)]
        min_words = 2 if context else 3          # generic rules need a longer, more specific phrase
        clauses = [c for c in clauses if len(c.split()) >= min_words]
        rules.append({"id": str(row.get("rule_id", "")), "condition": condition, "level": level,
                      "context": context, "clauses": list(dict.fromkeys(clauses)),
                      "needs_two": " plus " in f" {raw.lower()} ",     # compound rules need two findings
                      "action": str(row.get("recommended_system_action", "")), "source": str(row.get("source_basis", ""))})
    return rules


def match_risk_rules(norm_text, diseases, rules):
    padded = f" {norm_text} "
    tokens = norm_text.split()
    hits = []
    for rule in rules:
        if rule["context"] and not (rule["context"] & set(diseases)):
            continue
        matched = []
        for clause in rule["clauses"]:
            pos = padded.find(f" {clause} ")
            if pos < 0:
                continue
            start = len(padded[:pos].split()) if pos > 0 else 0
            if is_negated(tokens, start):
                continue
            matched.append(clause)
        if matched and (len(matched) >= 2 or not rule["needs_two"]):
            hits.append({"rule_id": rule["id"], "condition": rule["condition"], "level": rule["level"],
                         "action": rule["action"], "source": rule["source"], "matched": matched})
    return hits


# Everyday wordings for the same 12 rules (medassist_risk_triggers.csv). "all_of" holds groups separated by "&"; a rule
# fires when every group has at least one of its "|" words in the message. The level comes from the rules file unless given.
def build_risk_triggers(df):
    if df is None or df.empty or "all_of" not in df.columns:
        return []
    return [{"id": str(r["rule_id"]).strip(), "level": str(r.get("level", "")).strip().upper(),
             "groups": [[w.strip() for w in g.split("|") if w.strip()] for g in str(r["all_of"]).split("&")]}
            for _, r in df.fillna("").iterrows()]


def very_high_bp(text):
    """A reading such as "bp 190/125": 180 or more over anything, or anything over 120 or more."""
    if not re.search(r"\bb\.?p\b|pressure|ಬಿಪಿ|ರಕ್ತದೊತ್ತಡ|बीपी|रक्तचाप", text, re.I):
        return False
    for high, low in re.findall(r"(?<!\d)(\d{2,3})\s*(?:/|over|by)\s*(\d{2,3})(?!\d)", text, re.I):
        high, low = int(high), int(low)
        if 90 <= high <= 300 and 40 <= low < high and (high >= 180 or low >= 120):
            return True
    return False


def add_trigger_hits(text, hits, rules, triggers):
    """Add the rules reported in everyday words. "What is ..." questions are left alone."""
    norm = normalize(text)
    if is_informational(norm) and not is_personal(norm):
        return hits
    if very_high_bp(text):
        norm += " bpcrisis"
    by_id, found = {r["id"]: r for r in rules}, {h["rule_id"]: h for h in hits}
    wanted = [(r["id"], "") for r in rules if _mentions(norm, r["condition"])]        # the risk named as in the rules file
    wanted += [(t["id"], t["level"]) for t in triggers if all(any(_mentions(norm, w) for w in g) for g in t["groups"])]
    for rule_id, level in wanted:
        rule = by_id.get(rule_id)
        if not rule:
            continue
        level = level or rule["level"]
        old = found.get(rule_id)
        if old is None or (level == "EMERGENCY" and old["level"] != "EMERGENCY"):
            found[rule_id] = {"rule_id": rule_id, "condition": rule["condition"], "level": level,
                              "action": rule["action"], "source": rule["source"], "matched": []}
    return list(found.values())


# ------------------------------------------- entity lexicon + NER examples (entity chips in the analysis panel)
def build_entity_index(lexicon_df, ner_df):
    entries = []
    if lexicon_df is not None and not lexicon_df.empty and "canonical_entity" in lexicon_df.columns:
        for _, r in lexicon_df.fillna("").iterrows():
            tag = f"{r['entity_type']}|{r['canonical_entity']}"
            for alias in [r["canonical_entity"]] + str(r.get("aliases", "")).split("|"):
                if alias.strip():
                    entries.append((alias.strip(), tag))
    if ner_df is not None and not ner_df.empty and "entity" in ner_df.columns:
        for _, r in ner_df.fillna("").drop_duplicates(["entity", "entity_type"]).iterrows():
            if str(r["entity"]).strip():
                entries.append((str(r["entity"]).strip(), f"{r['entity_type']}|{str(r['entity']).strip()}"))
    return AliasIndex(entries)


_GENERIC = {"high", "low"}   # annotation fragments in the NER examples, not entities on their own


def entity_hits(index, text):
    """Exact (never fuzzy) dataset entities: [(type, name, matched_alias_normalized)]."""
    out = []
    for h in index.find(text, skip_negated=True):
        if h["method"] == "exact" and h["alias"] not in _GENERIC:
            etype, name = h["canonical"].split("|", 1)
            out.append((etype, name, h["alias"]))
    return out


# ------------------------------------------------------------------------- ML models (nlp_models.py)
ADMIN_REPLY = {
    "en": "This looks like a request about \"{label}\". I can't handle appointments, insurance, billing, refills or similar administrative tasks here - please contact your clinic or hospital. I can help with general health information, symptom guidance and medicine safety information.",
    "kn": "ಇದು \"{label}\" ಕುರಿತ ವಿನಂತಿಯಂತೆ ಕಾಣುತ್ತದೆ. ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್, ವಿಮೆ, ಬಿಲ್ಲಿಂಗ್, ರೀಫಿಲ್ ಮುಂತಾದ ಆಡಳಿತಾತ್ಮಕ ಕೆಲಸಗಳನ್ನು ನಾನು ಇಲ್ಲಿ ಮಾಡಲಾಗುವುದಿಲ್ಲ - ದಯವಿಟ್ಟು ನಿಮ್ಮ ಕ್ಲಿನಿಕ್ ಅಥವಾ ಆಸ್ಪತ್ರೆಯನ್ನು ಸಂಪರ್ಕಿಸಿ. ಸಾಮಾನ್ಯ ಆರೋಗ್ಯ ಮಾಹಿತಿ, ಲಕ್ಷಣಗಳ ಮಾರ್ಗದರ್ಶನ ಮತ್ತು ಔಷಧ ಸುರಕ್ಷತಾ ಮಾಹಿತಿಯಲ್ಲಿ ನಾನು ಸಹಾಯ ಮಾಡಬಲ್ಲೆ.",
    "hi": "यह \"{label}\" से जुड़ा अनुरोध लगता है। मैं यहाँ अपॉइंटमेंट, बीमा, बिलिंग, रिफिल जैसे प्रशासनिक काम नहीं कर सकता - कृपया अपने क्लिनिक या अस्पताल से संपर्क करें। मैं सामान्य स्वास्थ्य जानकारी, लक्षण मार्गदर्शन और दवा सुरक्षा जानकारी में मदद कर सकता हूँ।",
}
ML_INTENT_MIN = 0.65        # model probability needed before the administrative fallback is used
ML_PATTERN_MIN = 25.0       # % score needed before a dataset symptom pattern is shown
ML_PATTERN_MIN_SYMPTOMS = 2


class MLBridge:
    """Loads the cached models from models/ (trained by nlp_models.py). Never trains at runtime-critical paths
    unless the cache is invalid; any failure leaves the chatbot working without ML."""

    def __init__(self, data_dir: Path, model_dir: Path):
        self.models, self.error = None, None
        try:
            from .nlp_models import NLPModels
            self.models = NLPModels(data_dir, model_dir, None)
        except Exception as exc:                      # pragma: no cover - defensive
            self.error = f"{type(exc).__name__}: {exc}"

    @property
    def ready(self):
        return self.models is not None

    def admin_intent(self, text):
        if not self.ready:
            return None
        label, prob = self.models.intent(text)
        return (label, prob) if prob >= ML_INTENT_MIN else None

    def patterns(self, text, n_symptoms):
        if not self.ready or n_symptoms < ML_PATTERN_MIN_SYMPTOMS:
            return []
        return [p for p in self.models.symptom_prediction(text) if p["confidence"] >= ML_PATTERN_MIN]


# ----------------------------------------------------------------------------- dataset overview (/api/datasets)
DATASET_ROLES = {
    "medassist_medical_knowledge_base.csv": "disease answers in chat + Library page",
    "medassist_disease_aliases.csv": "disease name variants / misspellings",
    "medassist_symptom_aliases.csv": "symptom wording variants",
    "medassist_medicine_knowledge_base.csv": "medicine answers",
    "medassist_extra_symptoms.csv": "extra symptoms: wordings + precautions in English/Kannada/Hindi (add a row = new symptom)",
    "medassist_otc_guidance.csv": "general over-the-counter options for symptoms ('tablets for this?'), with cautions",
    "medassist_medical_entity_lexicon.csv": "extra disease/symptom aliases + entity chips",
    "medassist_ner_dataset.csv": "entity chips (known symptom/disease/medication mentions)",
    "medassist_risk_assessment_rules.csv": "emergency / urgent warning rules",
    "medassist_risk_triggers.csv": "everyday wordings that switch on the 12 risk rules",
    "medassist_emergency_contacts.csv": "tap-to-call numbers on the emergency card",
    "medassist_emergency_hints.csv": "condition hints on the emergency card",
    "healthcare_intent_train.csv": "trains the administrative-intent model (fallback for unknown messages)",
    "Symptom2Disease.csv": "trains the symptom-pattern model",
    "Disease and symptoms dataset.csv": "trains the symptom-pattern model",
    "converstional healthcare datasets.json": "read only by nlp_models as a fallback training source; NOT used for answers (unverified doctor replies)",
}


def dataset_overview(data_dir: Path):
    rows = []
    for p in sorted(data_dir.rglob("*")):
        if p.is_file():
            rows.append({"file": p.name, "size_bytes": p.stat().st_size, "role": DATASET_ROLES.get(p.name, "not used")})
    return rows


# Shown when someone asks for tablets "for this" but no symptoms have been described in the conversation yet.
NEED_SYMPTOMS_REPLY = {
    "en": "Tell me your symptoms first (for example: \"I have a headache for two days\") and I can share general over-the-counter information. Or name the medicine you want to know about. I give general information only, not prescriptions.",
    "kn": "ಮೊದಲು ನಿಮ್ಮ ಲಕ್ಷಣಗಳನ್ನು ತಿಳಿಸಿ (ಉದಾಹರಣೆಗೆ: \"ನನಗೆ ಎರಡು ದಿನಗಳಿಂದ ತಲೆನೋವು ಇದೆ\"), ಆಗ ನಾನು ಸಾಮಾನ್ಯ ಮಾಹಿತಿಯನ್ನು ನೀಡಬಲ್ಲೆ. ಅಥವಾ ನೀವು ತಿಳಿಯಲು ಬಯಸುವ ಔಷಧದ ಹೆಸರನ್ನು ಹೇಳಿ. ನಾನು ಸಾಮಾನ್ಯ ಮಾಹಿತಿ ಮಾತ್ರ ನೀಡುತ್ತೇನೆ, ಔಷಧಿ ಸೂಚಿಸುವುದಿಲ್ಲ.",
    "hi": "पहले अपने लक्षण बताइए (जैसे: \"मुझे दो दिन से सिरदर्द है\"), फिर मैं सामान्य जानकारी दे सकता हूँ। या उस दवा का नाम बताइए जिसके बारे में जानना है। मैं केवल सामान्य जानकारी देता हूँ, दवा नहीं लिखता।",
}
REFERS_TO_SYMPTOMS = r"\b(this|these|it|them|something|anything|which|suggest|recommend|what (?:can|should)|tablets? for|medicines? for)\b"
