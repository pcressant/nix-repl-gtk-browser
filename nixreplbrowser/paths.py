"""Paths in the REPL scope: ('pkgs', 'python3Packages', 'requests', 0).

The first segment is a scope variable; the following ones are attribute
names (str) or list indices (int).

Text syntax (display and input): pkgs.python3Packages."a.b"[0]
"""

from __future__ import annotations

import re
from typing import Union

from .i18n import _

Seg = Union[str, int]
Path = tuple  # tuple[Seg, ...]

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_'-]*$")
_KEYWORDS = frozenset(
    {"if", "then", "else", "assert", "with", "let", "in", "rec", "inherit", "or"}
)


def is_identifier(name: str) -> bool:
    return bool(_IDENT.match(name)) and name not in _KEYWORDS


def nix_string(s: str) -> str:
    """Nix string literal, safe for any text (including "${")."""
    out = (
        s.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("${", "\\${")
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )
    return f'"{out}"'


def _attr_text(name: str) -> str:
    return name if is_identifier(name) else nix_string(name)


def format_path(path: Path) -> str:
    """('pkgs', 'a.b', 0) -> 'pkgs."a.b"[0]'"""
    out = ""
    for seg in path:
        if isinstance(seg, int):
            out += f"[{seg}]"
        else:
            text = _attr_text(seg)
            out += text if not out else "." + text
    return out


def to_expr(path: Path) -> str:
    """Nix expression for the value at the end of the path."""
    if not path:
        raise ValueError(_("empty path"))
    head = path[0]
    if not isinstance(head, str) or not is_identifier(head):
        raise ValueError(_("{name} is not a usable variable name").format(name=repr(head)))
    expr = head
    for seg in path[1:]:
        if isinstance(seg, int):
            expr = f"(builtins.elemAt ({expr}) {seg})"
        else:
            expr = f"({expr}).{nix_string(seg)}"
    return expr


class PathSyntaxError(ValueError):
    pass


def parse_path(text: str) -> Path:
    """'pkgs."a.b"[0].c' -> ('pkgs', 'a.b', 0, 'c'). Raises PathSyntaxError."""
    s = text.strip()
    i = 0
    n = len(s)
    segs: list[Seg] = []
    expect_attr = True  # at the start or after a dot, a name is expected

    def fail(msg: str) -> PathSyntaxError:
        return PathSyntaxError(_("{message} (position {position} in “{text}”)").format(
            message=msg, position=i + 1, text=text.strip()))

    if not s:
        raise PathSyntaxError(_("empty path"))
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if expect_attr:
            if c == '"':
                i += 1
                buf = []
                while True:
                    if i >= n:
                        raise fail(_("missing closing quote"))
                    c = s[i]
                    if c == "\\":
                        if i + 1 >= n:
                            raise fail(_("incomplete escape"))
                        nxt = s[i + 1]
                        buf.append({"n": "\n", "r": "\r", "t": "\t"}.get(nxt, nxt))
                        i += 2
                    elif c == '"':
                        i += 1
                        break
                    else:
                        buf.append(c)
                        i += 1
                segs.append("".join(buf))
            else:
                m = re.compile(r"[A-Za-z_][A-Za-z0-9_'-]*").match(s, i)
                if not m:
                    raise fail(_("attribute name expected"))
                segs.append(m.group(0))
                i = m.end()
            expect_attr = False
        elif c == ".":
            expect_attr = True
            i += 1
        elif c == "[":
            m = re.compile(r"\[\s*(\d+)\s*\]").match(s, i)
            if not m:
                raise fail(_("list index expected, e.g. [0]"))
            segs.append(int(m.group(1)))
            i = m.end()
        else:
            raise fail(_("unexpected character “{char}”").format(char=c))
    if expect_attr:
        raise fail(_("attribute name expected after the dot"))
    return tuple(segs)


def seg_label(seg: Seg) -> str:
    """Name of a segment as shown in the tree."""
    return f"[{seg}]" if isinstance(seg, int) else seg


def seg_spoken(seg: Seg) -> str:
    """Spoken name (accessible label) of a segment."""
    return _("element {index}").format(index=seg) if isinstance(seg, int) else seg
