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
  # The version is written only in pyproject.toml.
  version = (lib.importTOML ./pyproject.toml).project.version;
  pyproject = true;

  src = lib.fileset.toSource {
    root = ./.;
    fileset = lib.fileset.intersection (lib.fileset.unions [
      ./pyproject.toml
      ./LICENSE
      ./README.md
      ./README.fr.md
      ./CHANGELOG.md
      ./man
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

  # Menu entry, icon, AppStream metadata, manual pages (English, and French
  # picked by man under a French locale), and the documentation.
  postInstall = ''
    install -Dm644 data/io.github.pcressant.NixReplBrowser.desktop -t $out/share/applications
    install -Dm644 data/icons/io.github.pcressant.NixReplBrowser.svg -t $out/share/icons/hicolor/scalable/apps
    install -Dm644 data/io.github.pcressant.NixReplBrowser.metainfo.xml -t $out/share/metainfo
    install -Dm644 man/nix-repl-browser.1 -t $out/share/man/man1
    install -Dm644 man/fr/nix-repl-browser.1 -t $out/share/man/fr/man1
    install -Dm644 README.md README.fr.md CHANGELOG.md -t $out/share/doc/nix-repl-browser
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
    homepage = "https://github.com/pcressant/nix-repl-browser";
    changelog = "https://github.com/pcressant/nix-repl-browser/blob/main/CHANGELOG.md";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
    mainProgram = "nix-repl-browser";
  };
}
