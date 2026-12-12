#!/usr/bin/env bash
# Regenerates po/nix-repl-browser.pot from the sources and merges it into
# every po/*.po. Needs gettext (provided by `nix develop`).
set -eu
cd "$(dirname "$0")/.."
xgettext --language=Python --from-code=UTF-8 --keyword=_ --keyword=N_ \
  --keyword=ngettext:1,2 --add-comments=TRANSLATORS: \
  --package-name=nix-repl-browser \
  --output=po/nix-repl-browser.pot nixreplbrowser/*.py
shopt -s nullglob
for po in po/*.po; do
  msgmerge --quiet --update --backup=none "$po" po/nix-repl-browser.pot
done
