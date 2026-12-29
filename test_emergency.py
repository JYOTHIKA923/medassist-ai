"""Run:  python test_emergency.py      (no internet needed; a small fake map server stands in for OpenStreetMap)"""
import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from app import create_app
from app.services import emergency as em

fails = 0


def check(name, ok, info=""):
    global fails
    fails += (not ok)
    print("PASS" if ok else "FAIL", "|", name, info)


MODE = {"now": "ok"}
QUERIES = []
HERE = (12.8650, 77.5880)


def place(name, dlat, **tags):
    return {"type": "node", "id": 1, "lat": HERE[0] + dlat, "lon": HERE[1], "tags": {"amenity": "hospital", "name": name, **tags}}


NEAR = [place("Far Hospital", 0.040), place("City Hospital", 0.010, phone="+91 80 1234 5678; 080-999", emergency="yes"),
        {"type": "way", "id": 2, "center": {"lat": HERE[0] + 0.0101, "lon": HERE[1]}, "tags": {"name": "City Hospital"}},
        place("Bright Eye Hospital", 0.001), place("Smile Dental Hospital", 0.002), place("Middle Hospital", 0.020),
        place("Hospital A", 0.025), place("Hospital B", 0.030), place("Hospital C", 0.035)]


class FakeMap(BaseHTTPRequestHandler):
    def do_POST(self):
        q = urllib.parse.parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())["data"][0]
        QUERIES.append(q)
        mode = MODE["now"]
        if mode == "down":
            return self.send_error(504)
        data = {"elements": NEAR}
        if mode == "timeout":
            data = {"elements": [], "remark": "runtime error: Query timed out"}
        elif mode == "empty":
            data = {"elements": []}
        elif mode == "rural":
            data = {"elements": NEAR[:3] if "around:40000" in q else []}
        body = json.dumps(data).encode()
        self.send_response(200); self.end_headers(); self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    server = HTTPServer(("127.0.0.1", 0), FakeMap)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    em.OVERPASS_URLS = [f"http://127.0.0.1:{server.server_port}/"]
    web = create_app().test_client()

    def ask(q, lang="auto"):
        return web.post("/api/chat", json={"message": q, "language": lang, "session_id": "emgtest"}).get_json()

    # 1. Card: which messages show it, which numbers and which hint
    for q, level, hint in [("chest pain and sweating", "emergency", "cardiac"), ("I have covid and can't breathe", "emergency", "Breathing"),
                           ("my father is having a stroke", "emergency", "stroke"), ("I am vomiting blood", "emergency", "bleeding"),
                           ("he is having a seizure", "emergency", "Seizure"), ("ನನಗೆ ಎದೆ ನೋವು ಇದೆ", "emergency", "ಹೃದಯ"),
                           ("मुझे सांस लेने में दिक्कत हो रही है", "emergency", "साँस"), ("heart attack", "emergency", "cardiac"),
                           ("stroke", "emergency", "stroke"), ("what is asthma", "info", "Breathing"), ("I have dengue", "info", ""),
                           ("sepsis", "emergency", ""), ("snake bite on my leg", "emergency", "snake"), ("I want to die", "emergency", "14416")]:
        c = ask(q)["emergency_card"]
        ok = bool(c) and c["level"] == level and [x["number"] for x in c["contacts"]][:3] == ["112", "108", "102"]
        check("card: " + q.encode("ascii", "replace").decode(), ok and (not hint or hint in " ".join(c["hints"])), c and c["level"])
    for q in ["hello", "I have a mild headache for two days", "common cold", "eczema", "I have no chest pain, only a mild headache"]:
        check("no card: " + q, ask(q)["emergency_card"] is None)
    check("mental health number only when needed", "14416" not in str(ask("chest pain")["emergency_card"]["contacts"])
          and "14416" in str(ask("depression")["emergency_card"]["contacts"]))
    rows = web.get("/api/history/emgtest").get_json()
    check("card returns when an old chat is reopened", rows[1]["emergency_card"]["level"] == "emergency" and "cardiac" in str(rows[1]["emergency_card"]["hints"]))
    web.delete("/api/history/emgtest")

    # 2. Nearby hospitals
    def find(**body):
        r = web.post("/api/hospitals", json={"lat": HERE[0], "lon": HERE[1], **body})
        return r.status_code, r.get_json()

    code, d = find()
    names = [h["name"] for h in d["hospitals"]]
    check("nearest 5, sorted, no duplicates, no eye/dental only", names == ["City Hospital", "Middle Hospital", "Hospital A", "Hospital B", "Hospital C"], names)
    check("distance (0.01 degree north = 1.1 km)", d["hospitals"][0]["distance_km"] == 1.1)
    check("phone cleaned for dialling", d["hospitals"][0]["phone"] == "+918012345678")
    find(lat=13.0, lon=77.6)
    check("a new location makes a new search", "13.00000,77.60000" in QUERIES[-1])
    MODE["now"] = "rural"; code, d = find()
    check("search widens when nothing is close", d["radius_km"] == 40 and len(d["hospitals"]) == 2)
    MODE["now"] = "empty"; code, d = find()
    check("no hospital on the map", code == 200 and d["hospitals"] == [])
    r = web.post("/api/hospitals", json={"lat": HERE[0], "lon": HERE[1], "radius_km": 5, "elements": NEAR})
    check("answer fetched by the browser is filtered the same way", [h["name"] for h in r.get_json()["hospitals"]] == names)
    check("bad browser answers are refused", all(web.post("/api/hospitals", json={"lat": 1, "lon": 1, "radius_km": 5, "elements": bad}).status_code == 400 for bad in (5, ["x"], [{"lat": "a", "lon": None}])))
    for mode in ("down", "timeout"):
        MODE["now"] = mode
        check("map service " + mode + " -> fallback", find()[0] == 503)
    check("bad location refused", find(lat="x")[0] == 400 and find(lat=999)[0] == 400 and find(lat="nan")[0] == 400)
    # 3. The three urgency statuses
    for q, want in [("heart attack", "EMERGENCY"), ("what is heart attack", "EMERGENCY"), ("I have a heart attack", "EMERGENCY"), ("ಹೃದಯಾಘಾತ", "EMERGENCY"),
                    ("लकवा", "EMERGENCY"), ("blood is pouring from the wound and will not stop", "EMERGENCY"),
                    ("suddenly cannot move my right arm and leg", "EMERGENCY"), ("I am pregnant and bleeding heavily", "EMERGENCY"),
                    ("no fever but I have chest pain", "EMERGENCY"), ("he is not breathing, cannot breathe", "EMERGENCY"),
                    ("my chest pain will not stop", "EMERGENCY"), ("I had a heart attack 2 years ago and now I have chest pain", "EMERGENCY"),
                    ("मुझे सीने में दर्द है, आराम नहीं है", "EMERGENCY"), ("ನನಗೆ ಜ್ವರ ಇಲ್ಲ ಆದರೆ ಎದೆ ನೋವು ಇದೆ", "EMERGENCY"),
                    ("I have covid", "ASSESSMENT_NEEDED"), ("I have fever", "ASSESSMENT_NEEDED"), ("COVID-19", "NOT_ASSESSED"), ("what is asthma", "NOT_ASSESSED"),
                    ("how to prevent heart attack", "NOT_ASSESSED"), ("food poisoning", "NOT_ASSESSED"),
                    ("no breathing problems at all", "NOT_ASSESSED"), ("no trouble breathing and no chest pain", "NOT_ASSESSED"),
                    ("I had fainting episodes years ago but none recently", "NOT_ASSESSED"), ("no family history of stroke", "NOT_ASSESSED"),
                    ("ನನಗೆ ಎದೆ ನೋವು ಇಲ್ಲ", "NOT_ASSESSED"), ("मुझे सीने में दर्द नहीं है", "NOT_ASSESSED")]:
        got = ask(q)["risk"]["level"]
        check("status: " + q.encode("ascii", "replace").decode(), got == want, got)
    r = ask("COVID-19")
    check("covid lists when it becomes an emergency", "difficulty breathing at rest" in r["risk"]["emergency_if"])
    r = ask("what is heart attack")
    check("warning first, then the information", r["response"].startswith("EMERGENCY") and "general information" in r["response"])
    r = ask("I want to die")
    check("crisis message gets a supportive reply", "14416" in r["response"] and "medical emergency" not in r["response"])
    web.delete("/api/history/emgtest")

    # Every warning sign shown for a disease must turn the status to EMERGENCY; the disease name alone must not
    card = em.EmergencyCard(__import__("pathlib").Path("data"), __import__("pandas").read_csv("data/medassist_medical_knowledge_base.csv"))
    missed = [(d, x) for d in card.risky for x in card.warning_signs([d]) if ask(f"I have {d}: {x}")["risk"]["level"] != "EMERGENCY"]
    check("every warning sign of every disease gives EMERGENCY", not missed, missed)
    alone = [d for d in card.risky if d not in card.always and ask(d)["risk"]["level"] == "EMERGENCY"]
    check("a disease name alone is not an emergency", not alone, alone)
    for q, want in [("high blood pressure and I feel confused", "EMERGENCY"), ("I have high bp with severe headache", "EMERGENCY"),
                    ("I have dengue and bleeding", "EMERGENCY"), ("high blood pressure", "NOT_ASSESSED"), ("I have high blood pressure", "ASSESSMENT_NEEDED"),
                    ("I have high blood pressure but no confusion", "ASSESSMENT_NEEDED"), ("I have dengue, no bleeding", "ASSESSMENT_NEEDED"),
                    ("what is dengue and does it cause bleeding", "NOT_ASSESSED"), ("I have migraine and mild headache", "ASSESSMENT_NEEDED")]:
        got = ask(q)["risk"]["level"]
        check("disease + sign: " + q, got == want, got)
    ask("high blood pressure")
    check("sign given in the next message", ask("I have vision changes")["risk"]["level"] == "EMERGENCY")
    ask("hello"); web.delete("/api/history/emgtest")

    # The 12 risk rules: 10 are EMERGENCY and 2 (R008, R009) are URGENT in medassist_risk_assessment_rules.csv
    rules = {"R001": ["severe breathing difficulty", "unable to speak in sentences"], "R002": ["possible heart attack", "chest pain with sweating", "pain spreading to my arm and jaw"],
             "R003": ["possible severe sepsis", "confusion and rapid breathing", "I am confused with low blood pressure"],
             "R004": ["severe malaria warning signs", "malaria and jaundice", "malaria with dark urine", "मलेरिया और पीलिया"],
             "R005": ["severe dengue warning signs", "dengue with severe stomach pain", "dengue bleeding gums", "ಡೆಂಗ್ಯೂ ಮತ್ತು ರಕ್ತಸ್ರಾವ"],
             "R006": ["severe dehydration", "diarrhoea and unable to drink", "sunken eyes and very weak with loose motion"],
             "R007": ["very high blood pressure with symptoms", "bp is 190/125 and blurred vision", "मेरा बीपी 190/120 है और सिरदर्द"],
             "R010": ["asthma worsening", "asthma getting worse at rest", "severe wheezing"],
             "R011": ["pneumonia severe signs in child", "my child has cough and cannot drink", "ನನ್ನ ಮಗುವಿಗೆ ಕೆಮ್ಮು, ಹಾಲು ಕುಡಿಯುತ್ತಿಲ್ಲ"],
             "R012": ["COVID-19 severe signs", "covid and unable to speak in sentences"]}
    for rule_id, questions in rules.items():
        got = [ask(q)["risk"]["level"] for q in questions]
        check("risk rule " + rule_id + " gives EMERGENCY", set(got) == {"EMERGENCY"}, got)
    for rule_id, questions in {"R008": ["shingles near eye", "shingles on eyelid"], "R009": ["prolonged cough with fever", "cough for 3 weeks with weight loss"]}.items():
        got = [ask(q)["risk"] for q in questions]
        check("risk rule " + rule_id + " gives urgent doctor advice", all(x["level"] == "ASSESSMENT_NEEDED" and x.get("urgent") for x in got))
    for q in ["what is severe dehydration", "how to prevent severe dehydration", "my bp is 120/80", "I have loose motion", "I have asthma", "cough for 3 days", "I feel confused about my medicine", "my child has cough", "dengue but no bleeding"]:
        r = ask(q)["risk"]
        check("no false alarm: " + q, r["level"] != "EMERGENCY" and not r.get("urgent"), r["level"])
    r = ask("my bp is 180/120")
    check("very high reading alone: measure again, doctor today", r["risk"].get("urgent") and "measure it again" in r["response"] and "confusion" in r["emergency_card"]["signs"])
    ask("hello"); web.delete("/api/history/emgtest")

    # Everyday wordings of emergencies, and ordinary messages that must stay calm
    everyday = ("heart pain|pain in my heart|my heart hurts|I feel pain in left chest|squeezing feeling in chest|chest is heavy|breathing difficulty|not breathing|I cannot take breath|choking|"
                "he collapsed|i fainted|not waking up|he is not opening his eyes|she is not conscious|having fits|one side of body is weak|half of my face is not moving|bleeding is not stopping|"
                "blood is coming from mouth|cobra bite|bitten by snake|drank poison|overdose of tablets|electric shock|severe burn|road accident|fell down and hit my head|hit by a car|throat is swelling|"
                "ಹೃದಯ ನೋವು|ನನ್ನ ಎದೆ ತುಂಬಾ ನೋಯುತ್ತಿದೆ|ಉಸಿರಾಡಲು ತುಂಬಾ ಕಷ್ಟ|दिल में दर्द|मेरी छाती में बहुत दर्द है|उसे सांस नहीं आ रही है|I took too many tablets|he drank floor cleaner|baby turned blue|there is a lot of pain on the left side of my chest|hrudaya novu|dil mein dard").split("|")
    missed = [q for q in everyday if ask(q)["risk"]["level"] != "EMERGENCY"]
    check(f"{len(everyday)} everyday emergency wordings", not missed, [q.encode("ascii", "replace") for q in missed])
    calm = ("heartburn|broken heart|heart healthy diet|heart rate|stomach pain|back pain|breathing exercises|this fits me|gums bleeding when i brush|no heart pain|my heart is not paining|"
            "I dont have pain in my chest|bad breath|knee injury|food poisoning|fever is not responding to paracetamol|my stomach hurts but heart is fine|blood group|side of my face has pimples|I am not getting pain in chest|medicine for stroke").split("|")
    wrong = [q for q in calm if ask(q)["risk"]["level"] == "EMERGENCY"]
    check(f"{len(calm)} ordinary messages stay calm", not wrong, wrong)
    check("not understood but serious word: numbers are shown", ask("something strange with my heart")["emergency_card"] is not None)
    ask("hello"); web.delete("/api/history/emgtest")

    # Pain in any body part, one or many, with any everyday verb
    parts = {"leg": "leg pain", "legs": "leg pain", "feet": "leg pain", "ankle": "leg pain", "hand": "arm or hand pain", "hands": "arm or hand pain", "elbow": "arm or hand pain",
             "neck": "neck or shoulder pain", "shoulders": "neck or shoulder pain", "knees": "joint pain", "teeth": "toothache", "tooth": "toothache", "ears": "ear pain", "eyes": "eye pain",
             "head": "headache", "stomach": "abdominal pain", "back": "back pain", "throat": "sore throat", "body": "body pain"}
    wrong = [(q, got) for part, want in parts.items() for q in (f"my {part} is paining", f"my {part} are paining from 2 days", f"{part} pain", f"pain in my {part}", f"my {part} hurt a lot", f"my {part} is very much paining")
             if (got := ask(q)["summary"]["symptoms"]) != [want]]
    check(f"{len(parts) * 6} body-part pain messages", not wrong, wrong)
    r = ask("my legs are paining from 2 days")
    check("legs paining from 2 days: symptom and duration", "leg pain" in r["response"] and "2 days" in r["response"])
    check("two parts with sides", set(ask("my right leg and left hand are paining")["summary"]["symptoms"]) == {"leg pain", "arm or hand pain"})
    for q in ["I had pain yesterday", "year pain", "my leg is not paining", "no leg pain"]:
        got = web.post("/api/chat", json={"message": q, "language": "en", "session_id": "emgfresh"}).get_json()["summary"]["symptoms"]
        web.delete("/api/history/emgfresh")
        check("no wrong symptom: " + q, got == [], got)
    # Everyday chat
    for q, word in [("who are u", "MedAssist AI"), ("who are you", "MedAssist AI"), ("what is your name", "MedAssist AI"), ("are you a doctor", "not a doctor"), ("ನೀವು ಯಾರು", "ವೈದ್ಯನಲ್ಲ"),
                    ("आप कौन हैं", "डॉक्टर नहीं"), ("i am sick", "What symptoms"), ("i have pain", "Where is the pain"), ("ok", "Okay"), ("hii", "Hello")]:
        r = ask(q)
        check("chat: " + q.encode("ascii", "replace").decode(), word in r["response"], r["response"][:60])
    check("chat words do not hide a symptom", ask("hi i am sick with fever")["summary"]["symptoms"] == ["fever"])
    ask("hello"); web.delete("/api/history/emgtest")

    # Answers to "How long have you had these symptoms?"
    def after_leg_pain(q, lang="en"):
        web.delete("/api/history/emgtime")
        for x in ("my legs are paining", q):
            r = web.post("/api/chat", json={"message": x, "language": lang, "session_id": "emgtime"}).get_json()
        return r
    answers = {"from yesterday": "since yesterday", "yesterday": "since yesterday", "from 2 days": "2 days", "2 days back": "2 days", "since morning": "since morning", "last night": "since last night",
               "few days": "a few days", "from monday": "since Monday", "half an hour": "30 minutes", "long time": "a long time", "it started yesterday": "since yesterday", "day before yesterday": "since the day before yesterday",
               "just now": "just started", "for 3 weeks": "3 weeks", "ನಿನ್ನೆಯಿಂದ": "since yesterday", "ಎರಡು ದಿನದಿಂದ": "2 days", "ಬೆಳಿಗ್ಗೆಯಿಂದ": "since this morning", "कल से": "since yesterday", "दो दिन से": "2 days",
               "2 din se": "2 days", "kal se": "since yesterday", "ninneyinda": "since yesterday", "yesterday and it is severe": "since yesterday"}
    wrong = [(q, got) for q, want in answers.items() if (got := after_leg_pain(q)["summary"])["symptoms"] != ["leg pain"] or got["duration"] != want]
    check(f"{len(answers)} answers to 'how long'", not wrong, wrong)
    for q, want in {"very severe": "severe", "too much": "severe", "not much": "mild", "little": "mild", "moderate": "moderate"}.items():
        r = after_leg_pain(q)
        check("severity answer: " + q, "Severity you reported:** " + want in r["response"] and "severity" not in r["risk"]["missing_info"])
    check("still asks how long after a severity answer", "How long" in after_leg_pain("mild")["response"])
    check("another symptom is added, not replaced", after_leg_pain("i also have fever")["summary"]["symptoms"] == ["leg pain", "fever"])
    check("an emergency sign in the answer is still caught", after_leg_pain("from yesterday and chest pain")["risk"]["level"] == "EMERGENCY")
    check("Kannada and Hindi replies say the time in that language", "ನಿನ್ನೆಯಿಂದ" in after_leg_pain("from yesterday", "kn")["response"] and "कल से" in after_leg_pain("from yesterday", "hi")["response"])
    after_leg_pain("ok")
    r = web.post("/api/chat", json={"message": "from yesterday", "language": "en", "session_id": "emgtime"}).get_json()
    check("remembers the symptom after 'ok'", r["summary"]["symptoms"] == ["leg pain"] and r["summary"]["duration"] == "since yesterday")
    web.delete("/api/history/emgtime")
    for q, want in {"I am 45 years old and have leg pain": "", "I have high fever": "", "leg pain for 2 years": "2 years"}.items():
        got = web.post("/api/chat", json={"message": q, "language": "en", "session_id": "emgtime"}).get_json(); web.delete("/api/history/emgtime")
        check("full message: " + q, got["summary"]["duration"] == want and "Severity you" not in got["response"], got["summary"]["duration"])

    # 4. Private history: a second browser cannot list, open, continue, download or delete another user's chat
    from app import create_app as make
    app = make()
    asha, ravi = app.test_client(), app.test_client()
    say = lambda who, q, sid: who.post("/api/chat", json={"message": q, "language": "en", "session_id": sid})
    say(asha, "I have fever for 3 days", "test-asha"); say(ravi, "hello", "test-ravi")
    check("each user lists only own chats", [x["session_id"] for x in asha.get("/api/history").get_json()] == ["test-asha"]
          and [x["session_id"] for x in ravi.get("/api/history").get_json()] == ["test-ravi"])
    check("cannot open", ravi.get("/api/history/test-asha").status_code == 404)
    check("cannot continue", say(ravi, "tablets for this", "test-asha").status_code == 403)
    check("cannot download", ravi.get("/api/summary.pdf?session_id=test-asha").status_code == 404)
    check("cannot delete", ravi.delete("/api/history/test-asha").status_code == 404 and len(asha.get("/api/history/test-asha").get_json()) == 2)
    check("a forged cookie does not work", app.test_client().get("/api/history", headers={"Cookie": "medassist_user=' OR 1=1"}).get_json() == [])
    pdf = asha.get("/api/summary.pdf?session_id=test-asha")
    check("own PDF works", pdf.mimetype == "application/pdf" and pdf.data[:4] == b"%PDF")
    check("QR code", b"<svg" in asha.get("/api/qr/112").data and asha.get("/api/qr/abc").status_code == 400)
    asha.delete("/api/history/test-asha"); ravi.delete("/api/history/test-ravi")
    # "I don't have fever": accepted, and removed from what was told before
    def talk(*messages, language="en"):
        talk.n += 1
        for m in messages:
            r = asha.post("/api/chat", json={"message": m, "language": language, "session_id": f"denied-{talk.n}"}).get_json()
        return r
    talk.n = 0
    for lang, words in {"en": ["i don't have fever", "no fever", "I am not having fever", "never had fever", "fever is gone now", "no fever, no cough", "i dont have fevr",
                               "not fever", "no chest pain", "I do not have diabetes", "I don't have any symptoms", "no pain"],
                        "kn": ["ನನಗೆ ಜ್ವರ ಇಲ್ಲ", "jwara illa", "ನನಗೆ ಮಧುಮೇಹ ಇಲ್ಲ", "ಎದೆ ನೋವು ಇಲ್ಲ"], "hi": ["मुझे बुखार नहीं है", "bukhar nahi hai", "कोई लक्षण नहीं है"]}.items():
        for m in words:
            r = talk("fever", m, language=lang)
            check("denied: " + m, r["risk"]["level"] == "NOT_ASSESSED" and r["emergency_card"] is None and r["response"].startswith(("Okay, noted", "Good to hear", "ಸರಿ", "ನಿಮಗೆ", "ठीक है", "अच्छी")), r["response"][:60])
    check("denied symptom is forgotten", talk("fever and cough", "no fever", "tablets for this?")["summary"]["symptoms"] == ["cough"])
    for m, want in {"no fever but cough": ["cough"], "fever is not going away": ["fever"], "no relief from fever": ["fever"], "fever gone up to 103": ["fever"],
                    "fever has not gone": ["fever"], "ಜ್ವರ ಕಡಿಮೆಯಾಗುತ್ತಿಲ್ಲ": ["fever"], "बुखार नहीं जा रहा": ["fever"], "no appetite": ["loss of appetite"]}.items():
        check("still a symptom: " + m, talk(m)["summary"]["symptoms"] == want)
    for m in ("chest pain is gone now", "I have never had chest pain like this", "no fever but chest pain", "he is not breathing", "no breathing"):
        check("still an emergency: " + m, talk(m)["risk"]["level"] == "EMERGENCY")
    check("a question is not a severity", "severe" not in talk("cough", "is this serious?")["response"].split("General")[0])
    for i in range(1, talk.n + 1):
        asha.delete(f"/api/history/denied-{i}")
    print("\nFAILED:", fails)
    raise SystemExit(1 if fails else 0)
