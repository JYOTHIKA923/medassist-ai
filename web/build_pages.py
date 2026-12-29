"""Builds the GitHub Pages version of MedAssist AI in docs/.

Run it after any change to app/ or data/:   python web/build_pages.py
Needs the packages in requirements.txt. docs/pyodide/ (Python for the browser) is already in the repository.
"""
import importlib.util
import json
import re
import shutil
import sys
import warnings
import zipfile
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB, OUT = ROOT / "web", ROOT / "docs"
sys.path.insert(0, str(ROOT))
warnings.filterwarnings("ignore")

import joblib
import pandas as pd
from app import VERSION, create_app
from app.services.data_loader import load_any

LIBS = ["flask", "werkzeug", "jinja2", "markupsafe", "itsdangerous", "click", "blinker", "pypdf"]


def change(text, *pairs):
    for old, new in pairs:
        if old not in text:
            sys.exit(f"build_pages.py: this text is no longer in the page code: {old}")
        text = text.replace(old, new)
    return text


def write(name, text):
    (OUT / name).parent.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(text, encoding="utf-8", newline="\n")


def model_files(z):
    for name in ("intent", "symptom"):
        pipe = joblib.load(ROOT / "models" / f"{name}_model.joblib")
        tfidf, clf = pipe.named_steps["tfidf"], pipe.named_steps["clf"]
        words = [w for w, _ in sorted(tfidf.vocabulary_.items(), key=lambda x: x[1])]
        z.writestr(f"models/{name}.json", json.dumps({"classes": [str(c) for c in clf.classes_], "words": words,
                                                    "intercept": [float(x) for x in clf.intercept_]}, ensure_ascii=False))
        z.writestr(f"models/{name}.bin", array("f", tfidf.idf_.tolist() + clf.coef_.T.ravel().tolist()).tobytes())
    z.write(ROOT / "models/model_metadata.json", "models/model_metadata.json")


def main():
    for old in OUT.glob("*"):
        if old.name != "pyodide":
            shutil.rmtree(old) if old.is_dir() else old.unlink()
    app = create_app()
    client, v = app.test_client(), f"v={VERSION}"

    # pages and scripts: the same files with addresses that work under /medassist-ai/
    pages = f'<script src="pages.js?{v}"></script>\n<script src="static/'
    for page, name in (("/", "index.html"), ("/library", "library.html")):
        html = client.get(page).get_data(as_text=True)
        html = change(html, ('"/static/', '"static/')).replace('href="/library"', 'href="library.html"').replace('href="/"', 'href="./"')
        write(name, html.replace('<script src="static/', pages, 1))
    shutil.copytree(ROOT / "app/static", OUT / "static", dirs_exist_ok=True)
    js = lambda f: (ROOT / "app/static" / f).read_text(encoding="utf-8")
    write("static/app.js", change(js("app.js"), ('window.location.href="/api/summary.pdf?session_id="+encodeURIComponent(medassistSessionId)',
                                                'printChat("/api/summary.pdf?session_id="+encodeURIComponent(medassistSessionId))')))
    write("static/emergency.js", change(js("emergency.js"), ('qr.src="/api/qr/"+encodeURIComponent(number)', 'apiImage(qr,"/api/qr/"+encodeURIComponent(number))')))
    write("static/camera.js", change(js("camera.js"), ('"/static/ocr/tesseract.min.js"', '"static/ocr/tesseract.min.js"'),
                                     ('location.origin+"/static/ocr/"', 'new URL("static/ocr/",location.href).href')))
    css = (ROOT / "app/static/style.css").read_text(encoding="utf-8")
    write("static/style.css", css + ".start-bar{position:sticky;top:0;z-index:5;padding:10px 16px;background:#1d4b91;color:#fff;text-align:center;font-size:14px;line-height:1.6}"
          ".start-bar.failed{background:#8b1e1e}.start-bar a{color:#fff;font-weight:700;margin-left:8px}\n")
    write("library.json", json.dumps(client.get("/api/library").get_json(), ensure_ascii=False))
    write(".nojekyll", "")
    for f in ("pages.js", "worker.mjs"):
        write(f, (WEB / f).read_text(encoding="utf-8"))

    # the Python side: app code, small tables, models and pure-Python libraries
    with zipfile.ZipFile(OUT / "app.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.write(WEB / "boot.py", "boot.py")
        for p in sorted((ROOT / "app").rglob("*.py")):
            z.write(WEB / "light/nlp_models.py" if p.name == "nlp_models.py" else p, p.relative_to(ROOT))
        for p in sorted((WEB / "light").rglob("*.py")):
            if p.name != "nlp_models.py":
                z.write(p, Path("light") / p.relative_to(WEB / "light"))
        tables = {}
        for p in sorted((ROOT / "data").glob("medassist_*.csv")):
            df = load_any(p)
            tables[p.name] = {"columns": list(df.columns), "rows": json.loads(json.dumps([[None if pd.isna(x) else x for x in row] for row in df.astype(object).values.tolist()]))}
            z.write(p, f"data/{p.name}")
        z.writestr("data/frames.json", json.dumps(tables, ensure_ascii=False))
        model_files(z)
        for lib in LIBS:
            folder = Path(importlib.util.find_spec(lib).origin).parent
            for p in sorted(folder.rglob("*.py")):
                z.write(p, Path("libs") / lib / p.relative_to(folder))
            for info in folder.parent.glob(f"{lib}-*.dist-info"):
                for p in [info / "METADATA", *info.rglob("LICENSE*")]:
                    if p.exists():
                        z.write(p, Path("libs") / info.name / p.relative_to(info))
    size = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file()) / 1e6
    print(f"docs/ is ready: Version {VERSION}, {size:.1f} MB")


if __name__ == "__main__":
    main()
