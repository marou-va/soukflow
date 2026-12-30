"""Real failures: kill Cassandra nodes while the shop is being searched, then bring them back.

Needs the application started with: python start.py --cluster        Lasts about 3 minutes.
"""
import json
import pathlib
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

from cassandra import ConsistencyLevel
from cassandra.query import SimpleStatement

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "db"))
from connection import open_cluster  # noqa: E402

URL = "http://127.0.0.1:8000/api/"
SEARCHES = ("search?category=laptop&max_price=6000", "search?category=gloves", "search?category=phone&text=samsung")


def get(path):
    with urllib.request.urlopen(URL + path, timeout=60) as r:
        return json.load(r)


def key(answer):
    return answer["total"], [r["id"] for r in answer["results"]]


def docker(*args):
    subprocess.run(["docker", *args], check=True, capture_output=True, timeout=90)


def searches(seconds, action=None):
    """Search without stopping; the action happens in the middle of the traffic. Return right, wrong, refused, times."""
    right = wrong = refused = 0
    times, end = [], time.time() + seconds
    worker = threading.Thread(target=action) if action else None
    if worker:
        worker.start()
    while time.time() < end or (worker and worker.is_alive()):
        for s in SEARCHES:
            start = time.time()
            try:
                same = key(get(s)) == expected[s]
                right, wrong = right + same, wrong + (not same)
            except urllib.error.HTTPError as e:
                refused += e.code == 503
                e.close()
                time.sleep(0.3)
            times.append(time.time() - start)
    if worker:
        worker.join()
    return right, wrong, refused, times


def step(title, *args):
    right, wrong, refused, times = searches(*args)
    times.sort()
    print(f"{title:<44}{right:>6}{wrong:>8}{refused:>9}{times[len(times) // 2]:>9.2f} s{times[-1]:>8.2f} s", flush=True)
    return right, wrong, refused


def back(names):
    """Wait until the application itself sees every node again."""
    docker("start", *names)
    for _ in range(60):
        try:
            if all(n["up"] for n in get("base/journal")["nodes"]):
                return True
        except urllib.error.HTTPError as e:
            e.close()
        time.sleep(2)
    return False


sys.stdout.reconfigure(encoding="utf-8")
if len(get("base/journal")["nodes"]) != 3:
    sys.exit("Il faut 3 nœuds : python start.py --cluster")
expected = {s: key(get(s)) for s in SEARCHES}
print(f"{'':<44}{'justes':>6}{'fausses':>8}{'refusées':>9}{'médiane':>11}{'maximum':>10}")
n1, n2, n3 = "soukflow-node1", "soukflow-node2", "soukflow-node3"
ok = True


def tried(name, result):
    global ok
    ok &= bool(result)
    print(f"{name} : {'oui' if result else 'NON'}", flush=True)


cluster = open_cluster()
session = cluster.connect("soukflow")
TEST = "WHERE shop='test-panne' AND offer_id='1' AND day='2026-01-01'"  # a row of our own, deleted at the end
try:
    ok &= step("3 nœuds actifs", 8)[1:] == (0, 0)
    ok &= step("node2 coupé pendant les recherches", 20, lambda: docker("kill", n2))[1:] == (0, 0)
    session.execute(f"UPDATE price_history_by_offer SET price=123 {TEST}")
    print("Prix écrit pendant la panne : accepté par 2 nœuds sur 3", flush=True)
    tried("node2 revenu sans relancer l'application", back([n2]))
    time.sleep(20)  # the other nodes kept the missed writes ("hints") and send them now
    right, wrong, refused = step("node1 et node3 coupés : 1 nœud sur 3", 15, lambda: docker("kill", n1, n3))
    ok &= wrong == 0 and refused > 0  # one copy of three is not enough: refuse rather than risk an old price
    alone = SimpleStatement(f"SELECT price FROM price_history_by_offer {TEST}", consistency_level=ConsistencyLevel.ONE)
    row = session.execute(alone, timeout=20).one()
    tried("node2, seul, connaît le prix écrit pendant sa panne", row and row.price == 123)
finally:
    tried("Tous les nœuds revenus sans relancer l'application", back([n1, n2, n3]))
    session.execute(f"DELETE FROM price_history_by_offer {TEST}")
    cluster.shutdown()
ok &= step("3 nœuds de nouveau actifs", 8)[1:] == (0, 0)
print("Résultat :", "OK" if ok else "ÉCHEC")
sys.exit(0 if ok else 1)
