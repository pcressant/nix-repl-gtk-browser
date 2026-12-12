{
  lib,
  python3Packages,
  wrapGAppsHook4,
  gobject-introspection,
  gtk4,
  gettext,
}:

python3Packages.buildPythonApplication {
  pname = "nix-repl-browser";
  version = "0.2.0";
  pyproject = true;

  src = lib.fileset.toSource {
    root = ./.;
    fileset = lib.fileset.intersection (lib.fileset.unions [
      ./pyproject.toml
      ./LICENSE
      ./README.md
      ./nixreplbrowser
      ./data
      ./po
      ./tests
    ]) (lib.fileset.fileFilter (f: !(lib.hasSuffix ".pyc" f.name)) ./.);
  };

  build-system = [ python3Packages.setuptools ];
  nativeBuildInputs = [
    wrapGAppsHook4
    gobject-introspection
    gettext
  ];
  buildInputs = [ gtk4 ];
  dependencies = [ python3Packages.pygobject3 ];

  # Translations, compiled into the package before setuptools copies it.
  preBuild = ''
    bash po/compile.sh
  '';

  # A single wrapper: Python's, with the GTK environment.
  dontWrapGApps = true;
  preFixup = ''
    makeWrapperArgs+=("''${gappsWrapperArgs[@]}")
  '';

  # Applications menu entry.
  postInstall = ''
    install -Dm644 data/io.github.pcressant.NixReplBrowser.desktop -t $out/share/applications
  '';

  # Pure tests during the build; those that need `nix repl` are skipped in
  # the sandbox (no nix): run them with `nix develop`.
  nativeCheckInputs = [ python3Packages.unittestCheckHook ];
  unittestFlags = [
    "-s"
    "tests"
  ];
  pythonImportsCheck = [ "nixreplbrowser.session" ];

  meta = {
    description = "Accessible GTK browser (Orca, keyboard) for nix repl";
    homepage = "https://github.com/pcressant/nix-repl-gtk-browser";
    changelog = "https://github.com/pcressant/nix-repl-gtk-browser/blob/main/CHANGELOG.md";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
    mainProgram = "nix-repl-browser";
  };
}
