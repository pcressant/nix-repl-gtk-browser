{
  description = "Accessible GTK browser (Orca, keyboard) for nix repl";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { self, nixpkgs }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
      ];
      forAll = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      packages = forAll (pkgs: rec {
        nix-repl-browser = pkgs.callPackage ./package.nix { };
        default = nix-repl-browser;
      });

      checks = forAll (pkgs: {
        default = self.packages.${pkgs.stdenv.hostPlatform.system}.default;
      });

      # nix develop: local code + the whole headless test bench
      devShells = forAll (pkgs: {
        default = pkgs.mkShell {
          packages = [
            (pkgs.python3.withPackages (ps: [ ps.pygobject3 ]))
            pkgs.gtk4
            pkgs.gobject-introspection
            pkgs.gettext
            # tests/gui/run.sh
            pkgs.at-spi2-core
            pkgs.xvfb-run
            pkgs.xauth # used by xvfb-run
            pkgs.util-linux # unshare, for the isolated Orca
            pkgs.xdotool
            pkgs.dbus
            pkgs.openbox
            pkgs.setxkbmap
            pkgs.xkbcomp
            pkgs.xkeyboard-config
            pkgs.orca
          ];
          shellHook = ''
            export PYTHONPATH="$PWD''${PYTHONPATH:+:$PYTHONPATH}"
            export AT_SPI_LIBEXEC=${pkgs.at-spi2-core}/libexec
            po/compile.sh
          '';
        };
      });
    };
}
