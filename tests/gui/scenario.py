"""Full keyboard scenario on tests/fixture.nix, checked through AT-SPI (what Orca receives)."""

import harness
from harness import (check, describe, expect_announce, expect_focus, focused, key,
                     log_lines, pump, text_of, type_text, wait_for_app)

# --- wait for the start
wait_for_app()
o = expect_focus("focus on the first scope variable", "big")
check("the row is a list item, not a button", o is not None and o.get_role_name() != "button",
      describe(o))
check("level/position description", o is not None and "level 1, 1 of" in (o.get_description() or ""))

# --- laziness: nothing is expanded at start
check("no expansion at start", not any("listing" in l for l in log_lines()),
      str([l for l in log_lines() if "listing" in l][:3]))

# --- keyboard expansion
key("Right")
expect_announce("expansion of big announced", "5000 children")
expect_focus("big stays focused, expanded", "expanded")
key("Right")
expect_focus("right: first child", "k0, integer 0")
o = focused()
check("level 2 in the description", o is not None and "level 2, 1 of 5000" in (o.get_description() or ""),
      describe(o))
n_info = sum(1 for l in log_lines() if "attrInfos" in l)
check("previews loaded in batches (visible rows only)", 0 < n_info <= 3, f"{n_info} queries")
key("Left")
expect_focus("left: back to the parent", "big")
key("Left")
expect_focus("left: collapsed", "collapsed")
expect_announce("collapse announced", "collapsed")

# --- typing among siblings
key("s", wait=0.1)
key("m")
expect_focus("typing “sm” → small", "small")
pump(1.2)  # typing starts over after 1 s
key("d")
expect_focus("typing “d” → deep", "deep")
key("d")
expect_focus("“d” again → drv", "drv")
o = focused()
check("package described", o is not None and "package fake-1.0" in (o.get_name() or ""), describe(o))

# --- go to an off-screen path
key("ctrl+l")
type_text("big.k4321")
key("Return", wait=1.5)
expect_focus("Ctrl+L big.k4321 (off screen)", "k4321, integer 4321")
key("ctrl+l")
type_text('weird."${injection}"')
key("Return", wait=1.5)
expect_focus("name with ${…} reached", "${injection}, integer 3")
key("ctrl+l")
type_text("small.nope")
key("Return", wait=1.0)
expect_announce("path not found announced", "not found")
key("Escape")

# --- history
key("alt+Left", wait=1.5)
expect_focus("Alt+Left: back", "k4321")
key("alt+Right", wait=1.5)
expect_focus("Alt+Right: forward", "${injection}")

# --- isolated errors
key("ctrl+l")
type_text("errs")
key("Return", wait=1.0)
key("Right", wait=1.5)
key("Right", wait=1.0)
key("Down", wait=1.0)
expect_focus("child 2 of errs in error", "missing, error: attribute 'nope' missing")
key("Down", wait=1.0)
expect_focus("the other children stay readable", "ok, integer 1")

# --- details
key("ctrl+l")
type_text("drv")
key("Return", wait=1.5)
key("ctrl+2", wait=0.8)
o = focused()
txt = text_of(o)
check("details readable with the keyboard", "Description: a fake package" in txt, repr(txt[:200]))
check("details zone labelled", o is not None and "Details" in (o.get_name() or ""), describe(o))

# --- back from the details to the tree with Shift+Tab: the row we left
key("ctrl+l")
type_text("big.k3")
key("Return", wait=1.5)
expect_focus("big.k3 focused", "k3,")
key("Return", wait=0.8)
o = focused()
check("Enter on a leaf → details", o is not None and "Details" in (o.get_name() or ""), describe(o))
key("shift+Tab", wait=0.8)
expect_focus("Shift+Tab: back on the row we left, not the last one", "k3,")

# --- REPL console
key("ctrl+3", wait=0.5)
o = focused()
check("command zone labelled", o is not None and "Command" in (o.get_name() or ""), describe(o))
type_text("y = small.a + 41")
key("Return", wait=1.5)
expect_announce("binding announced", "Added to scope: y")
type_text("y * 2")
key("Return", wait=1.5)
expect_announce("result announced", "84")
type_text("1 +")
key("Return", wait=1.5)
expect_announce("syntax error announced", "syntax")
type_text("slow")
key("Return", wait=2.0)
key("Escape", wait=1.0)
expect_announce("Escape cancels the command", "cancelled")
type_text("y")
key("Return", wait=3.0)
expect_announce("session restored after cancellation", "42")
key("ctrl+l")
type_text("y")
key("Return", wait=1.5)
o = expect_focus("y appears in the tree", "y, integer 42")
check("positions updated after adding to scope", o is not None and "10 of 10" in (o.get_description() or ""),
      describe(o))

# --- bounded value
key("ctrl+l")
type_text("small")
key("Return", wait=1.5)
key("ctrl+p", wait=2.0)
expect_announce("value shown", "Value shown")
key("ctrl+4", wait=0.5)
o = focused()
txt = text_of(o)
check("output holds the rendered value", 'b = "two";' in txt, repr(txt[-300:]))

# --- timeout in the tree (3 s), then the session goes on
key("ctrl+l")
type_text("slow")
key("Return", wait=6.0)
o = expect_focus("slow node: timeout shown", "timed out", timeout=8)

# --- search (dialog)
key("ctrl+l")
type_text("deep")
key("Return", wait=1.0)
key("ctrl+f", wait=1.0)
o = focused()
check("search dialog: focus on the field", o is not None and "Name containing" in (o.get_name() or ""),
      describe(o))
type_text("targ")
key("Tab", wait=0.3)
key("ctrl+a")
type_text("5")
key("Return", wait=1.0)
# the search comes after the slow evaluation of "slow" (3 s timeout + restart)
expect_announce("search finished", "1 result", timeout=20)
expect_focus("focus on the result", "deep.l1.l2.l3.target")
key("Return", wait=2.5)
expect_focus("Enter: goes to the result", "target, integer 42")

# --- favorites
key("ctrl+d", wait=1.0)
o = focused()
check("favorite dialog: name field filled in", o is not None and "Favorite name" in (o.get_name() or ""),
      describe(o))
key("ctrl+a")
type_text("target")
key("Return", wait=1.0)
expect_announce("favorite added", "favorite target added")
key("ctrl+l")
type_text("small")
key("Return", wait=1.0)
key("ctrl+b", wait=1.0)
expect_focus("list of favorites", "target: deep.l1.l2.l3.target")
key("Return", wait=2.0)
expect_focus("favorite → node", "target, integer 42")

# --- F6 goes through the zones
key("F6", wait=0.5)
expect_focus("F6 → details", "Details")
key("F6", wait=0.5)
expect_focus("F6 → command", "Command")

# --- help: the full documentation button is reachable with Tab
key("F1", wait=1.0)
expect_focus("help opens on the shortcuts", "Shortcuts")
key("Tab", wait=0.5)
expect_focus("Tab: full documentation button", "Full documentation")
key("Escape", wait=1.0)

# --- laziness summary
lines = log_lines()
print(f"\n{len(lines)} commands sent to the REPL")
check("never an unbounded :p on a tree value",
      not any(l.startswith(":p ") and "builtins.toJSON" not in l and "trace" not in l for l in lines))
harness.finish()
