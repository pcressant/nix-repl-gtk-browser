"""Back/forward navigation history (explicit jumps only)."""

from __future__ import annotations

from typing import Optional

from .paths import Path


class History:
    def __init__(self, limit: int = 200) -> None:
        self._back: list[Path] = []
        self._forward: list[Path] = []
        self.limit = limit

    def jumped(self, origin: Optional[Path]) -> None:
        """Called before a jump: remembers where we leave from."""
        if origin is None:
            return
        if not self._back or self._back[-1] != origin:
            self._back.append(tuple(origin))
            del self._back[:-self.limit]
        self._forward.clear()

    def back(self, current: Optional[Path]) -> Optional[Path]:
        if not self._back:
            return None
        if current is not None:
            self._forward.append(tuple(current))
        return self._back.pop()

    def forward(self, current: Optional[Path]) -> Optional[Path]:
        if not self._forward:
            return None
        if current is not None:
            self._back.append(tuple(current))
        return self._forward.pop()

    @property
    def can_back(self) -> bool:
        return bool(self._back)

    @property
    def can_forward(self) -> bool:
        return bool(self._forward)
