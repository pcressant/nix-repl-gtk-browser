"""Real scenario on nixpkgs (slow, needs <nixpkgs>). Usage:
SCENARIO=tests/gui/scenario_nixpkgs.py APP_ARGS="--timeout 10" tests/gui/run.sh"""

import time

import harness
from harness import (check, describe, expect_announce, expect_focus, focused, key,
                     log_lines, pump, text_of, type_text, wait_for_app)

wait_for_app()


key("ctrl+3")
t0 = time.monotonic()
type_text("pkgs = import <nixpkgs> {}")
key("Return", wait=1.0)
expect_announce("pkgs added", "Added to scope: pkgs", timeout=30)
type_text("lib = pkgs.lib")
key("Return", wait=1.0)
expect_announce("lib added", "Added to scope: lib", timeout=30)

key("ctrl+l")
type_text("pkgs")
key("Return", wait=1.0)
expect_focus("pkgs in the tree", "pkgs, set", timeout=40)
t0 = time.monotonic()
key("Right")
expect_announce("pkgs expanded", "children", timeout=60)
print(f"      expanding pkgs: {time.monotonic() - t0:.1f} s")
key("Right")
o = expect_focus("first package", "AAAAAASomeThingsFailToEvaluate", timeout=30)
check("level 2 announced", o is not None and "level 2" in (o.get_description() or ""), describe(o))
t0 = time.monotonic()
for ch in "python3":
    key(ch, wait=0.05)
pump(1.5)
o = expect_focus("typing “python3” → python3", "python3", timeout=30)
print(f"      typing: {time.monotonic() - t0:.1f} s")

t0 = time.monotonic()
key("ctrl+l")
type_text("pkgs.python3Packages.requests")
key("Return", wait=1.0)
o = expect_focus("deep path in nixpkgs", "requests, package", timeout=60)
print(f"      jump to requests: {time.monotonic() - t0:.1f} s")
pump(2.0)
key("ctrl+2", wait=1.0)
txt = text_of(focused())
print("      details:", txt.replace("\n", " | ")[:400])
check("package details (version + description)", "Version:" in txt and "Description:" in txt, repr(txt[:300]))

key("ctrl+l")
type_text("lib.foldl")
key("Return", wait=1.0)
expect_focus("lib.foldl", "foldl, function", timeout=30)
key("ctrl+l")
type_text("pkgs.writeShellApplication")
key("Return", wait=1.0)
expect_focus("function with named arguments, in words", "writeShellApplication, function, required arguments", timeout=30)
key("ctrl+l")
type_text("lib.foldl")
key("Return", wait=1.0)
expect_focus("back to lib.foldl", "foldl, function", timeout=30)
pump(2.5)
key("ctrl+2", wait=1.0)
txt = text_of(focused())
check("function documentation", "Documentation:" in txt and "left fold" in txt, repr(txt[:300]))

lines = log_lines()
print(f"\n{len(lines)} commands sent to the REPL")
big = [l for l in lines if "attrInfos" in l]
print(f"      preview queries: {len(big)}, max size {max((l.count('\"') // 2 for l in big), default=0)} names")
harness.finish()
