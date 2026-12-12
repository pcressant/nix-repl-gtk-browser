# nix-repl-browser

*[Français](README.fr.md)*

A GTK 4 browser for `nix repl`, designed first for **Orca** and the
**keyboard**.

On the left, the tree of everything in the REPL scope, expanded level by
level. On the right, the details of the selected node (type, value, version
and description of a package, source file, documentation of a function). At
the bottom, **the real `nix repl`**: what you type there (`pkgs = import
<nixpkgs> {}`, `:lf .`, `:l`, `:a`…) shows up in the tree.

## Running

```sh
nix run .                                    # empty scope, type your commands at the bottom
nix run . -- --file '<nixpkgs>'              # all of nixpkgs at the root of the scope
nix run . -- nixpkgs                         # a flake
nix run . -- --expr 'import ./default.nix {}'
nix run . -- --timeout 20 .#nixosConfigurations.my-machine
```

Any argument the browser does not know is passed to `nix repl`. Its own
options: `--timeout S` (maximum time for one evaluation of the tree, 10 s by
default), `--favorites FILE`, `--nix PROGRAM`.

Without flakes: `nix-build`, then `./result/bin/nix-repl-browser`.

Once the package is installed, the browser appears in the applications menu
under Development.

It works just as well with the mouse and without a screen reader: everything
Orca announces is also shown in the status bar, and the window size and the
position of its separators are kept between sessions
(`~/.config/nix-repl-browser/window.json`).

## Language

The interface is in English, translated into French. The language follows
the environment, as for any gettext program (`LANGUAGE`, `LC_ALL`,
`LC_MESSAGES`, `LANG`): with `LANG=fr_FR.UTF-8`, everything is in French. To
force English: `LANGUAGE=en nix-repl-browser`.

Translations live in `po/`:

- `po/nix-repl-browser.pot`: the template, extracted from the sources;
- `po/fr.po`: French;
- `po/update.sh`: extracts the texts again and updates every `.po`;
- `po/compile.sh`: compiles the `.po` files into `nixreplbrowser/locale/`
  (done by the Nix build and by `nix develop`).

To add a language: `msginit -i po/nix-repl-browser.pot -o po/xx.po -l xx`,
translate, then `po/compile.sh`. Keep the fields in braces (`{n}`, `{path}`…)
as they are.

## Keyboard

| Key | Action |
|---|---|
| Up / Down | previous / next node |
| Right | expand; if already expanded, go to the first child |
| Left | collapse; if already collapsed, go to the parent |
| + / - | expand / collapse |
| Enter | expand or collapse; on a leaf, go to the details |
| letters | go to the next sibling whose name starts that way (`python3`…) |
| F6 / Shift+F6 | next / previous zone (tree, details, command, output) |
| Ctrl+1 … Ctrl+4 | tree, details, command, REPL output |
| Ctrl+L | go to a path: `pkgs.python3Packages.requests`, `a."b.c"[0]` |
| Alt+Left / Alt+Right | jump history |
| Ctrl+F | search for a name (bounded depth, Escape to stop) |
| Ctrl+D / Ctrl+B | add to favorites / list of favorites (Delete removes) |
| Ctrl+P | show the value, forced down to the chosen depth |
| Ctrl+I | insert the node's path into the command |
| Ctrl+Shift+C | copy the path |
| F5 | read the node again from the REPL |
| Escape | cancel the running evaluation |
| F1 | help |

In the command field, Up / Down recall previous commands.

## What an Orca user hears

Checked with Orca 51 (see *Tests*). Going down into `pkgs`:

> pkgs, set, 28870 attributes, collapsed — level 1, 1 of 2
> *(Right)* 28870 children — *(Right)* AAAAAASomeThingsFailToEvaluate, error: … — level 2, 1 of 28870
> *(types “python3”)* python3, package python3-3.14.10, collapsed — 20559 of 28870

- Each row has a full label: name, type, preview, collapsed or expanded.
- The level is spoken only when it changes, as in a native tree.
- What arrives later is announced: number of children after an expansion,
  result of a command, errors, end of a search.
- Nothing is announced twice. The visual content of the rows is hidden from
  Orca, otherwise it reads the triangle ("collapsed button") and each column.

## How it works

- **A single `nix repl`, which stays alive.** The tree, the details and the
  console talk to it. What has already been evaluated stays in memory, as in
  the REPL.
- **Lazy.** Expanding a node reads only its names (`attrNames`). The preview
  (the type) is computed only for visible rows, in batches. Nothing is forced
  deeply, except "Show value", which is bounded in depth and width.
  Derivations stay leaves there.
- **Isolated errors.** A child that calls `abort`, a missing attribute or a
  stack overflow escape `tryEval` and would make the whole batch fail. The
  batch is then split in two until the culprit is isolated, and its
  neighbours show normally.
- **Timeout and cancellation.** `nix repl` cannot interrupt an evaluation
  without exiting (SIGINT ends it). On timeout or Escape, the process is
  therefore killed, restarted, and the **session journal is replayed**
  (bindings, `:l`, `:lf`, `:a`). Your variables are kept.
- **Commands checked before sending.** A syntax error is reported at once,
  instead of leaving the REPL waiting for more input. `:e`, `:sh`, `:u`, `:i`
  and `:q` are refused, as they would open an invisible editor or shell.

## Tests

```sh
nix develop
python3 -m unittest discover -s tests          # unit tests + real nix repl
tests/gui/run.sh                                # headless interface, ~2 min
SCENARIO=tests/gui/scenario_nixpkgs.py APP_ARGS="--timeout 10" tests/gui/run.sh
ORCA_LOG=/tmp/orca.log tests/gui/run.sh         # + an isolated Orca; read "SPEECH OUTPUT"
```

The interface scenarios check the English texts: `run.sh` starts the
application with `LANGUAGE=en` (`APP_LANGUAGE=fr` to watch it in French; the checks
themselves expect English). The unit tests force English too, and
`tests/test_i18n.py` checks that every catalog is complete and keeps its
fields.

`tests/gui/run.sh` starts the application in Xvfb, with a private
accessibility bus. It drives it with the keyboard through `xdotool` and
checks, through AT-SPI, what Orca receives: name and description of the
focused element, and announcements. It never touches your screen (X11 is
forced) or your Orca. With `ORCA_LOG`, the test Orca runs in a separate
process namespace, with a throwaway `HOME`: it does not replace yours and does
not speak, it only writes what it would say.

## Known limits

- **It does not attach to a `nix repl` already open in a terminal.** The
  browser's console *is* the REPL.
- **One evaluation at a time.** A long command (`:b` of a big package)
  blocks the tree until it ends or until Escape.
- **The scope follows what the browser knows**: your bindings, and what
  `:ll` lists after `:l`, `:lf` and `:a`. An added name that is not an
  identifier (`"x y"`) is shown but cannot be inspected.
- **The search does not go into derivations**, nor beyond 50 elements of a
  list. On the root of nixpkgs at depth 2, it evaluates every package (about
  15 s, cancellable).
- **Under Wayland, the level and position GTK exposes for a flattened tree
  are wrong.** The application therefore provides them in the row
  description.
- Orca reads "[ 1 2 3 ]" for a list: that is the raw REPL output.

## License

MIT, see [LICENSE](LICENSE).
