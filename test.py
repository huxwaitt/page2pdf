"""End-to-end tests (browser windows open briefly): .venv/bin/python test.py"""
import base64
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

from page2pdf import kc_url

assert kc_url("https://kc.example/a/page/3", 1) == "https://kc.example/a"
assert kc_url("https://kc.example/a/page/1/", 1) == "https://kc.example/a/"
assert kc_url("https://kc.example/a/page/3/", 2) == "https://kc.example/a/page/2/"
assert kc_url("https://kc.example/a?x=1#top", 2) == "https://kc.example/a/page/2?x=1"


def png(width, height, rgb):
    """A plain-colour PNG of an exact size, as a data: address."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = (b"\x00" + bytes(rgb) * width) * height
    return "data:image/png;base64," + base64.b64encode(
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")).decode()


def pictures(pdf):
    """Every picture drawn in a PDF, as (page number, left, right, bottom, top) in points."""
    drawn = []
    for number, page in enumerate(PdfReader(BytesIO(pdf)).pages, 1):
        def visit(op, args, cm, tm):
            if op == b"Do" and page["/Resources"]["/XObject"][args[0]]["/Subtype"] == "/Image":
                xs = [cm[4] + a * cm[0] + b * cm[2] for a in (0, 1) for b in (0, 1)]
                ys = [cm[5] + a * cm[1] + b * cm[3] for a in (0, 1) for b in (0, 1)]
                drawn.append((number, min(xs), max(xs), min(ys), max(ys)))
        page.extract_text(visitor_operand_before=visit)
    return drawn


TEXT = "<p>text</p>" * 15
# Pictures that used to come out split or cropped: taller than a page, wider than the paper, inside a column wider
# than the paper, an embedded frame wider than the paper (what a big video embed is), a built-in video wider than
# the paper, and one that lands on a page boundary. The last is a small cropped thumbnail that must not change.
FRAME = f"<body style='margin:0'><img style='display:block;width:100%;height:100%' src='{png(160, 30, (30, 90, 200))}'>"
PICTURES = (TEXT + f'<img src="{png(600, 2500, (200, 200, 30))}">'
            + TEXT + f'<img width="1600" height="300" src="{png(1600, 300, (200, 30, 200))}">'
            + TEXT + f'<div style="width:1400px"><img style="width:100%" src="{png(700, 300, (30, 200, 200))}"></div>'
            + TEXT + f'<iframe width="1600" height="300" style="border:0" srcdoc="{FRAME}"></iframe>'
            + TEXT + f'<video width="1600" height="300" poster="{png(160, 30, (200, 120, 30))}"></video>'
            + TEXT + f'<img src="{png(600, 800, (200, 30, 30))}">'
            + f'<img style="width:200px;height:200px;object-fit:cover" src="{png(600, 300, (90, 90, 90))}">')

# A stand-in kc: /doc has 3 pages, /locked refuses page 2, /single sends page 2 back to page 1.
PAGES = {"/doc": "one", "/doc/page/2": "two", "/doc/page/3": "three", "/locked": "one", "/single": "one",
         "/login": "signed in", "/pictures": PICTURES,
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
    """The name, per-page text and bytes of the PDF a run saved (and clean it up)."""
    assert "Saved " in out, out
    pdf = Path(out.split("Saved ")[1].splitlines()[0])
    assert pdf.parent == Path.home() / "Downloads", pdf
    data = pdf.read_bytes()
    pdf.unlink()
    return pdf.name, [page.extract_text().strip() for page in PdfReader(BytesIO(data)).pages], data


server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=server.serve_forever, daemon=True).start()
kc = f"http://127.0.0.1:{server.server_port}"

# Not kc: answer n, press Enter, pick tab 1 of the two that are open.
name, text, _ = saved(run("data:text/html,<title>a/b:c</title><script>window.open('about:blank')</script>hello", "n\n\n1\n"))
assert name.startswith("a b c ") and text == ["hello"], (name, text)

# kc, starting in the middle of a document: goes back to page 1 and stitches all three pages in order.
name, text, _ = saved(run(kc + "/doc/page/2", "y\n\n"))
assert name.startswith("kc doc ") and text == ["one", "two", "three"], (name, text)

# kc, single page: page 2 redirects back to page 1, so the document is just that page.
assert saved(run(kc + "/single", "y\n\n"))[1] == ["one"]

# kc that answers any page number: stops at the first page that repeats an earlier one.
out = run(kc + "/endless", "y\n\n")
assert "page 4 repeats an earlier page" in out, out
assert [t.split()[0] for t in saved(out)[1]] == ["one", "two", "three"]

# kc where a page is headed Conclusion: that page is the last, even though later pages exist.
out = run(kc + "/concl", "y\n\n")
name, text, _ = saved(out)
assert "page 2 has a CONCLUSION heading" in out and len(text) == 2 and text[1].endswith("two"), (out, text)

# kc, locked page: an error naming the page, and nothing saved.
out = run(kc + "/locked", "y\n\n")
assert "Saved " not in out and "page 2 of this document did not open (HTTP 403)" in out, out

# Content that only appears when scrolled to is in the PDF, because every page is scrolled through before saving.
assert "LAZYTEXT" in saved(run(kc + "/lazy", "n\n\n"))[1][-1]

# Pictures stay whole: each is drawn once (so none is split across pages) and entirely inside its page (so none
# is cropped), which means the oversized ones were shrunk. The last two were not oversized and must be untouched:
# the thumbnail is still square and still a third as wide as the 600px picture before it.
drawn = pictures(saved(run(kc + "/pictures", "n\n\n"))[2])
assert len(drawn) == 7, drawn
assert all(l >= -1 and r <= 613 and b >= -1 and t <= 793 for _, l, r, b, t in drawn), drawn
(width, _), (thumb_width, thumb_height) = [(r - l, t - b) for _, l, r, b, t in drawn[-2:]]
assert abs(thumb_width - thumb_height) < 1 and abs(width - 3 * thumb_width) < 2, drawn

# A sign-in survives quitting and relaunching, until --forget deletes it.
saved(run(kc + "/login", "n\n\n"))
assert "session=abc" in saved(run(kc + "/whoami", "n\n\n"))[1][0]
out = run("--forget", "")
assert "Saved sign-ins deleted" in out and not Path(PROFILE).exists(), out
assert "nobody" in saved(run(kc + "/whoami", "n\n\n"))[1][0]

shutil.rmtree(PROFILE, ignore_errors=True)
print("ok")
