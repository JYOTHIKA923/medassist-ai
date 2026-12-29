# MedAssist AI - complete change log (single updated project)

## Replaced files (existing, edited)
- app/services/engine.py          - data-driven disease/medicine/symptom lookup, urgency statuses, risk-rule + ML + entity connections
- app/services/nlp_models.py      - ONLY the cache signature: files starting with "medassist_" no longer force a model retrain
- app/static/app.js : analysis panel shows urgency status; chat bubbles render **bold**; confidence only when real
- data/medassist_medical_knowledge_base.csv - added one row: Cancer (now in Library + chat)
- models/model_metadata.json      - signature updated so the existing .joblib models are reused (no retraining on startup)

## New files
- app/services/matcher.py, urgency.py, extras.py
- data/medassist_disease_aliases.csv, medassist_symptom_aliases.csv, medassist_medicine_knowledge_base.csv (107 medicines)
- test_medassist.py (python test_medassist.py)   - 55 checks
- evaluate_models.py (python evaluate_models.py) - hold-out evaluation of the two ML models
- CHANGES.md

## Dataset connections (what uses what)
| File | Used for |
|---|---|
| medassist_medical_knowledge_base.csv | disease answers + Library |
| medassist_disease_aliases.csv / medassist_symptom_aliases.csv | name / wording variants |
| medassist_medicine_knowledge_base.csv | medicine answers |
| medassist_medical_entity_lexicon.csv | extra disease/symptom aliases + entity chips |
| medassist_ner_dataset.csv | entity chips |
| medassist_risk_assessment_rules.csv | emergency / urgent warning rules (R001-R012) |
| healthcare_intent_train.csv | intent model -> fallback for UNKNOWN messages about appointments, billing, refills... |
| Symptom2Disease.csv + Disease and symptoms dataset.csv | symptom-pattern model (needs >= 2 symptoms, score >= 25%, shown as "not a diagnosis") |
| converstional healthcare datasets.json | NOT used for answers: unverified doctor replies. Only nlp_models' fallback training source |

Existing behaviour is unchanged: every new connection only adds information or handles messages that were "unknown" before.

## Measured (hold-out 80/20, on the project's own datasets - not clinical accuracy)
- Intent model: accuracy 0.895, macro-F1 0.889 (13 administrative classes)
- Symptom-pattern model: accuracy 0.968, macro-F1 0.933 (59 diseases; short real-world inputs give much lower scores, hence the 25% / 2-symptom gate)

## Add a disease / medicine / alias / rule
Add a CSV row and restart. No Python change needed.

## Caveats
- Medicine source_url = NHS medicines index page; verify each row. Cancer row cites the WHO fact sheet; verify.
- Kannada/Hindi strings in urgency.py and extras.py were written by an AI assistant; have a native speaker review.
- Urgency is rule-based, NOT a validated triage tool. Risk-rule matching is deliberately conservative (disease-specific rules need that disease mentioned).

## Follow-up fix
- A bare number ("3") or transliterated unit ("3 deena", "3 dina", "3 din") after a symptom message is now read as the duration
  (a bare number is recorded as "N days (assumed)"), and the reply stays in the conversation's language.
- Voice input / read-aloud code is unchanged from your original; it depends on the browser (see notes).

## Chat layout fix
- app/static/style.css (appended at the end): the chat card is now one screen tall; messages scroll inside it and the
  input box stays in place (like ChatGPT / Claude). Verified in a headless browser: after 12 long exchanges the page height
  did not grow and the newest message was in view.

## Context fixes + bigger chat area
- engine.py: several body parts sharing one pain word are now all recognised ("stomach and head pain", "pain in my stomach and
  head", "my head and chest hurt"); back/neck/knee/leg/arm/shoulder/joint/muscle pain map to the closest supported symptom
  ("body pain"). Durations written as words or ranges ("two days", "a week", "3-4 days", "a couple of days", "since yesterday")
  are read, so the bot no longer asks "how long?" when you already said it.
- data/medassist_symptom_aliases.csv: "upset stomach", "stomach cramps" -> abdominal pain.
- app/templates/index.html: <body class="chat-page">; app/static/style.css: on desktop the page no longer scrolls; the header is compact,
  the chat area is larger, side panels scroll on their own.
- Known limit: matching is dictionary + rules. It reads word combinations, not full meaning.

## "Tablets for this?"
- data/medassist_otc_guidance.csv (new): symptom -> commonly used over-the-counter medicine, role, caution, avoid_if_symptom.
- engine.py: a request like "tell me the tablets for this?" / "what can I take for a headache" now answers from that file using
  the current or previous message's symptoms. No doses; an anti-inflammatory is left out and flagged when stomach pain is present;
  every answer says it is general information, to ask a pharmacist, and when to see a doctor. Add rows to the CSV to extend it.
- A named medicine ("can I take dolo for fever") still uses the medicine knowledge base as before.

## "Tablets for this" remembers the conversation
- engine.py / extras.py: the last symptoms you described are remembered for the whole chat (not just the previous message), so
  "suggest me tablets for this" still works after an unrelated question. With no symptoms known it asks you to describe them first.

## Spelling mistakes
- matcher.py: a single swapped pair of neighbouring letters is accepted for words of 6+ letters ("typhiod" -> typhoid); a
  "Did you mean ...?" hint is shown for short unknown messages (suggestion only - it never decides anything).
- data/medassist_symptom_aliases.csv and medassist_disease_aliases.csv: common misspellings of short words (feaver, fevar, coff,
  dizy, dengu, cancr, tifoid, ...). Add more misspellings there - no Python change needed.
- Fuzzy matching stays conservative: no guessing for words under 6 letters, same first letter, high similarity.
- "hello there", "good morning doctor" are greetings; the appointment/billing fallback needs 3+ words.

## Typos inside "stomach and head pain"
- engine.py: typos next to a body part are repaired before matching ("head poain", "stomch and hed pian", "hurtz").
- matcher.py: a two-word fuzzy match must be close word by word, so "head paid" no longer counts as "head pain".

## 8 new symptoms + new emergency phrases
- data/medassist_extra_symptoms.csv (new): fatigue, runny nose, back pain, joint pain, constipation, acidity, chills, loss of appetite
  - wordings (English, Kannada, Hindi, typed-in-English-letters) and precautions in 3 languages. Add a row = a new symptom (no Python change).
  - engine.py reads it at start-up; wordings now owned by a specific symptom are removed from the broader "body pain".
- data/medassist_otc_guidance.csv: rows for the new symptoms (runny nose, back pain, joint pain, constipation, acidity).
- engine.py: new emergency phrases - one-sided weakness, face drooping, slurred speech, vomiting blood, severe bleeding, sudden severe headache.
- Kannada/Hindi precautions were written by an AI assistant: have a native speaker review them. Emergency phrases are English only for now.

## Emergency card + nearby hospitals (as described in the project paper, Section 5)
New files
- app/services/emergency.py, app/static/emergency.js: the card and the OpenStreetMap (Overpass API) hospital search.
- data/medassist_emergency_contacts.csv: numbers on the card (112, 108, 102; 14416 only for mental-health messages).
- data/medassist_emergency_hints.csv: condition hints in English/Kannada/Hindi. Add or edit a row and restart.
- run_mobile.py: opens the same app on a phone over https (phones do not share location with a plain http page).
- test_emergency.py: no internet needed.
Small hooks in existing files
- engine.py / routes.py: replies carry "emergency_card"; new POST /api/hospitals; the card also returns when an old chat is reopened.
- app.js (2 calls), index.html (1 script tag), style.css (appended), extras.py (2 dataset descriptions), requirements.txt (cryptography).
Behaviour
- Red card: whenever the urgency status is EMERGENCY. Calmer card: diseases whose risk_level in the knowledge base can become an
  emergency.
- Location is asked for only after "Find nearby hospitals" is pressed, is used for one search and is not stored.
- The search starts at 5 km and widens to 15 and 40 km. It shows the nearest 5 by straight-line (haversine) distance.
  Eye, dental, skin, fertility, ayurveda, homeopathy and similar single-speciality places are left out unless marked emergency=yes.
- If location is refused or the map does not answer, the numbers stay and a "Search on Google Maps" link appears.
Known limits: OpenStreetMap can miss hospitals or phone numbers. Kannada/Hindi card text was written by an AI assistant and the
first-aid hints need a clinician's check.

## PDF, status panel, private history, calling from a computer
- app/services/chat_pdf.py (new): the chat PDF is now made with PyMuPDF, which joins Kannada and Hindi letters correctly.
  uharfbuzz is no longer needed. reportlab is used only for the QR code.
- Urgency status: the panel shows all three statuses with the current one lit. EMERGENCY now also covers named emergencies:
  heart attack and sepsis (risk_level is EMERGENCY in the knowledge base) and rows with status "emergency" in
  medassist_emergency_hints.csv (stroke, severe bleeding, poison or snake bite, heat stroke, thoughts of suicide). Diseases that
  only sometimes become an emergency (COVID-19, asthma, dengue...) keep their status and list "Becomes an emergency if".
- Denied or past symptoms no longer raise the alarm ("no trouble breathing and no chest pain", "ಎದೆ ನೋವು ಇಲ್ಲ", "सीने में दर्द नहीं है").
- Private history: each browser has its own random id in an HttpOnly cookie, and list, open, continue, PDF and delete all check it.
  Chats saved before this change have no owner and are not shown. People who share one browser still share its history.
- Chats can be deleted with the bin button. Uploaded files get unique temporary names.
- One language menu (in the header), shared with the Health Library page. Panel titles follow the language.
- On a computer, pressing a number opens a window with a QR code (scan it to open the phone's dial pad), copy and call options.
- verify_installation.py works again (it crashed on the dataset check); two missing spellings were added.

## Version 3: old copy no longer hides the new one
- run.py / run_mobile.py: if another copy is still running on the port, the app starts on the next free port and opens that address.
- The page shows "Version 3" at the top right, and style/script files carry the version so the browser never uses old cached ones.

## Version 4: disease + warning sign = EMERGENCY
- A disease together with one of its own red_flag_symptoms (knowledge base) now gives EMERGENCY, also when the sign comes in the
  next message. Before, only 40 of the 80 listed signs did. The disease name alone keeps its status.
- The card shows the warning signs as buttons ("Do you have any of these now? Tap it").
- Cancer: a lump, weight loss and swallowing difficulty are no longer listed as emergencies (they stay in the reply text).

## Version 5: all 12 risk rules work
- data/medassist_risk_triggers.csv (new): everyday wordings, with some Kannada and Hindi, for the 12 rules in
  medassist_risk_assessment_rules.csv. R001-R007 and R010-R012 give EMERGENCY; R008 and R009 are URGENT in the rules file and give
  "Assessment needed" with prompt medical advice.
- Blood pressure readings are understood: 180 or more over, or over 120 or more. With a symptom: EMERGENCY. Alone: measure again
  and contact a doctor the same day.

## Version 6: everyday emergency wordings
- "heart pain" and many other wordings now give EMERGENCY (medassist_symptom_aliases.csv, medassist_emergency_hints.csv), in English,
  Kannada and Hindi. New groups: choking, severe allergy, electric shock, severe burn, serious injury, drowning.
- Flexible matching (_FLEXIBLE in emergency.py) accepts extra words and other word order: "pain on the left side of my chest".
- Safety net: when a message is not understood but has a serious word (heart, chest, breath, blood...), the numbers are still shown.

## Version 7: pain in any body part, everyday chat
- "my legs are paining", "pain in both my hands", "my teeth hurt a lot": one or many, with any everyday verb, for all body parts.
- New symptoms with their own precautions in English, Kannada and Hindi (medassist_extra_symptoms.csv): leg, arm or hand, neck or
  shoulder, tooth, ear and eye pain. Tablet guidance for them is in medassist_otc_guidance.csv (none for eye pain).
- app/services/small_talk.py (new): "who are you", "are you a doctor", "help", "I am sick", "ok"... in three languages.
- Fixed: "I had pain" was read as headache and "year pain" as ear pain. Symptom names now follow the reply language.

## Version 8: answers to the chatbot's own questions
- app/services/followup.py (new): "from yesterday", "since morning", "few days", "2 days back", "very severe", "not much"..., also in Kannada,
  Hindi and in English letters (ninneyinda, kal se). The reply shows the time and severity in the reply language.
- "I also have fever" adds to the earlier symptoms. "ok" or a question in between no longer makes it forget them.
- A severe symptom gets "see a doctor today". "I don't know", "no other symptoms" and "it is better now" get their own replies.

## Report support
- evaluate_queries.py (new): the 80 new messages and 750 typing mistakes used in Table 6.2 of the project report. The program itself is unchanged.

## Version 8.1: hospital search on an online server
- Free map servers limit each internet address, and an online host shares its address with other apps. Online, the user's own browser
  now asks OpenStreetMap first and the Flask server is the backup. On the project computer the server still asks first.

## Version 8.2: camera and photo reading
- "Open camera" opens the webcam in a window on a computer (take, check, take again, use). A phone still opens its own camera app.
- When the server has no Tesseract, the browser reads the photo (Tesseract.js, included in app/static/ocr). Large photos are made smaller first.

## Version 8.4: GitHub Pages and "no fever"
- The whole app can run on GitHub Pages without a server: Python runs inside the visitor's browser (Pyodide). See web/ and docs/.
- "I don't have fever", "fever is gone", "ಜ್ವರ ಇಲ್ಲ" and "बुखार नहीं है" are accepted, and the symptom is removed from the conversation (app/services/denied.py).

## Version 8.5: many users at the same time
- `load_test.py` measures the reply time for 1 to 100 simultaneous users.
- With 50 or more users some messages failed with "database is locked". The reply is now worked out before the database is used, and SQLite runs in WAL mode.
