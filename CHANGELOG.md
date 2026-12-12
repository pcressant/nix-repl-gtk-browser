# Changelog

## 0.3.0 — 2026-12-12

- Everything announced to Orca is also shown in the status bar.
- Window size, maximized state and separator positions are kept between
  sessions.
- Manual page, in English and French (`man nix-repl-browser` follows the
  locale); README and changelog installed in `share/doc`.
- The help window has a button opening the full documentation in the web
  browser, in the language of the interface.
- Own icon, and AppStream metadata for software centres.
- `--version` option; the version is written only in `pyproject.toml`.
- After a jump, the target row is always scrolled into view.
- Continuous integration on GitHub Actions.
- The repository is renamed `nix-repl-browser`, like the program.
- Tree columns line up whatever the depth; zone titles in bold; room around
  the text of the details, output and help.

## 0.2.0 — 2026-12-12

First release.

- Lazy tree of the `nix repl` scope, details pane, and the real `nix repl`
  as a console.
- Designed for Orca and the keyboard: full row labels, level and position in
  the row description, announcements for what arrives later.
- Jump to a path, jump history, bounded name search, favorites.
- Timeouts and cancellation restart the REPL and replay the session.
- English interface, French translation.
- Applications menu entry.
