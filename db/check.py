"""Run the four questions the tables were designed for, and check the results."""
import sys

from cassandra import InvalidRequest
from connection import open_cluster

sys.stdout.reconfigure(encoding="utf-8")
TABLES = ("products_by_category", "products_by_brand", "offers_by_product", "price_history_by_offer")


def main():
    cluster = open_cluster()
    s = cluster.connect("soukflow")
    print("Rows:", {t: s.execute(f"SELECT count(*) FROM {t}").one()[0] for t in TABLES})

    print("\nQ1 laptops, bucket by bucket")
    for b in range(4):
        rows = list(s.execute("SELECT name FROM products_by_category WHERE category='laptop' AND bucket=%s", (b,)))
        print(f"  bucket {b}: {len(rows)}")

    print("\nQ2 Lenovo laptops")
    first = list(s.execute("SELECT product_id, name FROM products_by_brand WHERE category='laptop' AND brand='LENOVO'"))
    for r in first:
        print("  ", r.product_id, r.name[:60])

    print("\nQ3 who sells it now?")
    offers = list(s.execute("SELECT * FROM offers_by_product WHERE product_id=%s", (first[0].product_id,)))
    for r in offers:
        print("  ", r.shop, r.price, "MAD, in stock:", r.in_stock)

    print("\nQ4 price history")
    for r in s.execute("SELECT * FROM price_history_by_offer WHERE shop=%s AND offer_id=%s", (offers[0].shop, offers[0].offer_id)):
        print("  ", r.day, r.price)

    print("\nQ3 again: one used laptop, several offers")
    pid = "used:lenovo-l13-i5-10-8-256-ssd"
    for r in sorted(s.execute("SELECT * FROM offers_by_product WHERE product_id=%s", (pid,)), key=lambda r: r.price):
        print("  ", r.shop, r.offer_id, r.condition, r.price, "MAD")

    print("\nA question no table was designed for")
    try:
        s.execute("SELECT name FROM products_by_category WHERE name='x'")
        print("   accepted (unexpected)")
    except InvalidRequest as e:
        print("   refused:", str(e)[:170])
    cluster.shutdown()


if __name__ == "__main__":
    main()
