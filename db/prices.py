"""Write the fair prices in Cassandra: one static value per product, and a copy on the shelf read by the search."""
from decimal import Decimal

from connection import write_all


def save(session, prices):
    """Return (written, without a product). An estimate without offers would create an empty product."""
    known = {r.product_id: r.fair_price for r in session.execute("SELECT DISTINCT product_id, fair_price FROM offers_by_product")}
    update = session.prepare("UPDATE offers_by_product SET fair_price=?, fair_low=?, fair_high=? WHERE product_id=?")
    todo = [(update, (*(Decimal(str(f[k])) for k in ("fair", "low", "high")), i)) for i, f in prices.items() if i in known]
    written = len(todo)
    shelf = session.prepare("UPDATE offers_by_category SET fair_price=?, fair_low=?, fair_high=? WHERE category=? AND bucket=? AND product_id=? AND shop=? AND offer_id=?")
    todo += [(update, (None, None, None, i)) for i, old in known.items() if old is not None and i not in prices]  # old estimates
    for r in session.execute("SELECT category, bucket, product_id, shop, offer_id, fair_price FROM offers_by_category"):
        f = prices.get(r.product_id)
        if f or r.fair_price is not None:
            values = [Decimal(str(f[k])) if f else None for k in ("fair", "low", "high")]
            todo.append((shelf, (*values, r.category, r.bucket, r.product_id, r.shop, r.offer_id)))
    write_all(session, todo)
    return written, len(prices) - written
