"""Optional browser integration check. Run with python3 -m tests.browser_smoke."""
import argparse
import subprocess
import tempfile
import threading
from pathlib import Path
from urllib.parse import unquote

from wargame.server import ROOT, Session, ThreadingHTTPServer, handler


def run(width, height):
    session = Session(ROOT / "scenarios/long-hook.json", seed=17, doctrine="depth")
    finished = threading.Event()
    result = []
    body = (ROOT / "web/app.js").read_bytes() + b"\n" + Path(__file__).with_suffix(".js").read_bytes()

    class SmokeHandler(handler(session)):
        def do_GET(self):
            if self.path == "/app.js":
                self.send_response(200)
                self.send_header("Content-Type", "text/javascript")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path.startswith("/check/"):
                result.append(unquote(self.path[7:]))
                self.send_json({})
                finished.set()
            else:
                super().do_GET()

    with tempfile.TemporaryDirectory() as profile, ThreadingHTTPServer(("127.0.0.1", 0), SmokeHandler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        Path(profile, "user.js").write_text(
            'user_pref("browser.shell.checkDefaultBrowser", false);\n'
            'user_pref("browser.startup.page", 0);\n'
        )
        cmd = ["firefox", "--headless", "--no-remote", "--profile", profile,
               "--width", str(width), "--height", str(height),
               f"http://127.0.0.1:{server.server_port}/"]
        try:
            with subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as browser:
                try:
                    finished.wait(30)
                finally:
                    browser.terminate()
                    try:
                        browser.wait(timeout=6)
                    except subprocess.TimeoutExpired:
                        browser.kill()
        finally:
            server.shutdown()
    if not result or not result[0].startswith("PASS"):
        raise SystemExit(result[0] if result else "Firefox did not complete the check in 30 seconds.")
    print(result[0])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=int, default=1440)
    parser.add_argument("--height", type=int, default=900)
    args = parser.parse_args()
    run(args.width, args.height)
