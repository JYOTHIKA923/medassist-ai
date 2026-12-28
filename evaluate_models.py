"""Hold-out evaluation of the project's two ML models. Run: python evaluate_models.py
Uses the project's own training code (app/services/nlp_models.py) but trains on 80% of the rows and
scores the other 20%. Nothing in models/ is overwritten. Results are accuracy on the project's datasets,
NOT clinical accuracy."""
import tempfile, time
from pathlib import Path
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, f1_score
import app.services.nlp_models as nm

results = {}
RealPipeline = nm.Pipeline

class EvalPipeline:
    def __init__(self, steps): self.real = RealPipeline(steps)
    def fit(self, X, y):
        X, y = list(X), list(y)
        counts = {l: y.count(l) for l in set(y)}
        keep = [i for i, l in enumerate(y) if counts[l] >= 2]          # stratify only classes with >=2 rows
        Xk, yk = [X[i] for i in keep], [y[i] for i in keep]
        Xtr, Xte, ytr, yte = train_test_split(Xk, yk, test_size=0.2, random_state=42, stratify=yk)
        t = time.time(); self.real.fit(Xtr, ytr)
        pred = self.real.predict(Xte)
        results[f"model_{len(results)+1}"] = {"rows": len(X), "classes": len(set(y)),
            "accuracy": round(accuracy_score(yte, pred), 4), "macro_f1": round(f1_score(yte, pred, average="macro"), 4),
            "seconds": round(time.time() - t, 1)}
        return self
    def __getattr__(self, n): return getattr(self.real, n)

nm.Pipeline = EvalPipeline
nm.joblib.dump = lambda *a, **k: None
nm.NLPModels._save_model_metadata = lambda self: None
nm.NLPModels._load_cached_models = lambda self: False
tmp = Path(tempfile.mkdtemp())
m = nm.NLPModels(Path("data"), tmp, None)
names = ["intent model", "symptom model"]
for n, (k, v) in zip(names, results.items()):
    print(n, v)
