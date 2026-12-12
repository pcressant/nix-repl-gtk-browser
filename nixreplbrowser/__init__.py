"""Accessible GTK browser for `nix repl`."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("nix-repl-browser")  # from pyproject.toml, once installed
except PackageNotFoundError:  # running from the sources
    __version__ = "dev"
