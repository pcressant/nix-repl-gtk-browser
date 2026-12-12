"""Window geometry kept between sessions: size, maximized, pane positions."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from typing import Optional


def default_path() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "nix-repl-browser", "window.json")


@dataclass
class WindowState:
    width: int = 1200
    height: int = 800
    maximized: bool = False
    tree_width: int = 640       # position of the tree | details separator
    top_height: int = 520       # position of the browser | console separator

    @classmethod
    def load(cls, path: Optional[str] = None) -> "WindowState":
        """Saved state, or the defaults if the file is missing or unreadable."""
        state = cls()
        try:
            with open(path or default_path(), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return state
        if not isinstance(data, dict):
            return state
        for f in fields(cls):
            v = data.get(f.name)
            if f.type == "bool" and isinstance(v, bool):
                setattr(state, f.name, v)
            elif f.type == "int" and isinstance(v, int) and not isinstance(v, bool) and 100 <= v <= 20000:
                setattr(state, f.name, v)
        return state

    def save(self, path: Optional[str] = None) -> None:
        """Atomic write; a failure only loses the geometry, never the session."""
        path = path or default_path()
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(asdict(self), f, indent=2)
            os.replace(tmp, path)
        except OSError:
            pass
