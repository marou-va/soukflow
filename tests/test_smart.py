"""Sentences, advice and shop files. Invented products, no Cassandra and no network."""
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "search"), str(ROOT / "collector"), str(ROOT / "db")]
import advise  # noqa: E402
import import_csv  # noqa: E402
from catalog import product  # noqa: E402
from load import category, latest_files  # noqa: E402
from server import answer, detail  # noqa: E402
from understand import Reader  # noqa: E402


def item(pid, kind, name, price, brand="", stock=None, **specs):
    return product(pid, kind, [{"shop": "jumia", "name": name, "price": price, "in_stock": stock, "url": ""}], brand, specs)


def pc(pid, price, cpu="i5-1135G7", ram=16, disk=512, state="reconditionné", **k):
    return item(pid, "laptop", f'HP EliteBook 840 {cpu} {ram}Go {disk}Go SSD 14" {state}', price, "HP", **k)


SHELF = [pc("a", 4000), pc("b", 3000, ram=8, disk=256), pc("c", 3500), pc("d", 3400, cpu="i7-1165G7", ram=32), pc("e", 2000, stock=False),
         item("g1", "gloves", "Gants de running adulte noir", 69, "KIPRUN", audience="homme,femme", rating="4.8", reviews="1912"),
         item("g2", "gloves", "Gants de running adulte bleu", 99, "KIPRUN", audience="homme,femme", rating="4.5", reviews="300"),
         item("g3", "gloves", "Moufles de ski enfant", 49, "WEDZE", audience="enfant", rating="4.9", reviews="80"),
         item("j1", "jacket", "Doudoune imperméable femme noir", 299, "SIMOND", audience="femme", rating="4.6", reviews="50"),
         item("s1", "sleeping", "Sac de couchage de camping", 199, "QUECHUA"), item("b1", "backpack", "Sac à dos de randonnée 20L", 99, "QUECHUA"),
         item("p1", "phone", "Samsung Galaxy A17 8 Go + 256 Go", 2679, "Samsung")]


class Sentences(unittest.TestCase):
    reader = Reader(SHELF)

    def read(self, text):
        r = self.reader.read(text)
        return r["category"], r["criteria"]

    def test_clothes(self):
        self.assertEqual(self.read("doudoune imperméable femme noire moins de 300 dh"),
                         ("jacket", {"max_price": 300, "audience": "femme", "text": "doudoune impermeable noir"}))

    def test_sleeping_bag_is_not_a_bag(self):
        self.assertEqual(self.read("sac de couchage")[0], "sleeping")
        self.assertEqual(self.read("sac à dos randonnée"), ("backpack", {"activity": "randonnée"}))

    def test_laptop_and_phone(self):
        self.assertEqual(self.read("pc pour coder moins de 5000 dh"), ("laptop", {"max_price": 5000, "usage": "coding"}))
        self.assertEqual(self.read("elitebook 840 32 go"), ("laptop", {"brand": "hp", "ram": 32, "text": "elitebook 840"}))
        self.assertEqual(self.read("samsung 256 go"), ("phone", {"brand": "samsung", "storage": 256}))

    def test_typing_error_is_reported(self):
        r = self.reader.read("moufle de sky enfnt doudoun")
        self.assertIn("doudoun", r["fixed"])

    def test_unknown_product_is_admitted(self):
        for text in ("frigo", "un cadeau pour ma fille", ""):
            self.assertTrue(self.reader.read(text)["unsure"], text)
        self.assertEqual(self.reader.read("frigo")["ignored"], ["frigo"])

    def test_every_answer_can_be_searched(self):
        for text in ("pc hdd tactile 14 pouces i7 neuf rtx 4060", "samsung", "gants pas cher", "entre 100 et 200 dh veste"):
            r = self.reader.read(text)
            answer({"category": r["category"], **{k: str(v) for k, v in r["criteria"].items()}}, SHELF)


class Advice(unittest.TestCase):
    def test_counts_keep_the_other_filters(self):
        f = answer({"category": "laptop", "max_price": "3450", "ram": "16"}, SHELF)["facets"]
        self.assertEqual((f["ram"]["8"], f["ram"]["32"]), (3, 1))  # sold out counts unless hidden
        f = answer({"category": "laptop", "max_price": "3450", "available": "1"}, SHELF)["facets"]
        self.assertEqual(f["ram"]["8"], 2)

    def test_count_equals_the_click(self):
        for ram in ("8", "16", "32"):
            n = answer({"category": "laptop", "storage": "512"}, SHELF)["facets"]["ram"][ram]
            r = answer({"category": "laptop", "storage": "512", "ram": ram}, SHELF)
            self.assertEqual(n, r["total"] if r["exact"] else 0)

    def test_ways_out_work(self):
        r = answer({"category": "laptop", "ram": "32", "max_price": "3000"}, SHELF)
        self.assertFalse(r["exact"])
        budget = r["ways_out"][0]
        self.assertEqual((budget["key"], budget["value"], budget["count"]), ("max_price", 3400, 1))
        self.assertTrue(answer({"category": "laptop", "ram": "32", "max_price": "3400"}, SHELF)["exact"])

    def test_better_is_cheaper_and_never_worse(self):
        self.assertEqual([q["id"] for q in detail("a", SHELF)["better"]], ["d", "c"])  # not b (8 GB), not e (sold out)
        self.assertEqual(detail("b", SHELF)["better"], [])

    def test_unknown_specs_are_never_called_better(self):
        vague = item("v", "laptop", "HP EliteBook reconditionné", 500, "HP")
        self.assertNotIn("v", [q["id"] for q in detail("a", SHELF + [vague])["better"]])

    def test_better_gloves_same_use(self):
        self.assertEqual([q["id"] for q in detail("g2", SHELF)["better"]], ["g1"])
        self.assertEqual(detail("g1", SHELF)["better"], [])

    def test_picks_are_different_and_available(self):
        p = [x["id"] for x in answer({"category": "laptop"}, SHELF)["picks"]]
        self.assertEqual(len(p), len(set(p)))
        self.assertNotIn("e", p)

    def test_histogram_counts_everything(self):
        self.assertEqual(sum(answer({"category": "laptop", "max_price": "10"}, SHELF)["prices"]["counts"]), 5)
        self.assertEqual(sum(advise.histogram(advise_w("sleeping"), [SHELF[9]])["counts"]), 1)  # one product


def advise_w(category):
    from search import blank
    return blank(category=category)


class ShopFile(unittest.TestCase):
    def test_excel_file(self):
        rows, errors = import_csv.read("\ufeffNom;Prix;Catégorie;Stock;Pour\nPull noir;1 149,50 DH;Pull;oui;femme\n", "kiabi", "2026-12-24")
        self.assertEqual(errors, [])
        self.assertEqual((rows[0]["price"], rows[0]["category"], rows[0]["in_stock"], rows[0]["specs"]), ("1149.50", "sweater", True, {"audience": "femme"}))

    def test_wrong_lines_are_listed(self):
        _, errors = import_csv.read("nom,prix,categorie,lien\n,10,pull,\nA,gratuit,pull,\nB,5,fusée,javascript:x\nC,5,pull,\nC,5,pull,\n", "x", "2026-12-24")
        self.assertEqual([e.split(" :")[0] for e in errors], ["ligne 2", "ligne 3", "ligne 4", "ligne 6"])
        self.assertIn("colonnes absentes", import_csv.read("nom;prix\nA;1\n", "x", "d")[1][0])
        self.assertTrue(import_csv.read("", "x", "d")[1])

    def test_model_file_is_valid(self):
        rows, errors = import_csv.read((ROOT / "data" / "modele_boutique.csv").read_text(encoding="utf-8"), "x", "2026-12-24")
        self.assertEqual((len(rows), errors), (2, []))

    def test_only_the_last_file_of_each_shop(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ("kiabi_2026-12-23", "kiabi_2026-12-24", "jumia_2026-12-20"):
                pathlib.Path(d, n + ".jsonl").write_text(json.dumps({}))
            self.assertEqual([f.stem for f in latest_files(d)], ["jumia_2026-12-20", "kiabi_2026-12-24"])

    def test_hardware_keeps_its_numbers(self):
        offer = lambda n: [{"shop": "pcstore", "name": n, "price": 5000, "in_stock": True, "url": "u"}]
        reader = Reader([product("a", "graphics", offer("MSI RTX 5060 8G GAMING OC")), product("b", "graphics", offer("MSI RTX 3050 6G")), product("c", "processor", offer("AMD Ryzen 7 7800X3D Tray"))])
        self.assertEqual(reader.read("carte graphique rtx 5060 moins de 6000 dh"), {**reader.read("carte graphique rtx 5060 moins de 6000 dh"), "category": "graphics", "criteria": {"max_price": 6000, "text": "rtx 5060"}})
        self.assertEqual(reader.read("processeur ryzen 7 7800x3d")["criteria"]["text"], "ryzen 7 7800x3d")

    def test_spare_parts_are_not_bikes(self):
        r = lambda c, n: category({"category": c, "name": n, "specs": {}})
        self.assertEqual([r("bike", "Pédales plates"), r("bike", "Trottinette électrique"), r("bike", "Vélo"), r("tent", "2 mâts de camping"), r("tent", "Tente 2 places")],
                         ["accessory", "scooter", "bike", "accessory", "tent"])


if __name__ == "__main__":
    unittest.main()
