"""Load test: how many people can use MedAssist AI at the same time?

1. Start the app:            python run.py
2. In a second terminal:     python load_test.py
   (another port:            python load_test.py http://127.0.0.1:5001)

Every simulated user has a private session and sends 5 messages one after the other without any pause. Real people pause
to read and type, so this is harder than normal use. The test chats are deleted at the end.
"""
import http.cookiejar
import json
import sys
import threading
import time
import urllib.request
import uuid

URL = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5000").rstrip("/")
if not URL.startswith(("http://127.0.0.1", "http://localhost")):
    sys.exit("Run the load test only on your own computer.")
USERS = [1, 5, 10, 25, 50, 100]
MESSAGES = ["fever and cough for 2 days", "what is dengue", "no fever", "ನನಗೆ ತಲೆನೋವು ಇದೆ", "chest pain and sweating"]


def user(start, times, errors):
    web = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    chat = "load-" + uuid.uuid4().hex
    start.wait()
    for text in MESSAGES:
        body = json.dumps({"message": text, "language": "auto", "session_id": chat}).encode()
        began = time.perf_counter()
        try:
            with web.open(urllib.request.Request(URL + "/api/chat", body, {"Content-Type": "application/json"}), timeout=60) as r:
                if not json.load(r).get("response"):
                    raise ValueError("empty reply")
            times.append(time.perf_counter() - began)
        except Exception as e:
            errors.append(f"{type(e).__name__}: {e}")
    try:
        web.open(urllib.request.Request(URL + "/api/history/" + chat, method="DELETE"), timeout=60).close()
    except Exception:
        pass


def run(n):
    times, errors, start = [], [], threading.Barrier(n + 1)
    threads = [threading.Thread(target=user, args=(start, times, errors)) for _ in range(n)]
    for t in threads:
        t.start()
    start.wait()
    began = time.perf_counter()
    for t in threads:
        t.join()
    total, times = time.perf_counter() - began, sorted(times)
    p95 = times[max(0, int(len(times) * .95 + .5) - 1)] if times else 0
    average = sum(times) / len(times) if times else 0
    print(f"{n:>5} | {n * len(MESSAGES):>8} | {len(errors):>6} | {average:>9.2f} s | {p95:>9.2f} s | {len(times) / total:>8.1f}")
    return errors


if __name__ == "__main__":
    try:
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(URL + "/api/status", timeout=10).close()
    except OSError:
        sys.exit(f"The app is not running at {URL}. Start it with: python run.py")
    run_errors = []
    print("Users | Messages | Failed | Average     | 95% within  | Messages/s")
    for n in USERS:
        run_errors += run(n)
    for e in sorted(set(run_errors))[:5]:
        print("Error:", e)
