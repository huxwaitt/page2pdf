# page2pdf

Save the web page you are looking at as a PDF in your Downloads folder — the page itself, not just its link.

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

1. In the browser window that opens, go to the page you want. Sign in if you need to, and scroll to the bottom
   once if the page loads pictures as you scroll.
2. Go back to the terminal and press Enter.
3. The PDF is saved to `~/Downloads`, named after the page title and the time.

If several tabs are open, it lists them and asks which one to save. You can keep saving pages; type `q` and press
Enter to quit. Sign-ins last only until you quit.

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
Pages it opens by itself are not scrolled, so pictures that only load while scrolling may be missing.

## If something goes wrong

- `page2pdf --check` starts the browser, makes a test PDF in memory, and prints the browser and Playwright versions.
- If the browser has gone missing (for example a cleanup app emptied the cache), page2pdf downloads it again by
  itself the next time it starts.
- "Could not save … Operation not permitted": allow your terminal app to use the Downloads folder in
  System Settings > Privacy & Security > Files and Folders.
- Anything else, or after a macOS update breaks it: run `sh install.sh` again. It rebuilds everything and is also
  how you update to the newest Playwright and browser.

## For developers

```sh
.venv/bin/python test.py
```

Runs the real flows against a small stand-in site (a browser window opens a few times): a normal page, a
three-page kc document, a single-page kc document and a locked page. Test PDFs are checked and deleted; prints `ok`.

## Uninstall

Delete the folder, remove the `page2pdf` line from `~/.zshrc` and from `~/.bash_profile` (or `~/.profile`), and
delete `~/Library/Caches/ms-playwright`.

## License

[MIT](LICENSE)
