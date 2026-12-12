"""Entry point: nix-repl-browser [options] [nix repl arguments]"""

from __future__ import annotations

import argparse
import shutil
import sys

from . import __version__
from .i18n import _


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        prog="nix-repl-browser",
        description=_("Accessible GTK browser for nix repl. Unrecognised arguments are passed "
                      "to nix repl (e.g. --file '<nixpkgs>', nixpkgs, .#nixosConfigurations.machine)."),
        epilog=_("Examples: nix-repl-browser --file '<nixpkgs>'   |   nix-repl-browser nixpkgs"
                 "   |   nix-repl-browser --expr 'import ./default.nix {}'"),
    )
    p.add_argument("--timeout", type=float, default=10.0,
                   help=_("maximum time (s) for one evaluation of the tree, default 10. "
                          "Typed commands have none: Escape cancels them."))
    p.add_argument("--favorites", metavar=_("FILE"), default=None,
                   help=_("favorites file (default: ~/.config/nix-repl-browser/favorites.json)"))
    p.add_argument("--nix", metavar=_("PROGRAM"), default="nix", help=_("nix command to use"))
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args, repl_args = p.parse_known_args(argv)
    if repl_args[:1] == ["--"]:
        repl_args = repl_args[1:]
    return args, repl_args


def main(argv=None) -> None:
    args, repl_args = parse_args(argv)
    if shutil.which(args.nix) is None:
        sys.exit(_("nix-repl-browser: command “{command}” not found").format(command=args.nix))

    from .favorites import Favorites
    from .repl import Repl
    from .session import Session
    from .ui import BrowserApp, post_to_gtk
    from .worker import Worker

    session = Session(Repl(repl_args, nix=args.nix), timeout=args.timeout)
    worker = Worker(session, post_to_gtk)
    worker.start()
    favorites = Favorites(args.favorites)
    app = BrowserApp(worker, favorites, " ".join(repl_args))
    sys.exit(app.run([sys.argv[0]]))
