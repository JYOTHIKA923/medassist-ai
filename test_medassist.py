"""Run:  python test_medassist.py      (no server needed; uses the engine directly)"""
from pathlib import Path
from app.services.engine import MedAssistEngine

e = MedAssistEngine(Path("data"), Path("models"))
fails = 0

def check(q, intent=None, level=None, has=None, lacks=None, lang="auto"):
    global fails
    r = e.chat(q, lang, "test-" + q[:20])
    ok = (intent is None or r["intent"] == intent) and (level is None or r["risk"]["level"] == level)
    ok = ok and (has is None or has.lower() in r["response"].lower()) and (lacks is None or lacks.lower() not in r["response"].lower())
    fails += (not ok)
    print(("PASS" if ok else "FAIL"), "|", q, "->", r["intent"], r["risk"]["level"], "|", r["response"][:60].replace("\n", " "))

# disease names, spelling, spacing, questions
for q in ["COVID-19", "covid-19", "COVID19", "covid 19", "covid", "coronavirus", "corona virus", "covd 19",
          "What is COVID-19?", "Tell me about covid symptoms", "  COVID   19!! "]:
    check(q, "health_information", "NOT_ASSESSED", has="COVID-19 — general information")
check("tell me about typhoid", "health_information", "NOT_ASSESSED", has="Typhoid fever")
check("what is migrane", "health_information", has="Migraine")
check("flu", "health_information", has="Influenza")
check("uti", "health_information", has="Urinary tract infection")
# risk behaviour
check("I have COVID-19", "health_information", "ASSESSMENT_NEEDED", has="how long")
check("I have a fever and cough", "symptom_check", "ASSESSMENT_NEEDED")
check("I have COVID-19 and severe difficulty breathing", level="EMERGENCY", has="EMERGENCY")
check("what is the capital of France", level="NOT_ASSESSED")
check("I have no chest pain, only a mild headache", level="ASSESSMENT_NEEDED", lacks="EMERGENCY WARNING")
check("hello", "greeting", "NOT_ASSESSED")
# symptom wording
for q in ["feeling feverish", "running a temperature"]:
    check(q, "symptom_check", "ASSESSMENT_NEEDED", has="fever")
for q in ["breathing problem", "hard to breathe", "shortness of breath"]:
    check(q, level="EMERGENCY")
for q in ["stomach ache", "stomachache", "pain in my stomach"]:
    check(q, "symptom_check", "ASSESSMENT_NEEDED", has="abdominal pain")
# false-positive guards
for q in ["express yourself", "the thyroid report", "hepatitis c", "mapping the region"]:
    check(q, intent="unknown" if q != "the thyroid report" else None, level="NOT_ASSESSED")
# medicines
check("what is paracetamol", "medicine_information", has="liver")
check("dolo", "medicine_information", has="Paracetamol")
check("paracetmol", "medicine_information", has="Paracetamol")
check("tell me about pantop", "medicine_information", has="Pantoprazole")
check("combiflam", "medicine_information", has="Ibuprofen + paracetamol")
check("can I take dolo for fever", "medicine_information", has="Paracetamol")
check("xyzmedicine tablet", "medicine_information", has="do not have a verified")
check("ibuprofen dose for my child", "medicine_information", has="cannot recommend")
# multilingual
check("ಜ್ವರ ಇದೆ", "symptom_check", "ASSESSMENT_NEEDED")
check("मुझे बुखार है", "symptom_check", "ASSESSMENT_NEEDED")
check("ಉಸಿರಾಟದ ತೊಂದರೆ", level="EMERGENCY")
check("ಮಧುಮೇಹ ಬಗ್ಗೆ ತಿಳಿಸಿ", "health_information", "NOT_ASSESSED")
check("अस्थमा क्या है", "health_information", has="Asthma")
# follow-up keeps symptoms
r1 = e.chat("I have a fever", "en", "fu"); r2 = e.chat("3 days", "en", "fu")
ok = r2["intent"] == "symptom_check" and "fever" in r2["response"].lower(); fails += (not ok)
print("PASS" if ok else "FAIL", "| follow-up '3 days'")

# ---- previously unconnected datasets (rules, NER/lexicon, ML models)
check("I have dengue and severe abdominal pain", level="EMERGENCY")            # risk rules CSV (R005)
check("severe abdominal pain", level="ASSESSMENT_NEEDED")                      # rule needs the disease context
check("I have shingles near the eye", level="ASSESSMENT_NEEDED", has="general information")  # URGENT rule
check("what is dengue", level="NOT_ASSESSED")
check("I want to book an appointment", "administrative_request", "NOT_ASSESSED", has="Appointment")  # intent model fallback
check("remind me to refill my prescription", "administrative_request", has="Refill")
check("asdf qwer zzz", "unknown", "NOT_ASSESSED")
r = e.chat("my doctor prescribed salbutamol for asthma", "en", "ent")
ok = {("salbutamol", "MEDICATION"), ("Asthma", "DISEASE")} <= {(x["text"], x["type"]) for x in r["entities"]}; fails += (not ok)
print("PASS" if ok else "FAIL", "| entity chips from NER/lexicon/KB")
r = e.chat("I have high fever, headache, pain behind my eyes and joint pain", "en", "pat")
ok = bool(r["predictions"]) and r["predictions"][0]["label"] == "Dengue"; fails += (not ok)
print("PASS" if ok else "FAIL", "| symptom-pattern model", r["predictions"])
r = e.chat("I have a fever", "en", "pat2"); ok = r["predictions"] == []; fails += (not ok)
print("PASS" if ok else "FAIL", "| no pattern for a single symptom")
ok = e.ml.ready and len(e.risk_rules) == 12 and not e.ner.empty and not e.rules.empty; fails += (not ok)
print("PASS" if ok else "FAIL", "| all datasets loaded:", e.ml.ready, len(e.risk_rules))
check("what is metronidazole", "medicine_information", has="Metronidazole")
check("tell me about meftal", "medicine_information", has="Mefenamic")
check("warfarin", "medicine_information", has="bleeding")
check("pantop d", "medicine_information", has="domperidone")
check("my zinc roof leaks", level="NOT_ASSESSED", lacks="Common uses")
check("iron man movie", lacks="Common uses")
# follow-up answers: bare number / transliterated unit, language kept
for first, second, marker in [("ನನಗೆ ಜ್ವರ ಬಂದಿದೆ", "3", "ಗುರುತಿಸಿದ"), ("ನನಗೆ ಜ್ವರ ಬಂದಿದೆ", "3 deena", "ಗುರುತಿಸಿದ"), ("I have a fever", "3 dina", "fever"), ("मुझे बुखार है", "3 din", "पहचाने")]:
    sid = "fu-" + second + first[:4]; e.chat(first, "auto", sid); r = e.chat(second, "auto", sid)
    ok = r["intent"] == "symptom_check" and marker in r["response"] and "3 day" in r["summary"]["duration"]; fails += (not ok)
    print("PASS" if ok else "FAIL", "| follow-up", repr(second), "after", repr(first))
# context: several body parts sharing one pain word, and durations written as words
for q, syms, dur in [("im suffering from stomach and head pain from two days", {"headache", "abdominal pain"}, "2 days"),
                     ("I have pain in my stomach and head for 2 days", {"headache", "abdominal pain"}, "2 days"),
                     ("stomach pain and headache for a week", {"headache", "abdominal pain"}, "1 week"),
                     ("I have headache for a couple of days", {"headache"}, "about 2 days"),
                     ("fever for 3-4 days", {"fever"}, "3-4 days"),
                     ("I have headache and an upset stomach since yesterday", {"headache", "abdominal pain"}, "since yesterday")]:
    r = e.chat(q, "en", "ctx-" + q[:12]); ok = set(r["summary"]["symptoms"]) == syms and r["summary"]["duration"] == dur and "How long" not in r["response"]
    fails += (not ok); print("PASS" if ok else "FAIL", "| context:", q, r["summary"]["symptoms"], r["summary"]["duration"])
# "tablets for this?" uses the symptoms from the previous message (data/medassist_otc_guidance.csv); never a dose
e.chat("im suffering from stomach and head pain from two days", "en", "otc1"); r = e.chat("tell me the tablets for this?", "en", "otc1")
ok = ("Paracetamol" in r["response"] and "cannot recommend a personal dose" in r["response"] and "Be careful with: Ibuprofen" in r["response"]
      and "- Ibuprofen" not in r["response"] and " mg" not in r["response"] and r["summary"]["symptoms"] == ["headache", "abdominal pain"]
      and r["summary"]["duration"] == "2 days"); fails += (not ok)
print("PASS" if ok else "FAIL", "| tablets for this? -> OTC guidance, NSAID withheld because of stomach pain")
r = e.chat("what can I take for a headache", "en", "otc2"); ok = "- Ibuprofen" in r["response"] and "- Paracetamol" in r["response"]; fails += (not ok)
print("PASS" if ok else "FAIL", "| what can I take for a headache")
check("tablets for this", "medicine_information", "NOT_ASSESSED", has="Tell me your symptoms first")   # nothing to refer to
check("I have diarrhea", "symptom_check"); r = e.chat("what medicine can I use", "en", "otc3")
# context survives unrelated messages in between; helpful reply when there is nothing to refer to
for q in ["I have a headache for two days", "what is covid", "hello"]: e.chat(q, "en", "mem1")
r = e.chat("suggest me tablets for this", "en", "mem1"); ok = "Paracetamol" in r["response"] and "cannot recommend a personal dose" in r["response"]; fails += (not ok)
print("PASS" if ok else "FAIL", "| 'suggest me tablets for this' after unrelated messages")
r = e.chat("suggest me tablets for this", "en", "mem2"); ok = "Tell me your symptoms first" in r["response"]; fails += (not ok)
print("PASS" if ok else "FAIL", "| 'tablets for this' with no symptoms -> asks for symptoms")
# spelling mistakes (short words via data aliases, swaps, hints)
for q, want in [("I have feaver", "fever"), ("I have fevar", "fever"), ("I have fever and coff", "cough"), ("I feel dizy", "dizziness"), ("I have hedache and vomitting", "vomiting")]:
    r = e.chat(q, "en", "sp-" + q); ok = r["intent"] == "symptom_check" and want in r["summary"]["symptoms"]; fails += (not ok)
    print("PASS" if ok else "FAIL", "| misspelt symptom:", q, r["summary"]["symptoms"])
for q, want in [("tell me about dengu", "Dengue"), ("what is typhiod", "Typhoid fever"), ("what is cancr", "Cancer"), ("what is diabetis", "Diabetes"), ("what is asthama", "Asthma")]:
    r = e.chat(q, "en", "sp-" + q); ok = want in r["response"][:60]; fails += (not ok)
    print("PASS" if ok else "FAIL", "| misspelt disease:", q)
for q, want in [("ibuprofin", "Ibuprofen"), ("cetrizine", "Cetirizine"), ("paracetmol", "Paracetamol")]:
    r = e.chat(q, "en", "sp-" + q); ok = want in r["response"][:40]; fails += (not ok)
    print("PASS" if ok else "FAIL", "| misspelt medicine:", q)
r = e.chat("fvr", "en", "sp-fvr"); ok = r["intent"] == "unknown"; fails += (not ok); print("PASS" if ok else "FAIL", "| too-short typo is not guessed")
r = e.chat("couch", "en", "sp-couch"); ok = "Did you mean: cough" in r["response"]; fails += (not ok); print("PASS" if ok else "FAIL", "| did-you-mean hint (suggestion only)")
check("hello there", "greeting")
# typos inside a shared-pain phrase ("stomach and head poain") and no false hit on "head paid"
for q, dur in [("im suffereing from stomach and head poain from past three days", "3 days"), ("stomch and hed pian for two days", "2 days"),
               ("pain in my stomch and hed", ""), ("my stomach and head hurtz", "")]:
    r = e.chat(q, "en", "ty-" + q[:15]); ok = set(r["summary"]["symptoms"]) == {"headache", "abdominal pain"} and r["summary"]["duration"] == dur
    fails += (not ok); print("PASS" if ok else "FAIL", "| typo in shared pain phrase:", q)
r = e.chat("the head paid for it", "en", "ty-paid"); ok = r["summary"]["symptoms"] == []; fails += (not ok); print("PASS" if ok else "FAIL", "| 'head paid' is not a headache")
# new symptoms from data/medassist_extra_symptoms.csv, in three languages, and new emergency phrases
for q, want in [("I feel very tired and have no energy", "fatigue"), ("I have a runny nose and sneezing", "runny nose"),
                ("I have lower back pain", "back pain"), ("my knee pain is bad", "joint pain"), ("I am constipated", "constipation"),
                ("I have acidity and bloating", "acidity"), ("I have chills", "chills"), ("I have no appetite", "loss of appetite"),
                ("ನನಗೆ ಆಯಾಸ ಇದೆ", "fatigue"), ("मुझे कब्ज है", "constipation"), ("मुझे कमर दर्द है", "back pain"), ("ನನಗೆ ಚಳಿ ಇದೆ", "chills")]:
    r = e.chat(q, "auto", "new-" + q[:12]); ok = r["intent"] == "symptom_check" and r["summary"]["symptoms"] == [want]
    fails += (not ok); print("PASS" if ok else "FAIL", "| new symptom:", q.encode("ascii", "replace").decode(), r["summary"]["symptoms"])
for q in ["weakness on one side of my body", "my face is drooping and I have slurred speech", "I am vomiting blood", "I have heartburn with chest pressure"]:
    check(q, level="EMERGENCY")
check("I have no chills and no fever", level="NOT_ASSESSED")
r = e.chat("I have back and knee pain", "en", "new-parts"); ok = set(r["summary"]["symptoms"]) == {"back pain", "joint pain"}; fails += (not ok)
print("PASS" if ok else "FAIL", "| back and knee pain are two specific symptoms")
e.chat("I have lower back pain for 2 days", "en", "new-otc"); r = e.chat("suggest me tablets for this", "en", "new-otc")
ok = "- Paracetamol" in r["response"] and "- Ibuprofen" in r["response"] and "cannot recommend a personal dose" in r["response"]; fails += (not ok)
print("PASS" if ok else "FAIL", "| tablets for back pain")
print("\nFAILED:", fails)
raise SystemExit(1 if fails else 0)
