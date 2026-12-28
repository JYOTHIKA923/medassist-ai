"""Offline smoke test for MedAssist AI. Run after installing requirements."""
import uuid
from app import create_app

app = create_app()
app.config.update(TESTING=True)
client = app.test_client()

checks = []
def check(name, passed, detail=""):
    checks.append((name, bool(passed), detail))

r = client.get("/")
check("Home page", r.status_code == 200, f"HTTP {r.status_code}")
r = client.get("/api/status")
status = r.get_json() or {}
check("Status endpoint", r.status_code == 200, f"HTTP {r.status_code}")
r = client.get("/api/datasets")
datasets = r.get_json() or {}
check("Datasets and ML models loaded", r.status_code == 200 and len(datasets.get("files", [])) >= 8 and datasets.get("ml_models_ready"), f"{len(datasets.get('files', []))} files")

for text, language, expected in [
    ("I hav fevr", "en", "fever"),
    ("headche since morning", "en", "headache"),
    ("my whole body is aching", "en", "body pain"),
    ("ನನ್ನ ಮೈ ನೋಯುತ್ತಿದೆ", "kn", "body pain"),
    ("मेरे पूरे शरीर में दर्द है", "hi", "body pain"),
    ("I cannot breathe", "en", "EMERGENCY"),
    ("What are the uses of paracetamol?", "en", "medicine_information"),
]:
    session = "smoke-" + uuid.uuid4().hex[:12]
    r = client.post("/api/chat", json={"message": text, "language": language, "session_id": session})
    data = r.get_json() or {}
    actual = data.get("risk", {}).get("level") if expected == "EMERGENCY" else data.get("intent") if expected == "medicine_information" else " ".join(e.get("text", "") for e in data.get("entities", []))
    passed = r.status_code == 200 and expected.lower() in str(actual).lower()
    check(f"Chat: {text[:32]}", passed, f"HTTP {r.status_code}; matched={actual}")

session = "smoke-pdf-" + uuid.uuid4().hex[:12]
client.post("/api/chat", json={"message":"ನನ್ನ ಮೈ ನೋಯುತ್ತಿದೆ", "language":"kn", "session_id":session})
r = client.get("/api/summary.pdf", query_string={"session_id":session})
check("Multilingual PDF endpoint", r.status_code == 200 and r.mimetype == "application/pdf", f"HTTP {r.status_code}; {r.mimetype}")

for name, passed, detail in checks:
    print(("PASS" if passed else "FAIL") + " | " + name + (" | " + detail if detail else ""))
print(f"\nResult: {sum(p for _,p,_ in checks)}/{len(checks)} checks passed")
raise SystemExit(0 if all(p for _,p,_ in checks) else 1)
