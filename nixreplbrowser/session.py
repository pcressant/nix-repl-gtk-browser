"""REPL session: scope, console, and lazy inspection queries.

All methods run in the worker thread (never in GTK).
"""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Any, Iterator, Optional, Sequence

from .i18n import N_, _
from .paths import Path, Seg, is_identifier, nix_string, to_expr
from .repl import (PRELUDE_NAME, Output, Repl, ReplCancelled, ReplError,
                   ReplTimeout, error_message)

P = PRELUDE_NAME

# Commands that open an editor or a shell, or quit: impossible here.
BLOCKED = {
    ":e": N_("opens an editor"),
    ":edit": N_("opens an editor"),
    ":sh": N_("opens a shell"),
    ":u": N_("opens a shell"),
    ":i": N_("installs into the profile"),
    ":q": N_("would quit the REPL"),
    ":quit": N_("would quit the REPL"),
}
# Commands that change the scope: replayed after a restart.
LOADERS = {":l", ":load", ":lf", ":load-flake", ":a", ":add"}
RELOAD = {":r", ":reload"}
# Commands whose argument is an expression (checked before sending).
EXPR_ARG = {":a", ":add", ":p", ":print", ":t", ":b", ":bl", ":doc", ":log"}

_BINDING = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_'-]*)\s*=(?!=)\s*(.*)$")


@dataclass
class ConsoleResult:
    command: str
    output: str = ""          # stdout then stderr, as in a terminal
    error: Optional[str] = None
    scope_added: list = field(default_factory=list)   # new or redefined names
    scope_reset: bool = False                          # the whole scope must be reloaded


def classify(line: str) -> tuple[str, str, str]:
    """('binding', nom, expr) | ('command', ':cmd', arg) | ('expr', '', expr) | ('empty', '', '')"""
    s = line.strip()
    if not s:
        return ("empty", "", "")
    if s.startswith(":"):
        cmd, _sep, arg = s.partition(" ")
        return ("command", cmd, arg.strip())
    m = _BINDING.match(s)
    if m and is_identifier(m.group(1)):
        return ("binding", m.group(1), m.group(2))
    return ("expr", "", s)


def check_syntax(expr: str) -> Optional[str]:
    """Nix syntax error of `expr`, or None. Without nix-instantiate: None."""
    exe = shutil.which("nix-instantiate")
    if exe is None or not expr.strip():
        return None
    def parse(text: str) -> Optional[str]:
        proc = subprocess.run(
            [exe, "--parse", "--expr", text],
            capture_output=True, text=True, timeout=30,
        )
        if proc.returncode == 0:
            return None
        return error_message(proc.stderr) or proc.stderr.strip() or _("syntax error")

    err = parse(expr)
    if err is None or not err.startswith("undefined variable"):
        return err
    # `--parse` rejects unknown variables, yet they may come from the REPL
    # scope. Under `with`, name resolution becomes dynamic.
    return parse(f"with {{}}; (\n{expr}\n)")


class Session:
    def __init__(self, repl: Repl, timeout: float = 10.0, retry_timeout: float = 1.5) -> None:
        self.repl = repl
        self.timeout = timeout
        # After a batch that times out, each key is retried alone with this
        # short timeout: a single slow value must not hide its neighbours.
        self.retry_timeout = min(retry_timeout, timeout)
        self.scope: list[str] = []

    # -- start and scope ------------------------------------------------------

    def start(self) -> Output:
        out = self.repl.start()
        self.scope = sorted(set(self._loaded_names()), key=str.lower)
        return out

    def _loaded_names(self) -> list[str]:
        out = self.repl.run(":ll", self.timeout)
        if out.error:  # "nothing has been loaded yet"
            return []
        return [l for l in out.stdout.splitlines() if l.strip()]

    def _add_scope(self, names: Sequence[str]) -> list[str]:
        merged = set(self.scope) | set(names)
        merged.discard(PRELUDE_NAME)
        self.scope = sorted(merged, key=str.lower)
        return [n for n in names if n != PRELUDE_NAME]

    # -- console ----------------------------------------------------------------

    def console(self, line: str, timeout: Optional[float] = None) -> ConsoleResult:
        """Runs a line typed by the user, as in `nix repl`."""
        kind, head, rest = classify(line)
        res = ConsoleResult(command=line.strip())
        if kind == "empty":
            return res
        if kind == "command" and head in BLOCKED:
            res.error = _("{command} {reason}: not available in the browser").format(
                command=head, reason=_(BLOCKED[head]))
            res.output = res.error
            return res
        to_check = None
        if kind == "binding":
            to_check = rest
        elif kind == "expr":
            to_check = rest
        elif kind == "command" and head in EXPR_ARG and rest:
            to_check = rest
        if to_check is not None:
            err = check_syntax(to_check)
            if err:
                res.error = _("syntax error: {error}").format(error=err)
                res.output = res.error
                return res

        out = self.repl.run(line.strip(), timeout)
        parts = [p for p in (out.stderr, out.stdout) if p.strip()]
        res.output = "\n".join(parts)
        res.error = out.error
        if res.error:
            return res
        if kind == "binding":
            if head == PRELUDE_NAME:
                res.error = _("{name} is reserved for the browser").format(name=PRELUDE_NAME)
                return res
            self.repl.record(line.strip())
            res.scope_added = self._add_scope([head])
        elif kind == "command" and head in LOADERS:
            self.repl.record(line.strip())
            res.scope_added = self._add_scope(self._loaded_names())
        elif kind == "command" and head in RELOAD:
            self.repl.record(line.strip())
            self._add_scope(self._loaded_names())
            res.scope_reset = True
        return res

    # -- inspection ---------------------------------------------------------------

    def listing(self, path: Path) -> dict:
        """{'t': 'set', 'names': [...]} | {'t': 'list', 'n': 3} | {'t': other}"""
        return self.repl.query(f"{P}.listing ({to_expr(path)})", self.timeout)

    def infos(self, path: Path, keys: Sequence[Seg]) -> list[dict]:
        """Short infos of the children `keys` of node `path` (names or indices).

        A child whose error escapes tryEval makes the whole batch fail: the
        batch is then split in two until the culprits are isolated. A batch
        that times out is retried key by key with a short timeout.
        """
        keys = list(keys)
        if not keys:
            return []
        if not path:  # first level: the scope variables
            usable = [k for k in keys if is_identifier(k)]
            got = iter(self._batch(lambda ks: f"map {P}.info [ {' '.join(f'({k})' for k in ks)} ]",
                                   usable, self.timeout))
            return [next(got) if is_identifier(k) else {"t": "inaccessible"} for k in keys]
        expr = to_expr(path)
        if isinstance(keys[0], int):
            build = lambda ks: f"{P}.elemInfos ({expr}) [ {' '.join(str(k) for k in ks)} ]"
        else:
            build = lambda ks: f"{P}.attrInfos ({expr}) [ {' '.join(nix_string(k) for k in ks)} ]"
        return self._batch(build, keys, self.timeout)

    def _batch(self, build, keys: list, timeout: float) -> list[dict]:
        if not keys:
            return []
        try:
            return self.repl.query(build(keys), timeout)
        except ReplCancelled:
            raise
        except ReplTimeout as exc:
            if len(keys) == 1:
                return [{"t": "timeout", "msg": str(exc)}]
            return [r for k in keys for r in self._batch(build, [k], self.retry_timeout)]
        except ReplError as exc:  # Nix error or crash: isolate the culprit
            if len(keys) == 1:
                return [{"t": "error", "msg": str(exc)}]
            mid = len(keys) // 2
            return self._batch(build, keys[:mid], timeout) + self._batch(build, keys[mid:], timeout)

    def details(self, path: Path) -> dict:
        """Node details: info + source position, package meta, function docs."""
        expr = to_expr(path)
        if len(path) > 1:
            parent = to_expr(path[:-1])
            last = path[-1]
            if isinstance(last, int):
                q = f"{P}.details null null ({expr})"
            else:
                q = f"{P}.details ({parent}) {nix_string(last)} ({expr})"
        else:
            q = f"{P}.details null null ({expr})"
        try:
            d = self.repl.query(q, self.timeout)
        except ReplCancelled:
            raise
        except ReplTimeout as exc:
            return {"t": "timeout", "msg": str(exc)}
        except ReplError as exc:
            return {"t": "error", "msg": str(exc)}
        if d.get("t") == "error":
            d["msg"] = self.error_of(path)
        elif d.get("t") == "lambda":
            try:
                out = self.repl.run(f":doc {expr}", self.timeout)
                if not out.error and out.stdout.strip():
                    d["doc"] = out.stdout.strip()
            except ReplCancelled:
                raise
            except ReplError:
                pass
        return d

    def error_of(self, path: Path) -> str:
        """The real error message of a node (tryEval does not give it)."""
        try:
            self.repl.query(f"builtins.typeOf ({to_expr(path)})", self.timeout)
        except ReplCancelled:
            raise
        except ReplError as exc:
            return str(exc)
        return _("error (message unavailable)")

    def show(self, path: Path, depth: int, width: int = 100) -> dict:
        return self.repl.query(
            f"{P}.show {int(depth)} {int(width)} ({to_expr(path)})", self.timeout
        )

    # -- search ------------------------------------------------------------------

    def search(self, roots: Sequence[Path], needle: str, depth: int,
               list_cap: int = 50) -> Iterator[tuple[str, Any]]:
        """Bounded breadth-first walk for names containing `needle` (any case).

        Yields ('hit', path) and ('progress', nodes_visited). Goes into neither
        derivations (the whole dependency graph) nor functions. Each query is
        short: the caller may stop between two steps.
        """
        low = needle.lower()
        frontier: list[tuple[Path, int]] = []
        for r in roots:
            if low in str(r[-1]).lower():
                yield ("hit", r)
            frontier.append((r, 1))
        visited = 0
        while frontier:
            path, level = frontier.pop(0)
            if level > depth:
                continue
            try:
                lst = self.listing(path)
            except ReplCancelled:
                raise
            except ReplError:
                continue
            visited += 1
            if lst.get("t") == "set":
                keys: list = lst["names"]
                for k in keys:
                    if low in k.lower():
                        yield ("hit", path + (k,))
            elif lst.get("t") == "list":
                keys = list(range(min(lst["n"], list_cap)))
            else:
                continue
            yield ("progress", visited)
            if level >= depth or not keys:
                continue
            for i in range(0, len(keys), 200):
                chunk = keys[i:i + 200]
                infos = self.infos(path, chunk)
                for k, inf in zip(chunk, infos):
                    if inf.get("t") in ("set", "list"):
                        frontier.append((path + (k,), level + 1))
                yield ("progress", visited)
