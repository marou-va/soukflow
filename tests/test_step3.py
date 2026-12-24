"""Offline tests of the search. The small catalogue is INVENTED."""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "search")]
from catalog import product  # noqa: E402
from search import search, understand  # noqa: E402


def item(pid, name, price, shop="jumia", stock=None, category="laptop"):
    return product(pid, category, [{"shop": shop, "name": name, "price": price, "in_stock": stock, "url": ""}])


SHELF = [
    item("old", "ThinkPad X270 12.5\" i5 6ème Génération 8Go 128Go SSD", 1800.0),
    item("good", "HP EliteBook 840 G8 14\" i5 11e Gén 16Go 256Go SSD Remis à neuf", 3900.0),
    item("game", "MSI Cyborg 15 i7-13620H 16GB 512GB SSD RTX 3050 4GB 15.6\"", 10590.0, "ultrapc", True),
    item("gone", "MSI Cyborg 15 i7-13620H 16GB 512GB SSD RTX 3050 4GB 15.6\"", 10000.0, "ultrapc", False),
]


class Understanding(unittest.TestCase):
    def test_budgets(self):
        for text, low, high in (("moins de 8 000 DH", None, 8000), ("budget 3000", None, 3000), ("under 8k", None, 8000),
                                ("entre 3000 et 4000 dh", 3000, 4000), ("de 2 à 3 mille dh", 2000, 3000), ("un bon pc", None, None)):
            w = understand(text)
            self.assertEqual((w["min_price"], w["max_price"]), (low, high), text)

    def test_ram_is_not_a_budget(self):
        w = understand("thinkpad avec 16 go de ram, max 3000 dh")
        self.assertEqual((w["ram"], w["max_price"], w["brand"]), (16, 3000, "lenovo"))

    def test_refurbished_is_not_new(self):
        self.assertEqual(understand("pc remis à neuf")["condition"], "used")
        self.assertEqual(understand("pc neuf")["condition"], "new")


class Ranking(unittest.TestCase):
    def ids(self, query):
        return [r["product"]["id"] for r in search(query, SHELF)[2]]

    def test_budget_is_strict_and_cheapest_does_not_win(self):
        self.assertEqual(self.ids("pc léger pour coder moins de 4000 dh"), ["good", "old"])

    def test_cheap_request_prefers_the_low_price(self):
        self.assertEqual(self.ids("pc portable pas cher")[0], "old")

    def test_available_before_sold_out(self):
        self.assertEqual(self.ids("pc gamer"), ["game", "gone"])

    def test_impossible_request_says_so(self):
        _, exact, results = search("pc gamer moins de 2000 dh", SHELF)
        self.assertFalse(exact)
        self.assertTrue(all(r["broken"] for r in results))

    def test_unknown_condition_is_not_called_new(self):
        self.assertEqual(self.ids("pc neuf"), ["game", "gone"])


if __name__ == "__main__":
    unittest.main()
