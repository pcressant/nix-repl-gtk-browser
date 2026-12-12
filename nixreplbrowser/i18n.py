"""Translations: English in the code, other languages in po/*.po.

Catalogs are compiled into nixreplbrowser/locale/<lang>/LC_MESSAGES/ by the
Nix build, or by `po/compile.sh` (run by the shellHook of `nix develop`).
The language comes from the environment (LANGUAGE, LC_ALL, LC_MESSAGES,
LANG), as for any gettext program. Without a catalog, English is shown.
"""

from __future__ import annotations

import gettext
from pathlib import Path

DOMAIN = "nix-repl-browser"
LOCALE_DIR = Path(__file__).with_name("locale")

_t = gettext.translation(DOMAIN, localedir=LOCALE_DIR, fallback=True)


def use(languages: list[str] | None) -> None:
    """Switch language (tests); None goes back to the environment."""
    global _t
    _t = gettext.translation(DOMAIN, localedir=LOCALE_DIR, languages=languages, fallback=True)


def _(message: str) -> str:
    return _t.gettext(message)


def ngettext(singular: str, plural: str, n: int, **fields) -> str:
    """Plural form for `n`, with `{n}` and the other `fields` filled in."""
    return _t.ngettext(singular, plural, n).format(n=n, **fields)


def N_(message: str) -> str:
    """Marks a string for extraction; translated later, where it is used."""
    return message
