"""Read Cassandra at every request. Nothing is served from an old copy, and there is no fallback on files.

One search on a category = 4 queries for its products (one per bucket), then one query per product for its offers.
All go straight to one partition, and are sent together: that is why hundreds of them stay fast.
"""
import collections
import datetime as dt
import pathlib
import sys
import threading
import time

from cassandra import DriverException, OperationTimedOut, RequestExecutionException
from cassandra.cluster import NoHostAvailable
from cassandra.concurrent import execute_concurrent_with_args

from connection import open_cluster

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "search"))
from catalog import BUCKETS, CATEGORIES, product  # noqa: E402

KEYSPACE = "soukflow"
DOWN = (NoHostAvailable, OperationTimedOut, DriverException, RequestExecutionException, OSError)
PRODUCTS = "SELECT product_id, brand, specs FROM products_by_category WHERE category=? AND bucket=?"
OFFERS = "SELECT shop, name, price, in_stock, url, seen_on, fair_price, fair_low, fair_high FROM offers_by_product WHERE product_id=?"


class Live:
    def __init__(self):
        self.cluster = self._session = None
        self.connecting = threading.Lock()
        self.journal, self.lock = collections.deque(maxlen=60), threading.Lock()
        self.day = ""  # last collection seen in the rows read

    @property
    def session(self):
        """Connect at the first need, and try again at the next one if it failed. Later losses are repaired by the driver."""
        with self.connecting:
            if not self._session:
                cluster = open_cluster(timeout=10)
                try:
                    session = cluster.connect(KEYSPACE)
                    self.products, self.offers = session.prepare(PRODUCTS), session.prepare(OFFERS)
                except Exception:
                    cluster.shutdown()
                    raise
                self.products.is_idempotent = self.offers.is_idempotent = True  # a read may safely be sent to two nodes
                self.cluster, self._session = cluster, session
            return self._session

    def nodes(self):
        """The nodes as the driver sees them now."""
        hosts = self.session.cluster.metadata.all_hosts()
        return sorted(({"name": f"{h.rack}", "address": h.broadcast_address or h.address, "up": bool(h.is_up)} for h in hosts), key=lambda n: n["name"])

    def note(self, cql, queries, rows, start):
        with self.lock:
            self.journal.appendleft({"at": dt.datetime.now().strftime("%H:%M:%S"), "cql": cql, "queries": queries, "rows": rows,
                                     "ms": round(1000 * (time.perf_counter() - start), 1)})

    def many(self, cql, arguments):
        """The same query for several partitions, sent together."""
        start = time.perf_counter()
        session = self.session
        statement = self.products if cql is PRODUCTS else self.offers
        found = [list(r.result_or_exc) for r in execute_concurrent_with_args(session, statement, arguments, concurrency=64, raise_on_first_error=True)]
        self.note(cql, len(arguments), sum(map(len, found)), start)
        return found

    def shelf(self, *categories):
        """The products of these categories with their offers, as they are in Cassandra now."""
        keys = [(c, b) for c in categories for b in range(BUCKETS)]
        found = [(c, r) for (c, _), rows in zip(keys, self.many(PRODUCTS, keys)) for r in rows]
        if not found:
            return []
        out = []
        for (c, p), rows in zip(found, self.many(OFFERS, [(p.product_id,) for _, p in found])):
            if not rows:  # deleted between the two reads
                continue
            self.day = max([self.day, *(str(r.seen_on) for r in rows if r.seen_on)])
            f = rows[0]  # static columns: the same estimate on every row of the partition
            fair = {"fair": float(f.fair_price), "low": float(f.fair_low), "high": float(f.fair_high)} if f.fair_price else None
            offers = [{"shop": r.shop, "name": r.name, "price": float(r.price), "in_stock": r.in_stock, "url": r.url} for r in rows if r.price is not None]
            if offers:
                out.append(product(p.product_id, c, offers, p.brand or "", p.specs, fair))
        return out

    def everything(self):
        return self.shelf(*CATEGORIES)

    def close(self):
        if self.cluster:
            self.cluster.shutdown()
