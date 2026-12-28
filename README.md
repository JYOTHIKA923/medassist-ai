# MedAssist AI

A multilingual health information assistant with an emergency card. It understands everyday wording and typing mistakes in English, Kannada and Hindi.

> **General information only.** MedAssist AI does not diagnose, prescribe or replace a doctor, and it can miss an emergency. In an emergency in India, call **112** or **108**.

## Features

- Chat in English, Kannada and Hindi, with typing mistakes repaired
- Three urgency statuses with the reason: not assessed, assessment needed, emergency
- Emergency card with 112, 108 and 102 (dial pad on a phone, QR code on a computer)
- Nearby hospitals from OpenStreetMap, with location permission
- Health library, report upload, voice input and chat PDF
- Private chat history for each browser

## Technology

Python 3.13, Flask, scikit-learn (TF-IDF and logistic regression), pandas, SQLite, OpenStreetMap Overpass API, HTML, CSS and JavaScript.

## Run on your computer

```bash
pip install -r requirements.txt
python run.py
```

To open it on a phone on the same Wi-Fi, use `python run_mobile.py`.

## Tests

```bash
python verify_installation.py
python test_medassist.py
python test_emergency.py
python evaluate_queries.py
```

## Datasets

The trained models are in `models/`. Three large training files are not in this repository: `Disease and symptoms dataset.csv`, `converstional healthcare datasets.json` and `healthcare_intent_train.csv`. The app works without them. To run `evaluate_models.py` or to train again, copy them into `data/`.

## Deploy on Render

`render.yaml` holds the settings. In Render choose **New > Blueprint** and select this repository. On the free plan the app sleeps when nobody uses it, and the chat history is cleared when it restarts. Text in photos is read inside the browser (Tesseract.js, in `app/static/ocr/`), because the server has no OCR program. Scanned PDFs are not read there.

## Team

Jyothika G. S., K. H. Tanushree, Poshika A., Sneha

Guide: Mrs. Bhavya N Javagal, Assistant Professor, Department of CSE, RV Institute of Technology and Management, Bengaluru

Hospital data © OpenStreetMap contributors.
