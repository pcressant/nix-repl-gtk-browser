# Inspection functions loaded into the REPL under the name `__nixreplbrowser`.
#
# Rule: a value is never forced beyond weak head normal form (WHNF), except
# in `show`, which is bounded in depth and width. Every risky access goes
# through `tryEval`; what escapes it (abort, missing attribute…) makes the
# whole query fail, and the Python side then isolates the faulty child by
# bisection.
let
  tryEval = builtins.tryEval;

  safe =
    x:
    let
      r = tryEval x;
    in
    if r.success then r.value else null;

  safeStr =
    x:
    let
      v = safe x;
    in
    if builtins.isString v then v else null;

  typeOf =
    x:
    let
      r = tryEval (builtins.typeOf x);
    in
    if r.success then r.value else "error";

  isDrv = x: safe ((x.type or null) == "derivation") == true;

  cut = n: s: if builtins.stringLength s <= n then s else builtins.substring 0 n s;

  # Short description of a value: its type and a cheap preview.
  info =
    x:
    let
      t = typeOf x;
    in
    if t == "set" then
      if isDrv x then
        {
          t = "drv";
          name = safeStr x.name;
        }
      else
        {
          t = "set";
          n = safe (builtins.length (builtins.attrNames x));
          functor = safe (x ? __functor) == true;
        }
    else if t == "list" then
      {
        inherit t;
        n = safe (builtins.length x);
      }
    else if t == "lambda" then
      {
        inherit t;
        args = safe (builtins.functionArgs x);
      }
    else if t == "string" then
      {
        inherit t;
        v = cut 200 x;
        len = builtins.stringLength x;
      }
    else if t == "path" then
      {
        inherit t;
        # toString does not copy the path into the store (unlike toJSON).
        v = toString x;
      }
    else if t == "int" || t == "float" || t == "bool" || t == "null" then
      {
        inherit t;
        v = x;
      }
    else
      { inherit t; };

  pos = parent: name: safe (builtins.unsafeGetAttrPos name parent);
in
{
  inherit info;

  # What is needed to expand a node.
  listing =
    x:
    let
      t = typeOf x;
    in
    if t == "set" then
      {
        inherit t;
        names = builtins.attrNames x;
      }
    else if t == "list" then
      {
        inherit t;
        n = builtins.length x;
      }
    else
      { inherit t; };

  # Infos of a batch of children (attribute names or list indices).
  attrInfos = x: names: map (n: info x.${n}) names;
  elemInfos = x: idxs: map (i: info (builtins.elemAt x i)) idxs;

  # Details of the selected node: more costly, one value at a time.
  details =
    parent: name: x:
    let
      i = info x;
    in
    i
    // {
      pos = if parent == null then null else pos parent name;
    }
    // (
      if i.t == "drv" then
        {
          pname = safeStr x.pname;
          version = safeStr x.version;
          description = safeStr (x.meta.description or null);
          homepage = safeStr (x.meta.homepage or null);
          position = safeStr (x.meta.position or null);
          system = safeStr x.system;
          outputs =
            let
              o = safe (x.outputs or null);
            in
            if builtins.isList o && builtins.all builtins.isString o then o else null;
        }
      else if i.t == "string" then
        { v = cut 20000 x; }
      else
        { }
    );

  # Value forced down to depth `d`, with at most `w` children per level.
  # Derivations stay leaves (their attributes hold the whole dependency
  # graph).
  show =
    let
      go =
        d: w: x:
        let
          i = info x;
        in
        if d <= 0 then
          i
        else if i.t == "set" then
          let
            names = builtins.attrNames x;
            kept =
              if builtins.length names <= w then names else builtins.genList (k: builtins.elemAt names k) w;
          in
          i
          // {
            c = map (n: {
              k = n;
              v = go (d - 1) w x.${n};
            }) kept;
          }
        else if i.t == "list" then
          let
            n = builtins.length x;
            m = if n <= w then n else w;
          in
          i // { c = builtins.genList (k: go (d - 1) w (builtins.elemAt x k)) m; }
        else
          i;
    in
    go;
}
