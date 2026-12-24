"""Compare our search with a keyword search on fixed requests.

    python search/measure.py pool    -> data/search_to_judge.csv (top 3 of both, mixed)
    python search/measure.py score   -> precision at 3, once the file is judged
"""
import csv
import pathlib
import random
import sys

from catalog import from_files
from search import search, text_only

FILE = pathlib.Path("data/search_to_judge.csv")
QUERIES = [
    "PC portable léger pour coder, moins de 4000 DH",
    "ordinateur pour étudiant, budget 2000 dh",
    "PC gamer neuf, max 15 000 dh",
    "un thinkpad avec 16 go de ram",
    "macbook pas cher",
    "HP elitebook tactile entre 3000 et 4000 dh",
    "laptop for video editing with 32gb ram",
    "PC neuf pour programmer moins de 20000 dh",
    "dell latitude i7 pour le bureau",
    "PC avec disque SSD 512 go moins de 4500 dh",
    "écran portable pas cher",
    "petit ordinateur portable pour voyager, moins de 2500 dh",
]


def tops(query, products):
    # Both systems search the same shelf, so the comparison is about ranking.
    w, _, results = search(query, products, 3)
    shelf = [p for p in products if p["category"] == w["category"]]
    return [r["product"] for r in results], text_only(query, shelf, 3)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    products = from_files()
    if sys.argv[1:] == ["pool"]:
        if FILE.exists():
            sys.exit(f"{FILE} exists: move it first.")
        rows = []
        for n, q in enumerate(QUERIES, 1):
            found = {p["id"]: p for top in tops(q, products) for p in top}
            items = list(found.values())
            random.Random(n).shuffle(items)
            rows += [[n, q, p["id"], p["name"], p["price"], {True: "yes", False: "no"}.get(p["in_stock"], "?"), "", ""] for p in items]
        with FILE.open("w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f, delimiter=";").writerows([["query_no", "query", "id", "name", "price", "in_stock", "good (1/0)", "judged_by"], *rows])
        print(len(rows), "results to judge in", FILE)
        return
    with FILE.open(encoding="utf-8-sig", newline="") as f:
        judged = {(int(r["query_no"]), r["id"]): int(r["good (1/0)"]) for r in csv.DictReader(f, delimiter=";") if r["good (1/0)"]}
    totals = [0.0, 0.0]
    for n, q in enumerate(QUERIES, 1):
        ours, base = tops(q, products)
        missing = [p["id"] for p in ours + base if (n, p["id"]) not in judged]
        if missing:
            sys.exit(f"Not judged for request {n}: {missing}. The ranking changed: judge again.")
        # Fewer than 3 results is not hidden: we divide by what was shown.
        scores = [sum(judged[n, p["id"]] for p in top) / len(top) for top in (ours, base)]
        totals = [t + s for t, s in zip(totals, scores)]
        print(f"{scores[0]:>5.0%} {scores[1]:>5.0%}  ({len(ours)} / {len(base)} shown)  {q}")
    print(f"\nPrecision at 3 -> our search {totals[0] / len(QUERIES):.0%}, keywords only {totals[1] / len(QUERIES):.0%}")


if __name__ == "__main__":
    main()
