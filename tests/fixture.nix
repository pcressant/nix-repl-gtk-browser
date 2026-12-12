# Test scope: nix repl --file tests/fixture.nix
{
  small = {
    a = 1;
    b = "two";
    c = [ 1 2 3 ];
    d = null;
    e = true;
    f = 1.5;
    p = ./fixture.nix;
    multi = "line 1\nline 2";
  };
  errs = {
    ok = 1;
    thrown = throw "boom";
    aborted = abort "ouch";
    missing = { }.nope;
    overflow = let f = n: 1 + f (n + 1); in f 0;
  };
  weird = {
    "a.b" = 1;
    "x y" = 2;
    "\${injection}" = 3;
    "if" = 4;
    "é" = 5;
  };
  big = builtins.listToAttrs (builtins.genList (i: { name = "k${toString i}"; value = i; }) 5000);
  drv = derivation {
    name = "fake-1.0";
    builder = "/bin/sh";
    system = "x86_64-linux";
  } // {
    pname = "fake";
    version = "1.0";
    meta.description = "a fake package";
  };
  fn = { a, b ? 2 }: a + b;
  lst = [ { x = 1; } "s" (throw "e") ];
  slow = builtins.foldl' (a: b: a + b) 0 (builtins.genList (i: i) 100000000);
  deep = { l1 = { l2 = { l3 = { target = 42; }; }; }; };
}
