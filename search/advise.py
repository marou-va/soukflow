"""Help to choose: counts beside each filter, ways out of an empty search, three picks, a better product for less.

Every sentence shown is computed from the catalogue: no text is generated.
"""
import collections
import math
import re

from catalog import COMPUTING
from search import NEEDS, TextIndex, capacity, cpu_name, price_verdict, violations

DISK = {120: 128, 240: 256, 250: 256, 500: 512}
AT_LEAST = {"ram", "storage"}
KEEP = {"query", "category", "words"}


def fits(p, w):
    return not violations(p, w) and not (w.get("available") and p["in_stock"] is False)


def facets(w, shelf, fields):
    """For each choice: how many products if it is clicked, the other filters staying the same."""
    out = {}
    for f in fields:
        base = [p for p in shelf if fits(p, {**w, f: None})]
        if f == "usage":
            out[f] = {u: sum(fits(p, {**w, f: u}) for p in base) for u in NEEDS}
            continue
        if f not in AT_LEAST and f != "screen":  # one pass: a shelf may have hundreds of brands
            seen = collections.Counter(v for p in base for v in (set(p[f]) if isinstance(p[f], list) else [p[f]]) if v)
            out[f] = {str(v): seen[v] for p in shelf for v in (p[f] if isinstance(p[f], list) else [p[f]]) if v}
            continue
        count = {}
        values = {DISK.get(v, v) for p in shelf for v in (p[f] if isinstance(p[f], list) else [p[f]]) if v}
        for v in values:
            count[str(v)] = sum((p[f] or 0) >= v * 0.9 if f in AT_LEAST else bool(p[f]) and abs(p[f] - v) <= 0.7 for p in base)
        out[f] = count
    return out


def histogram(w, shelf, bins=24):
    """Number of products by price, on a log scale: half the laptops cost under 5 000 MAD, the dearest 58 000."""
    low, high = math.log(min(p["price"] for p in shelf)), math.log(max(p["price"] for p in shelf) + 1)
    count = [0] * bins
    for p in shelf:
        if fits(p, {**w, "min_price": None, "max_price": None}):
            count[min(bins - 1, int((math.log(p["price"]) - low) / (high - low) * bins))] += 1
    return {"counts": count, "edges": [round(math.exp(low + (high - low) * i / bins)) for i in range(bins + 1)]}


def ways_out(w, shelf):
    """Nothing fits: which single change gives results?"""
    out = []
    if w["max_price"]:
        prices = [p["price"] for p in shelf if fits(p, {**w, "max_price": None}) and p["price"] > w["max_price"]]
        if prices:
            budget = math.ceil(min(prices) / 50) * 50
            out.append({"key": "max_price", "value": budget, "count": sum(x <= budget for x in prices)})
    for k, v in w.items():
        if k in KEEP | {"max_price", "cheap"} or not v:
            continue
        n = sum(fits(p, {**w, k: None}) for p in shelf)
        if n:
            out.append({"key": k, "value": None, "count": n})
    if w.get("words"):
        n = sum(fits(p, {**w, "words": None}) for p in shelf)
        if n:
            out.append({"key": "text", "value": None, "count": n})
    return sorted(out, key=lambda x: (x["key"] != "max_price", -x["count"]))[:3]


def money(n):
    return f"{n:,.0f} MAD".replace(",", "\u202f")


def under(p):
    """How far below the usual price, in %."""
    return round(100 * (1 - p["price"] / p["fair"]["fair"])) if p.get("fair") else 0


def picks(w, results):
    """Up to three different products, each the best on ONE stated criterion."""
    pool = [r["product"] for r in results if r["product"]["in_stock"] is not False]
    if len(pool) < 4:
        return []
    out = []

    def add(label, p, why):
        if p and p["id"] not in [x["product"]["id"] for x in out]:
            out.append({"label": label, "product": p, "why": why})

    category = pool[0]["category"]
    if category == "laptop":
        need = w["usage"] or "office"
        low, good, _ = NEEDS[need]
        p = pool[0]
        why = [f"{p['ram']} Go de RAM" + (", confortable" if p["ram"] >= good else ", suffisant") if p["ram"] and p["ram"] >= low else None,
               f"processeur {cpu_name(p['cpu_family'])}" + (f" de {p['gen']}e génération" if p["gen"] else "") if p["cpu_family"] else None,
               f"{money(w['max_price'] - p['price'])} sous ton budget" if w["max_price"] and w["max_price"] - p["price"] >= 50 else None]
        add("Meilleur équilibre", p, why)
        half = pool[:max(3, len(pool) // 2)]  # a low price on a weak match is not a good deal
        deals = [p for p in half if under(p) >= 10 and p["id"] != pool[0]["id"] and (p["gen"] or 0) >= 8]
        if deals:
            p = max(deals, key=under)
            add("Bonne affaire à vérifier", p, [f"{under(p)} % sous le prix habituel estimé", "lis bien l’état et la garantie"])
        fine = [p for p in pool if (p["ram"] or 0) >= max(8, low) and p["disk"] == "ssd" and (p["gen"] or 0) >= 8]
        if fine:
            p = min(fine, key=lambda p: p["price"])
            add("Le moins cher sans gros défaut", p, [f"au moins {max(8, low)} Go de RAM, SSD et processeur de 8e génération ou plus"])
    elif category in ("phone", "tablet"):
        add("Meilleur équilibre", pool[0], [f"{pool[0]['ram']} Go de RAM" if pool[0]["ram"] else None, capacity(pool[0]["storage"]) + " de stockage" if pool[0]["storage"] else None])
        fine = [p for p in pool if (p["ram"] or 0) >= 6 and (p["storage"] or 0) >= 128]
        if fine:
            add("Le moins cher à l’aise", min(fine, key=lambda p: p["price"]), ["au moins 6 Go de RAM et 128 Go de stockage"])
        big = [p for p in pool if (p["storage"] or 0) >= 256]
        if big:
            add("Beaucoup de place", min(big, key=lambda p: p["price"]), ["le moins cher avec 256 Go ou plus"])
    elif category not in COMPUTING:
        rated = [p for p in pool if p["rating"]]
        if len(rated) < 4:
            return []
        say = lambda p: f"{p['rating']:g} / 5 selon {p['reviews']} avis".replace(".", ",")
        add("Meilleur équilibre", rated[0], [say(rated[0]), "bonne note et prix contenu"])
        liked = [p for p in rated if p["rating"] >= 4.5]
        if liked:
            p = max(liked, key=lambda p: p["reviews"])
            add("Le plus approuvé", p, [say(p), "le plus d’avis parmi les mieux notés"])
        cheap = [p for p in rated if p["rating"] >= 4.3 and p["reviews"] >= 20]
        if cheap:
            p = min(cheap, key=lambda p: p["price"])
            add("Petit prix bien noté", p, [say(p), "le moins cher noté 4,3 ou plus"])
    return [{**x, "why": [y for y in x["why"] if y]} for x in out] if len(out) > 1 else []


def cpu_rank(p):
    """(family, level): i5 and i7 compare; an i5 and a Ryzen 5 do not."""
    m = re.fullmatch(r"([a-z]+?)(?:ai)?(\d)", p["cpu_family"] or "")
    return (m[1], int(m[2])) if m else None


def gpu_rank(name):
    """rtx4060 -> ('rtx', 40, 60)"""
    m = re.match(r"([a-z]+)(\d+)(\d\d)", name or "")
    return (m[1], int(m[2]), int(m[3])) if m else None


def at_least_as_good(a, b):
    """Is laptop a as good as b on every point we know? Unknown means no."""
    x, y = cpu_rank(a), cpu_rank(b)
    if not x or not y or x[0] != y[0] or x[1] < y[1] or not a["gen"] or not b["gen"] or a["gen"] < b["gen"]:
        return False
    if any(not a[k] or not b[k] or a[k] < b[k] for k in ("ram", "storage")) or b["disk"] == "ssd" and a["disk"] != "ssd":
        return False
    if b["gpu"]:
        g, h = gpu_rank(a["gpu"]), gpu_rank(b["gpu"])
        if not g or not h or g[0] != h[0] or g[1] < h[1] or g[2] < h[2]:
            return False
    if a["screen"] and b["screen"] and abs(a["screen"] - b["screen"]) > 1.2:
        return False
    return a["condition"] == b["condition"] and a["condition"] is not None


def better(p, shelf):
    """Cheaper by 3 % or more, and not worse on what the adverts say."""
    cheaper = [q for q in shelf if q["id"] != p["id"] and q["price"] <= p["price"] * 0.97 and q["in_stock"] is not False]
    if p["category"] == "laptop":
        found = [q for q in cheaper if at_least_as_good(q, p)]
    elif p["category"] in ("phone", "tablet"):
        found = [q for q in cheaper if p["ram"] and p["storage"] and q["brand"] == p["brand"] and (q["ram"] or 0) >= p["ram"] and (q["storage"] or 0) >= p["storage"]]
    elif p["category"] in COMPUTING or not p["rating"] or not p["activity"]:
        found = []
    else:  # same people, same activity, same first word: a mitten is not a glove
        first = lambda q: q["name"].lower().split()[0]
        found = [q for q in cheaper if q["rating"] and q["rating"] >= p["rating"] and q["reviews"] >= 50 and first(q) == first(p)
                 and set(p["audience"]) <= set(q["audience"]) and set(p["activity"]) & set(q["activity"])]
    return sorted(found, key=lambda q: q["price"])[:3]


def similar(p, shelf, n=4):
    """Content-based recommendation: cosine between TF-IDF vectors of the names, at a comparable price."""
    index = TextIndex(shelf)
    near = [q for q in shelf if q["id"] != p["id"] and 0.6 <= q["price"] / p["price"] <= 1.6 and q["in_stock"] is not False]
    a = index.vectors[p["id"]]
    cosine = lambda q: sum(x * index.vectors[q["id"]].get(word, 0) for word, x in a.items())
    return sorted(near, key=lambda q: (-cosine(q), q["price"], q["id"]))[:n]


def pros_cons(p, shelf):
    """What stands out, against the other products of the same shelf."""
    good, bad = [], []
    verdict = price_verdict(p)
    if verdict == "low":
        good.append(f"Prix {under(p)} % sous l’estimation du modèle")
    if verdict == "high":
        bad.append(f"Prix {-under(p)} % au-dessus de l’estimation du modèle")
    if p["category"] == "laptop":
        if p["ram"]:
            (good if p["ram"] >= 16 else bad if p["ram"] < 8 else []).append(f"{p['ram']} Go de RAM" + (" : à l’aise pour plusieurs années" if p["ram"] >= 16 else " : vite limité"))
        if p["gen"] and p["gen"] < 8 and re.match(r"i\d", p["cpu_family"] or ""):
            bad.append(f"Processeur Intel de {p['gen']}e génération : Windows 11 n’est pas officiellement pris en charge avant la 8e")
        if p["disk"] == "hdd":
            bad.append("Disque dur classique : démarrage lent")
        if p["condition"] == "used":
            bad.append("Reconditionné : demande l’état de la batterie et la garantie")
        if p["condition"] is None:
            bad.append("L’annonce ne dit pas si le PC est neuf")
        missing = [n for n, k in (("RAM", "ram"), ("stockage", "storage"), ("processeur", "cpu_family"), ("taille d’écran", "screen")) if not p[k]]
        if missing:
            bad.append("Non précisé : " + ", ".join(missing))
    elif p.get("rating"):
        rates = sorted(q["rating"] for q in shelf if q.get("rating"))
        middle = rates[len(rates) // 2]
        if p["reviews"] < 20:
            bad.append(f"Seulement {p['reviews']} avis : la note est peu sûre")
        elif p["rating"] > middle:
            good.append("Mieux noté que la plupart du rayon")
        elif p["rating"] < 4:
            bad.append("Note plus basse que la plupart du rayon")
    if len({o["shop"] for o in p["offers"]}) > 1:
        good.append("Vendu par plusieurs boutiques : compare avant d’acheter")
    if p["in_stock"] is False:
        bad.append("En rupture de stock")
    return good, bad
