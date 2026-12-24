"""Choose pairs to label by hand, within and between shops.

Usage: python matching/pairs.py data/ultrapc_DAY.jsonl data/jumia_DAY.jsonl
The program's own verdicts go to another file, so they don't influence you.
"""
import collections
import csv
import itertools
import json
import pathlib
import random
import sys

from match import compare

SIZE = 80


def write(path, header, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f, delimiter=";").writerows([header, *rows])


def main(paths):
    out = pathlib.Path("data/pairs_to_label.csv")
    if out.exists():
        sys.exit(f"{out} already exists: move it first, so your labels are not lost.")
    rows = [json.loads(x) for p in paths for x in pathlib.Path(p).read_text(encoding="utf-8").splitlines()]
    pairs = [(*compare(p, q), p, q) for p, q in itertools.combinations(rows, 2) if p["category"] == q["category"]]
    print("verdicts:", dict(collections.Counter(x[0] for x in pairs)))
    between = [x for x in pairs if x[3]["shop"] != x[4]["shop"] and x[0] == "same"]
    print("same product found in two shops:", len(between))
    # Everything interesting, then the "different" pairs that look most alike.
    chosen = [x for x in pairs if x[0] != "different"]
    chosen += sorted((x for x in pairs if x[0] == "different"), key=lambda x: -x[1])[:max(0, SIZE - len(chosen))]
    random.Random(0).shuffle(chosen)
    write(out, ["pair", "label (same / variant / different)", "name_1", "name_2"],
          [[i, "", x[3]["name"], x[4]["name"]] for i, x in enumerate(chosen, 1)])
    write("data/pairs_predicted.csv", ["pair", "verdict", "text_score", "reason"],
          [[i, *x[:3]] for i, x in enumerate(chosen, 1)])
    print(f"{len(chosen)} pairs written to {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
