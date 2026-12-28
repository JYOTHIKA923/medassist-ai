from pathlib import Path
import re
import json
import numpy as np
import pandas as pd
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import MultiLabelBinarizer
from sklearn.metrics import accuracy_score
from .data_loader import load_any, all_data_files, find_best_file, find_column

def clean_text(s):
    return re.sub(r"\s+", " ", str(s).strip().lower())

class NLPModels:
    def __init__(self, data_dir: Path, model_dir: Path, lexicon):
        self.data_dir = data_dir
        self.model_dir = model_dir
        self.model_dir.mkdir(parents=True, exist_ok=True)
        self.intent_model = None
        self.symptom_model = None
        self.symptom_vectorizer = None
        self.intent_source = "built-in fallback"
        self.symptom_source = "built-in fallback"
        self.metadata_path = self.model_dir / "model_metadata.json"
        self.data_signature = self._current_data_signature()
        if not self._load_cached_models():
            self._train_intent()
            self._train_symptoms()
            self._save_model_metadata()

    def _current_data_signature(self):
        parts=[]
        for path in all_data_files(self.data_dir):
            if path.name.lower().startswith("medassist_"):
                continue  # knowledge/alias/rule CSVs do not train these models; editing them must not force a retrain
            try:
                stat=path.stat(); parts.append(f"{path.name}:{stat.st_size}")
            except OSError:
                continue
        return "|".join(sorted(parts))

    def _load_cached_models(self):
        try:
            if not self.metadata_path.exists(): return False
            metadata=json.loads(self.metadata_path.read_text(encoding="utf-8"))
            saved=set(filter(None,metadata.get("data_signature","").split("|"))); now=set(filter(None,self.data_signature.split("|")))
            # On GitHub and on the server the large training files are left out. Then keep the trained models: retraining
            # from the few files that remain would give weaker ones.
            large_files_left_out={x.rsplit(":",1)[0] for x in now} < {x.rsplit(":",1)[0] for x in saved}
            if now != saved and not large_files_left_out: return False
            intent_path=self.model_dir/"intent_model.joblib"; symptom_path=self.model_dir/"symptom_model.joblib"
            if not intent_path.exists() or not symptom_path.exists(): return False
            self.intent_model=joblib.load(intent_path); self.symptom_model=joblib.load(symptom_path)
            self.intent_source=metadata.get("intent_source","cached local model")
            self.symptom_source=metadata.get("symptom_source","cached local model")
            return True
        except Exception:
            return False

    def _save_model_metadata(self):
        try:
            self.metadata_path.write_text(json.dumps({"data_signature":self.data_signature,"intent_source":self.intent_source,"symptom_source":self.symptom_source},ensure_ascii=False,indent=2),encoding="utf-8")
        except OSError:
            pass

    def _train_intent(self):
        texts, labels = [], []
        files = find_best_file(self.data_dir, ["healthcare_intent", "intent", "healthcare"])
        for _, p in files[:5]:
            try:
                df = load_any(p)
            except Exception:
                continue
            text_col = find_column(df, ["conversation_turn", "text", "utterance", "query", "patient_message", "input"])
            label_col = find_column(df, ["use_case", "intent", "label", "category"])
            if text_col and label_col:
                part = df[[text_col, label_col]].dropna()
                for t, y in part.itertuples(index=False):
                    t, y = clean_text(t), str(y).strip()
                    if len(t) >= 3 and y:
                        texts.append(t); labels.append(y)
                if len(texts) >= 100:
                    self.intent_source = p.name
                    break

        if len(set(labels)) < 2 or len(texts) < 20:
            seed = {
                "greeting": ["hello", "hi", "good morning", "namaste", "namaskara"],
                "symptom_check": ["i have fever", "i have headache and cough", "check my symptoms", "what could these symptoms mean"],
                "disease_information": ["what is dengue", "tell me about malaria", "what are symptoms of tuberculosis"],
                "medicine_information": ["what is paracetamol", "tell me about this medicine", "medicine information"],
                "preventive_care": ["how can i prevent dengue", "how to stay healthy", "prevention tips"],
                "health_education": ["explain diabetes", "teach me about hypertension", "what is sepsis"],
                "risk_assessment": ["is this serious", "do i need emergency care", "is this dangerous"],
                "report_analysis": ["explain my report", "analyze this blood report", "what does my lab report mean"],
                "conversation_summary": ["summarize our conversation", "give me a summary"],
                "follow_up": ["yes", "no", "it started yesterday", "for two days"],
                "emergency_help": ["i cannot breathe", "severe chest pain", "i am unconscious"],
            }
            texts = [clean_text(x) for k,v in seed.items() for x in v]
            labels = [k for k,v in seed.items() for _ in v]
            self.intent_source = "built-in fallback intents"

        pipe = Pipeline([
            ("tfidf", TfidfVectorizer(ngram_range=(1,2), sublinear_tf=True, min_df=1, max_features=30000)),
            ("clf", LogisticRegression(max_iter=1200, class_weight="balanced"))
        ])
        pipe.fit(texts, labels)
        self.intent_model = pipe
        joblib.dump(pipe, self.model_dir / "intent_model.joblib")

    def _train_symptoms(self):
        """Train on both supplied symptom datasets when their schemas allow it."""
        rows = []
        files = find_best_file(self.data_dir, ["disease", "symptom", "symptom2disease"])
        # Use the wide disease/symptom matrix and the free-text Symptom2Disease set.
        for _, p in files:
            try:
                df = load_any(p)
            except Exception:
                continue
            label_col = find_column(df, ["disease", "diseases", "label", "diagnosis", "prognosis", "condition"])
            if not label_col:
                continue
            text_col = find_column(df, ["text", "symptoms", "symptom_description", "patient_message"])
            if text_col and len(df.columns) <= 10:
                part = df[[text_col, label_col]].dropna()
                for t, y in part.itertuples(index=False):
                    if str(t).strip() and str(y).strip():
                        rows.append((str(t), str(y)))
                continue
            # Wide binary matrix: symptom column names, not the 0/1 values, form text.
            symptom_cols = [c for c in df.columns if c != label_col]
            if len(symptom_cols) < 10:
                continue
            sample = df[[label_col] + symptom_cols].head(10000).copy()
            values = sample[symptom_cols].apply(pd.to_numeric, errors="coerce").fillna(0)
            labels = sample[label_col].fillna("").astype(str).tolist()
            columns = [str(c).replace("_", " ").strip() for c in symptom_cols]
            matrix = values.to_numpy()
            for idx, label in enumerate(labels):
                if not label.strip():
                    continue
                active = [columns[j] for j, value in enumerate(matrix[idx]) if value > 0]
                if active:
                    rows.append((" ".join(active), label.strip()))

        # De-duplicate examples and keep the training size reasonable for student laptops.
        unique = {}
        for text, label in rows:
            key = (clean_text(text), str(label).strip())
            if key[0] and key[1]: unique[key] = (text, str(label).strip())
        rows = list(unique.values())[:25000]
        if len(rows) < 20 or len(set(y for _, y in rows)) < 2:
            rows = [
                ("high fever severe headache pain behind eyes muscle joint pain nausea vomiting rash", "Dengue"),
                ("fever chills headache", "Malaria"),
                ("prolonged cough chest pain weakness fatigue weight loss fever night sweats", "Tuberculosis"),
                ("increased thirst frequent urination blurred vision fatigue weight loss", "Diabetes"),
                ("headache blurred vision chest pain dizziness nausea vomiting confusion", "Hypertension"),
                ("chest pressure shortness of breath nausea cold sweat pain arm jaw", "Heart attack"),
                ("fever shivering rapid breathing fast heart rate body pain confusion low urine output", "Sepsis"),
                ("cough wheezing shortness of breath chest tightness", "Asthma"),
                ("cough difficult breathing fever fast breathing chest discomfort", "Pneumonia"),
                ("loose stools abdominal discomfort thirst", "Diarrhoeal disease"),
            ]
            self.symptom_source = "built-in fallback"
        else:
            source_names = [p.name for _, p in files if any(key in p.name.lower() for key in ("disease", "symptom"))]
            self.symptom_source = " + ".join(source_names[:2])

        texts = [clean_text(x) for x, _ in rows]
        labels = [y for _, y in rows]
        pipe = Pipeline([
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1, max_features=30000)),
            ("clf", LogisticRegression(max_iter=1200, class_weight="balanced"))
        ])
        pipe.fit(texts, labels)
        self.symptom_model = pipe
        joblib.dump(pipe, self.model_dir / "symptom_model.joblib")

    def intent(self, text):
        p = self.intent_model.predict_proba([clean_text(text)])[0]
        idx = int(np.argmax(p))
        return str(self.intent_model.classes_[idx]), float(p[idx])

    def symptom_prediction(self, symptom_text):
        p = self.symptom_model.predict_proba([clean_text(symptom_text)])[0]
        order = np.argsort(p)[::-1][:3]
        return [{"label": str(self.symptom_model.classes_[i]), "confidence": round(float(p[i])*100, 1)}
                for i in order]

    def status(self):
        return {
            "intent_source": self.intent_source,
            "symptom_source": self.symptom_source,
            "intent_classes": int(len(self.intent_model.classes_)),
            "symptom_classes": int(len(self.symptom_model.classes_))
        }
