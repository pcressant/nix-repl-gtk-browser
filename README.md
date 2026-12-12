# nix-repl-browser

*[Version française](README.fr.md)*

[![CI](https://github.com/pcressant/nix-repl-browser/actions/workflows/ci.yml/badge.svg)](https://github.com/pcressant/nix-repl-browser/actions/workflows/ci.yml)

A graphical browser for `nix repl`, designed first for screen reader (Orca)
and keyboard users, and just as usable with a mouse.

It shows everything in the REPL scope as a tree you expand level by level,
the details of the selected value beside it, and the real `nix repl` below,
where you type your own commands.

![The scope tree with pkgs.python3Packages.requests selected, its details
on the right (version 2.34.2, "HTTP library for Python", homepage, recipe),
and the REPL console below with the command pkgs = import <nixpkgs> {}](docs/screenshot-en.png)

## Contents

- [Features](#features)
- [Installation](#installation)
- [Usage](#usage)
- [Accessibility](#accessibility)
- [Files and settings](#files-and-settings)
- [How it works](#how-it-works)
- [Known limitations](#known-limitations)
- [Development](#development)
- [License](#license)

## Features

- **Scope tree.** Every variable of the REPL, expanded on demand: attribute
  sets, lists, packages. Each row shows the name, the type and a short
  preview.
- **Details.** For the selected node: type, value, source file and line;
  name, version, description and homepage of a package; arguments and
  documentation of a function.
- **The real `nix repl`.** Commands typed in the console (`pkgs = import
  <nixpkgs> {}`, `:lf .`, `:l`, `:a`…) run in the same session, and new
  variables appear in the tree.
- **Navigation.** Jump to a path such as `pkgs.python3Packages.requests`,
  go back and forward, search names, keep favorites.
- **Safe evaluation.** Nothing is evaluated deeper than needed; slow or
  failing values are isolated, and every evaluation can be cancelled.
- **English and French**, following the language of the system.

## Installation

### Requirements

- Linux, with GTK 4.
- Nix, with the `nix` command in `PATH`: the browser runs your own
  `nix repl`.

### With flakes

```sh
nix run github:pcressant/nix-repl-browser            # try it
nix profile install github:pcressant/nix-repl-browser
```

### Without flakes

```sh
nix-build
./result/bin/nix-repl-browser
```

Once installed, the browser is in the applications menu, under
Development.

## Usage

### Starting

```sh
nix-repl-browser                                    # empty scope
nix-repl-browser --file '<nixpkgs>'                 # all of nixpkgs in the scope
nix-repl-browser nixpkgs                            # a flake
nix-repl-browser --expr 'import ./default.nix {}'
nix-repl-browser .#nixosConfigurations.my-machine
```

Any argument the browser does not know is passed to `nix repl`.

### Options

- `--timeout SECONDS`: maximum time for one evaluation of the tree,
  10 by default. Commands typed in the console have no limit; Escape
  cancels them.
- `--favorites FILE`: favorites file, `~/.config/nix-repl-browser/favorites.json`
  by default.
- `--nix PROGRAM`: the `nix` command to run.
- `--version`: show the version.

### The window

The window has four zones, reached with F6 or Ctrl+1 to Ctrl+4:

1. **Scope tree**, on the left.
2. **Details** of the selected node, on the right.
3. **Command**, the input line of `nix repl`, at the bottom.
4. **REPL output**, above the command line.

The top bar holds the path field and the Search, Favorites and Help
buttons. The status bar, at the very bottom, shows the current path and
the result of the last action.

### Getting help

- **F1** shows all keyboard shortcuts. Its *Full documentation* button
  opens this page in the web browser, in the language of the interface.
- **`man nix-repl-browser`** gives the manual in a terminal, in English or
  French depending on the locale. It works offline.
- This README, its French version and the changelog are also installed in
  `share/doc/nix-repl-browser` of the package.

### Keyboard shortcuts

**Zones**

| Key | Action |
|---|---|
| F6 / Shift+F6 | next / previous zone |
| Ctrl+1 … Ctrl+4 | tree, details, command, REPL output |

**Tree**

| Key | Action |
|---|---|
| Up / Down | previous / next node |
| Right | expand; if already expanded, go to the first child |
| Left | collapse; if already collapsed, go to the parent |
| + / - | expand / collapse |
| Enter | expand or collapse; on a leaf, go to the details |
| Letters | go to the next sibling whose name starts that way |
| F5 | read the node again from the REPL |

**Navigation**

| Key | Action |
|---|---|
| Ctrl+L | go to a path, e.g. `pkgs.python3Packages.requests` or `a."b.c"[0]` |
| Alt+Left / Alt+Right | back / forward in the jump history |
| Ctrl+F | search for a name, with a bounded depth |
| Ctrl+D | add the node to favorites |
| Ctrl+B | list of favorites (Enter goes there, Delete removes) |

**Values and command**

| Key | Action |
|---|---|
| Ctrl+P | show the value in the output, down to the chosen depth |
| Ctrl+I | insert the node's path into the command |
| Ctrl+Shift+C | copy the node's path |
| Up / Down | in the command: previous commands |
| Escape | cancel the running evaluation |
| Ctrl+Q | quit |

## Accessibility

Checked with Orca 51 (see [Tests](#tests)). Going down into `pkgs`, Orca says:

> pkgs, set, 28870 attributes, collapsed — level 1, 1 of 2
>
> *(Right)* 28870 children — *(Right)* AAAAAASomeThingsFailToEvaluate,
> error: … — level 2, 1 of 28870
>
> *(types “python3”)* python3, package python3-3.14.10, collapsed —
> 20559 of 28870

- Each row has a full label: name, type, preview, collapsed or expanded.
- The level is spoken only when it changes, as in a native tree.
- What arrives later is announced: number of children after an expansion,
  result of a command, errors, end of a search. Nothing is announced twice.
- The visual columns of the rows are hidden from Orca, which would
  otherwise read the triangle ("collapsed button") and each column.
- Every zone has a visible title with a mnemonic, which Orca reads.
- Everything Orca announces is also written in the status bar, for those
  who do not use a screen reader.

## Files and settings

| File | Content |
|---|---|
| `~/.config/nix-repl-browser/favorites.json` | favorites |
| `~/.config/nix-repl-browser/window.json` | window size and separator positions |

`XDG_CONFIG_HOME` replaces `~/.config` when it is set.

The language follows the environment, as for any gettext program
(`LANGUAGE`, `LC_ALL`, `LC_MESSAGES`, `LANG`). To force English:
`LANGUAGE=en nix-repl-browser`.

## How it works

- **A single `nix repl`, kept alive.** The tree, the details and the
  console all talk to it, so what has been evaluated once stays in memory.
- **Lazy.** Expanding a node reads only its names (`attrNames`). Types and
  previews are computed only for visible rows, in batches. "Show value" is
  the only deep evaluation, and it is bounded in depth and width;
  derivations stay leaves there.
- **Isolated errors.** A child that calls `abort`, a missing attribute or a
  stack overflow escape `tryEval` and would make its whole batch fail. The
  batch is then split in two until the culprit is found, and its neighbours
  show normally.
- **Timeout and cancellation.** `nix repl` cannot stop an evaluation
  without exiting. On timeout or Escape, the process is killed, restarted,
  and the session journal (bindings, `:l`, `:lf`, `:a`) is replayed: your
  variables are kept.
- **Commands checked first.** A syntax error is reported at once instead of
  leaving the REPL waiting for more input. `:e`, `:sh`, `:u`, `:i` and `:q`
  are refused, as they would open an invisible editor or shell.

## Known limitations

- The browser does not attach to a `nix repl` already open in a terminal:
  its console *is* the REPL.
- One evaluation at a time: a long command (`:b` of a big package) blocks
  the tree until it ends or until Escape.
- The scope is what the browser knows: your bindings, and what `:ll` lists
  after `:l`, `:lf` and `:a`. A name that is not an identifier (`"x y"`) is
  shown but cannot be inspected.
- The search does not go into derivations, nor past the first 50 elements
  of a list. At the root of nixpkgs with depth 2, it evaluates every package
  (about 15 s, cancellable).
- Under Wayland, GTK exposes a wrong level and position for a flattened
  tree; the application therefore gives them in the row description.
- Orca reads "[ 1 2 3 ]" for a list: that is the raw REPL output.

## Development

### Development shell

```sh
nix develop
python3 -m nixreplbrowser --file tests/fixture.nix
```

The shell provides Python with PyGObject, GTK, gettext and the whole test
bench, and compiles the translations.

### Tests

Every push and pull request runs the build, the unit tests, the
validation of the translations, AppStream file, desktop file and manual
pages, and the interface scenario, on GitHub Actions
(`.github/workflows/ci.yml`).

```sh
python3 -m unittest discover -s tests       # unit tests, and a real nix repl
tests/gui/run.sh                             # the interface, headless, about 2 min
SCENARIO=tests/gui/scenario_nixpkgs.py APP_ARGS="--timeout 10" tests/gui/run.sh
ORCA_LOG=/tmp/orca.log tests/gui/run.sh      # with an isolated Orca
```

- The unit tests check messages in English, whatever your language.
  `tests/test_i18n.py` checks that every catalog is complete and keeps its
  fields.
- `tests/gui/run.sh` starts the application in Xvfb with a private
  accessibility bus, drives it with `xdotool`, and checks through AT-SPI
  what Orca receives: name and description of the focused element, and
  announcements. It never touches your screen or your Orca.
- The interface scenarios expect English. `APP_LANGUAGE=fr` runs the
  application in French to look at it; the checks will then fail.
- With `ORCA_LOG`, a real Orca runs in a separate process namespace, with a
  throwaway `HOME`. It does not replace yours and does not speak: read the
  "SPEECH OUTPUT" lines of its log.

### Translations

Texts are written in English in the code and translated with gettext.

| File | Role |
|---|---|
| `po/nix-repl-browser.pot` | template, extracted from the sources |
| `po/fr.po` | French |
| `po/update.sh` | extracts the texts again and updates every `.po` |
| `po/compile.sh` | compiles the `.po` files into `nixreplbrowser/locale/` |

To add a language:

```sh
msginit -i po/nix-repl-browser.pot -o po/xx.po -l xx
# translate po/xx.po, keeping the fields in braces ({n}, {path}…) as they are
po/compile.sh
```

## License

MIT, see [LICENSE](LICENSE).
