"""Chat report as a PDF. PyMuPDF joins Kannada and Hindi letters correctly (conjuncts and vowel signs)."""
import re
from datetime import datetime
from html import escape
from io import BytesIO

LABELS = {
    "en": {"title": "Conversation Summary", "conversation": "Conversation", "generated": "Generated",
           "user": "You", "safety_title": "Safety note",
           "safety": "This chatbot provides general information, not a diagnosis or prescription. Confirm medical concerns with a qualified healthcare professional. Seek emergency care for emergency symptoms."},
    "kn": {"title": "ಸಂಭಾಷಣೆ ಸಾರಾಂಶ", "conversation": "ಸಂಭಾಷಣೆ", "generated": "ರಚಿಸಿದ ಸಮಯ",
           "user": "ನೀವು", "safety_title": "ಸುರಕ್ಷತಾ ಸೂಚನೆ",
           "safety": "ಈ ಸಹಾಯಕ ಸಾಮಾನ್ಯ ಮಾಹಿತಿ ನೀಡುತ್ತದೆ; ರೋಗನಿರ್ಣಯ ಅಥವಾ ಔಷಧ ಸೂಚನೆ ನೀಡುವುದಿಲ್ಲ. ವೈದ್ಯಕೀಯ ಕಳವಳಗಳಿಗೆ ಅರ್ಹ ವೈದ್ಯರನ್ನು ಸಂಪರ್ಕಿಸಿ. ತುರ್ತು ಲಕ್ಷಣಗಳಿದ್ದರೆ ತಕ್ಷಣ ತುರ್ತು ಚಿಕಿತ್ಸೆ ಪಡೆಯಿರಿ."},
    "hi": {"title": "बातचीत का सारांश", "conversation": "बातचीत", "generated": "बनाने का समय",
           "user": "आप", "safety_title": "सुरक्षा सूचना",
           "safety": "यह सहायक सामान्य जानकारी देता है, निदान या दवा का नुस्खा नहीं। चिकित्सा संबंधी चिंताओं के लिए योग्य चिकित्सक से संपर्क करें। आपात लक्षणों में तुरंत चिकित्सा सहायता लें।"},
}

CSS = """
@font-face{font-family:latin;src:url(NotoSans-Regular.ttf)}
@font-face{font-family:kannada;src:url(NotoSansKannada-Regular.ttf)}
@font-face{font-family:hindi;src:url(NotoSansDevanagari-Regular.ttf)}
body{font-family:latin;font-size:11pt;line-height:1.5;color:#1b2433}
.kn{font-family:kannada}.hi{font-family:hindi}
h1{font-size:22pt;font-weight:normal;text-align:center;margin:0 0 6pt}
h2{font-size:14pt;font-weight:normal;color:#0b766e;margin:12pt 0 4pt}
h3{font-size:12.5pt;font-weight:normal;color:#2458a6;margin:14pt 0 2pt}
p{margin:0 0 5pt}.b{margin-left:12pt}.strong{color:#0b766e}
"""
# A run of one script, including the joiners (ZWJ/ZWNJ) and dandas that belong to it.
_RUNS = re.compile("([\u0c80-\u0cff][\u0c80-\u0cff\u200c\u200d]*)|([\u0900-\u097f][\u0900-\u097f\u200c\u200d]*)")


def _markup(line):
    """Escape the text, give each script its own font and colour the **bold** parts."""
    def one(text):
        return _RUNS.sub(lambda m: f'<span class="{"kn" if m.group(1) else "hi"}">{m.group(0)}</span>', escape(text))
    return "".join(f'<span class="strong">{one(x[2:-2])}</span>' if re.fullmatch(r"\*\*.+\*\*", x) else one(x)
                   for x in re.split(r"(\*\*.+?\*\*)", line))


def chat_html(title, rows):
    everything = " ".join(str(r["content"] or "") for r in rows)
    lang = "kn" if re.search("[\u0c80-\u0cff]", everything) else "hi" if re.search("[\u0900-\u097f]", everything) else "en"
    t = LABELS[lang]
    html = [f"<h1>MedAssist AI</h1><h2>{_markup(t['title'])}</h2>",
            f"<p>{_markup(t['conversation'] + ': ' + title)}</p>",
            f"<p>{_markup(t['generated'] + ': ' + datetime.now().strftime('%Y-%m-%d %H:%M'))}</p>"]
    for r in rows:
        html.append(f"<h3>{_markup(t['user'] if r['role'] == 'user' else 'MedAssist AI')}</h3>")
        for line in str(r["content"] or "").splitlines():
            line = line.strip()
            if not line:
                continue
            if line.startswith(("• ", "- ")):
                html.append(f'<p class="b">• {_markup(line[2:])}</p>')
            elif re.fullmatch(r"\*\*[^*]+\*\*", line):
                html.append(f"<h2>{_markup(line[2:-2])}</h2>")
            else:
                html.append(f"<p>{_markup(line)}</p>")
    html.append(f"<h2>{_markup(t['safety_title'])}</h2><p>{_markup(t['safety'])}</p>")
    return "".join(html)


def build_chat_pdf(title, rows, font_dir):
    import pymupdf
    story = pymupdf.Story(chat_html(title, rows), user_css=CSS, archive=pymupdf.Archive(str(font_dir)))
    out, page = BytesIO(), pymupdf.paper_rect("a4")
    writer, more = pymupdf.DocumentWriter(out), 1
    while more:
        device = writer.begin_page(page)
        more, _ = story.place(page + (48, 48, -48, -48))
        story.draw(device)
        writer.end_page()
    writer.close()
    return out.getvalue()
