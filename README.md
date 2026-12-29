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
python load_test.py            # while python run.py is running in another terminal
```

## Datasets

The trained models are in `models/`. Three large training files are not in this repository: `Disease and symptoms dataset.csv`, `converstional healthcare datasets.json` and `healthcare_intent_train.csv`. The app works without them. To run `evaluate_models.py` or to train again, copy them into `data/`.

## Live app on GitHub Pages

https://jyothika923.github.io/medassist-ai/

There is no server. `docs/` holds the finished site, and the Python code runs inside the visitor's browser with [Pyodide](https://pyodide.org). Chats and uploaded files stay in that browser. The first visit downloads about 15 MB.

After changing anything in `app/` or `data/`, build the site again and push:

```bash
python web/build_pages.py
```

In GitHub, **Settings > Pages** must use the branch `main` and the folder `/docs`. `render.yaml` and `wsgi.py` are only for running the app on a server such as Render instead.

## Team

Jyothika G. S., K. H. Tanushree, Poshika A., Sneha

Guide: Mrs. Bhavya N Javagal, Assistant Professor, Department of CSE, RV Institute of Technology and Management, Bengaluru

Hospital data © OpenStreetMap contributors.
