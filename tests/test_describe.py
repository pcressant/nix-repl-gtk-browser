import unittest

from nixreplbrowser import describe as D
from nixreplbrowser import i18n


class DescribeTest(unittest.TestCase):
    def setUp(self):
        i18n.use(["en"])  # whatever the language of the environment

    def test_type_phrase(self):
        self.assertEqual(D.type_phrase({"t": "set", "n": 1}), "set, 1 attribute")
        self.assertEqual(D.type_phrase({"t": "set", "n": 5000}), "set, 5000 attributes")
        self.assertEqual(D.type_phrase({"t": "drv", "name": "hello-2.12"}), "package hello-2.12")
        self.assertEqual(D.type_phrase({"t": "list", "n": 0}), "list, 0 elements")
        self.assertEqual(D.type_phrase({"t": "bool", "v": False}), "boolean false")
        self.assertEqual(D.type_phrase({"t": "error", "msg": "boom"}), "error: boom")
        self.assertEqual(D.type_phrase(None), "loading…")
        self.assertEqual(D.type_phrase({"t": "string", "v": "a\nb"}), "string “a⏎b”")

    def test_function_args_are_spoken_in_words(self):
        self.assertEqual(D.type_phrase({"t": "lambda", "args": {}}), "function")
        self.assertEqual(D.type_phrase({"t": "lambda", "args": {"a": False, "b": True}}),
                         "function, required argument: a, and 1 optional")
        self.assertEqual(D.type_phrase({"t": "lambda", "args": {"x": True}}),
                         "function, 1 optional argument")

    def test_expandable(self):
        self.assertTrue(D.expandable({"t": "set"}))
        self.assertTrue(D.expandable({"t": "drv"}))
        self.assertFalse(D.expandable({"t": "int"}))
        # a failed preview must not turn a set into a leaf
        self.assertIsNone(D.expandable({"t": "timeout"}))
        self.assertIsNone(D.expandable({"t": "error"}))
        self.assertIsNone(D.expandable(None))

    def test_render_value(self):
        v = {"t": "set", "n": 3, "c": [
            {"k": "a", "v": {"t": "int", "v": 1}},
            {"k": "b.c", "v": {"t": "string", "v": "x", "len": 1}},
        ]}
        self.assertEqual(D.render_value(v),
                         '{\n  a = 1;\n  "b.c" = "x";\n  # … 1 more attribute\n}')
        self.assertEqual(D.render_value({"t": "list", "n": 2}), "[ … ]  # 2 elements")
        self.assertEqual(D.render_value({"t": "drv", "name": "h"}), "«package h»")

    def test_details_text(self):
        text = D.details_text(("pkgs", "hello"), {
            "t": "drv", "name": "hello-2.12", "version": "2.12", "description": "hello",
            "pos": {"file": "/x.nix", "line": 3, "column": 5}})
        self.assertIn("Path: pkgs.hello", text)
        self.assertIn("Version: 2.12", text)
        self.assertIn("Defined in: /x.nix, line 3, column 5", text)


if __name__ == "__main__":
    unittest.main()
