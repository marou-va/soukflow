"""Start everything: Cassandra in Docker, its tables, the products, then the application.

Usage: python start.py              one node, about 1 GB of memory
       python start.py --cluster    three nodes, about 3 GB: one of them may stop without stopping the shop
Then open http://localhost:8000 (the shop) or http://localhost:8000/base (the database).
"""
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).parent
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "db"), str(ROOT / "search")]
SINGLE, NODES = "soukflow-cassandra", ("node1", "node2", "node3")
CLUSTER = ("compose", "-f", "docker-compose.cluster.yml")


def docker(*args, timeout=60):
    try:
        return subprocess.run(["docker", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except FileNotFoundError:
        sys.exit("Docker est introuvable. Installe Docker Desktop : https://www.docker.com/products/docker-desktop/")
    except subprocess.TimeoutExpired:
        sys.exit("Docker ne répond plus, souvent faute de mémoire. Ferme des programmes, redémarre Docker Desktop, puis relance.")


def check(result, what):
    if result.returncode:
        sys.exit(f"{what} Docker Desktop est-il ouvert ?\n{result.stderr.strip()[-400:]}")


def wait(name):
    """True when this node accepts connections. The first start creates the database: up to 5 minutes."""
    import time
    from connection import PORTS, answers
    port = dict(zip(("soukflow-node1", "soukflow-node2", "soukflow-node3"), PORTS.values())).get(name, 9042)
    print(f"{name} démarre", end="", flush=True)
    for _ in range(100):
        state = docker("inspect", "-f", "{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}", name).stdout.split()
        # Docker opens the port before Cassandra is ready, so the health check decides when there is one.
        if state == ["running", "healthy"] or (state == ["running"] and answers(port) and connects()):
            print(" : prêt.")
            return True
        if state[:1] == ["exited"]:
            break
        print(".", end="", flush=True)
        time.sleep(3)
    print(f" : échec, souvent faute de mémoire. Détails : docker logs --tail 30 {name}")
    return False


def connects():
    from connection import open_cluster
    cluster = open_cluster()
    try:
        cluster.connect()
        return True
    except Exception:  # not ready yet: the driver has several errors for that
        return False
    finally:
        cluster.shutdown()


def start_single():
    docker(*CLUSTER, "stop", timeout=180)  # both use port 9042; the data stays in its volumes
    exists = docker("container", "inspect", SINGLE).returncode == 0
    check(docker("start", SINGLE) if exists else docker("compose", "up", "-d", timeout=1200), "Cassandra ne démarre pas.")
    if not wait(SINGLE):
        sys.exit(1)


def start_cluster():
    docker("stop", "-t", "45", SINGLE)
    ready = 0
    for node in NODES:  # one after the other: two nodes must not join at the same moment
        check(docker(*CLUSTER, "up", "-d", node, timeout=1200), f"{node} ne démarre pas.")
        ready += wait(f"soukflow-{node}")
    if ready < 2:
        sys.exit("Il faut au moins 2 nœuds sur 3. Ferme des programmes, ou lance : python start.py")


def prepare(copies):
    """Create what is missing: tables, number of copies, products."""
    from connection import open_cluster
    cluster = open_cluster()
    session = cluster.connect()
    ddl = re.sub(r"--.*", "", (ROOT / "db" / "schema.cql").read_text(encoding="utf-8"))
    for statement in filter(str.strip, ddl.split(";")):
        session.execute(statement)
    now = session.execute("SELECT replication FROM system_schema.keyspaces WHERE keyspace_name='soukflow'").one().replication["dc1"]
    if int(now) != copies:  # only on a new cluster, before any product is loaded
        session.execute(f"ALTER KEYSPACE soukflow WITH replication = {{'class': 'NetworkTopologyStrategy', 'dc1': {copies}}}")
    empty = not session.execute("SELECT category FROM soukflow.shelves_by_site LIMIT 1").one()  # written last: a loading cut half-way starts again
    cluster.shutdown()
    if empty:
        if not list((ROOT / "data").glob("*_20??-??-??.jsonl")):
            sys.exit("Cassandra est vide. Collecte d'abord des produits : python collector/listings.py")
        subprocess.run([sys.executable, str(ROOT / "db" / "reload.py")], cwd=ROOT, check=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    check(docker("version"), "Docker ne répond pas.")
    cluster = "--cluster" in sys.argv
    start_cluster() if cluster else start_single()
    prepare(3 if cluster else 1)
    import server
    server.main()


if __name__ == "__main__":
    main()
