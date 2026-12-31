"""Estimate the usual price of every product that is not a laptop, from its name and its brand.

Laptops have their own model (fair_price.py), because their adverts give comparable facts: RAM, processor...
A shirt or a cream has only a name. This model learns what the words, the brand and the quantities are worth:
"soie" adds, "lot de 3" adds, "50 ml" costs less than "200 ml".

    python ml/fair_price.py     -> runs both models and saves their estimates

Honest by construction:
- a product is estimated by a model that saw neither its price nor its twins (same name, other colour, size or shop);
- a shelf shows estimates only where the error was measured as small enough, and smaller than with the median price.
"""
import collections
import math
import pathlib
import re
import sys

import numpy as np
from scipy.sparse import csr_matrix, hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import Ridge
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "matching"))
from match import normalise  # noqa: E402

FOLDS, COVERAGE = 5, 0.8
MIN_PRODUCTS, MAX_ERROR = 40, 30  # a shelf needs enough products to be judged, and a median error of 30 % at most
COLOURS = (r"\b(?:noire?s?|blanc(?:he)?s?|bleue?s?|marine|rouges?|verte?s?|grise?s?|beiges?|roses?|jaunes?|oranges?|violette?s?|kaki|marron|brune?s?|turquoise"
           r"|bordeaux|black|white|blue|red|green|gr[ea]y|pink|claire?s?|foncee?s?|fonce|fumee?|anthracite|naturel|corail|lilas?|menthe|multicolore)\b")
NUMBER = r"(\d+(?:[.,]\d+)?)"
QUANTITIES = {"ml": NUMBER + r" ?ml\b", "litres": NUMBER + r" ?l(?:itres?)?\b", "grams": NUMBER + r" ?(?:g|gr|grammes)\b", "kilos": NUMBER + r" ?kg\b",
              "units": r"(\d+) ?(?:gelules|comprimes|capsules|sachets|pcs|pieces|places|personnes|gummies|softgels)", "centimetres": NUMBER + r" ?cm\b",
              "metres": NUMBER + r" ?m\b", "watts": r"(\d+) ?w\b", "inches": NUMBER + r' ?(?:"|pouces)', "gigabytes": r"(\d+) ?(?:go|gb)\b", "pack": r"lot de (\d+)"}


def twins(p):
    """The same text for two versions of one product: without colours, numbers and word order."""
    words = re.findall(r"[a-z]{3,}", re.sub(COLOURS, " ", normalise(p["name"])))
    return " ".join(sorted(set(words))) or p["id"]


def quantities(p):
    """Each quantity on a log scale, with a flag that says whether the name gives it."""
    text, out = normalise(p["name"]), []
    number = lambda s: float(s.replace(",", "."))
    for pattern in QUANTITIES.values():
        m = re.search(pattern, text)
        out += [math.log1p(number(m[1])) if m else 0, m is not None]
    m = re.search(NUMBER + "x" + NUMBER, text)  # 160x200: the area
    return [float(v) for v in (*out, math.log1p(number(m[1]) * number(m[2])) if m else 0, m is not None, "enfant" in text or "enfant" in (p.get("audience") or []))]


class Model:
    """Ridge on the words. It learns the gap with the median price of the shelf, on a log scale."""

    def fit(self, products, y):
        shelves = collections.defaultdict(list)
        for p, v in zip(products, y):
            shelves[p["category"]].append(v)
        self.median, self.everywhere = {c: float(np.median(v)) for c, v in shelves.items()}, float(np.median(y))
        self.words = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, token_pattern=r"[a-z0-9_]{2,}")
        self.shelf_words = TfidfVectorizer(min_df=2, token_pattern=r"\S+")  # "table" is not worth the same among sports goods and furniture
        self.scale, self.order = StandardScaler(), sorted(shelves)
        self.words.fit(map(self.text, products))
        self.shelf_words.fit(map(self.text_by_shelf, products))
        self.scale.fit([quantities(p) for p in products])
        self.ridge = Ridge(alpha=0.5, solver="sparse_cg", tol=1e-3).fit(self.matrix(products), np.asarray(y) - self.base(products))
        return self

    @staticmethod
    def text(p):
        return f"{normalise(p['name'])} brand_{(p['brand'] or 'none').replace(' ', '_')}"

    def text_by_shelf(self, p):
        return " ".join(f"{p['category']}|{w}" for w in self.text(p).split())

    def base(self, products):
        return np.array([self.median.get(p["category"], self.everywhere) for p in products])

    def matrix(self, products):
        numbers = self.scale.transform([quantities(p) for p in products])
        shelf = {c: i for i, c in enumerate(self.order)}
        width = numbers.shape[1]
        rows, columns, values = [], [], []
        for i, p in enumerate(products):  # the value of 1 cm is learned for each shelf
            if p["category"] in shelf:
                start = shelf[p["category"]] * width
                rows += [i] * width
                columns += range(start, start + width)
                values += list(numbers[i])
        by_shelf = csr_matrix((values, (rows, columns)), shape=(len(products), width * len(shelf)))
        return hstack([self.words.transform(map(self.text, products)), self.shelf_words.transform(map(self.text_by_shelf, products)), numbers * 0.1, by_shelf * 0.15]).tocsr()

    def predict(self, products):
        return self.base(products) + self.ridge.predict(self.matrix(products))


def unseen(products, y, groups):
    """(model, median): each product estimated without its price and without its twins."""
    model, median = np.empty(len(y)), np.empty(len(y))
    for train, test in GroupKFold(FOLDS, shuffle=True, random_state=0).split(y, y, groups):
        m = Model().fit([products[i] for i in train], y[train])
        hidden = [products[i] for i in test]
        model[test], median[test] = m.predict(hidden), m.base(hidden)
    return model, median


def percent(y, predicted):
    return 100 * np.abs(np.exp(predicted - y) - 1)


def gain(error, reference, groups, rng):
    """95 % interval of the gain in median error, redrawing the groups of twins: is it real or luck?"""
    members = list({g: np.flatnonzero(groups == g) for g in set(groups)}.values())
    draws = []
    for _ in range(400):
        i = np.concatenate([members[j] for j in rng.integers(len(members), size=len(members))])
        draws.append(np.median(reference[i]) - np.median(error[i]))
    return [float(v) for v in np.percentile(draws, (2.5, 97.5))]


def estimate(products, price):
    """Return (prices, report by shelf). price: function giving the price of a product."""
    products = sorted((p for p in products if price(p) > 0), key=lambda p: p["id"])
    y, shelf = np.log([price(p) for p in products]), np.array([p["category"] for p in products])
    groups = np.array([twins(p) for p in products])
    guess, median = unseen(products, y, groups)
    error, reference = percent(y, guess), percent(y, median)
    rng, report, out = np.random.default_rng(0), {}, {}
    for c in sorted(set(shelf)):
        here = np.flatnonzero(shelf == c)
        r = {"products": len(here), "error": float(np.median(error[here])), "median_price_error": float(np.median(reference[here]))}
        r["gain"] = gain(error[here], reference[here], groups[here], rng) if len(here) >= MIN_PRODUCTS else None
        r["shown"] = bool(r["gain"] and r["gain"][0] > 0 and r["error"] <= MAX_ERROR)
        report[c] = r
        if not r["shown"]:
            continue
        gap, inside = np.abs(y[here] - guess[here]), []
        for i, g in zip(here, gap):
            margin = np.quantile(gap[groups[here] != groups[i]], COVERAGE)  # its own error must not set its own range
            low, mid, high = (float(f"{math.exp(guess[i] + d * margin):.3g}") for d in (-1, 0, 1))
            inside.append(g <= margin)
            out[products[i]["id"]] = {"fair": mid, "low": low, "high": high}
        r["coverage"] = float(np.mean(inside))
    total = {"products": len(products), "error": float(np.median(error)), "median_price_error": float(np.median(reference)), "estimated": len(out),
             "error_shown": float(np.median(error[[i for i, p in enumerate(products) if p["id"] in out]])) if out else None}
    return out, {"total": total, "shelves": report}


def show(report):
    t = report["total"]
    print(f"\n{t['products']} other products: median error {t['error']:.1f} %, against {t['median_price_error']:.1f} % with the median price of the shelf")
    print(f"{t['estimated']} estimates shown" + (f", median error {t['error_shown']:.1f} %" if t["error_shown"] else ""))
    print(f"{'shelf':<18}{'products':>9}{'error':>8}{'median':>8}  shown")
    for c, r in sorted(report["shelves"].items(), key=lambda x: x[1]["error"]):
        print(f"{c:<18}{r['products']:>9}{r['error']:>8.0f}{r['median_price_error']:>8.0f}  {'yes' if r['shown'] else 'no'}")
