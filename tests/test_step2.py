"""Offline tests. The Jumia card and the rewritten names are INVENTED for testing."""
import glob
import itertools
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "matching"), str(ROOT / "collector")]
from jumia import parse_listing, parse_price  # noqa: E402
from match import compare, config_key, features  # noqa: E402

P = lambda name, sku="": {"name": name, "sku": sku}
MSI = 'MSI Cyborg 15 A13UC-2230XMA Intel i7-13620H/16GB DDR5/512GB SSD/RTX 3050 4GB/15.6" 144Hz/FreeDos /Black'


class Matching(unittest.TestCase):
    def test_features(self):
        f = features(MSI)
        self.assertEqual((f["brand"], f["cpu"], f["ram"], f["storage"], f["gpu"], f["screen"]),
                         ("msi", "i713620h", 16, 512, "rtx3050", 15.6))
        self.assertIn("a13uc-2230xma", f["refs"])

    def test_short_processor_names(self):
        self.assertEqual([features(n)["cpu_family"] for n in ("HP ProBook 445 G10 AMD R5 7530u 16GB 512G SSD", "Lenovo ThinkPad L16 U5- 16 Go -512 Go SSD", "MSI Thin i5 8Go")],
                         ["ryzen5", "ultra5", "i5"])

    def test_same_reference(self):
        self.assertEqual(compare(P(MSI), P("PC Gamer MSI Cyborg 15 A13UC-2230XMA - Core i7 13620H - 16 Go - 512 Go SSD"))[0], "same")

    def test_missing_reference_goes_to_a_human(self):
        self.assertEqual(compare(P("Lenovo ThinkPad L13 i5 8Go"), P("ThinkPad L13 Core i5 256Go SSD"))[0], "to_check")

    def test_real_jumia_spellings(self):
        key = "used:lenovo-l13-i5-10-8-256-ssd"
        self.assertEqual(config_key("RENEWED Thinkpad L13 Core i5-10ème Génération-RAM 8GB -256 SSD-Remis a Neuf"), key)
        self.assertEqual(config_key("Lenovo ThinkPad L13 i5-10210U 8Go 256Go SSD RMISE À NEUF"), key)
        self.assertEqual(config_key("RENEWED Fujitsu Lifebook E746-INTEL i5-RAM 8 - 256 Go SSD-6 EME GENERATION"), "used:fujitsu-e746-i5-6-8-256-ssd")

    def test_incomplete_offer_gets_no_key(self):
        self.assertIsNone(config_key("RENEWED Elitebook 820 i5 remise à neuf"))

    def test_other_storage(self):
        self.assertEqual(compare(P(MSI), P("MSI Cyborg 15 i7-13620H 16Go 1To SSD RTX 3050"))[0], "different")

    def test_new_vs_used(self):
        self.assertEqual(compare(P(MSI), P(MSI + " Reconditionné"))[2], "new vs used")

    def test_same_barcode(self):
        self.assertEqual(compare(P("MSI Cyborg", "4711377412513"), P(MSI, "4711377412513"))[2], "barcode")

    def test_real_ultrapc_products_are_never_merged(self):
        files = glob.glob(str(ROOT / "data/ultrapc_*.jsonl"))
        if not files:
            self.skipTest("no UltraPC data on this computer")
        path = pathlib.Path(files[0])
        rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
        wrong = [(a["name"], b["name"]) for a, b in itertools.combinations(rows, 2) if compare(a, b)[0] == "same"]
        self.assertEqual(wrong, [])


class Jumia(unittest.TestCase):
    def test_listing(self):
        card = ('<article class="prd"><a href="/customer/account/login/" class="btn"></a><a href="/hp-250.html" class="core" '
                'data-gtm-id="HP1" data-gtm-brand="Hp" data-gtm-price="370" data-gtm-category="Computing/Laptops/Notebooks">'
                '<h3 class="name">HP 250 &amp; G9</h3><div class="prc _inl">3,999.00 Dhs</div></a></article>')
        rows, skipped = parse_listing(card + "<article>pub</article>", "2026-12-24")
        self.assertEqual((rows[0]["offer_id"], rows[0]["name"], rows[0]["price"], len(skipped)), ("HP1", "HP 250 & G9", "3999.00", 1))

    def test_price_range_refused(self):
        self.assertIsNone(parse_price("1,000.00 Dhs - 2,000.00 Dhs"))


if __name__ == "__main__":
    unittest.main()
