"""Count each shelf once after a loading, and keep the result in Cassandra: the site opens by reading one partition."""
import datetime as dt
import json
import pathlib
import sys
from decimal import Decimal

ROOT = pathlib.Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "search"), str(ROOT / "db")]


def write():
    from live import Live
    from server import options
    live = Live()
    try:
        shelves = options(live.everything())
        session, day = live.session, dt.date.fromisoformat(live.day) if live.day else None
        insert = session.prepare("INSERT INTO shelves_by_site (site,category,products,min_price,max_price,choices,seen_on,price_error) VALUES ('soukflow',?,?,?,?,?,?,?)")
        estimates = ROOT / "data" / "fair_prices.json"
        errors = json.loads(estimates.read_text(encoding="utf-8")).get("others", {}).get("shelves", {}) if estimates.exists() else {}
        for c, s in shelves.items():
            low, high = (Decimal(str(x)) for x in s["prices"])
            session.execute(insert, (c, s["count"], low, high, json.dumps(s["fields"], ensure_ascii=False), day,
                                     round(errors[c]["error"]) if errors.get(c, {}).get("shown") else None))
        for r in session.execute("SELECT category FROM shelves_by_site WHERE site='soukflow'"):
            if r.category not in shelves:
                session.execute("DELETE FROM shelves_by_site WHERE site='soukflow' AND category=%s", (r.category,))
        return len(shelves), sum(s["count"] for s in shelves.values())
    finally:
        live.close()


if __name__ == "__main__":
    print("%d shelves, %d products" % write())
