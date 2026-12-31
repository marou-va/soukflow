"""The form: choices, strict filters, wrong values. No Cassandra and no network."""
import json
import pathlib
import sys
import threading
import unittest
import urllib.error
import urllib.request
import http.server

ROOT = pathlib.Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "search"), str(ROOT / "collector")]
from catalog import product  # noqa: E402
from server import answer, explore, handler, options  # noqa: E402
from cassandra import OperationTimedOut  # noqa: E402
import jumia  # noqa: E402


def offer(name, price, shop="decathlon", stock=None):
    return {"shop": shop, "name": name, "price": price, "in_stock": stock, "url": "https://example.ma/x"}


SHELF = [
    product("a", "gloves", [offer("Gants de running adulte noir", 69)], "KIPRUN", {"audience": "homme,femme", "rating": "4.8", "reviews": "1912"}),
    product("b", "gloves", [offer("Gants de ski enfant bleu", 99)], "WEDZE", {"audience": "enfant", "rating": "5.0", "reviews": "1"}),
    product("c", "laptop", [offer("MSI Modern 14 Intel Core i5-1334U/16GB DDR4/512GB SSD/14\"", 9000, "nextlevelpc", True),
                            offer("MSI Modern 14 i5-1334U 16GB 512GB SSD", 8500, "ultrapc", False)]),
]


class Store:
    """Stands for Cassandra. What it holds may change, or it may stop answering."""
    def __init__(self, products):
        self.products, self.day, self.down = list(products), "2026-12-24", False

    def shelf(self, *categories):
        return [p for p in self.everything() if p["category"] in categories]

    def summary(self):
        return options(self.everything())

    def category(self, pid):
        return next((p["category"] for p in self.everything() if p["id"] == pid), None)

    def everything(self):
        if self.down:
            raise OperationTimedOut("stopped")
        return list(self.products)


def serve(test, store):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler(store))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)
    return f"http://127.0.0.1:{server.server_port}"


def get(url):
    with urllib.request.urlopen(url) as r:
        return json.load(r)


class Form(unittest.TestCase):
    def names(self, **params):
        r = answer(params, SHELF)
        return r["exact"], [x["name"][:16] for x in r["results"]]

    def test_adult_gloves_are_for_women_too(self):
        self.assertEqual(self.names(category="gloves", audience="femme"), (True, ["Gants de running"]))

    def test_activity_and_closest(self):
        self.assertEqual(self.names(category="gloves", activity="ski"), (True, ["Gants de ski enf"]))
        exact, _ = self.names(category="gloves", activity="ski", audience="femme")
        self.assertFalse(exact)

    def test_budget_is_strict(self):
        self.assertEqual(self.names(category="gloves", max_price="80")[1], ["Gants de running"])

    def test_one_review_does_not_win(self):
        self.assertEqual(self.names(category="gloves")[1][0], "Gants de running")

    def test_available_offer_leads(self):
        offers = answer({"category": "laptop", "ram": "16"}, SHELF)["results"][0]["offers"]
        self.assertEqual([(o["shop"], o["price"]) for o in offers], [("nextlevelpc", 9000), ("ultrapc", 8500)])

    def test_closest_keeps_the_brand(self):
        mac = product("m", "laptop", [offer("MacBook Pro 2017 i5 8Go 256Go SSD reconditionné", 3000, "jumia")])
        r = answer({"category": "laptop", "brand": "apple", "condition": "new"}, SHELF + [mac])
        self.assertEqual((r["exact"], [x["name"][:7] for x in r["results"]]), (False, ["MacBook"]))

    def test_words_sort_and_pages(self):
        many = [product(f"n{i}", "gloves", [offer(f"Gants modèle {i} noir", 200 - i)], "X") for i in range(15)] + SHELF
        first = answer({"category": "gloves", "text": "NOIR modele", "sort": "cheap"}, many)
        self.assertEqual((first["total"], first["more"], len(first["results"]), first["results"][0]["offers"][0]["price"]), (15, True, 12, 186))
        self.assertEqual(len(answer({"category": "gloves", "text": "noir modele", "page": "2"}, many)["results"]), 3)
        self.assertFalse(answer({"category": "gloves", "text": "introuvable"}, many)["exact"])

    def test_hide_sold_out(self):
        gone = product("s", "laptop", [offer("MSI i7 16GB 512GB SSD", 1, "ultrapc", False)])
        self.assertEqual(answer({"category": "laptop", "available": "1"}, SHELF + [gone])["total"], 1)

    def test_choices_exist_in_catalogue(self):
        o = options(SHELF)
        self.assertEqual(set(o), {"laptop", "gloves"})
        self.assertIn(["femme", 1], o["gloves"]["fields"]["audience"])

    def test_wrong_values_give_400(self):
        base = serve(self, Store(SHELF))
        for bad in ("max_price=abc", "max_price=-5", "category=xyz", "usage=xyz", "hack=1", "sort=x", "page=0", "page=a", "screen=nan"):
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(f"{base}/api/search?{bad}")
            self.assertEqual(e.exception.code, 400, bad)
            e.exception.close()
        self.assertEqual(len(get(f"{base}/api/search?category=gloves")["results"]), 2)

    def test_every_search_reads_again(self):
        store = Store(SHELF)
        base = serve(self, store)
        price = lambda: [r["offers"][0]["price"] for r in get(f"{base}/api/search?category=gloves&text=ski")["results"]]
        self.assertEqual(price(), [99])
        store.products[1] = product("b", "gloves", [offer("Gants de ski enfant bleu", 55)], "WEDZE", {"audience": "enfant"})
        self.assertEqual(price(), [55])

    def test_no_answer_without_cassandra(self):
        store = Store(SHELF)
        base = serve(self, store)
        get(f"{base}/api/options")
        store.down = True
        for page in ("options", "search?category=gloves", "product?id=b"):
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(f"{base}/api/{page}")
            self.assertEqual(e.exception.code, 503, page)
            e.exception.close()

    def test_database_page_only_reads(self):
        for q in ("DROP TABLE offers_by_product", "TRUNCATE offers_by_product", "SELECT * FROM a; DROP TABLE a", "UPDATE a SET b=1", "", "selection"):
            with self.assertRaises(ValueError, msg=q):
                explore.select(None, q)  # refused before reaching Cassandra

    def test_phone_specs_and_colours(self):
        from match import phone_key, phone_specs
        for name, ram, storage in (('Honor T20 Pro 6.7" -32 Go + 3 Go RAM – Orange', 3, 32), ("Samsung Galaxy A07 - 128 Go + 6 Go Ram", 6, 128),
                                   ("Itel A300+ 6,78’’ – 12(4+8) RAM + 64 ROM – 4G LTE", 4, 64), ("Apple Iphone 17 Pro 256GB Silver", None, 256),
                                   ("Nokia téléphone 5310 Noir", None, None)):
            self.assertEqual(phone_specs(name), {"ram": ram, "storage": storage}, name)
        key = phone_key("Samsung Galaxy A18 4 Go - 128 Go – Argent")
        self.assertEqual(key, phone_key("Samsung Galaxy A18 4 Go - 128 Go – Vert"))
        for other in ("Samsung Galaxy A18 6 Go - 128 Go – Vert", "Samsung Galaxy A08 4 Go - 128 Go – Vert", "Samsung Galaxy A18 5G 4 Go - 128 Go – Vert"):
            self.assertNotEqual(key, phone_key(other))

    def test_phone_ranking_is_not_only_the_price(self):
        shelf = [product(n, "phone", [offer(n, price, "jumia")], "X") for n, price in
                 (("Nokia 106", 125), ("Samsung Galaxy A17 8 Go + 256 Go", 2679), ("Apple Iphone 17 Pro 256GB", 14300))]
        self.assertEqual(answer({"category": "phone"}, shelf)["results"][0]["name"], "Samsung Galaxy A17 8 Go + 256 Go")

    def test_jumia_phone_card(self):
        card = ('<article><a class="core" href="/x.html" data-gtm-id="P1" data-gtm-brand="Samsung" data-gtm-category="%s">'
                '<h3 class="name">Samsung Galaxy A16 - 8Go RAM - 256Go</h3><div class="prc">1,999.00 Dhs</div></a></article>')
        rows, _ = jumia.parse_listing(card % "Phones &amp; Tablets/Mobile Phones/Smartphones", "2026-12-24")
        self.assertEqual([(r["category"], r["price"]) for r in rows], [("phone", "1999.00")])
        self.assertEqual(jumia.parse_listing(card % "Phones &amp; Tablets/Mobile Phone Accessories/Cases", "2026-12-24")[0], [])
        p = product("p", "phone", [offer(rows[0]["name"], 1999, "jumia")], "Samsung")
        self.assertEqual((p["ram"], p["storage"], p["brand"]), (8, 256, "samsung"))


if __name__ == "__main__":
    unittest.main()
