#!/bin/sh
# Setup on macOS: sh install.sh   (safe to run again to repair or update)
set -e
cd "$(dirname "$0")"
trap '[ $? -eq 0 ] || echo "Install FAILED - see the error above, then run again: sh install.sh" >&2' EXIT

command -v python3 >/dev/null || {
  echo "python3 not found. Install Apple's developer tools first: xcode-select --install" >&2
  exit 1
}

# shortcut: 3.10 is the oldest Python the current Playwright supports (late 2026); raise it when that moves.
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || OLD_PYTHON=1

python3 -m venv --clear .venv
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet playwright pypdf
chmod +x bin/page2pdf
# Downloads the browser if it is missing, then proves it starts and can make a PDF (a window flashes briefly).
.venv/bin/python page2pdf.py --check

LINE="export PATH=\"$PWD/bin:\$PATH\""
case "$SHELL" in
  */zsh)
    RC="${ZDOTDIR:-$HOME}/.zshrc"
    grep -qxF "$LINE" "$RC" 2>/dev/null || echo "$LINE" >> "$RC"
    echo "Installed. Open a new terminal window and run: page2pdf"
    ;;
  *)
    echo "Installed, but your shell is not zsh, so PATH was not changed."
    echo "Add this line to your shell's startup file, then open a new terminal window:"
    echo "  $LINE"
    ;;
esac

[ -z "$OLD_PYTHON" ] || cat <<'EOF'

Note: this Mac's python3 is older than 3.10, so an older Playwright and browser were installed (versions above).
It works, but that browser will not get updates. To get the current one, install a newer Python
(python.org or Homebrew) and run this installer again.
EOF
