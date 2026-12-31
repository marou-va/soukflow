"""Look inside Cassandra from the browser: schema, partitions, rows, and SELECT queries. Read only."""
import re
import time

from cassandra import InvalidRequest
from cassandra.protocol import SyntaxException
from cassandra.query import SimpleStatement

KEYSPACE, ROWS, PARTITIONS = "soukflow", 50, 200
QUESTIONS = {"products_by_category": "Quels produits sont dans ce rayon ?", "products_by_brand": "Quels produits cette marque a-t-elle dans ce rayon ?",
             "offers_by_product": "Qui vend ce produit, et à quel prix ?", "offers_by_category": "Que vend ce rayon, avec toutes les offres ?", "shelves_by_site": "Que contient la boutique ?", "price_history_by_offer": "Comment le prix de cette offre a-t-il évolué ?"}
ORDER = {"partition_key": 0, "clustering": 1, "static": 2, "regular": 3}


def text(v):
    """A cell as text. Maps are written key: value."""
    if v is None:
        return None
    if isinstance(v, bool):
        return "true" if v else "false"
    if hasattr(v, "items"):
        return ", ".join(f"{k}: {x}" for k, x in v.items())
    return str(v)


def table_of(result, limit):
    rows = []
    for r in result:
        if len(rows) == limit:
            return {"columns": list(result.column_names), "rows": rows, "more": True}
        rows.append([text(v) for v in r])
    return {"columns": list(result.column_names), "rows": rows, "more": False}


def schema(session):
    """Read from system_schema: Cassandra describes itself with its own tables."""
    local = session.execute("SELECT cluster_name, release_version, data_center FROM system.local").one()
    space = session.execute("SELECT replication FROM system_schema.keyspaces WHERE keyspace_name=%s", (KEYSPACE,)).one()
    tables = {r.table_name: [] for r in session.execute("SELECT table_name FROM system_schema.tables WHERE keyspace_name=%s", (KEYSPACE,))}
    for c in session.execute("SELECT table_name, column_name, kind, position, type, clustering_order FROM system_schema.columns WHERE keyspace_name=%s", (KEYSPACE,)):
        if c.table_name in tables:
            tables[c.table_name].append({"name": c.column_name, "kind": c.kind, "position": c.position, "type": c.type, "order": c.clustering_order})
    known = session.cluster.metadata.keyspaces[KEYSPACE].tables
    return {"cluster": local.cluster_name, "version": local.release_version, "datacenter": local.data_center, "keyspace": KEYSPACE,
            "replication": text(space.replication),
            "tables": [{"name": t, "question": QUESTIONS.get(t, ""), "columns": sorted(cs, key=lambda c: (ORDER[c["kind"]], c["position"], c["name"])),
                        "cql": known[t].export_as_string() if t in known else ""} for t, cs in sorted(tables.items(), key=lambda x: list(QUESTIONS).index(x[0]) if x[0] in QUESTIONS else 9)]}


def key_columns(session, name):
    """Table and column names cannot be query parameters: only names Cassandra knows are accepted."""
    table = session.cluster.metadata.keyspaces[KEYSPACE].tables.get(name)
    if not table:
        raise ValueError("table inconnue")
    return [(c.name, c.cql_type) for c in table.partition_key]


def partitions(session, name):
    keys = ", ".join(k for k, _ in key_columns(session, name))
    cql = f'SELECT {keys}, token({keys}) AS "token" FROM {name} PER PARTITION LIMIT 1 LIMIT {PARTITIONS + 1}'
    return {"cql": cql, **table_of(session.execute(cql), PARTITIONS)}


def rows(session, name, values):
    keys = key_columns(session, name)
    if set(values) != {k for k, _ in keys}:
        raise ValueError("il faut toute la clé de partition")
    where = " AND ".join(f"{k}=%s" for k, _ in keys)
    given = [int(values[k]) if kind == "int" else values[k] for k, kind in keys]
    start = time.perf_counter()
    found = table_of(session.execute(f"SELECT * FROM {name} WHERE {where}", given), ROWS)
    shown = " AND ".join(f"{k}={v}" if kind == "int" else "{}='{}'".format(k, str(v).replace("'", "''")) for (k, kind), v in zip(keys, given))
    return {"cql": f"SELECT * FROM {name} WHERE {shown}", "ms": round(1000 * (time.perf_counter() - start), 1), **found}


def select(session, query):
    """One SELECT, nothing else: this page must never change the data."""
    q = query.strip().rstrip(";").strip()
    if not re.match(r"(?i)select\s", q) or ";" in q or len(q) > 1000:
        raise ValueError("une seule requête SELECT est acceptée ici")
    start = time.perf_counter()
    try:
        found = table_of(session.execute(SimpleStatement(q, fetch_size=ROWS + 1), timeout=15), ROWS)
    except (InvalidRequest, SyntaxException) as e:  # Cassandra's own explanation is the useful part
        return {"cql": q, "refused": re.sub(r'^.*?message="(.*)"$', r"\1", str(e), flags=re.S)}
    return {"cql": q, "ms": round(1000 * (time.perf_counter() - start), 1), **found}
