"""Fair price: no guess without facts, no leak between training and test, verdicts."""
import pathlib
import sys
import unittest

import numpy as np

ROOT = pathlib.Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "ml"), str(ROOT / "app"), str(ROOT / "search")]
from catalog import product  # noqa: E402
from fair_price import COLUMNS, candidates, configuration, errors, generation, predict_unseen, row, splits, usable  # noqa: E402
from search import price_verdict  # noqa: E402
from server import answer  # noqa: E402


def laptop(name, price=2000, shop="jumia", fair=None, category="laptop"):
    return product(name, category, [{"shop": shop, "name": name, "price": price, "in_stock": None, "url": "https://x.ma"}], fair=fair)


T440 = "RENEWED PC PORTABLE LENOVO Thinkpad-T440 Core i5 RAM 8GB 500 HDD -Remis a Neuf"
GAMER = 'ASUS TUF Intel i7-14650HX/16GB DDR5/1TB SSD/RTX 5070 Ti 12G/16″ 165Hz/Win11'


class FairPrice(unittest.TestCase):
    def test_generation(self):
        for name, expected in ((T440, 4), (T440.replace("T440", "T410"), 1), (T440.replace("T440", "T470s"), 7),
                               ("RENEWED Dell Latitude E7480 i5 8G 256Go SSD", 7), ("RENEWED Dell Latitude E5470 i5 8G 256Go SSD", 6),
                               ("RENEWED MacBook Air i5 8Go 128Go SSD", None), (GAMER, 14), ("MSI Intel Core 7 150U/16GB/512GB SSD", 14)):
            self.assertEqual(generation(laptop(name)), expected, name)

    def test_no_estimate_without_facts(self):
        self.assertTrue(usable(laptop(T440)))
        self.assertFalse(usable(laptop("RENEWED EliteBook 820- i5 + Cartable - remise à neuf")))
        self.assertFalse(usable(laptop("Lenovo ThinkPad X270 i5 6ème Génération, 8Go RAM, 128Go SSD")), "condition unknown")
        self.assertFalse(usable(laptop("MSI PRO MP161 15.6\"", category="portable_monitor")))

    def test_row(self):
        r = dict(zip(COLUMNS, row(laptop(GAMER, shop="nextlevelpc")), strict=True))
        self.assertEqual((r["RAM"], r["gamme de la carte graphique"], r["génération de la carte graphique"], r["taille d'écran"]), (4, 75, 50, 16))
        self.assertEqual((r["reconditionné"], r["marque asus"], r["marque hp"]), (False, True, False))

    def test_same_configuration_never_on_both_sides(self):
        self.assertEqual(configuration(laptop(T440)), configuration(laptop(T440.replace("AZERTY", "") + " SOURIS")))
        groups = np.array([f"g{i // 3}" for i in range(60)])
        X = np.zeros((60, 2))
        for train, test in splits(X, np.zeros(60), groups, 0):
            self.assertFalse(set(groups[train]) & set(groups[test]))

    def test_models_learn_and_random_prices_do_not(self):
        rng = np.random.default_rng(1)
        X = np.column_stack([np.arange(120) % 2, rng.uniform(2, 6, 120), rng.uniform(7, 11, 120)])
        y = 7 + 0.5 * X[:, 1] - X[:, 0]
        groups = np.arange(120)
        for name, model in candidates().items():
            self.assertLess(np.median(errors(y, predict_unseen(model, X, y, groups, 0))), 15, name)
            shuffled = rng.permutation(y)
            learned = np.median(errors(shuffled, predict_unseen(model, X, shuffled, groups, 0)))
            self.assertGreater(learned, 30, f"{name}: predicts random prices, so something leaks")

    def test_verdict_and_form(self):
        fair = {"fair": 2000, "low": 1500, "high": 2600}
        self.assertEqual([price_verdict(laptop(T440, p, fair=fair)) for p in (1400, 1500, 2600, 2700)], ["low", "normal", "normal", "high"])
        self.assertIsNone(price_verdict(laptop(T440)))
        r = answer({"category": "laptop"}, [laptop(T440, 1400, fair=fair)])["results"][0]
        self.assertEqual((r["verdict"], r["fair"]["fair"]), ("low", 2000))


if __name__ == "__main__":
    unittest.main()
