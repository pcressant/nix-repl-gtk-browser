"""Driving a persistent `nix repl` process.

Protocol: each command is followed by
    :p builtins.trace "<marker>" "<marker>"
which writes the marker to stdout and "trace: <marker>" to stderr. Once both
have arrived, everything before them belongs to the command.

`nix repl` cannot interrupt an evaluation without exiting (SIGINT ends it,
even in a terminal). On timeout or cancellation, the process is therefore
killed, restarted, and the session journal is replayed (bindings, :l, :lf,
:a…). Bindings being lazy, this is fast.
"""

from __future__ import annotations

import json
import os
import re
import select
import signal
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Sequence

from .i18n import _
from .paths import nix_string

PRELUDE_PATH = Path(__file__).with_name("prelude.nix")
PRELUDE_NAME = "__nixreplbrowser"

_LOG = os.environ.get("NIXREPLBROWSER_LOG")  # log of sent commands (tests)
_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\r")


class ReplError(Exception):
    """An evaluation failed. `details` holds the full error output."""

    def __init__(self, message: str, details: str = "") -> None:
        super().__init__(message)
        self.details = details or message


class ReplTimeout(ReplError):
    pass


class ReplCancelled(ReplError):
    pass


class ReplCrashed(ReplError):
    """The process died during a command (it has been restarted)."""


class ReplStartError(ReplError):
    """The REPL does not start (invalid arguments, flake not found…)."""


@dataclass
class Output:
    stdout: str
    stderr: str

    @property
    def error(self) -> Optional[str]:
        return error_message(self.stderr)


def strip_ansi(text: str) -> str:
    return _ANSI.sub("", text)


def error_message(stderr: str) -> Optional[str]:
    """The most precise Nix error message (the last "error:"), or None."""
    lines = [l.strip() for l in stderr.splitlines()]
    idx = [i for i, l in enumerate(lines) if l.startswith("error:")]
    if not idx:
        return None
    i = idx[-1]
    msg = lines[i][len("error:"):].strip()
    if not msg:
        msg = next((l for l in lines[i + 1:] if l), _("unknown error"))
    return msg


class Repl:
    """A live `nix repl`. Not thread-safe: a single thread uses it,
    except `cancel()`, which may be called from anywhere."""

    def __init__(
        self,
        args: Sequence[str] = (),
        nix: str = "nix",
        start_timeout: float = 300.0,
        cwd: Optional[str] = None,
    ) -> None:
        self.args = list(args)
        self.nix = nix
        self.start_timeout = start_timeout
        self.cwd = cwd
        self.journal: list[str] = []
        self.startup_output = Output("", "")
        self._proc: Optional[subprocess.Popen] = None
        self._lock = threading.Lock()
        self._cancel_requested = False
        self._cancellable = False
        self.restarts = 0

    # -- lifecycle -----------------------------------------------------------

    def start(self) -> Output:
        """Starts (or restarts) the REPL, loads the prelude, replays the journal."""
        self._spawn()
        out = self._roundtrip(None, self.start_timeout, cancellable=False, starting=True)
        self.startup_output = out
        prelude = self._roundtrip(
            f"{PRELUDE_NAME} = import (/. + {nix_string(str(PRELUDE_PATH))})",
            self.start_timeout,
            cancellable=False,
        )
        if prelude.error:
            raise ReplStartError(_("unreadable prelude: {error}").format(error=prelude.error), prelude.stderr)
        for line in self.journal:
            self._roundtrip(line, self.start_timeout, cancellable=False)
        return out

    def _spawn(self) -> None:
        self.kill()
        env = dict(os.environ)
        env.update({"NO_COLOR": "1", "TERM": "dumb", "NIX_PAGER": "cat", "PAGER": "cat"})
        self._proc = subprocess.Popen(
            [self.nix, "repl", "--quiet", *self.args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=self.cwd,
            env=env,
            start_new_session=True,  # so that its children (builds…) are killed too
        )
        for f in (self._proc.stdout, self._proc.stderr):
            os.set_blocking(f.fileno(), False)

    def kill(self) -> None:
        with self._lock:
            proc, self._proc = self._proc, None
        if proc is None:
            return
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        proc.wait()
        for f in (proc.stdin, proc.stdout, proc.stderr):
            try:
                f.close()
            except OSError:
                pass

    close = kill

    def cancel(self) -> bool:
        """Cancels the running command (any thread). Returns False if there is nothing to cancel."""
        with self._lock:
            if not self._cancellable or self._proc is None:
                return False
            self._cancel_requested = True
            pid = self._proc.pid
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        return True

    # -- commands -------------------------------------------------------------

    def run(self, line: str, timeout: Optional[float]) -> Output:
        """Runs one REPL line. On timeout/cancellation/crash: restarts, then raises."""
        if "\n" in line:
            raise ValueError(_("a REPL command fits on one line"))
        if _LOG:
            with open(_LOG, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        if self._proc is None:
            self.start()
        try:
            return self._roundtrip(line, timeout, cancellable=True)
        except (ReplTimeout, ReplCancelled, ReplCrashed):
            self.restarts += 1
            self.start()
            raise

    def query(self, expr: str, timeout: Optional[float]) -> Any:
        """Evaluates `expr` and returns its value, decoded from JSON."""
        out = self.run(f":p builtins.toJSON ({expr})", timeout)
        err = out.error
        if err:
            raise ReplError(err, out.stderr)
        text = out.stdout.strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            raise ReplError(_("unexpected REPL answer: {text}").format(text=repr(text[:200])), out.stderr)

    def record(self, line: str) -> None:
        """Adds to the journal a command that changes the scope (replayed on restart)."""
        self.journal.append(line)

    # -- machinery ------------------------------------------------------------

    def _roundtrip(self, line: Optional[str], timeout: Optional[float],
                   cancellable: bool, starting: bool = False) -> Output:
        proc = self._proc
        if proc is None:
            raise ReplCrashed(_("the REPL is not running"))
        marker = f"@@nixreplbrowser-{uuid.uuid4().hex}@@"
        payload = ""
        if line is not None:
            payload += line + "\n"
        payload += f":p builtins.trace {nix_string(marker)} {nix_string(marker)}\n"
        with self._lock:
            self._cancel_requested = False
            self._cancellable = cancellable
        try:
            try:
                proc.stdin.write(payload.encode())
                proc.stdin.flush()
            except (BrokenPipeError, ValueError, OSError):
                pass  # the process is dead: reading will notice
            return self._read_until(proc, marker, timeout, starting)
        finally:
            with self._lock:
                self._cancellable = False

    def _read_until(self, proc: subprocess.Popen, marker: str,
                    timeout: Optional[float], starting: bool) -> Output:
        out_buf = bytearray()
        err_buf = bytearray()
        mark_b = marker.encode()
        trace_b = b"trace: " + mark_b
        deadline = None if timeout is None else time.monotonic() + timeout
        fds = {proc.stdout.fileno(): out_buf, proc.stderr.fileno(): err_buf}
        open_fds = set(fds)
        while True:
            out_done = (b"\n" + mark_b + b"\n") in (b"\n" + bytes(out_buf))
            err_done = trace_b in err_buf
            if out_done and err_done:
                break
            if not open_fds:
                return self._dead(proc, out_buf, err_buf, starting)
            wait = 0.5
            if deadline is not None:
                left = deadline - time.monotonic()
                if left <= 0:
                    self.kill()
                    raise ReplTimeout(_("evaluation stopped after {seconds} s").format(seconds=f"{timeout:g}"))
                wait = min(wait, left)
            ready, _w, _x = select.select(list(open_fds), [], [], wait)
            for fd in ready:
                try:
                    chunk = os.read(fd, 1 << 16)
                except BlockingIOError:
                    continue
                except OSError:
                    chunk = b""
                if chunk:
                    fds[fd].extend(chunk)
                else:
                    open_fds.discard(fd)
        stdout = bytes(out_buf)
        stdout = stdout[: (b"\n" + stdout).find(b"\n" + mark_b + b"\n")]
        stderr = bytes(err_buf)
        cut = stderr.find(trace_b)
        stderr = stderr[: stderr.rfind(b"\n", 0, cut) + 1] if cut > 0 else b""
        return Output(
            strip_ansi(stdout.decode("utf-8", "replace")).strip("\n"),
            strip_ansi(stderr.decode("utf-8", "replace")).strip("\n"),
        )

    def _dead(self, proc, out_buf, err_buf, starting) -> Output:
        with self._lock:
            cancelled = self._cancel_requested
            self._cancel_requested = False
        stderr = strip_ansi(bytes(err_buf).decode("utf-8", "replace"))
        if self._proc is proc:
            self.kill()
        if cancelled:
            raise ReplCancelled(_("evaluation cancelled"))
        if starting:
            msg = error_message(stderr) or _("the REPL stopped while starting")
            raise ReplStartError(msg, stderr)
        msg = error_message(stderr) or _("the nix repl process stopped")
        raise ReplCrashed(_("the REPL crashed: {error}").format(error=msg), stderr)
