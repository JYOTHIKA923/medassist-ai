from pathlib import Path
import os, sqlite3, sys, json, re, uuid
from datetime import datetime
import pandas as pd
from flask import Response, g, render_template, request, jsonify, send_file
from werkzeug.utils import secure_filename
from io import BytesIO
from .services.chat_pdf import build_chat_pdf
from .services.emergency import find_hospitals, hospitals_from_browser, qr_svg, MapServiceError

ALLOWED = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".txt", ".csv"}

def register_routes(app, engine):
    db_path = Path(app.instance_path) / "medassist_history.sqlite3"
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    several_users = sys.platform != "emscripten"      # on GitHub Pages the database is in the browser and has one user
    def connect():
        con = sqlite3.connect(db_path, timeout=30)      # many users at once: wait for a turn instead of failing
        con.row_factory = sqlite3.Row
        if several_users:
            con.execute("PRAGMA synchronous=NORMAL")
        return con
    if several_users:
        connect().execute("PRAGMA journal_mode=WAL")      # reading and writing at the same time
    with connect() as con:
        con.execute("CREATE TABLE IF NOT EXISTS conversations (session_id TEXT PRIMARY KEY, title TEXT, created_at TEXT, updated_at TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, role TEXT, content TEXT, created_at TEXT)")
        if "owner" not in [c["name"] for c in con.execute("PRAGMA table_info(conversations)")]:
            con.execute("ALTER TABLE conversations ADD COLUMN owner TEXT")

    # Private history: each browser gets its own random id in a cookie that page scripts cannot read, and every history
    # query below checks it. Chats saved before this change have no owner, so nobody can open them.
    def cookie_name():
        return "medassist_user_secure" if request.is_secure else "medassist_user"

    @app.before_request
    def identify_user():
        g.user = request.cookies.get(cookie_name(), "")
        g.new_user = not re.fullmatch(r"[0-9a-f]{32}", g.user)
        if g.new_user:
            g.user = uuid.uuid4().hex

    @app.after_request
    def remember_user(response):
        if g.get("new_user") and request.endpoint != "static":
            response.set_cookie(cookie_name(), g.user, max_age=365 * 24 * 3600, httponly=True, samesite="Lax", secure=request.is_secure)
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def owns(con, session_id):
        return con.execute("SELECT title FROM conversations WHERE session_id=? AND owner=?", (session_id, g.user)).fetchone()

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/library")
    def library_page():
        return render_template("library.html")

    @app.get("/api/status")
    def status(): return jsonify(engine.status())

    @app.get("/api/datasets")
    def datasets_status():
        return jsonify(engine.dataset_report)

    @app.post("/api/chat")
    def chat():
        data = request.get_json(silent=True) or {}
        text = str(data.get("message", "")).strip()
        language = str(data.get("language", "auto")).strip()
        session_id = re.sub(r"[^a-zA-Z0-9_-]", "", str(data.get("session_id", "default")))[:100] or "default"
        if not text: return jsonify({"error":"Please enter a message."}), 400
        # Work out the reply first and write to the database afterwards, so that one user's message never makes others wait for
        # the database (see load_test.py).
        with connect() as con:
            exists = con.execute("SELECT 1 FROM conversations WHERE session_id=?", (session_id,)).fetchone()
            if exists and not owns(con, session_id):
                return jsonify({"error": "This conversation belongs to another user. Please start a new chat."}), 403
        result = engine.chat(text, language, g.user + ":" + session_id)
        now = datetime.now().isoformat(timespec="seconds")
        with connect() as con:
            con.execute("INSERT OR IGNORE INTO conversations(session_id,title,created_at,updated_at,owner) VALUES(?,?,?,?,?)", (session_id, text[:70], now, now, g.user))
            if not owns(con, session_id):
                return jsonify({"error": "This conversation belongs to another user. Please start a new chat."}), 403
            con.execute("INSERT INTO messages(session_id,role,content,created_at) VALUES(?,?,?,?)", (session_id,"user",text,now))
            con.execute("INSERT INTO messages(session_id,role,content,created_at) VALUES(?,?,?,?)", (session_id,"assistant",str(result.get("response","")),now))
            con.execute("UPDATE conversations SET updated_at=? WHERE session_id=?", (now,session_id))
        return jsonify(result)

    # Nearby hospitals for the emergency card. POST keeps the location out of URLs and logs; it is not stored.
    @app.post("/api/hospitals")
    def hospitals():
        data = request.get_json(silent=True) or {}
        try:
            lat, lon = float(data["lat"]), float(data["lon"])
        except (KeyError, TypeError, ValueError):
            return jsonify({"error": "Location is missing."}), 400
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return jsonify({"error": "Location is not valid."}), 400
        language = data.get("language")
        language = language if language in ("en", "kn", "hi") else "en"
        if "elements" in data:
            try:
                return jsonify(hospitals_from_browser(data["elements"], lat, lon, int(data["radius_km"]), language))
            except (KeyError, TypeError, ValueError, AttributeError):
                return jsonify({"error": "The map answer is not valid."}), 400
        try:
            return jsonify(find_hospitals(lat, lon, language))
        except MapServiceError:
            return jsonify({"error": "The map service is busy or offline."}), 503

    @app.get("/api/qr/<number>")
    def phone_qr(number):
        if not re.fullmatch(r"\+?\d{3,15}", number):
            return jsonify({"error": "Not a phone number."}), 400
        return Response(qr_svg(number), mimetype="image/svg+xml")

    @app.get("/api/history")
    def history():
        with connect() as con:
            rows=con.execute("SELECT session_id,title,created_at,updated_at FROM conversations WHERE owner=? ORDER BY updated_at DESC LIMIT 100",(g.user,)).fetchall()
        return jsonify([dict(r) for r in rows])

    @app.get("/api/history/<session_id>")
    def history_detail(session_id):
        session_id=re.sub(r"[^a-zA-Z0-9_-]", "", session_id)[:100]
        with connect() as con:
            if not owns(con, session_id): return jsonify({"error":"Conversation not found."}),404
            rows=con.execute("SELECT role,content,created_at FROM messages WHERE session_id=? ORDER BY id",(session_id,)).fetchall()
        items, asked = [dict(r) for r in rows], ""
        for item in items:
            if item["role"] == "user":
                asked = item["content"]
            else:
                item["emergency_card"] = engine.card_for_saved(asked, item["content"])
        return jsonify(items)

    @app.delete("/api/history/<session_id>")
    def delete_history(session_id):
        session_id=re.sub(r"[^a-zA-Z0-9_-]", "", session_id)[:100]
        with connect() as con:
            if not owns(con, session_id): return jsonify({"error":"Conversation not found."}),404
            con.execute("DELETE FROM messages WHERE session_id=?",(session_id,))
            con.execute("DELETE FROM conversations WHERE session_id=?",(session_id,))
        engine.sessions.pop(g.user + ":" + session_id, None)
        return jsonify({"ok":True})

    # Build the library once from the datasets already loaded by the engine.
    # This avoids repeatedly reading the 100+ MB symptom matrix for every search.
    def build_library_index():
        by_disease = {}
        def split_values(value):
            if value is None or (isinstance(value, float) and pd.isna(value)):
                return []
            return [x.strip() for x in re.split(r"[;|,]", str(value)) if x.strip()]

        # Curated knowledge-base rows are the only source for precautions and red flags.
        kb = getattr(engine, "kb", pd.DataFrame())
        if isinstance(kb, pd.DataFrame) and not kb.empty:
            for _, row in kb.fillna("").iterrows():
                disease = str(row.get("disease", "")).strip()
                if not disease:
                    continue
                key = disease.casefold()
                by_disease[key] = {
                    "disease": disease,
                    "category": str(row.get("category", "Dataset entry")),
                    "symptoms": str(row.get("common_symptoms", "")),
                    "red_flags": str(row.get("red_flag_symptoms", "")),
                    "precautions": str(row.get("prevention_or_self_care", "")),
                    "general_info": str(row.get("management_or_medication_note", "")),
                    "risk_level": str(row.get("risk_level", "")),
                    "source": str(row.get("source_url", "")),
                    "data_type": "curated_knowledge_base"
                }

        # Wide disease/symptom matrix: one row per example; columns are symptom features.
        matrix = getattr(engine, "disease_symptom_data", pd.DataFrame())
        if isinstance(matrix, pd.DataFrame) and not matrix.empty:
            disease_col = next((c for c in matrix.columns if str(c).strip().casefold() in {"disease", "diseases", "condition", "label"}), None)
            if disease_col:
                symptom_cols = [c for c in matrix.columns if c != disease_col]
                # Aggregate positive symptom columns across rows for each disease.
                for disease, group in matrix.groupby(disease_col, dropna=True, sort=False):
                    name = str(disease).strip()
                    if not name or name.casefold() == "nan":
                        continue
                    symptoms = []
                    for col in symptom_cols:
                        values = pd.to_numeric(group[col], errors="coerce")
                        if (values.fillna(0) > 0).any():
                            symptoms.append(str(col).replace("_", " ").strip())
                    key = name.casefold()
                    if key not in by_disease:
                        by_disease[key] = {
                            "disease": name, "category": "Disease/symptom dataset",
                            "symptoms": "; ".join(symptoms), "red_flags": "",
                            "precautions": "", "general_info": "This is a disease-label and symptom-pattern association from the supplied dataset, not a diagnosis or a verified treatment guide.",
                            "risk_level": "", "source": "Disease and symptoms dataset (local)",
                            "data_type": "symptom_matrix"
                        }
                    else:
                        existing = set(split_values(by_disease[key].get("symptoms", "")))
                        existing.update(symptoms)
                        by_disease[key]["symptoms"] = "; ".join(sorted(existing, key=str.casefold))

        # Symptom2Disease contains patient-style symptom descriptions and labels, not clinical precautions.
        examples = getattr(engine, "symptom2disease_data", pd.DataFrame())
        if isinstance(examples, pd.DataFrame) and not examples.empty:
            label_col = next((c for c in examples.columns if str(c).strip().casefold() in {"label", "disease", "diseases", "condition"}), None)
            text_col = next((c for c in examples.columns if str(c).strip().casefold() in {"text", "symptoms", "description", "patient_text"}), None)
            if label_col:
                for label, group in examples.groupby(label_col, dropna=True, sort=False):
                    name = str(label).strip()
                    if not name or name.casefold() == "nan":
                        continue
                    key = name.casefold()
                    snippets = []
                    if text_col:
                        snippets = [str(v).strip() for v in group[text_col].dropna().head(3) if str(v).strip()]
                    if key not in by_disease:
                        by_disease[key] = {
                            "disease": name, "category": "Symptom-text dataset label",
                            "symptoms": "", "red_flags": "", "precautions": "",
                            "general_info": "This label appears in a symptom-text training dataset. It is not a confirmed diagnosis, and this dataset does not provide verified precautions.",
                            "risk_level": "", "source": "Symptom2Disease dataset (local)",
                            "data_type": "symptom_text_dataset"
                        }
                    by_disease[key]["dataset_examples"] = snippets
        return list(by_disease.values())

    library_index = build_library_index()

    @app.get("/api/library")
    def library():
        query = request.args.get("q", "").strip().casefold()
        items = []
        for original in library_index:
            item = dict(original)
            hay = " ".join(str(v) for v in item.values()).casefold()
            if not query or query in hay:
                items.append(item)
        return jsonify(items)

    @app.post("/api/upload")
    def upload():
        f=request.files.get("file")
        if not f or not f.filename: return jsonify({"error":"Please select a file or take a photo."}),400
        ext=Path(f.filename).suffix.lower()
        if ext not in ALLOWED: return jsonify({"error":"Use PDF, PNG, JPG, WEBP, TXT or CSV."}),400
        name=secure_filename(f.filename) or ("upload"+ext)
        tmp=Path(app.instance_path); tmp.mkdir(exist_ok=True)
        path=tmp/(uuid.uuid4().hex+ext); f.save(path)      # unique name: two users can upload report.pdf at the same time
        try: return jsonify({**engine.analyze_upload(path), "filename": name})
        finally:
            try: path.unlink()
            except OSError: pass

    @app.get("/api/summary.pdf")
    def summary_pdf():
        session_id=re.sub(r"[^a-zA-Z0-9_-]", "", request.args.get("session_id",""))[:100]
        if not session_id: return jsonify({"error":"No conversation selected."}),400
        with connect() as con:
            convo=owns(con,session_id)
            rows=con.execute("SELECT role,content,created_at FROM messages WHERE session_id=? ORDER BY id",(session_id,)).fetchall() if convo else []
        if not rows: return jsonify({"error":"No messages found for this conversation."}),404
        try:
            pdf=build_chat_pdf(convo["title"] or "Chat", rows, Path(app.root_path)/"static"/"fonts")
            return send_file(BytesIO(pdf),mimetype="application/pdf",as_attachment=True,download_name="MedAssist_Chat_Summary.pdf")
        except Exception as e: return jsonify({"error":"Could not create PDF: "+str(e)}),500
