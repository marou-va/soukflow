"""Search in plain French or English, then rank and explain.

Usage: python search/search.py "PC portable léger pour coder, moins de 4000 DH"

1. Understand: turn the sentence into constraints and a usage.
2. Filter: budget, RAM, brand... are strict. If nothing fits, say so and show the closest.
3. Rank: a weighted score, whose parts are shown as reasons.
"""
import collections
import math
import re
import sys

from catalog import COMPUTING, from_cassandra
from match import features, normalise

USAGES = {  # words -> usage
    "gaming": r"gam(?:ing|er|es?)|jeux?|jouer|play",
    "coding": r"cod(?:er|e|ing)|program\w*|developp\w*|develop\w*|informatique|data|machine learning",
    "creation": r"montage|photo\w*|video|graphi\w*|design|3d|autocad|architect\w*",
    "office": r"bureau\w*|office|word|excel|etud\w*|student|cours|internet|naviguer|mails?|ecole|travail",
}
NEEDS = {  # usage -> (minimum RAM, comfortable RAM, needs a graphics card)
    "gaming": (16, 16, True), "coding": (8, 16, False), "creation": (16, 32, False), "office": (4, 8, False)}
# With a budget, being cheaper matters less: the buyer already said what they can pay.
WEIGHTS = {"usage": 0.40, "cpu": 0.30, "text": 0.20, "price": 0.10}
WEIGHTS_OTHER = {"rating": 0.45, "price": 0.30, "text": 0.25}  # clothes and sport: customers' marks
WEIGHTS_PHONE = {"memory": 0.6, "price": 0.4}
WEIGHTS_CHEAP = {"usage": 0.30, "cpu": 0.15, "text": 0.20, "price": 0.35}
STATES = {"used": "reconditionné", "new": "neuf"}
NUMBER = r"(\d{1,3}(?:[ .]\d{3})+|\d+)\s*(k|mille)?"


def amount(number, unit):
    return int(re.sub(r"[ .]", "", number)) * (1000 if unit else 1)


def understand(query):
    t = normalise(query)
    w = {"query": query, "min_price": None, "max_price": None}
    money = r"\s*(?:dhs?|mad|dirhams?)?"
    m = re.search(rf"(?:entre|between|de)\s+{NUMBER}{money}\s+(?:et|and|a)\s+{NUMBER}{money}", t)
    if m:
        w["min_price"], w["max_price"] = sorted((amount(m[1], m[2] or m[4]), amount(m[3], m[4])))
    else:
        m = re.search(rf"(?:moins de|sous|max(?:imum)?|jusqu'?a|budget(?: de)?|under|below|less than|up to)\s*:?\s*{NUMBER}(?!\s*(?:go|gb|pouces|\"))", t) \
            or re.search(rf"{NUMBER}\s*(?:dhs?|mad|dirhams?)\b", t)
        if m:
            w["max_price"] = amount(m[1], m[2])
    rest = t.replace(m.group(0), " ") if m else t
    f = features(rest)
    w["brand"], w["model"], w["cpu_family"], w["gpu"] = f["brand"], f["model"], f["cpu_family"], f["gpu"]
    w["ram"], w["storage"], w["disk"], w["screen"] = f["ram"], f["storage"], f["disk"], f["screen"]
    w["condition"] = "used" if f["condition"] == "used" or re.search(r"\b(used|second hand)\b", rest) \
        else "new" if re.search(r"\b(neuf|neuve|new)\b", rest) else None
    w["touch"] = bool(re.search(r"tactile|touch", rest))
    w["light"] = bool(re.search(r"leger|light|transport|compact|petit(?! prix)", rest))
    w["usage"] = next((u for u, p in USAGES.items() if re.search(rf"\b(?:{p})\b", rest)), None)
    w["cheap"] = bool(re.search(r"pas cher|moins cher|cheap|economique|petit prix", rest))
    w["category"] = "portable_monitor" if re.search(r"ecran portable|moniteur|monitor", rest) \
        else "mini_pc" if re.search(r"mini ?pc|mac mini", rest) else "laptop"
    return w


def blank(**criteria):
    """Empty criteria, filled by the form."""
    keys = ("min_price", "max_price", "brand", "model", "condition", "cpu_family", "gpu", "disk", "ram", "storage",
            "screen", "usage", "audience", "activity")
    return {"query": "", "category": "laptop", **dict.fromkeys(keys), "touch": False, "light": False, "cheap": False, **criteria}


def violations(p, w):
    """Constraints the product breaks. Unknown information is reported, not guessed."""
    out = []
    if w["max_price"] and p["price"] > w["max_price"]:
        out.append(f"dépasse le budget de {p['price'] - w['max_price']:.0f} MAD")
    if w["min_price"] and p["price"] < w["min_price"]:
        out.append("sous le prix minimum")
    for key, label in (("brand", "marque"), ("model", "modèle"), ("condition", "état"), ("cpu_family", "processeur"),
                       ("gpu", "carte graphique"), ("disk", "type de disque")):
        if w.get(key) and p.get(key) != w[key]:
            out.append(f"{label} : {STATES.get(p[key], p[key]) or 'non précisé'}")
    for key, label in (("audience", "rayon"), ("activity", "activité")):  # a product may have several
        if w.get(key) and w[key] not in (p.get(key) or []):
            out.append(f"{label} : {', '.join(p.get(key) or []) or 'non précisé'}")
    for key, label in (("ram", "RAM"), ("storage", "stockage")):  # asking 8 GB accepts 16
        if w[key] and (p[key] or 0) < w[key] * 0.9:
            out.append(f"{label} : {p[key] or 'non précisé'}")
    if w["screen"] and (not p["screen"] or abs(p["screen"] - w["screen"]) > 0.7):
        out.append(f"écran : {p['screen'] or 'non précisé'}")
    if w["touch"] and "tactile" not in normalise(p["name"]):
        out.append("tactile non précisé")
    for word in w.get("words") or []:  # typed in the form: every word must be in the name
        if word not in normalise(p["name"]):
            out.append(f"mot absent : {word}")
    if w["usage"] == "gaming" and not p["gpu"]:
        out.append("pas de carte graphique dédiée indiquée")
    return out


def cpu_score(p):
    """0 to 1, from the generation: a rough guide, not a benchmark."""
    if p["cpu"] and p["cpu"].startswith("m") and p["brand"] == "apple":
        return 0.9
    if re.match(r"ultra|core|ryzen", p["cpu_family"] or ""):
        return 1.0
    return min((p["gen"] or 4) / 14, 1) * {"i3": 0.8, "i5": 0.9}.get(p["cpu_family"], 1)


def usage_score(p, w):
    ram = p["ram"] or 0
    low, good, _ = NEEDS[w["usage"] or "office"]
    score = 0.6 * (1 if ram >= good else 0.6 if ram >= low else 0) + 0.4 * (p["disk"] == "ssd")
    if w["light"]:
        score = 0.6 * score + 0.4 * (1 if p["screen"] and p["screen"] <= 14 else 0.3 if not p["screen"] else 0)
    return score


def words(text):
    return re.findall(r"[a-z0-9]+", normalise(text))


class TextIndex:
    """TF-IDF: a word counts more when few products contain it."""

    def __init__(self, products):
        docs = [collections.Counter(words(p["name"])) for p in products]
        seen = collections.Counter(x for d in docs for x in d)
        self.idf = {x: math.log((1 + len(docs)) / (1 + n)) + 1 for x, n in seen.items()}
        self.vectors = {p["id"]: self.vector(d) for p, d in zip(products, docs)}

    def vector(self, counts):
        v = {x: n * self.idf[x] for x, n in counts.items() if x in self.idf}
        norm = math.sqrt(sum(a * a for a in v.values())) or 1
        return {x: a / norm for x, a in v.items()}

    def score(self, query, pid):
        q, d = self.vector(collections.Counter(words(query))), self.vectors[pid]
        return sum(a * d.get(x, 0) for x, a in q.items())


def rating_score(p):
    """Few reviews are pulled towards an average mark, so 5.0 from one person does not win."""
    if not p.get("rating"):
        return 0.5
    n = p["reviews"]
    return max(0, min(1, ((p["rating"] * n + 4.3 * 50) / (n + 50) - 3) / 2))


def text_only(query, products, top=5):
    """Baseline to beat: keywords, without understanding the sentence."""
    index = TextIndex(products)
    return sorted(products, key=lambda p: -index.score(query, p["id"]))[:top]


def capacity(gb):
    return "stockage non précisé" if not gb else f"{gb // 1000} To" if gb >= 1000 else f"{gb} Go"


def cpu_name(family):
    """'ryzenai9' -> 'Ryzen AI 9'"""
    m = re.fullmatch(r"(ryzen|core|ultra)(ai)?(\d)", family)
    return " ".join(x for x in (m[1].capitalize(), "AI" if m[2] else "", m[3]) if x) if m else family


def reasons(p, w):
    out = [f"{p['price']:.0f} MAD" + (f", sous ton budget de {w['max_price']}" if w["max_price"] and p["price"] <= w["max_price"] else "")]
    if p["category"] not in COMPUTING:
        if p["rating"]:
            out.append(f"noté {p['rating']}/5 par {p['reviews']} clients")
        if p["audience"]:
            out.append(f"rayon {' et '.join(p['audience'])}")
        if p["ram"] or p["storage"]:
            out.append(f"{p['ram'] or '?'} Go de RAM, {capacity(p['storage'])}")
        return out
    if p["category"] != "portable_monitor":
        out.append(f"{p['ram'] or '?'} Go de RAM, {capacity(p['storage'])} {(p['disk'] or '').upper()}".strip())
    if p["cpu_family"]:
        out.append(f"processeur {cpu_name(p['cpu_family'])}" + (f" {p['gen']}e génération" if p["gen"] else ""))
    if p["gpu"]:
        out.append(f"carte graphique {p['gpu'].upper()}")
    if w["light"]:
        out.append(f"écran {p['screen']} pouces" if p["screen"] else "taille d'écran non précisée")
    out.append(STATES.get(p["condition"], "état non précisé : à vérifier"))
    if len(p["offers"]) > 1:
        out.append(f"{len(p['offers'])} offres, jusqu'à {max(o['price'] for o in p['offers']):.0f} MAD")
    if p["in_stock"] is False:
        out.append("EN RUPTURE")
    return out


def price_verdict(p):
    """Compare the price with the usual one. 1 in 5 falls outside the range by construction."""
    f = p.get("fair")
    if not f:
        return None
    return "low" if p["price"] < f["low"] else "high" if p["price"] > f["high"] else "normal"


def search(query, products, top=5):
    """Search from a sentence."""
    return rank(understand(query), products, top)


def rank(w, products, top=None):
    """Return (criteria, exact match or not, results)."""
    pool = [p for p in products if p["category"] == w["category"]]
    if not pool:
        return w, False, []
    broken = {p["id"]: violations(p, w) for p in pool}
    # No exact match: a used Mac is closer to "new Mac" than a new Asus.
    distance = {i: sum(3 if x.startswith(("marque", "modèle", "rayon")) else 1 for x in v) for i, v in broken.items()}
    fewest = min(distance.values())
    kept = [p for p in pool if distance[p["id"]] == fewest]
    weights = WEIGHTS_CHEAP if w["cheap"] or not w["max_price"] else WEIGHTS
    index = TextIndex(pool) if words(w["query"]) else None  # nothing typed: no need to weigh every word of the shelf
    text = {p["id"]: index.score(w["query"], p["id"]) if index else 0 for p in kept}
    best_text, low, high = max(text.values()) or 1, min(p["price"] for p in kept), max(p["price"] for p in kept)
    results = []
    for p in kept:
        price = 1 - (p["price"] - low) / (high - low) if high > low else 1
        if w["category"] == "phone":
            memory = min((p["ram"] or 0) / 8, 1) / 2 + min((p["storage"] or 0) / 256, 1) / 2
            parts, weights = {"memory": memory, "price": price}, WEIGHTS_PHONE
        elif w["category"] not in COMPUTING:
            parts = {"rating": rating_score(p), "price": price, "text": text[p["id"]] / best_text}
            weights = WEIGHTS_OTHER
        else:
            parts = {"usage": usage_score(p, w), "cpu": cpu_score(p), "text": text[p["id"]] / best_text,
                     "price": price}
        score = sum(weights[k] * v for k, v in parts.items())
        results.append({"product": p, "score": round(score, 3), "parts": parts, "reasons": reasons(p, w), "broken": broken[p["id"]]})
    # Sold out products come last, whatever their score.
    results.sort(key=lambda r: (r["product"]["in_stock"] is False, -r["score"], r["product"]["price"], r["product"]["id"]))
    return w, fewest == 0, results[:top]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    w, exact, results = search(" ".join(args), from_cassandra())
    print("Compris :", {k: v for k, v in w.items() if v and k != "query"})
    if not exact:
        print("Aucun produit ne respecte tout. Voici les plus proches :")
    for i, r in enumerate(results, 1):
        print(f"\n{i}. {r['product']['name'][:90]}  [{r['product']['shop']}, score {r['score']}]")
        print("   " + " ; ".join(r["reasons"]))
        if r["broken"]:
            print("   Attention : " + " ; ".join(r["broken"]))


if __name__ == "__main__":
    main()
