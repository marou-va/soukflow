"""The model of every shelf: it must learn from words, and must not cheat."""
import pathlib
import sys
import unittest

import numpy as np

ROOT = pathlib.Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "ml"), str(ROOT / "search")]
from catalog import product  # noqa: E402
from shelf_prices import QUANTITIES, estimate, quantities, twins  # noqa: E402


def item(i, name, price, category="shoes", brand="KIPRUN"):
    return product(f"x:{i}", category, [{"shop": "decathlon", "name": name, "price": price, "in_stock": None, "url": f"https://x.ma/{i}"}], brand)


def shop(rng, random=False):
    """240 products whose price depends on the material and the volume, 40 of them on a shelf without any rule."""
    words, out = [f"modele{chr(97 + i)}{chr(97 + j)}" for i in range(15) for j in range(16)], []
    for i, w in enumerate(words):
        leather, size = i % 2, int(rng.integers(1, 5)) * 100
        price = 100 * (3 if leather else 1) * (size / 100) ** 0.5
        out.append(item(i, f"{'cuir' if leather else 'toile'} {w} {size} ml", rng.uniform(10, 1000) if random else price, "face"))
    return out + [item(1000 + i, f"objet {w}", rng.uniform(10, 3000), "home") for i, w in enumerate(words[:60])]


class ShelfPrices(unittest.TestCase):
    price = staticmethod(lambda p: p["price"])

    def test_twins(self):
        a, b = item(1, "T-shirt de running homme Kiprun Run 500 bleu", 99), item(2, "T-shirt de running homme Kiprun Run 100 noir", 79)
        self.assertEqual(twins(a), twins(b))
        self.assertNotEqual(twins(a), twins(item(3, "Short de running homme Kiprun", 99)))

    def test_quantities(self):
        q = dict(zip([k + s for k in QUANTITIES for s in ("", "?")], quantities(item(1, "Gel 200 ml lot de 3", 50))))
        self.assertAlmostEqual(q["ml"], np.log1p(200))
        self.assertAlmostEqual(q["pack"], np.log1p(3))
        self.assertEqual((q["ml?"], q["kilos?"]), (1, 0))

    def test_learns_the_rule_and_hides_the_shelf_without_rule(self):
        out, report = estimate(shop(np.random.default_rng(0)), self.price)
        self.assertTrue(report["shelves"]["face"]["shown"])
        self.assertLess(report["shelves"]["face"]["error"], 15)
        self.assertFalse(report["shelves"]["home"]["shown"])
        self.assertNotIn("x:1000", out)
        self.assertTrue(0.7 < report["shelves"]["face"]["coverage"] < 0.9)

    def test_random_prices_are_never_shown(self):
        out, report = estimate(shop(np.random.default_rng(1), random=True), self.price)
        self.assertEqual(out, {}, "predicts random prices, so something leaks")


if __name__ == "__main__":
    unittest.main()
