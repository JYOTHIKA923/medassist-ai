from pathlib import Path
import json
import pandas as pd

SUPPORTED = {".csv", ".xlsx", ".xls", ".json", ".jsonl", ".parquet"}

def norm(s):
    return "".join(ch for ch in str(s).lower() if ch.isalnum())

def load_any(path: Path):
    ext = path.suffix.lower()
    if ext == ".csv":
        # Healthcare CSVs sometimes use Windows-1252/Latin-1 punctuation.
        last_error = None
        for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin1"):
            try:
                return pd.read_csv(path, low_memory=False, encoding=encoding)
            except UnicodeDecodeError as exc:
                last_error = exc
        raise last_error
    if ext in {".xlsx", ".xls"}:
        return pd.read_excel(path)
    if ext == ".parquet":
        return pd.read_parquet(path)
    if ext in {".json", ".jsonl"}:
        try:
            return pd.read_json(path, lines=(ext == ".jsonl"))
        except ValueError:
            with open(path, "r", encoding="utf-8") as f:
                obj = json.load(f)
            if isinstance(obj, list):
                return pd.DataFrame(obj)
            if isinstance(obj, dict):
                for key in ("data", "train", "records", "examples"):
                    if isinstance(obj.get(key), list):
                        return pd.DataFrame(obj[key])
                return pd.DataFrame([obj])
    raise ValueError(f"Unsupported file: {path}")

def all_data_files(data_dir: Path):
    return [p for p in data_dir.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED]

def find_best_file(data_dir: Path, keywords):
    candidates = []
    for p in all_data_files(data_dir):
        score = sum(1 for k in keywords if k in p.name.lower())
        if score:
            candidates.append((score, p))
    return sorted(candidates, key=lambda x: (-x[0], x[1].name.lower()))

def find_column(df, names):
    normalized = {norm(c): c for c in df.columns}
    for name in names:
        if norm(name) in normalized:
            return normalized[norm(name)]
    # fuzzy contains
    for c in df.columns:
        nc = norm(c)
        for name in names:
            nn = norm(name)
            if nn in nc or nc in nn:
                return c
    return None
