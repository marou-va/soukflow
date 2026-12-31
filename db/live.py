"""Read Cassandra at every request. Nothing is served from an old copy, and there is no fallback on files.

One search on a category = 4 queries sent together, one per bucket of offers_by_category. Each goes straight to one partition.
"""
import collections
import datetime as dt
import itertools
import json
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
SHELF = ("SELECT product_id, shop, name, brand, specs, price, in_stock, url, seen_on, fair_price, fair_low, fair_high "
         "FROM offers_by_category WHERE category=? AND bucket=?")

HOME = "SELECT category, products, min_price, max_price, choices, seen_on, price_error FROM shelves_by_site WHERE site='soukflow'"
WHERE = "SELECT category FROM offers_by_product WHERE product_id=? LIMIT 1"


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
                    self.read = session.prepare(SHELF)
                    self.home, self.where = session.prepare(HOME), session.prepare(WHERE)
                except Exception:
                    cluster.shutdown()
                    raise
                self.read.is_idempotent = self.home.is_idempotent = self.where.is_idempotent = True  # a read may safely be sent to two nodes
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

    def shelf(self, *categories):
        """The products of these categories with their offers, as they are in Cassandra now."""
        session, start = self.session, time.perf_counter()
        keys = [(c, b) for c in categories for b in range(BUCKETS)]
        found = [(c, list(r.result_or_exc)) for (c, _), r in zip(keys, execute_concurrent_with_args(session, self.read, keys, concurrency=16, raise_on_first_error=True))]
        self.note(SHELF, len(keys), sum(len(rows) for _, rows in found), start)
        out = []
        for c, rows in found:
            for pid, offers in itertools.groupby(rows, key=lambda r: r.product_id):  # sorted by the clustering key
                offers = [r for r in offers if r.price is not None]
                if not offers:
                    continue
                self.day = max([self.day, *(str(r.seen_on) for r in offers)])
                f = offers[0]
                fair = {"fair": float(f.fair_price), "low": float(f.fair_low), "high": float(f.fair_high)} if f.fair_price else None
                out.append(product(pid, c, [{"shop": r.shop, "name": r.name, "price": float(r.price), "in_stock": r.in_stock, "url": r.url} for r in offers],
                                   f.brand or "", f.specs, fair))
        return out

    def summary(self):
        """The shelves with their counts and choices, written by db/summary.py after each loading."""
        session, start = self.session, time.perf_counter()
        rows = list(session.execute(self.home))
        self.note(HOME, 1, len(rows), start)
        self.day = max([self.day, *(str(r.seen_on) for r in rows if r.seen_on)])
        return {r.category: {"count": r.products, "prices": [float(r.min_price), float(r.max_price)], "fields": json.loads(r.choices), "error": r.price_error} for r in rows}

    def category(self, pid):
        """The shelf of a product, or None."""
        session, start = self.session, time.perf_counter()
        row = session.execute(self.where, (pid,)).one()
        self.note(WHERE, 1, int(row is not None), start)
        return row and row.category

    def everything(self):
        return self.shelf(*CATEGORIES)

    def close(self):
        if self.cluster:
            self.cluster.shutdown()
