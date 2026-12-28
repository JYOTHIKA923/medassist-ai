import socket
import threading
import webbrowser

from app import create_app, VERSION


def free_port(port=5000):
    """An older copy of the app may still be running on port 5000. Windows lets both use the same port and the browser
    then shows the OLD one, so look for a port that nobody is answering on."""
    last = port + 50
    while port < last:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
        print(f"Port {port} is already used by another program (maybe an older MedAssist window). Trying {port + 1}...")
        port += 1
    raise SystemExit("No free port found. Close the other terminal windows and try again.")


if __name__ == "__main__":
    port = free_port()
    app = create_app()
    url = f"http://127.0.0.1:{port}"
    print(f"\nMedAssist AI version {VERSION}\nOpen this address:  {url}\n")
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()

    app.run(
        host="127.0.0.1",
        port=port,
        debug=False,
        use_reloader=False
    )
