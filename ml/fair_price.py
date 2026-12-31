"""Estimate the fair price of a laptop from its specifications, then of the other products (shelf_prices.py).

    python ml/fair_price.py     -> measures the models, then writes data/fair_prices.json and Cassandra

Fair = the usual price asked in our catalogue for these specifications. It is not the true value.
Each laptop is estimated by a model that never saw its price, nor any laptop with the same
configuration: otherwise the model would only repeat what it has read.
"""
import json
import math
import pathlib
import re
import statistics
import sys

import numpy as np
from sklearn.base import clone
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.model_selection import GroupKFold
from sklearn.neighbors import KNeighborsRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = pathlib.Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "search"), str(ROOT / "db")]
from catalog import from_cassandra  # noqa: E402
from match import normalise  # noqa: E402

OUT = ROOT / "data" / "fair_prices.json"
FOLDS, REPEATS, COVERAGE = 5, 6, 0.8
BRANDS = ("msi", "asus", "lenovo", "hp", "dell", "apple")
COLUMNS = ["reconditionné", "RAM", "stockage", "disque dur HDD", "gamme du processeur", "génération du processeur",
           "gamme de la carte graphique", "génération de la carte graphique", "taille d'écran", "tactile",
           *(f"marque {b}" for b in BRANDS)]


def generation(p):
    """Written in the advert, or read from the model number (approximate), or None.

    A missing generation must not become an average one: a 2010 laptop would look like a bargain.
    """
    if p["gen"]:
        return p["gen"]
    if re.match(r"core\d|ultra|ryzen", p["cpu_family"] or ""):
        return 14  # names used since about 2023
    model = p["model"] or ""
    m = re.fullmatch(r"[tlx]\d(\d)0s?(?:yoga)?", model) if p["brand"] == "lenovo" else None
    if m:  # ThinkPad T410 -> 1st, T440 -> 4th, T480 -> 8th
        return {"9": 8}.get(m[1]) or int(m[1]) or None
    m = re.fullmatch(r"8[2-5]0g(\d)", model) if p["brand"] == "hp" else None
    if m:  # EliteBook 840 G3 -> 6th, G5 -> 8th, G8 -> 11th
        return {"1": 4, "2": 5, "3": 6, "4": 7, "5": 8, "6": 8, "7": 10, "8": 11}.get(m[1])
    m = re.fullmatch(r"[57]\d(\d)0", model) if p["brand"] == "dell" else None
    if m:  # Latitude E7440 -> 4th, E5470 -> 6th, 7480 -> 7th, 5510 -> 10th
        return {"1": 10, "2": 2, "3": 3, "4": 4, "5": 5, "7": 6, "8": 7}.get(m[1])
    return None


def usable(p):
    """Without these facts an estimate would be a guess."""
    return p["category"] == "laptop" and all(p[k] for k in ("condition", "cpu_family", "ram", "storage")) and bool(generation(p))


def row(p):
    """One laptop as numbers. NaN = not written in the advert, filled with the median."""
    gpu = re.search(r"(\d+)(\d\d)(ti)?$", p["gpu"] or "")
    return [p["condition"] == "used", math.log2(p["ram"]), math.log2(p["storage"]), p["disk"] == "hdd",
            int(p["cpu_family"][-1]), generation(p),
            int(gpu[2]) + (5 if gpu[3] else 0) if gpu else 0, int(gpu[1]) if gpu else 0, p["screen"] or np.nan,
            bool(re.search(r"tactile|touch|yoga|x360", normalise(p["name"]))), *(p["brand"] == b for b in BRANDS)]


def price(p):
    """Median of the offers, so one odd advert weighs less."""
    return statistics.median(o["price"] for o in p["offers"])


def configuration(p):
    return "-".join(str(p[k]) for k in ("condition", "cpu_family", "ram", "storage", "gpu")) + f"-{generation(p)}"


def candidates():
    fill = lambda *steps: make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), *steps)
    return {
        "Régression linéaire (Ridge)": fill(StandardScaler(), Ridge(alpha=3)),
        "5 plus proches voisins": fill(StandardScaler(), KNeighborsRegressor(5, weights="distance")),
        "Forêt aléatoire": fill(RandomForestRegressor(150, min_samples_leaf=2, random_state=0)),
        "Gradient boosting": fill(GradientBoostingRegressor(n_estimators=150, max_depth=2, learning_rate=0.07, subsample=0.8, random_state=0)),
    }


def median_by_condition(X, y, train, test):
    """The simple reference: the median price of new, or of used, laptops."""
    out = np.empty(len(test))
    for used in (0, 1):
        here = X[test, 0] == used
        if here.any():
            seen = y[train][X[train, 0] == used]
            out[here] = DummyRegressor(strategy="median").fit(seen.reshape(-1, 1), seen).predict(np.zeros((here.sum(), 1)))
    return out


def splits(X, y, groups, seed):
    return GroupKFold(FOLDS, shuffle=True, random_state=seed).split(X, y, groups)


def predict_unseen(model, X, y, groups, seed):
    """Every laptop is predicted by a model trained without its configuration."""
    out = np.empty(len(y))
    for train, test in splits(X, y, groups, seed):
        out[test] = median_by_condition(X, y, train, test) if model is None else clone(model).fit(X[train], y[train]).predict(X[test])
    return out


def errors(y, predicted):
    """Relative error in %, on real prices (the models learn the logarithm)."""
    return 100 * np.abs(np.exp(predicted - y) - 1)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    laptops = sorted(from_cassandra(("laptop",)), key=lambda p: p["id"])  # fixed order: same data, same result
    kept = sorted((p for p in laptops if usable(p)), key=lambda p: p["id"])
    X = np.array([row(p) for p in kept], dtype=float)
    y = np.log([price(p) for p in kept])  # log: 500 MAD matters more on 2,000 than on 20,000
    groups = np.array([configuration(p) for p in kept])
    used = X[:, 0] == 1
    print(f"{len(kept)} laptops usable out of {len(laptops)}, {len(set(groups))} configurations")

    models = {"Prix médian (référence)": None, **candidates()}
    unseen = {k: np.array([predict_unseen(m, X, y, groups, s) for s in range(REPEATS)]) for k, m in models.items()}
    report = {}
    print(f"\n{'error in %, unseen laptops':<32}{'median':>8}{'new':>8}{'used':>8}{'mean':>8}")
    for k, runs in unseen.items():
        e = np.array([errors(y, r) for r in runs])
        report[k] = {"median": np.median(e, axis=1).mean(), "new": np.median(e[:, ~used], axis=1).mean(),
                     "used": np.median(e[:, used], axis=1).mean(), "mean": e.mean()}
        print(f"{k:<32}" + "".join(f"{v:>8.1f}" for v in report[k].values()))
    best = min(candidates(), key=lambda k: report[k]["mean"])
    print("\nChosen (lowest mean error):", best)

    # Is the gain real or luck? Redraw the configurations 2,000 times and compare the errors.
    names_of = sorted(set(groups))
    members = [np.flatnonzero(groups == g) for g in names_of]
    mean_error = {k: np.array([errors(y, r) for r in runs]).mean(axis=0) for k, runs in unseen.items()}
    rng, gains = np.random.default_rng(0), {}
    draws = [np.concatenate([members[j] for j in rng.integers(len(members), size=len(members))]) for _ in range(2000)]
    for k in models:
        if k != best:
            d = mean_error[k] - mean_error[best]
            gains[k] = [float(v) for v in np.percentile([d[i].mean() for i in draws], (2.5, 97.5))]
            print(f"  gain over {k}: {d.mean():.1f} points, 95 % interval {gains[k][0]:.1f} to {gains[k][1]:.1f}")

    # The range contains 80 % of the errors seen on unknown laptops, separately for new and used.
    estimate = unseen[best].mean(axis=0)
    gap = y - estimate
    out = {}
    inside = []
    for i, p in enumerate(kept):
        # The laptop's own error (and those of its configuration) must not set its own range.
        others = np.abs(gap[(used == used[i]) & (groups != groups[i])])
        margin = np.quantile(others, COVERAGE)
        low, mid, high = (float(round(math.exp(estimate[i] + d * margin), -1)) for d in (-1, 0, 1))
        inside.append(abs(gap[i]) <= margin)
        out[p["id"]] = {"fair": mid, "low": low, "high": high}
    print(f"{100 * np.mean(inside):.0f} % of the prices fall in their range (target {COVERAGE:.0%})")

    final = models[best].fit(X, y)
    importance = permutation_importance(final, X, y, n_repeats=20, random_state=0, scoring="neg_mean_absolute_error").importances_mean
    ranked = sorted(zip(COLUMNS, importance / importance.clip(0).sum()), key=lambda t: -t[1])
    print("Most useful:", ", ".join(f"{k} {v:.0%}" for k, v in ranked[:6]))
    import shelf_prices
    others, shelves = shelf_prices.estimate([p for p in from_cassandra() if p["category"] != "laptop"], price)
    shelf_prices.show(shelves)
    shelves["shelves"]["laptop"] = {"products": len(kept), "error": report[best]["median"], "median_price_error": report["Prix médian (référence)"]["median"], "shown": True}
    OUT.write_text(json.dumps({"model": best, "laptops": len(kept), "configurations": len(set(groups)), "errors": report, "gain_interval": gains,
                               "coverage": float(np.mean(inside)), "importance": [[k, float(v)] for k, v in ranked], "others": shelves, "prices": {**out, **others}},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    from connection import open_cluster
    from prices import save
    cluster = open_cluster()
    print(f"{save(cluster.connect('soukflow'), {**out, **others})[0]} estimates written in Cassandra")
    cluster.shutdown()
    import summary
    summary.write()  # the error of each shelf, shown beside its estimates
    names = {p["id"]: p for p in kept}
    for title, sign in (("Cheapest for their specifications", 1), ("Most expensive for their specifications", -1)):
        print("\n" + title)
        for i in sorted(out, key=lambda i: sign * price(names[i]) / out[i]["fair"])[:6]:
            f = out[i]
            print(f"  {price(names[i]):>6.0f}  fair {f['fair']:.0f} [{f['low']:.0f} - {f['high']:.0f}]  {names[i]['name'][:95]}")


if __name__ == "__main__":
    main()
