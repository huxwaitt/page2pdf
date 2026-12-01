"""Open a browser, let the user get to the right page, then save it as a PDF in ~/Downloads."""
import argparse
import io
import os
import re
import shutil
import subprocess
import sys
import time
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

INSTALL = f'sh "{Path(__file__).resolve().parent / "install.sh"}"'
try:
    from playwright.sync_api import Error, sync_playwright
    from pypdf import PdfWriter
except ImportError:
    sys.exit(f"page2pdf is not fully installed. Run: {INSTALL}")

PROMPT = "\nGo to the page you want, then press Enter here to save it as a PDF (q + Enter to quit): "
KC_PROMPT = ("\nGo to any page of the kc document you want, then press Enter here to save all of its pages "
             "as one PDF (q + Enter to quit): ")
# The browser profile, kept between launches so the user stays signed in. Tests point it somewhere else.
PROFILE = Path(os.environ.get("PAGE2PDF_PROFILE") or Path(__file__).resolve().parent / ".profile")
# Scroll through the page so content that only loads when scrolled to is there, wait for its pictures, go back up.
# shortcut: stops after 100 screens, so an endless-scroll page is saved up to there; raise it for longer pages.
SCROLL = """async () => {
    const pause = ms => new Promise(done => setTimeout(done, ms));
    const height = () => (document.scrollingElement || document.documentElement).scrollHeight;
    for (let i = 0, y = 0; i < 100 && y < height(); i++, y += innerHeight) {
        scrollTo({top: y, behavior: 'instant'});
        await pause(100);
    }
    const loading = [...document.images].filter(img => !img.complete && img.getClientRects().length);
    await Promise.race([pause(5000), Promise.all(loading.map(img => new Promise(done => {
        img.addEventListener('load', done, {once: true});
        img.addEventListener('error', done, {once: true});
    })))]);
    scrollTo({top: 0, behavior: 'instant'});
}"""
# US Letter in CSS pixels: the width the PDF is laid out at, and the tallest a picture may be to fit on one page
# (the page is 1056 high; the rest is left for a caption and spacing).
PAPER = {"width": 816, "height": 1056, "tallest": 960}
# Keep pictures whole: no page break inside one, and any that is taller or wider than the paper is shrunk, keeping
# its shape, so it fits on a single page instead of being split across pages or cropped at the edge.
# Embedded frames (a YouTube player, say) count as pictures too: in a PDF they are a still image of the player.
# shortcut: pictures drawn as CSS backgrounds are not covered, only img, svg, canvas, video and iframe elements.
FIT = """paper => {
    const style = document.head.appendChild(document.createElement('style'));
    style.dataset.page2pdf = '';
    style.textContent = 'img, svg, canvas, video, iframe, picture, figure { break-inside: avoid !important; }';
    for (const el of document.querySelectorAll('img, canvas, video, iframe, svg:not(svg svg)')) {
        const box = el.getBoundingClientRect();
        // The width available on paper: from the picture's left edge to the right edge, less a matching margin.
        const left = Math.max(box.left + scrollX, 0), room = paper.width - left - Math.min(left, 48);
        if (!box.width || !box.height || room <= 0) continue;
        const fit = Math.min(1, paper.tallest / box.height, room / box.width);
        if (fit === 1) continue;
        el.dataset.page2pdf = el.style.cssText;  // remembered, so UNFIT can put the live page back as it was
        for (const [name, value] of [['width', box.width * fit + 'px'], ['height', box.height * fit + 'px'],
                ['min-width', '0'], ['min-height', '0'], ['max-width', 'none'], ['max-height', 'none'],
                ['box-sizing', 'border-box']])
            el.style.setProperty(name, value, 'important');
    }
}"""
UNFIT = """() => {
    for (const el of document.querySelectorAll('[data-page2pdf]')) {
        if (el.tagName === 'STYLE') { el.remove(); continue; }
        el.style.cssText = el.dataset.page2pdf;
        delete el.dataset.page2pdf;
    }
}"""
MAX_PAGES = 200  # shortcut: safety stop if no end of the document is ever detected; raise it for longer documents.
# What a kc page holds, to spot a repeat (digits dropped, so a changing page number does not hide one; pictures
# kept, so picture-only pages still differ), and whether one of its headings is just the word "conclusion".
LOOK = """() => [
    document.body.innerText.replace(/\\d+/g, '').replace(/\\s+/g, ' ').trim(),
    [...document.images].map(i => i.currentSrc || i.src).join(' '),
    [...document.querySelectorAll('h1,h2,h3,h4,h5,h6,[role=heading]')]
        .some(h => /^[^a-z]*conclusion[^a-z]*$/i.test(h.innerText)),
]"""


def launch(p, profile=""):
    """Start the browser on the given profile folder ("" = a throwaway one that is deleted afterwards)."""
    if not Path(p.chromium.executable_path).exists():
        # First run, or the browser cache was cleared, or Playwright was updated: fetch it again.
        print("Downloading the browser (one time, a few hundred MB)...", flush=True)
        if subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"]).returncode:
            sys.exit("Could not download the browser. Check the internet connection and try again.")
    try:
        # Persistent context: every tab and window the user opens belongs to it.
        return p.chromium.launch_persistent_context(str(profile), headless=False, no_viewport=True)
    except Error as e:
        if "existing browser session" in str(e):
            sys.exit("page2pdf is already open in another Terminal window. Use that one, or quit it there first "
                     "(type q and press Enter).")
        raise


def ask_kc():
    while True:
        answer = input("Are you on kc? [y/n]: ").strip().lower()[:1]
        if answer in ("y", "n"):
            return answer == "y"


def pick(context):
    context.cookies()  # any round-trip: makes Playwright notice tabs opened or closed while we waited
    pages = context.pages
    if not pages:
        raise Error("the browser has no open tabs")
    if len(pages) == 1:
        return pages[0]
    # Playwright reports every tab as visible, so the tab in front cannot be detected: ask.
    for i, page in enumerate(pages, 1):
        print(f"  {i}. {page.title() or page.url}")
    n = int(input(f"Which tab? [1-{len(pages)}, Enter = {len(pages)}]: ").strip() or len(pages))
    if not 1 <= n <= len(pages):
        raise ValueError(n)
    return pages[n - 1]


def render(page):
    # Screen styles, so the PDF matches what is on screen instead of the site's print layout.
    page.emulate_media(media="screen")
    cdp = page.context.new_cdp_session(page)
    # Lay the page out at paper width while preparing it, so pictures are measured as the PDF will show them.
    cdp.send("Emulation.setDeviceMetricsOverride",
             {"width": PAPER["width"], "height": PAPER["height"], "deviceScaleFactor": 0, "mobile": False})
    try:
        page.evaluate(SCROLL)
        page.evaluate(FIT, PAPER)
        return page.pdf(print_background=True)
    finally:
        page.evaluate(UNFIT)
        cdp.send("Emulation.clearDeviceMetricsOverride")
        cdp.detach()


def kc_url(url, n):
    """Address of page n of the kc document that url belongs to: [base] for page 1, then [base]/page/n."""
    parts = urlsplit(url)
    slash = "/" if parts.path.endswith("/") else ""
    base = re.sub(r"/page/\d+/?$", "", parts.path).rstrip("/")
    return urlunsplit(parts._replace(path=base + (f"/page/{n}" if n > 1 else "") + slash, fragment=""))


def spot(url):
    parts = urlsplit(url)
    return parts.netloc, parts.path.rstrip("/")


def render_kc(page):
    """Render every page of the kc document the tab is on. Returns (title, [pdf, ...], address of page 1)."""
    start = page.url
    if not start.startswith("http"):
        raise Error("open a kc page in the browser first")
    first, pdfs, seen = kc_url(start, 1), [], set()
    for n in range(1, MAX_PAGES + 1):
        url = kc_url(start, n)
        if spot(page.url) != spot(url):  # page 1 is not reloaded when the user is already on it
            response = page.goto(url)
            status = response.status if response else 200
            if n > 1 and (status in (404, 410) or spot(page.url) == spot(first)):
                return title, pdfs, first  # no such page: the document ended at page n - 1
            if status >= 400 or spot(page.url) != spot(url):
                why = f"HTTP {status}" if status >= 400 else f"kc sent the browser to {page.url}"
                raise Error(f"page {n} of this document did not open ({why}), so nothing was saved. "
                            "If it needs an action to unlock it, do that in the browser window, "
                            "then press Enter here to try again.")
            try:
                page.wait_for_load_state("networkidle", timeout=5000)  # let late content arrive; never hang on it
            except Error:
                pass
        text, pictures, conclusion = page.evaluate(LOOK)
        if (text, pictures) in seen:  # kc answers any page number: a repeat means we are past the end
            print(f"  page {n} repeats an earlier page, so the document has {n - 1} pages", flush=True)
            return title, pdfs, first
        seen.add((text, pictures))
        if n == 1:
            title = page.title()
        pdfs.append(render(page))
        print(f"  page {n} done", flush=True)
        if conclusion:
            print(f"  page {n} has a CONCLUSION heading, so it is the last page", flush=True)
            return title, pdfs, first
    raise Error(f"gave up after {MAX_PAGES} pages without reaching the end, so nothing was saved")


def stitch(pdfs):
    if len(pdfs) == 1:
        return pdfs[0]
    writer, out = PdfWriter(), io.BytesIO()
    for pdf in pdfs:
        writer.append(io.BytesIO(pdf))
    writer.write(out)
    return out.getvalue()


def save(title, pdfs, source):
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", title).strip()[:80] or "page"
    path = Path.home() / "Downloads" / f"{name} {time.strftime('%Y%m%d-%H%M%S')}.pdf"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(stitch(pdfs))
    print(f"Saved {path}\n  from {source}" + (f" ({len(pdfs)} kc pages in one PDF)" if len(pdfs) > 1 else ""))


def session(context, url, kc):
    if url:
        try:
            context.pages[0].goto(url if "://" in url or url.startswith("data:") else "https://" + url)
        except Error as e:
            print(f"Could not open {url}: {e}")
    while True:
        try:
            if input(KC_PROMPT if kc else PROMPT).strip().lower() == "q":
                break
            page = pick(context)
            save(*(render_kc(page) if kc else (page.title(), [render(page)], page.url)))
        except (EOFError, KeyboardInterrupt):
            break
        except ValueError:
            print("Not one of the tab numbers; nothing saved.")
        except (Error, OSError) as e:
            print(f"Could not save: {e}")
            if isinstance(e, PermissionError):
                print("Allow your terminal app to use the Downloads folder in "
                      "System Settings > Privacy & Security > Files and Folders, then try again.")
            if not context.pages:
                break


def main():
    parser = argparse.ArgumentParser(prog="page2pdf", description=__doc__)
    parser.add_argument("url", nargs="?", help="page to open first, e.g. example.com")
    parser.add_argument("--check", action="store_true",
                        help="check that the browser starts and can make a PDF, then exit")
    parser.add_argument("--forget", action="store_true",
                        help="delete the saved sign-ins (the browser profile), then exit")
    args = parser.parse_args()
    if args.forget:
        shutil.rmtree(PROFILE, ignore_errors=True)
        if PROFILE.exists():
            sys.exit(f"Could not delete {PROFILE}. Quit page2pdf everywhere and try again.")
        print("Saved sign-ins deleted. The next launch starts signed out.")
        return
    kc = not args.check and ask_kc()
    with sync_playwright() as p:
        # --check uses a throwaway profile, so it works while page2pdf is open and never touches the sign-ins.
        context = launch(p, "" if args.check else PROFILE)
        try:
            if args.check:
                page = context.pages[0]
                page.pdf()  # in memory: proves this browser can make PDFs on this machine
                chrome = page.evaluate("navigator.userAgent.match(/Chrome\\/\\d+/)[0]")
                print(f"OK: the browser starts and can make PDFs ({chrome}, Playwright {version('playwright')}).")
            else:
                session(context, args.url, kc)
        finally:
            context.close()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit(130)
    except Error as e:
        sys.exit(f"page2pdf: {e}\nIf this keeps happening, repair the install: {INSTALL}")
