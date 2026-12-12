"""Favorites: named paths, saved as JSON (atomic write)."""

from __future__ import annotations

import json
import os
from typing import Optional

from .i18n import _
from .paths import Path, format_path, parse_path


def default_path() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "nix-repl-browser", "favorites.json")


class Favorites:
    def __init__(self, path: Optional[str] = None) -> None:
        self.path = path or default_path()
        self._items: dict[str, Path] = {}
        self.load_error: Optional[str] = None
        self.load()

    def load(self) -> None:
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return
        except (OSError, ValueError) as exc:
            self.load_error = _("unreadable favorites ({file}): {error}").format(file=self.path, error=exc)
            return
        for e in data.get("favorites", []):
            try:
                self._items[str(e["name"])] = parse_path(str(e["path"]))
            except (KeyError, ValueError, TypeError):
                continue

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        data = {"favorites": [{"name": n, "path": format_path(p)} for n, p in self.items()]}
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def add(self, name: str, path: Path) -> None:
        self._items[name] = tuple(path)
        self.save()

    def remove(self, name: str) -> bool:
        if self._items.pop(name, None) is None:
            return False
        self.save()
        return True

    def get(self, name: str) -> Optional[Path]:
        return self._items.get(name)

    def items(self) -> list[tuple[str, Path]]:
        return sorted(self._items.items(), key=lambda kv: kv[0].lower())
