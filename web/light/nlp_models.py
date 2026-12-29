"""The two trained models for GitHub Pages: the same numbers as models/*.joblib, used without scikit-learn.

build_pages.py exports the word lists and weights. The sums below are the ones scikit-learn does:
TF-IDF with sublinear term frequency and length 1, then logistic regression with softmax.
"""
import json
import math
import re
from array import array
from collections import Counter

_WORDS = re.compile(r"(?u)\b\w\w+\b")


def clean_text(s):
    return re.sub(r"\s+", " ", str(s).strip().lower())


class Model:
    def __init__(self, folder, name):
        info = json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))
        self.classes_, self.start = info["classes"], info["intercept"]
        self.column = {w: i for i, w in enumerate(info["words"])}
        self.numbers = array("f", (folder / f"{name}.bin").read_bytes())      # idf first, then the weights word by word

    def probabilities(self, text):
        words = _WORDS.findall(text.lower())
        count = Counter(self.column[w] for w in words + [a + " " + b for a, b in zip(words, words[1:])] if w in self.column)
        weight = {i: (1 + math.log(n)) * self.numbers[i] for i, n in count.items()}
        length = math.sqrt(sum(v * v for v in weight.values())) or 1
        score, k, first = list(self.start), len(self.classes_), len(self.column)
        for i, v in weight.items():
            row = self.numbers[first + i * k:first + (i + 1) * k]
            for c in range(k):
                score[c] += v / length * row[c]
        top = max(score)
        e = [math.exp(s - top) for s in score]
        return [x / sum(e) for x in e]


class NLPModels:
    def __init__(self, data_dir, model_dir, lexicon):
        info = json.loads((model_dir / "model_metadata.json").read_text(encoding="utf-8"))
        self.intent_source, self.symptom_source = info["intent_source"], info["symptom_source"]
        self.intent_model, self.symptom_model = Model(model_dir, "intent"), Model(model_dir, "symptom")

    def intent(self, text):
        p = self.intent_model.probabilities(clean_text(text))
        i = p.index(max(p))
        return self.intent_model.classes_[i], p[i]

    def symptom_prediction(self, symptom_text):
        p = self.symptom_model.probabilities(clean_text(symptom_text))
        return [{"label": self.symptom_model.classes_[i], "confidence": round(p[i] * 100, 1)}
                for i in sorted(range(len(p)), key=lambda i: -p[i])[:3]]

    def status(self):
        return {"intent_source": self.intent_source, "symptom_source": self.symptom_source,
                "intent_classes": len(self.intent_model.classes_), "symptom_classes": len(self.symptom_model.classes_)}
