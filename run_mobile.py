"""Open MedAssist AI on your phone:  python run_mobile.py
Phone and computer must be on the same Wi-Fi. A phone browser shares its location only with an https:// page,
so this starts the same app over https with a temporary certificate (the phone shows a warning once).
Each phone or browser sees only its own chat history.
run.py still works on the computer exactly as before."""
import socket

from app import create_app
from run import free_port


def wifi_address():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 80))        # sends nothing; only picks the network card in use
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    port = free_port(5443)
    app = create_app()
    print(f"\nOn your phone open:  https://{wifi_address()}:{port}")
    print("If the browser warns about the certificate, choose Advanced > Proceed.\n")
    app.run(host="0.0.0.0", port=port, ssl_context="adhoc", debug=False, use_reloader=False)
