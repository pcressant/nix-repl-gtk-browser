"""Backend tests against a real `nix repl` (skipped when nix is missing)."""

import os
import shutil
import time
import unittest

from nixreplbrowser import i18n
from nixreplbrowser.repl import Repl, ReplCancelled, ReplStartError, ReplTimeout
from nixreplbrowser.session import Session, classify

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(HERE, "fixture.nix")
i18n.use(["en"])  # messages are checked in English


@unittest.skipIf(shutil.which("nix") is None, "nix missing")
class SessionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Session(Repl(["--file", FIXTURE]), timeout=3)
        cls.s.start()

    @classmethod
    def tearDownClass(cls):
        cls.s.repl.close()

    def test_scope(self):
        self.assertIn("small", self.s.scope)
        self.assertNotIn("__nixreplbrowser", self.s.scope)

    def test_listing_is_one_level(self):
        self.assertEqual(self.s.listing(("small",))["names"],
                         ["a", "b", "c", "d", "e", "f", "multi", "p"])
        self.assertEqual(self.s.listing(("small", "c")), {"t": "list", "n": 3})

    def test_infos_isolate_uncatchable_errors(self):
        infos = self.s.infos(("errs",), ["ok", "thrown", "aborted", "missing", "overflow"])
        self.assertEqual(infos[0], {"t": "int", "v": 1})
        self.assertEqual([i["t"] for i in infos[1:]], ["error"] * 4)
        self.assertIn("ouch", infos[2]["msg"])
        self.assertIn("nope", infos[3]["msg"])

    def test_weird_names(self):
        names = self.s.listing(("weird",))["names"]
        self.assertIn("${injection}", names)
        infos = self.s.infos(("weird",), names)
        self.assertTrue(all(i["t"] == "int" for i in infos))

    def test_path_values_are_not_copied_to_store(self):
        info = self.s.infos(("small",), ["p"])[0]
        self.assertEqual(info["t"], "path")
        self.assertFalse(info["v"].startswith("/nix/store"))

    def test_details(self):
        d = self.s.details(("drv",))
        self.assertEqual((d["t"], d["version"], d["description"]), ("drv", "1.0", "a fake package"))
        d = self.s.details(("deep", "l1"))
        self.assertTrue(d["pos"]["file"].endswith("fixture.nix"))
        self.assertIn("ouch", self.s.details(("errs", "aborted"))["msg"])

    def test_slow_neighbour_does_not_hide_others(self):
        infos = self.s.infos((), ["slow", "small"])
        self.assertEqual(infos[0]["t"], "timeout")
        self.assertEqual(infos[1]["t"], "set")

    def test_show_is_bounded(self):
        v = self.s.show(("big",), 1, 10)
        self.assertEqual(v["n"], 5000)
        self.assertEqual(len(v["c"]), 10)

    def test_search(self):
        hits = [p for kind, p in self.s.search([("deep",)], "TARG", 5) if kind == "hit"]
        self.assertEqual(hits, [("deep", "l1", "l2", "l3", "target")])

    def test_console_and_restart_keep_bindings(self):
        r = self.s.console("kept = small.a + 41")
        self.assertEqual(r.scope_added, ["kept"])
        with self.assertRaises(ReplTimeout):
            self.s.repl.query("slow", 1)
        self.assertEqual(self.s.repl.query("kept", 3), 42)

    def test_console_rejects_before_sending(self):
        self.assertIn("syntax", self.s.console("1 +").error)
        self.assertIn("shell", self.s.console(":sh drv").error)
        self.assertIsNone(self.s.console("small.a").error)

    def test_cancel(self):
        import threading
        threading.Timer(0.5, self.s.repl.cancel).start()
        t0 = time.monotonic()
        with self.assertRaises(ReplCancelled):
            self.s.repl.run("slow", None)
        self.assertLess(time.monotonic() - t0, 10)
        self.assertEqual(self.s.repl.query("small.a", 3), 1)


@unittest.skipIf(shutil.which("nix") is None, "nix missing")
class StartErrorTest(unittest.TestCase):
    def test_bad_file(self):
        with self.assertRaises(ReplStartError):
            Repl(["--file", "/nonexistent/x.nix"], start_timeout=30).start()


class ClassifyTest(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(classify("x = 1"), ("binding", "x", "1"))
        self.assertEqual(classify("x == 1")[0], "expr")
        self.assertEqual(classify(":lf ."), ("command", ":lf", "."))
        self.assertEqual(classify("  "), ("empty", "", ""))


if __name__ == "__main__":
    unittest.main()
