"""Reading of the shop pages, and choice of the shelf from the name."""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "collector"), str(ROOT / "db")]
from classify import computing, market, pharmacy, sport  # noqa: E402
from listings import PAGES, parse_page  # noqa: E402
from load import read_files  # noqa: E402
from woocommerce import row  # noqa: E402

IKEA = """<div class="plp-mastercard plp-fragment-wrapper"><div data-product-number="70351725" data-price="3299" data-currency="MAD">
<a href="https://www.ikea.com/ma/fr/p/fridhult-70351725/"><img class="plp-image plp-product__image" alt="FRIDHULT Convertible, Knisa gris clair"></a>
<span>Avis: 2,5 sur 5 étoiles. Nombre total d’avis: </span><span>(12)</span></div></div>"""
TECH = """<div class="product-item product-item--vertical 1/1"><a href="/products/msi-thin"><img alt="MSI Thin B13UC i7-13620H/16GB/512GB Prix Maroc"></a>
<a class="product-item__vendor link" href="/x">MSI</a> <a href="/products/msi-thin" class="product-item__title text">MSI Thin B13UC i7-1...</a>
<div class="product-item__price-list price-list"><span class="price price--highlight"> <span class="visually-hidden">Prix réduit</span>10,490.00 dh</span></div>
<span class="product-item__inventory inventory">En stock.</span><input name="product-id" value="99" /></form>"""


class Pages(unittest.TestCase):
    def test_ikea(self):
        (r,), skipped = parse_page("ikea", IKEA, "sofa", None, "2026-12-30")
        self.assertEqual((r["offer_id"], r["name"], r["price"], r["specs"], skipped), ("70351725", "FRIDHULT Convertible, Knisa gris clair", "3299", {"rating": "2.5", "reviews": "12"}, 0))

    def test_techspace_full_name_and_price(self):
        (r,), _ = parse_page("techspace", TECH, "laptop", None, "2026-12-30")
        self.assertEqual((r["name"], r["brand"], r["price"], r["in_stock"]), ("MSI Thin B13UC i7-13620H/16GB/512GB", "MSI", "10490.00", True))

    def test_sold_out_without_price_is_skipped(self):
        self.assertEqual(parse_page("techspace", TECH.replace("10,490.00 dh", ""), "laptop", None, "d"), ([], 1))

    def test_no_page_twice(self):
        for shop, pages in PAGES.items():
            urls = [u for u, _, _ in pages]
            self.assertEqual(len(urls), len(set(urls)), shop)


class Shelves(unittest.TestCase):
    def test_sport(self):
        for name, shelf in {"T-shirt de running homme Dry noir": "tshirt", "Short de football enfant bleu": "shorts", "Maillot de bain fille une pièce": "swimwear",
                            "Chaussettes de randonnée x2": "socks", "Raquette de padel adulte": "racket", "Casque de vélo ville": "sport", "Sac de couchage 10°": "sleeping",
                            "Sac à dos 20L": "backpack", "Veste polaire sherpa": "jacket", "Collant de course à pied femme": "pants"}.items():
            self.assertEqual(sport(name), shelf, name)

    def test_pharmacy(self):
        for name, shelf in {"La Roche-Posay Anthelios fluide SPF50+ 50ml": "sun", "Klorane Shampoing Apaisant 200ml": "hair", "Gleamy Super Collagène 30Gélules": "supplement",
                            "Novexpert Sérum Eclat Vitamine C 30ml": "face", "Elgydium Dentifrice Anti-Plaque 75ml": "dental", "Avent Biberon 260ml": "baby",
                            "Eucerin Crème Pieds 10% urée": "body", "Tensiomètre bras": "medical"}.items():
            self.assertEqual(pharmacy(name), shelf, name)
        self.assertEqual(pharmacy("Produit X", ["Visage"]), "face")

    def test_computing(self):
        for name, shelves, shelf in (("Lenovo ThinkPad L14 i5 16Go", ["PC Portables", "Bureautique & Pro"], "laptop"), ("Docking Station WD19S", ["Convertisseur & Hub"], "peripheral"),
                                     ("RTX 5060 Ventus", ["Carte Graphique (GPU)", "Composants"], "graphics"), ("SSD Kingston NV3 1To", ["Stockage Interne", "Composants"], "disk"),
                                     ("Sac pour ordinateur", ["Accessoires", "PC Portables"], "backpack"), ("Patriot 32Go DDR5 SO-DIMM", ["PC Portables"], "memory"), ("MSI MAG A850GL 850W 80Plus Gold", ["Accessoires"], "psu"),
                                     ("PC Gamer Ryzen 5 5600 550W Gold", ["Jeux vidéo"], "desktop"), ("MSI MAG 27 pouces", ["Moniteur", "27 Pouces"], "monitor")):
            self.assertEqual(computing(name, shelves), shelf, name)

    def test_first_aid_is_not_for_the_face(self):
        for name, found in (("URGO bande de gaze 3m*5cm", "medical"), ("FFP2 MASQUE COVID", "medical"), ("MASQUE DE PROTECTION BOITE DE 10", "medical"),
                            ("GIFRER SERUM PHYSIOLOGIQUE 5 ML", "medical"), ("Masque visage argile", "face"), ("Serum visage acide hyaluronique", "face")):
            self.assertEqual(pharmacy(name), found, name)

    def test_wide_shelves_of_jumia(self):
        for shelf, name, found in (("fashion", "Trendyol T-Shirt Pour Femmes - Noir", "tshirt"), ("fashion", "ADIDAS Terrex Hiking Shoes", "shoes"), ("fashion", "Marwa Robe Longue", "fashion"),
                                   ("sport", "Barre fixe traction musculation dips", "fitness"), ("sport", "Barre de céréales x6", "nutrition"), ("home", "RICHBOND Couette pour lit 1 place", "bedding"),
                                   ("home", "Prima Aspirateur 1500 W", "appliance"), ("home", "Tefal Casserole Inox 18cm", "kitchen"), ("tv", "Support TV Mural Réglable", "accessory"),
                                   ("tv", "Sharp Smart TV LED 75 4K", "tv"), ("beauty", "Maybelline Mascara Sky High", "makeup"), ("baby", "Puzzle animaux", "toy")):
            self.assertEqual(market(name, shelf), found, name)

    def test_medicine_is_not_collected(self):
        p = {"id": 1, "name": "Movate Clobetasol Propionate 0.5mg", "shelves": [], "sku": "", "brand": "", "price": "5000", "unit": 2, "currency": "MAD", "in_stock": True, "url": "u"}
        self.assertIsNone(row("paramise", p, "d"))
        self.assertEqual(row("paramise", {**p, "name": "Baume mains"}, "d")["price"], "50.00")

    def test_condition_said_beside_the_name(self):
        p = {"id": 1, "name": "HP EliteBook 840 G5 i5 16GB 256GB", "shelves": ["PC Portables", "PC Portable Reconditionné"], "tags": [], "sku": "", "brand": "", "price": "300000",
             "unit": 2, "currency": "MAD", "in_stock": True, "url": "u"}
        used, new = row("pcstore", p, "d"), row("pcstore", {**p, "shelves": ["PC Portables"], "tags": ["Produits neuf"]}, "d")
        self.assertEqual((used["specs"], new["specs"]), ({"condition": "used"}, {"condition": "new"}))
        self.assertIn("reconditionné", used["name"])
        self.assertEqual(row("pcstore", {**p, "shelves": ["PC Portables"]}, "d")["specs"], {})

    def test_one_product_has_one_shelf(self):
        import json
        import tempfile
        code = "3337875945660"
        offers = [{"shop": s, "offer_id": "1", "sku": code, "category": c, "name": "CeraVe", "specs": {}} for s, c in (("a", "sun"), ("b", "face"), ("c", "sun"))]
        with tempfile.TemporaryDirectory() as folder:
            file = pathlib.Path(folder) / "x.jsonl"
            file.write_text("".join(json.dumps(o) + "\n" for o in offers), encoding="utf-8")
            self.assertEqual({(r["product_id"], r["category"]) for r in read_files([file])}, {("ean:" + code, "sun")})

    def offers(self, *rows):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            file = pathlib.Path(folder) / "x.jsonl"
            file.write_text("".join(json.dumps({"shop": s, "offer_id": str(i), "sku": sku, "category": "hair", "name": n, "price": str(price), "specs": {}}) + "\n"
                                    for i, (s, n, sku, price) in enumerate(rows)), encoding="utf-8")
            return [r["product_id"] for r in read_files([file])]

    def test_same_name_in_two_shops(self):
        code = "3337875945660"
        a, b = "D CAP ANTI PELLICULAIRE SHAMPOOING CHEVEUX GRAS 250 ML", "D-Cap Shampoing Anti Pelliculaire Cheveux Gras 250ml"
        self.assertEqual(self.offers(("x", a, code, 160), ("y", b, "", 162)), ["ean:" + code] * 2)
        for other in ((("y", b.replace("250", "400"), "", 162)), ("y", b.replace("Gras", "Secs"), "", 162), ("x", b, "", 162), ("y", b, "", 900)):
            self.assertEqual(len(set(self.offers(("x", a, code, 160), other))), 2, other)

    def test_a_vague_name_joins_nothing(self):
        self.assertEqual(len(set(self.offers(("x", "Crème visage", "", 50), ("y", "Crème visage", "", 50)))), 2)


if __name__ == "__main__":
    unittest.main()
