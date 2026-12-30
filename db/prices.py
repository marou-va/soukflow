"""Write the fair prices in Cassandra: one static value per product, shared by all its offers."""
from decimal import Decimal

from cassandra.concurrent import execute_concurrent


def save(session, prices):
    """Return (written, without a product). An estimate without offers would create an empty product."""
    known = {r.product_id: r.fair_price for r in session.execute("SELECT DISTINCT product_id, fair_price FROM offers_by_product")}
    update = session.prepare("UPDATE offers_by_product SET fair_price=?, fair_low=?, fair_high=? WHERE product_id=?")
    todo = [(update, (*(Decimal(str(f[k])) for k in ("fair", "low", "high")), i)) for i, f in prices.items() if i in known]
    written = len(todo)
    todo += [(update, (None, None, None, i)) for i, old in known.items() if old is not None and i not in prices]  # old estimates
    execute_concurrent(session, todo, concurrency=32, raise_on_first_error=True)
    return written, len(prices) - written
