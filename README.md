# page2pdf

[![tests](https://github.com/huxwaitt/page2pdf/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/huxwaitt/page2pdf/actions/workflows/test.yml)

**For web pages that will not let you save them as a PDF.**

Some sites block PDF export: you choose Print or Export as PDF and get a blank page, a "printing is disabled"
notice, or nothing but the page's link. page2pdf opens the page in its own browser window and saves what is
actually on the screen as a PDF in your Downloads folder.

It only saves pages you can already open and read in the browser. It does not get past logins, paywalls or locked
pages.

## Install (macOS)

You need an internet connection. You do **not** need Chrome or Chromium: page2pdf downloads its own browser.

1. Open the **Terminal** app (press Cmd+Space, type `Terminal`, press Enter).
2. Copy these three lines, paste them into the Terminal window, and press Enter:

   ```sh
   git clone https://github.com/huxwaitt/page2pdf.git
   cd page2pdf
   sh install.sh
   ```

   If the Mac asks to install "command line developer tools", click Install, wait for it to finish, then paste the
   three lines again.
3. Wait until it says `Installed.` (a few minutes; a browser window flashes briefly), then close the Terminal window.

From then on: open Terminal, type `page2pdf`, press Enter. There is nothing to edit or set up by hand.

What the installer does: it creates a `.venv` folder here, downloads Playwright's Chromium (a few hundred MB, kept
in `~/Library/Caches/ms-playwright`), checks that it starts and can make a PDF, and makes the `page2pdf` command
available by adding one line to `~/.zshrc` and to your bash startup file (`~/.bash_profile`, or `~/.profile` if that
is the one you have). If any step fails it says so and leaves those files alone. Keep the folder where it is; if
you move it, run `sh install.sh` again.

The Python that ships with macOS (3.9) works but gets an older Playwright and browser that no longer receive
updates; the installer tells you when that happens. With Python 3.10 or newer (python.org or Homebrew) you get the
current ones.

## Use

```sh
page2pdf                 # opens a browser window
page2pdf example.com     # ...or opens it on a page
```

1. In the browser window that opens, go to the page you want. Sign in if you need to.
2. Go back to the terminal and press Enter.
3. page2pdf scrolls through the page once (so content that only loads while scrolling is included) and saves the
   PDF to `~/Downloads`, named after the page title and the time.

If several tabs are open, it lists them and asks which one to save. You can keep saving pages; type `q` and press
Enter to quit.

**Pictures.** A picture is never split across two PDF pages or cut off at the edge of the paper: one that does not
fit in the space left moves to the top of the next page, and one that is taller or wider than a whole page is
shrunk, keeping its shape, until it fits. (Pictures a site draws as a CSS background are not covered.)

**Videos.** A PDF cannot play video, so a video becomes a still picture of whatever its player is showing. A
YouTube embed shows the player with the video's title, which is a clickable link to the video, but not its
preview image. Embedded players are kept whole and shrunk to fit the paper like pictures.

**Staying signed in.** page2pdf remembers sign-ins between launches, like a normal browser, so you do not have to
log in every time. They are kept in the `.profile` folder inside the page2pdf folder on this Mac, so anyone who can
use this Mac account can open those sites as you. `page2pdf --forget` deletes them. A site that signs you out
whenever the browser closes will still ask you to sign in again.

## kc documents (several pages in one PDF)

Every time it starts, page2pdf asks `Are you on kc? [y/n]`. Answer `n` for the normal behaviour above. Answer `y`
when you want a kc document that is split over several addresses (`…/page/2`, `…/page/3`, …):

1. Open **any** page of the document in the browser window and press Enter in the terminal.
2. page2pdf goes to page 1 (the address without `/page/N`), then through `/page/2`, `/page/3`, … until there is
   no next page, and saves all of them as a single PDF.

If a page does not open — for example because it has to be unlocked first — page2pdf stops, tells you which page,
and saves nothing. Do what the page asks in the browser window, then press Enter to try again.

How it decides where the document ends (kc answers any page number, so it cannot just wait for an error):

- a page that **repeats** an earlier page is past the end, and is left out. Numbers are ignored when comparing, so
  a page counter that keeps going up does not hide a repeat;
- a page with a heading that is just the word **Conclusion** (any capitalisation, e.g. `CONCLUSION` or
  `5. Conclusion`) is the last page, and is included;
- an address that answers *not found* (404/410) or sends the browser back to page 1 also means "no next page".

Any other refusal or redirect counts as a page that needs attention. It gives up after 200 pages (`MAX_PAGES`).

Limits: every page is scrolled through before it is saved, but a panel that scrolls *inside* a page is saved only
as far as it is visible, and an endless-scroll page is saved up to 100 screens.

## If something goes wrong

- `page2pdf --check` starts the browser, makes a test PDF in memory, and prints the browser and Playwright versions.
- If the browser has gone missing (for example a cleanup app emptied the cache), page2pdf downloads it again by
  itself the next time it starts.
- "Could not save … Operation not permitted": allow your terminal app to use the Downloads folder in
  System Settings > Privacy & Security > Files and Folders.
- The PDF is blank or shows a "printing is disabled" notice: page2pdf gets around sites that hide the page from
  printing with their print styles, which is the usual way. A site that uses a script to rewrite the page the moment
  printing starts can still defeat it.
- "page2pdf is already open in another Terminal window": only one can run at a time. Use that one, or quit it there.
- The browser behaves strangely, or you want to sign out everywhere: `page2pdf --forget`.
- Anything else, or after a macOS update breaks it: run `sh install.sh` again. It rebuilds everything and is also
  how you update to the newest Playwright and browser.

## For developers

```sh
.venv/bin/python test.py
```

Runs the real flows against a small stand-in site (a browser window opens several times): normal pages, kc
documents and their end rules, a locked page, scroll-loaded content, and sign-ins surviving a relaunch. It uses its
own temporary profile, never your sign-ins. Test PDFs are checked and deleted; prints `ok`.

Every push and pull request runs the real installer and these tests on macOS, first with the Python that ships
with macOS and then with a current one ([workflow](.github/workflows/test.yml)). Send changes to a branch first and move them
to `main` only when that check is green: `main` is what people install.

## Uninstall

Delete the folder, remove the `page2pdf` line from `~/.zshrc` and from `~/.bash_profile` (or `~/.profile`), and
delete `~/Library/Caches/ms-playwright`.

## License

[MIT](LICENSE)
