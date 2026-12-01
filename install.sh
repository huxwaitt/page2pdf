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

# Make the page2pdf command work in new Terminal windows for zsh and bash alike, with nothing to edit by hand.
LINE="export PATH=\"$PWD/bin:\$PATH\""
BASH_RC="$HOME/.bash_profile"
for f in "$HOME/.bash_profile" "$HOME/.bash_login" "$HOME/.profile"; do
  # bash reads only the first of these that exists, so the line has to go in that one.
  if [ -f "$f" ]; then BASH_RC="$f"; break; fi
done
for RC in "${ZDOTDIR:-$HOME}/.zshrc" "$BASH_RC"; do
  grep -qxF "$LINE" "$RC" 2>/dev/null || printf '\n%s\n' "$LINE" >> "$RC"
done

echo
echo "Installed. Close this window, open a new Terminal window, type page2pdf and press Enter."
case "$SHELL" in
  */zsh | */bash | */sh) ;;
  # shortcut: other shells (fish, tcsh...) get no PATH entry, only this always-working full path.
  *) echo "If that says the command is not found, paste this instead: \"$PWD/bin/page2pdf\"" ;;
esac

[ -z "$OLD_PYTHON" ] || cat <<'EOF'

Note: this Mac's python3 is older than 3.10, so an older Playwright and browser were installed (versions above).
It works, but that browser will not get updates. To get the current one, install a newer Python
(python.org or Homebrew) and run this installer again.
EOF
