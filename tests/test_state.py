import os
import tempfile
import threading
import time
import unittest

from nixreplbrowser import i18n
from nixreplbrowser.favorites import Favorites
from nixreplbrowser.history import History
from nixreplbrowser.windowstate import WindowState
from nixreplbrowser.worker import HIGH, LOW, Worker


class _FakeRepl:
    def cancel(self):
        return False


class _FakeSession:
    repl = _FakeRepl()


class WorkerTest(unittest.TestCase):
    def test_priority_and_latest_wins(self):
        results = []
        gate = threading.Event()
        w = Worker(_FakeSession(), post=lambda fn: fn())
        w.start()
        w.submit(lambda s: gate.wait(5), lambda r, e: None, HIGH)  # keeps the worker busy
        w.submit(lambda s: "low", lambda r, e: results.append(r), LOW)
        w.submit(lambda s: "d1", lambda r, e: results.append(r), key="details")
        w.submit(lambda s: "d2", lambda r, e: results.append(r), key="details")
        w.submit(lambda s: "high", lambda r, e: results.append(r), HIGH)
        gate.set()
        deadline = time.monotonic() + 5
        while len(results) < 3 and time.monotonic() < deadline:
            time.sleep(0.01)
        w.stop()
        self.assertEqual(results, ["high", "d2", "low"])

    def test_exception_is_delivered(self):
        got = []
        w = Worker(_FakeSession(), post=lambda fn: fn())
        w.start()
        w.submit(lambda s: 1 / 0, lambda r, e: got.append(e))
        deadline = time.monotonic() + 5
        while not got and time.monotonic() < deadline:
            time.sleep(0.01)
        w.stop()
        self.assertIsInstance(got[0], ZeroDivisionError)


class FavoritesTest(unittest.TestCase):
    def test_persist(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "sub", "f.json")
            f = Favorites(path)
            f.add("req", ("pkgs", "python3Packages", "requests"))
            f.add("odd", ("x", "a.b", 0))
            g = Favorites(path)
            self.assertEqual(g.get("odd"), ("x", "a.b", 0))
            self.assertEqual([n for n, _ in g.items()], ["odd", "req"])
            self.assertTrue(g.remove("req"))
            self.assertIsNone(Favorites(path).get("req"))

    def test_corrupt_file_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "f.json")
            with open(path, "w") as fh:
                fh.write("{not json")
            i18n.use(["en"])
            f = Favorites(path)
            self.assertEqual(f.items(), [])
            self.assertIn("unreadable", f.load_error)


class HistoryTest(unittest.TestCase):
    def test_back_forward(self):
        h = History()
        self.assertFalse(h.can_back)
        h.jumped(("a",))          # a -> b
        h.jumped(("b",))          # b -> c
        self.assertEqual(h.back(("c",)), ("b",))
        self.assertEqual(h.back(("b",)), ("a",))
        self.assertIsNone(h.back(("a",)))
        self.assertEqual(h.forward(("a",)), ("b",))
        h.jumped(("b",))          # new jump: the future is forgotten
        self.assertFalse(h.can_forward)


class WindowStateTest(unittest.TestCase):
    def test_roundtrip_and_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "sub", "window.json")
            self.assertEqual(WindowState.load(path), WindowState())
            WindowState(width=900, height=700, maximized=True, tree_width=300).save(path)
            g = WindowState.load(path)
            self.assertEqual((g.width, g.height, g.maximized, g.tree_width), (900, 700, True, 300))

    def test_bad_values_are_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "window.json")
            with open(path, "w") as fh:
                fh.write('{"width": -5, "height": "big", "maximized": 1, "tree_width": 400}')
            g = WindowState.load(path)
            self.assertEqual((g.width, g.height, g.maximized, g.tree_width),
                             (1200, 800, False, 400))
            with open(path, "w") as fh:
                fh.write("[1, 2]")
            self.assertEqual(WindowState.load(path), WindowState())


if __name__ == "__main__":
    unittest.main()
