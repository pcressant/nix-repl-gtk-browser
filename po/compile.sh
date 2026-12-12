#!/usr/bin/env bash
# Compiles po/<lang>.po into nixreplbrowser/locale/<lang>/LC_MESSAGES/.
# Needs msgfmt (gettext). Used by the Nix build and the `nix develop` shell.
set -eu
cd "$(dirname "$0")/.."
shopt -s nullglob
for po in po/*.po; do
  lang=$(basename "$po" .po)
  mkdir -p "nixreplbrowser/locale/$lang/LC_MESSAGES"
  msgfmt --check --output-file="nixreplbrowser/locale/$lang/LC_MESSAGES/nix-repl-browser.mo" "$po"
done
