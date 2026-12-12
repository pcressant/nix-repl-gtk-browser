import unittest

from nixreplbrowser.paths import (PathSyntaxError, format_path, nix_string, parse_path,
                                  to_expr)


class PathsTest(unittest.TestCase):
    def test_roundtrip(self):
        for p in [("pkgs",), ("pkgs", "python3Packages", "requests"), ("a", "b.c", 0, "d"),
                  ("x", "${injection}"), ("x", "if"), ("x", 'q"uote'), ("x", "é"), ("x", "")]:
            with self.subTest(p=p):
                self.assertEqual(parse_path(format_path(p)), p)

    def test_format(self):
        self.assertEqual(format_path(("pkgs", "a.b", 0)), 'pkgs."a.b"[0]')
        self.assertEqual(format_path(("x", "if")), 'x."if"')

    def test_parse(self):
        self.assertEqual(parse_path(" a . b [ 2 ] .c "), ("a", "b", 2, "c"))
        self.assertEqual(parse_path('a."b\\\\c\\"d"'), ("a", 'b\\c"d'))
        for bad in ["", "a.", ".a", 'a."b', "a[x]", "a b", "a.[0]"]:
            with self.subTest(bad=bad):
                with self.assertRaises(PathSyntaxError):
                    parse_path(bad)

    def test_nix_string_escapes_interpolation(self):
        self.assertEqual(nix_string("${x}"), '"\\${x}"')
        self.assertEqual(nix_string('a"b\\c\n'), '"a\\"b\\\\c\\n"')

    def test_to_expr(self):
        self.assertEqual(to_expr(("pkgs", "hello")), '(pkgs)."hello"')
        self.assertEqual(to_expr(("l", 2)), "(builtins.elemAt (l) 2)")
        with self.assertRaises(ValueError):
            to_expr(("x y",))
        with self.assertRaises(ValueError):
            to_expr(())


if __name__ == "__main__":
    unittest.main()
