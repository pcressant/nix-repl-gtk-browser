"""Shared tools of the scenarios: keyboard (xdotool) and AT-SPI reading,
that is, what Orca receives. The log of REPL commands is sys.argv[1]."""

import subprocess
import sys
import time

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, GLib  # noqa: E402

LOG = sys.argv[1]
import os  # noqa: E402

TITLE = {"fr": "Navigateur REPL Nix"}.get(os.environ.get("LANGUAGE", "")[:2], "Nix REPL Browser")
announcements: list[str] = []
failures = 0


def pump(seconds: float) -> None:
    ctx = GLib.MainContext.default()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while ctx.iteration(False):
            pass
        time.sleep(0.02)


def on_announce(ev):
    announcements.append(str(ev.any_data))


listener = Atspi.EventListener.new(on_announce)
listener.register("object:announcement")


def app():
    d = Atspi.get_desktop(0)
    for i in range(d.get_child_count()):
        a = d.get_child_at_index(i)
        if a is None:
            continue
        for j in range(a.get_child_count()):
            f = a.get_child_at_index(j)
            if f is not None and (f.get_name() or "").startswith(TITLE):
                return a
    return None


def app_frame():
    a = app()
    if a is None:
        return None
    for j in range(a.get_child_count()):
        f = a.get_child_at_index(j)
        if f is not None and (f.get_name() or "").startswith(TITLE):
            return f
    return None


def find(obj, pred, depth=0):
    if obj is None or depth > 40:
        return None
    try:
        if pred(obj):
            return obj
        for i in range(obj.get_child_count()):
            r = find(obj.get_child_at_index(i), pred, depth + 1)
            if r is not None:
                return r
    except GLib.Error:
        return None
    return None


def focused():
    """Focused object in the active window of the application (main or dialog)."""
    a = app()
    if a is None:
        return None
    for j in range(a.get_child_count()):
        f = a.get_child_at_index(j)
        if f is None or not f.get_state_set().contains(Atspi.StateType.ACTIVE):
            continue
        o = find(f, lambda o: o.get_state_set().contains(Atspi.StateType.FOCUSED))
        if o is not None:
            return o
    return find(app_frame(), lambda o: o.get_state_set().contains(Atspi.StateType.FOCUSED))


def describe(o):
    if o is None:
        return "(nothing)"
    return f"{o.get_role_name()} “{o.get_name()}” [{o.get_description()}]"


def key(*keys, wait=0.6):
    for k in keys:
        subprocess.run(["xdotool", "key", k], check=True)
        pump(0.08)
    pump(wait)


def type_text(text, wait=0.3):
    subprocess.run(["xdotool", "type", "--delay", "20", text], check=True)
    pump(wait)


def check(label, cond, extra=""):
    global failures
    if cond:
        print(f"OK    {label}")
    else:
        failures += 1
        print(f"FAIL  {label} {extra}")


def wait_for_app(label="window visible"):
    """Waits for the window, gives it keyboard focus, waits for "REPL ready"."""
    end = time.monotonic() + 40
    while app_frame() is None and time.monotonic() < end:
        pump(0.5)
    check(label, app_frame() is not None)
    pump(1.0)
    subprocess.run(["xdotool", "search", "--name", "^" + TITLE, "windowactivate", "--sync"],
                   check=False)
    pump(0.5)
    expect_announce("start announcement", "REPL ready")


def text_of(o):
    try:
        return Atspi.Text.get_text(o, 0, -1) if o is not None else ""
    except GLib.Error:
        return ""


def finish():
    print("\nRESULT:", "all good" if failures == 0 else f"{failures} failure(s)")
    sys.exit(1 if failures else 0)


def expect_focus(label, substr, timeout=5.0):
    end = time.monotonic() + timeout
    o = None
    while time.monotonic() < end:
        o = focused()
        if o is not None and substr in (o.get_name() or ""):
            break
        pump(0.2)
    check(label, o is not None and substr in (o.get_name() or ""), f"→ focus: {describe(o)}")
    print(f"      focus: {describe(o)}")
    return o


def expect_announce(label, substr, timeout=6.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if any(substr in a for a in announcements):
            break
        pump(0.2)
    hit = [a for a in announcements if substr in a]
    check(label, bool(hit), f"→ announcements: {announcements[-5:]}")
    if hit:
        print(f"      announcement: {hit[-1]!r}")
    announcements.clear()


def log_lines():
    with open(LOG, encoding="utf-8") as f:
        return [l.rstrip("\n") for l in f]


