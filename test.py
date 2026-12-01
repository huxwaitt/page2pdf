"""End-to-end tests (browser windows open briefly): .venv/bin/python test.py"""
import os
import shutil
import subprocess
import sys
import tempfile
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
PAGES = {"/doc": "one", "/doc/page/2": "two", "/doc/page/3": "three", "/locked": "one", "/single": "one",
         "/login": "signed in",
         # A long page whose last paragraph only appears once its end has been scrolled into view.
         "/lazy": "<p>line</p>" * 300 + '<div id="end">.</div><script>new IntersectionObserver((seen, o) => {'
                  'if (seen[0].isIntersecting) { document.body.insertAdjacentHTML("beforeend", "<p>LAZYTEXT</p>");'
                  ' o.disconnect() } }).observe(document.getElementById("end"))</script>'}


def content(path):
    doc, _, n = path.partition("/page/")
    n = int(n) if n.isdigit() else 1
    if doc == "/endless":  # answers any page number: after page 3 it shows page 3 again, with a new page number
        return f"<p>{('one', 'two', 'three')[min(n, 3) - 1]}</p><small>page {n}</small>"
    if doc == "/concl":  # page 2 is headed Conclusion; the pages after it exist and are all different
        return ("one", "<h2>5. Conclusion</h2>two")[n - 1] if n < 3 else "x" * n
    return PAGES.get(path)


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/single/page/2":
            self.send_response(302)
            self.send_header("Location", "/single")
            return self.end_headers()
        body = content(self.path)
        if self.path == "/whoami":
            body = "I see " + (self.headers.get("Cookie") or "nobody")
        self.send_response(200 if body else 403 if self.path.startswith("/locked") else 404)
        self.send_header("Content-Type", "text/html")
        if self.path == "/login":
            self.send_header("Set-Cookie", "session=abc; Max-Age=3600")
        self.end_headers()
        self.wfile.write(f"<title>kc doc</title>{body}".encode())

    def log_message(self, *args):
        pass


PROFILE = tempfile.mkdtemp(prefix="page2pdf-test-")  # never the real profile with the user's sign-ins


def run(arg, keys):
    done = subprocess.run([sys.executable, "page2pdf.py", arg], input=keys, capture_output=True, text=True,
                          cwd=Path(__file__).parent, env={**os.environ, "PAGE2PDF_PROFILE": PROFILE})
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

# kc that answers any page number: stops at the first page that repeats an earlier one.
out = run(kc + "/endless", "y\n\n")
assert "page 4 repeats an earlier page" in out, out
assert [t.split()[0] for t in saved(out)[1]] == ["one", "two", "three"]

# kc where a page is headed Conclusion: that page is the last, even though later pages exist.
out = run(kc + "/concl", "y\n\n")
name, text = saved(out)
assert "page 2 has a CONCLUSION heading" in out and len(text) == 2 and text[1].endswith("two"), (out, text)

# kc, locked page: an error naming the page, and nothing saved.
out = run(kc + "/locked", "y\n\n")
assert "Saved " not in out and "page 2 of this document did not open (HTTP 403)" in out, out

# Content that only appears when scrolled to is in the PDF, because every page is scrolled through before saving.
assert "LAZYTEXT" in saved(run(kc + "/lazy", "n\n\n"))[1][-1]

# A sign-in survives quitting and relaunching, until --forget deletes it.
saved(run(kc + "/login", "n\n\n"))
assert "session=abc" in saved(run(kc + "/whoami", "n\n\n"))[1][0]
out = run("--forget", "")
assert "Saved sign-ins deleted" in out and not Path(PROFILE).exists(), out
assert "nobody" in saved(run(kc + "/whoami", "n\n\n"))[1][0]

shutil.rmtree(PROFILE, ignore_errors=True)
print("ok")
