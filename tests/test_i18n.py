"""Translations: every catalog is complete and keeps the placeholders."""

import gettext
import re
import unittest

from nixreplbrowser import describe as D
from nixreplbrowser import i18n

FIELDS = re.compile(r"\{(\w*)\}")


def catalogs():
    return sorted(p.parent.parent.name for p in i18n.LOCALE_DIR.glob(f"*/LC_MESSAGES/{i18n.DOMAIN}.mo"))


@unittest.skipUnless(catalogs(), "no compiled catalog (run po/compile.sh)")
class CatalogTest(unittest.TestCase):
    def tearDown(self):
        i18n.use(["en"])

    def test_placeholders_are_kept(self):
        for lang in catalogs():
            cat = gettext.translation(i18n.DOMAIN, i18n.LOCALE_DIR, languages=[lang])._catalog
            for key, msgstr in cat.items():
                msgid = key[0] if isinstance(key, tuple) else key
                if not msgid:
                    continue  # header
                with self.subTest(lang=lang, msgid=msgid):
                    self.assertTrue(msgstr, "untranslated")
                    self.assertEqual(set(FIELDS.findall(msgstr)), set(FIELDS.findall(msgid)))

    def test_french(self):
        if "fr" not in catalogs():
            self.skipTest("no French catalog")
        i18n.use(["fr"])
        self.assertEqual(D.type_phrase({"t": "set", "n": 5000}), "ensemble, 5000 attributs")
        self.assertEqual(D.type_phrase({"t": "lambda", "args": {"a": False, "b": True}}),
                         "fonction, argument requis : a, et 1 facultatif")
        self.assertIn("Chemin : pkgs.hello", D.details_text(("pkgs", "hello"), {"t": "drv"}))


if __name__ == "__main__":
    unittest.main()
