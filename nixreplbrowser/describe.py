"""Text shown and spoken, built from the infos returned by the Nix prelude.

Pure Python: testable without GTK.
"""

from __future__ import annotations

import json
from typing import Optional

from .i18n import N_, _, ngettext
from .paths import Path, _attr_text, format_path, nix_string

PREVIEW = 60


def _cut(s: str, n: int = PREVIEW) -> str:
    s = s.replace("\n", "⏎")
    return s if len(s) <= n else s[: n - 1] + "…"


def field(label: str, value) -> str:
    """'Label: value' (French puts a space before the colon)."""
    return _("{label}: {value}").format(label=label, value=value)


def attributes(n: int) -> str:
    return ngettext("{n} attribute", "{n} attributes", n)


def elements(n: int) -> str:
    return ngettext("{n} element", "{n} elements", n)


def args_text(args: Optional[dict]) -> str:
    """{'a': False, 'b': True} -> '{ a, b ? }' ; {} -> 'x: …'"""
    if not args:
        return "x: …"
    return "{ " + ", ".join(f"{k} ?" if opt else k for k, opt in args.items()) + " }"


def spoken_args(args: Optional[dict]) -> str:
    """A function's arguments, in words and short: the tree row is read again
    each time it is reached; the full detail is in the Details pane."""
    if not args:
        return ""
    req = [k for k, opt in args.items() if not opt]
    n_opt = len(args) - len(req)
    if not req:
        return ngettext(", {n} optional argument", ", {n} optional arguments", n_opt)
    shown = ", ".join(req[:5])
    if len(req) > 5:
        shown += ngettext(" and {n} other", " and {n} others", len(req) - 5)
    text = ngettext(", required argument: {names}", ", required arguments: {names}",
                    len(req), names=shown)
    if n_opt:
        text += ngettext(", and {n} optional", ", and {n} optional", n_opt)
    return text


def type_phrase(info: Optional[dict]) -> str:
    """Readable (and speakable) summary of a value."""
    if info is None:
        return _("loading…")
    t = info.get("t")
    v = info.get("v")
    if t == "set":
        n = info.get("n")
        base = _("callable set") if info.get("functor") else _("set")
        return base if n is None else f"{base}, {attributes(n)}"
    if t == "drv":
        return _("package {name}").format(name=info.get("name") or _("(unreadable name)"))
    if t == "list":
        n = info.get("n")
        return _("list") if n is None else f"{_('list')}, {elements(n)}"
    if t == "lambda":
        return _("function") + spoken_args(info.get("args"))
    if t == "string":
        return _("string “{text}”").format(text=_cut(v or ""))
    if t == "int":
        return _("integer {value}").format(value=v)
    if t == "float":
        return _("float {value}").format(value=v)
    if t == "bool":
        return _("boolean true") if v else _("boolean false")
    if t == "null":
        return "null"
    if t == "path":
        return _("path {value}").format(value=v)
    if t == "error":
        msg = info.get("msg")
        return _("error: {message}").format(message=msg) if msg else _("error")
    if t == "timeout":
        return _("timed out")
    if t == "inaccessible":
        return _("name not usable as a variable")
    return t or "?"


_TAGS = {
    "set": N_("set"),
    "drv": N_("package"),
    "list": N_("list"),
    "lambda": N_("function"),
    "string": N_("string"),
    "int": N_("integer"),
    "float": N_("float"),
    "bool": N_("boolean"),
    "null": "null",
    "path": N_("path"),
    "error": N_("error"),
    "timeout": N_("timeout"),
    "inaccessible": "?",
}


def type_tag(info: Optional[dict]) -> str:
    """Short visual "type" column."""
    if info is None:
        return "…"
    t = info.get("t")
    return _(_TAGS[t]) if t in _TAGS else (t or "?")


def preview(info: Optional[dict]) -> str:
    """Visual "preview" column."""
    if info is None:
        return ""
    t = info.get("t")
    v = info.get("v")
    if t == "set":
        n = info.get("n")
        return "" if n is None else attributes(n)
    if t == "drv":
        return info.get("name") or ""
    if t == "list":
        n = info.get("n")
        return "" if n is None else elements(n)
    if t == "lambda":
        return args_text(info.get("args"))
    if t == "string":
        return json.dumps(_cut(v or "", 80), ensure_ascii=False)
    if t in ("int", "float", "path"):
        return str(v)
    if t == "bool":
        return "true" if v else "false"
    if t in ("error", "timeout"):
        return info.get("msg") or ""
    return ""


def expandable(info: Optional[dict]) -> Optional[bool]:
    """True/False when known, None when not known yet."""
    if info is None or info.get("t") in ("timeout", "error"):
        return None  # a failed preview says nothing about the children
    return info.get("t") in ("set", "drv", "list")


_DRV_FIELDS = (
    ("name", N_("Name")),
    ("pname", N_("Short name")),
    ("version", N_("Version")),
    ("description", N_("Description")),
    ("homepage", N_("Homepage")),
    ("system", N_("System")),
)


def details_text(path: Path, d: dict) -> str:
    """Content of the Details pane, one piece of information per line."""
    lines = [field(_("Path"), format_path(path))]
    t = d.get("t")
    if t == "drv":
        lines.append(field(_("Type"), _("package (derivation)")))
        for key, label in _DRV_FIELDS:
            if d.get(key):
                lines.append(field(_(label), d[key]))
        if d.get("outputs"):
            lines.append(field(_("Outputs"), ", ".join(d["outputs"])))
        if d.get("position"):
            lines.append(field(_("Recipe"), d["position"]))
    elif t == "lambda":
        args = d.get("args") or {}
        lines.append(field(_("Type"), _("function")))
        if args:
            req = [k for k, o in args.items() if not o]
            opt = [k for k, o in args.items() if o]
            if req:
                lines.append(field(_("Required arguments"), ", ".join(req)))
            if opt:
                lines.append(field(_("Optional arguments"), ", ".join(opt)))
        else:
            lines.append(field(_("Argument"), _("a single one, not destructured (x: …)")))
    elif t == "string":
        n = d.get("len", 0)
        lines.append(field(_("Type"), ngettext("string, {n} character", "string, {n} characters", n)))
    elif t in ("error", "timeout"):
        lines.append(field(_("Type"), _("error") if t == "error" else _("timed out")))
        if d.get("msg"):
            lines.append(field(_("Message"), d["msg"]))
    else:
        lines.append(field(_("Type"), type_phrase(d)))
    pos = d.get("pos")
    if pos and pos.get("file"):
        lines.append(field(_("Defined in"), _("{file}, line {line}, column {column}").format(
            file=pos["file"], line=pos.get("line"), column=pos.get("column"))))
    if t == "string":
        v = d.get("v") or ""
        lines.append(field(_("Value"), "").rstrip())
        lines.append(v + ("\n" + _("… (truncated)") if d.get("len", 0) > len(v) else ""))
    elif t in ("int", "float", "bool", "null", "path"):
        lines.append(field(_("Value"), render_value(d)))
    if d.get("doc"):
        lines.append("")
        lines.append(field(_("Documentation"), "").rstrip())
        lines.append(d["doc"])
    return "\n".join(lines)


def render_value(v: dict, indent: int = 0) -> str:
    """Nix-style rendering of the result of `show` (bounded depth)."""
    pad = "  " * (indent + 1)
    end = "  " * indent
    t = v.get("t")
    if t == "set":
        n = v.get("n") or 0
        kids = v.get("c")
        if kids is None:
            return "{ … }" + f"  # {attributes(n)}"
        if not kids:
            return "{ }"
        body = "".join(f"{pad}{_attr_text(c['k'])} = {render_value(c['v'], indent + 1)};\n" for c in kids)
        if n > len(kids):
            more = ngettext("… {n} more attribute", "… {n} more attributes", n - len(kids))
            body += f"{pad}# {more}\n"
        return "{\n" + body + end + "}"
    if t == "list":
        n = v.get("n") or 0
        kids = v.get("c")
        if kids is None:
            return "[ … ]" + f"  # {elements(n)}"
        if not kids:
            return "[ ]"
        body = "".join(f"{pad}{render_value(c, indent + 1)}\n" for c in kids)
        if n > len(kids):
            more = ngettext("… {n} more element", "… {n} more elements", n - len(kids))
            body += f"{pad}# {more}\n"
        return "[\n" + body + end + "]"
    if t == "drv":
        return "«" + _("package {name}").format(name=v.get("name") or "?") + "»"
    if t == "lambda":
        return f"«{_('function')} {args_text(v.get('args'))}»"
    if t == "string":
        s = v.get("v") or ""
        return nix_string(s) + ("…" if v.get("len", 0) > len(s) else "")
    if t == "bool":
        return "true" if v.get("v") else "false"
    if t == "null":
        return "null"
    if t in ("int", "float", "path"):
        return str(v.get("v"))
    if t == "error":
        return f"«{_('error')}»"
    return f"«{t}»"
