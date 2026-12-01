"""End-to-end tests (browser windows open briefly): .venv/bin/python test.py"""
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

from page2pdf import kc_url

assert kc_url("https://kc.example/a/page/3", 1) == "https://kc.example/a"
assert kc_url("https://kc.example/a/page/1/", 1) == "https://kc.example/a/"
assert kc_url("https://kc.example/a/page/3/", 2) == "https://kc.example/a/page/2/"
assert kc_url("https://kc.example/a?x=1#top", 2) == "https://kc.example/a/page/2?x=1"

# A stand-in kc: /doc has 3 pages, /locked refuses page 2, /single sends page 2 back to page 1.
PAGES = {"/doc": "one", "/doc/page/2": "two", "/doc/page/3": "three", "/locked": "one", "/single": "one"}


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/single/page/2":
            self.send_response(302)
            self.send_header("Location", "/single")
            return self.end_headers()
        body = PAGES.get(self.path)
        self.send_response(200 if body else 403 if self.path.startswith("/locked") else 404)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(f"<title>kc doc</title><h1>{body}</h1>".encode())

    def log_message(self, *args):
        pass


def run(url, keys):
    done = subprocess.run([sys.executable, "page2pdf.py", url], input=keys, capture_output=True, text=True,
                          cwd=Path(__file__).parent)
    return done.stdout + done.stderr


def saved(out):
    """The name and per-page text of the PDF a run saved (and clean it up)."""
    assert "Saved " in out, out
    pdf = Path(out.split("Saved ")[1].splitlines()[0])
    assert pdf.parent == Path.home() / "Downloads", pdf
    text = [page.extract_text().strip() for page in PdfReader(BytesIO(pdf.read_bytes())).pages]
    pdf.unlink()
    return pdf.name, text


server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=server.serve_forever, daemon=True).start()
kc = f"http://127.0.0.1:{server.server_port}"

# Not kc: answer n, press Enter, pick tab 1 of the two that are open.
name, text = saved(run("data:text/html,<title>a/b:c</title><script>window.open('about:blank')</script>hello", "n\n\n1\n"))
assert name.startswith("a b c ") and text == ["hello"], (name, text)

# kc, starting in the middle of a document: goes back to page 1 and stitches all three pages in order.
name, text = saved(run(kc + "/doc/page/2", "y\n\n"))
assert name.startswith("kc doc ") and text == ["one", "two", "three"], (name, text)

# kc, single page: page 2 redirects back to page 1, so the document is just that page.
assert saved(run(kc + "/single", "y\n\n"))[1] == ["one"]

# kc, locked page: an error naming the page, and nothing saved.
out = run(kc + "/locked", "y\n\n")
assert "Saved " not in out and "page 2 of this document did not open (HTTP 403)" in out, out

print("ok")
