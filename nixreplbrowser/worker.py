"""Single work queue in front of the REPL (which handles one thing at a time).

- priority: user actions go before loading previews;
- key: a new task with the same key replaces the pending one ("latest wins",
  e.g. details of the selected node while moving fast with the arrows);
- results are handed to the GTK thread through `post` (GLib.idle_add for real).
"""

from __future__ import annotations

import heapq
import itertools
import threading
from typing import Any, Callable, Optional

from .i18n import _

HIGH, NORMAL, LOW = 0, 1, 2


class Task:
    def __init__(self, fn, done, priority, key, label):
        self.fn = fn
        self.done = done
        self.priority = priority
        self.key = key
        self.label = label
        self.dropped = False


class Worker:
    def __init__(self, session, post: Callable[[Callable[[], None]], None],
                 on_busy: Optional[Callable[[Optional[str]], None]] = None) -> None:
        self.session = session
        self.post = post
        self.on_busy = on_busy
        self._heap: list = []
        self._keys: dict[str, Task] = {}
        self._seq = itertools.count()
        self._cv = threading.Condition()
        self._stop = False
        self._current: Optional[Task] = None
        self._thread = threading.Thread(target=self._loop, name="repl-worker", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def submit(self, fn: Callable[[Any], Any], done: Callable[[Any, Optional[BaseException]], None],
               priority: int = NORMAL, key: Optional[str] = None, label: str = "") -> Task:
        """`fn(session)` runs in the worker; `done(result, exception)` in GTK."""
        task = Task(fn, done, priority, key, label)
        with self._cv:
            if key is not None:
                old = self._keys.get(key)
                if old is not None:
                    old.dropped = True
                self._keys[key] = task
            heapq.heappush(self._heap, (priority, next(self._seq), task))
            self._cv.notify()
        return task

    def cancel_current(self) -> Optional[str]:
        """Interrupts the running evaluation. Returns its label, or None."""
        with self._cv:
            task = self._current
        if task is None:
            return None
        if self.session.repl.cancel():
            return task.label or _("evaluation")
        return None

    def drop_pending(self, predicate: Callable[[Task], bool]) -> None:
        with self._cv:
            for _p, _s, t in self._heap:
                if predicate(t):
                    t.dropped = True

    def stop(self) -> None:
        with self._cv:
            self._stop = True
            self._cv.notify()
        self.session.repl.cancel()

    @property
    def busy_label(self) -> Optional[str]:
        t = self._current
        return t.label if t is not None else None

    def _loop(self) -> None:
        while True:
            with self._cv:
                while not self._stop and not self._heap:
                    self._cv.wait()
                if self._stop:
                    return
                _p, _s, task = heapq.heappop(self._heap)
                if task.key is not None and self._keys.get(task.key) is task:
                    del self._keys[task.key]
                if task.dropped:
                    continue
                self._current = task
            if task.label and self.on_busy:
                self.post(lambda l=task.label: self.on_busy(l))
            result, error = None, None
            try:
                result = task.fn(self.session)
            except BaseException as exc:  # handed to the UI, never swallowed
                error = exc
            with self._cv:
                self._current = None
            if task.label and self.on_busy:
                self.post(lambda: self.on_busy(None))
            self.post(lambda t=task, r=result, e=error: t.done(r, e))
