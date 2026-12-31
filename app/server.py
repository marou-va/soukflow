"""Search form in the browser. Standard library only: nothing to install.

Usage: python start.py (starts Cassandra too), or python app/server.py if Cassandra already runs.
Every search, product sheet and count is read from Cassandra at that moment.
"""
import collections
import http.server
import json
import pathlib
import re
import sys
import threading
import time
import urllib.parse

ROOT = pathlib.Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "search"), str(ROOT / "db")]
import explore  # noqa: E402
from live import DOWN  # noqa: E402
from catalog import COMPUTING  # noqa: E402
from match import normalise  # noqa: E402
from advise import better, facets, histogram, picks, pros_cons, similar, ways_out  # noqa: E402
from search import NEEDS, blank, capacity, cpu_name, price_verdict, rank  # noqa: E402
from understand import Reader  # noqa: E402

GROUPS = {
    "Informatique et téléphones": {"laptop": "PC portables", "phone": "Téléphones", "tablet": "Tablettes", "headphones": "Écouteurs", "watch": "Montres",
                                   "speaker": "Enceintes", "powerbank": "Batteries externes", "tv": "Télévisions", "games": "Jeux vidéo",
                                   "portable_monitor": "Écrans portables", "mini_pc": "Mini PC", "desktop": "PC de bureau", "monitor": "Écrans", "disk": "Disques et clés USB", "keyboard": "Claviers", "mouse": "Souris",
                                   "mousepad": "Tapis de souris", "camera": "Webcams et micros", "peripheral": "Accessoires PC"},
    "Composants PC": {"graphics": "Cartes graphiques", "processor": "Processeurs", "motherboard": "Cartes mères", "memory": "Mémoire RAM", "psu": "Alimentations",
                      "case": "Boîtiers", "cooling": "Refroidissement", "component": "Autres composants"},
    "Vêtements": {"jacket": "Vestes", "sweater": "Pulls et polaires", "pants": "Pantalons et leggings", "tshirt": "T-shirts et maillots", "shorts": "Shorts", "hat": "Bonnets et casquettes", "gloves": "Gants",
                  "socks": "Chaussettes", "swimwear": "Maillots de bain", "underwear": "Sous-vêtements", "fashion": "Autres vêtements"},
    "Chaussures et sacs": {"shoes": "Chaussures", "backpack": "Sacs", "sunglasses": "Lunettes de soleil"},
    "Sport et plein air": {"bike": "Vélos", "scooter": "Trottinettes", "fitness": "Fitness", "tent": "Tentes", "sleeping": "Couchage", "ball": "Ballons",
                           "bottle": "Gourdes", "racket": "Raquettes", "skate": "Rollers et skate", "camping": "Camping", "nutrition": "Nutrition", "sport": "Autres sports"},
    "Maison et famille": {"sofa": "Canapés et fauteuils", "chair": "Chaises", "table": "Tables et bureaux", "storage": "Rangements", "bed": "Lits et matelas",
                          "bedding": "Textiles", "light": "Luminaires", "kitchen": "Cuisine", "appliance": "Électroménager", "home": "Décoration et maison", "baby": "Bébé", "toy": "Jouets"},
    "Beauté et santé": {"face": "Visage", "sun": "Solaire", "body": "Corps et hygiène", "makeup": "Maquillage", "hair": "Cheveux", "dental": "Dents", "supplement": "Compléments alimentaires",
                        "medical": "Petit matériel de santé", "beauty": "Autre beauté"}}
GROUP = {c: g for g, cs in GROUPS.items() for c in cs}
LABELS = {c: label for group in GROUPS.values() for c, label in group.items()}
COMPUTER = ("usage", "condition", "brand", "ram", "storage", "screen", "cpu_family", "gpu")
FIELDS = {"laptop": COMPUTER, "mini_pc": ("brand", "ram", "storage"), "portable_monitor": ("brand", "screen"),
          "phone": ("brand", "ram", "storage"), "tablet": ("brand", "ram", "storage")}
OTHER = ("audience", "activity", "brand")
NUMBERS, FLAGS = {"min_price", "max_price", "ram", "storage", "screen"}, {"light", "touch", "cheap", "available"}
PAGE = 12
PAGES = {"/": "index.html", "/base": "base.html"}
SORTS = {"best": None, "cheap": lambda r: r["product"]["price"], "dear": lambda r: -r["product"]["price"],
         "deal": lambda r: r["product"]["price"] / r["product"]["fair"]["fair"] if r["product"]["fair"] else 9,
         "rating": lambda r: -(r["product"].get("rating") or 0)}


def options(products):
    """The choices of the form come from the catalogue, so no choice is empty."""
    out = {}
    for c in LABELS:
        shelf = [p for p in products if p["category"] == c]
        if not shelf:
            continue
        fields = {}
        for f in FIELDS.get(c, OTHER):
            if f == "usage":
                fields[f] = [[u, None] for u in NEEDS]
                continue
            count = collections.Counter(v for p in shelf for v in (p[f] if isinstance(p[f], list) else [p[f]]) if v)
            if f == "storage":  # 250 and 256 GB are the same choice
                count = collections.Counter(x for v, n in count.items() for x in [{120: 128, 250: 256, 500: 512}.get(v, v)] * n)
            order = sorted(count) if f in NUMBERS else [v for v, _ in count.most_common()]
            fields[f] = [[v, count[v]] for v in order]
        out[c] = {"label": LABELS[c], "group": GROUP[c], "count": len(shelf), "fields": fields,
                  "prices": [min(p["price"] for p in shelf), max(p["price"] for p in shelf)]}
    return out


def criteria(params):
    """Turn the form into search criteria. A wrong value raises ValueError."""
    w = blank()
    for k, v in params.items():
        if not v:
            continue
        if k in ("sort", "page"):
            continue
        if k == "text":
            w["query"] = v[:100]
            w["words"] = normalise(w["query"]).split()
        elif k in FLAGS:
            w[k] = v == "1"
        elif k in NUMBERS:
            w[k] = float(v) if k == "screen" else int(v)
            if not 0 <= w[k] < 10**7:
                raise ValueError(k)
        elif k in w and k != "query":
            w[k] = v
        else:
            raise ValueError(k)
    if w["category"] not in LABELS or w["usage"] and w["usage"] not in NEEDS:
        raise ValueError("category or usage")
    return w


def title(p):
    """A short name: adverts repeat the specifications and write in capitals."""
    if p["category"] not in COMPUTING:
        return p["name"]
    t = re.sub(r"(?i)\b(renewed|pc portable gamer|(pc|ordinateur) portable|ordinateur|notebook|ultraportable|ultrabook|ultra-fin|hewlett packard|hb|pc)\b", " ", p["name"])
    t = re.sub(r"\s+", " ", re.sub(r"[®™]", "", t)).strip(" -–:/,").replace(" ,", "")
    cut = re.search(r"(?i)[\s\-–/(,|:]+(intel|amd|qualcomm|snapdragon|core\b|cor i|ryzen|ultra \d|i[3579]\b|m\d\b|ram\b|\d+ ?(go|gb|g|to|tb)\b|\d+ ?[eéè]me|ecran|écran|\d{5}[uh]?\b|\d\d([.,]\d)?[ -]*([\"”″]|pouces|inch)|remis|garantie|disk)", t)
    short = (t[:cut.start()] if cut else t).strip(" -–:/,(+")
    if len(short) < 4 or normalise(short) == p["brand"]:
        short = t[:60]
    if p["brand"] and p["brand"] not in normalise(short):
        short = f"{p['brand']} {short}"
    nice = {"hp": "HP", "msi": "MSI", "asus": "ASUS", "thinkpad": "ThinkPad", "elitebook": "EliteBook", "probook": "ProBook",
            "macbook": "MacBook", "ideapad": "IdeaPad", "lenovo": "Lenovo", "dell": "Dell", "apple": "Apple", "latitude": "Latitude",
            "acer": "Acer", "yoga": "Yoga", "gigabyte": "Gigabyte", "fujitsu": "Fujitsu", "core": "Core"}
    out = []
    for word in re.split(r"[\s]+|(?<=[a-zA-Z]{4})-(?=[a-zA-Z])", short):
        word = nice.get(word.lower(), word)
        if not out or out[-1].lower() != word.lower():  # "Msi MSI" -> "MSI"
            out.append(word)
    return " ".join(out)


def facts(p):
    """Label and value, for the card and for the comparison table."""
    size = lambda gb: capacity(gb) if gb else None
    disk = (p["disk"] or "").upper()
    out = [("État", {"new": "Neuf", "used": "Reconditionné"}.get(p["condition"], "Non précisé") if p["category"] == "laptop" else None),
           ("Processeur", p["cpu_family"] and cpu_name(p["cpu_family"]) + (f" {p['gen']}e gén." if p["gen"] else "")),
           ("RAM", p["ram"] and f"{p['ram']} Go"), ("Stockage", p["storage"] and f"{size(p['storage'])} {disk}".strip()),
           ("Carte graphique", p["gpu"] and re.sub(r"^(rtx|gtx|rx)(\d+)(ti)?$", lambda m: f"{m[1].upper()} {m[2]}" + (" Ti" if m[3] else ""), p["gpu"])),
           ("Écran", p["screen"] and f"{p['screen']:g} pouces".replace(".", ",")),
           ("Pour", ", ".join(p.get("audience") or [])), ("Activité", ", ".join(p.get("activity") or []))]
    return [[k, v] for k, v in out if v]


def card(p, broken=()):
    return {"id": p["id"], "title": title(p), "name": p["name"], "facts": facts(p), "broken": list(broken),
            "rating": p.get("rating"), "reviews": p.get("reviews"), "fair": p["fair"], "verdict": price_verdict(p), "laptop": p["category"] == "laptop",
            "ram": p["ram"], "storage": p["storage"], "gen": p["gen"],
            "offers": [{k: o[k] for k in ("shop", "price", "in_stock", "url")} for o in p["offers"]]}


def detail(pid, products):
    p = next((p for p in products if p["id"] == pid), None)
    if not p:
        raise ValueError("produit inconnu")
    shelf = [q for q in products if q["category"] == p["category"]]
    good, bad = pros_cons(p, shelf)
    best = better(p, shelf)
    known = {q["id"] for q in best}
    return {**card(p), "category": p["category"], "good": good, "bad": bad, "better": [card(q) for q in best],
            "similar": [card(q) for q in similar(p, shelf) if q["id"] not in known]}


def answer(params, products):
    sort, page = params.get("sort") or "best", int(params.get("page") or 1)
    if sort not in SORTS or not 1 <= page <= 1000:
        raise ValueError("sort or page")
    w, exact, results = rank(criteria(params), products)
    if w.get("available"):
        results = [r for r in results if r["product"]["in_stock"] is not False]
    ranked = list(results)
    if SORTS[sort]:  # stable: equal prices keep the order of relevance
        results.sort(key=SORTS[sort])
    shown = results[(page - 1) * PAGE:page * PAGE]
    help_ = {}
    if page == 1:  # the next pages only need the products
        shelf = [p for p in products if p["category"] == w["category"]]
        if shelf:
            help_ = {"facets": facets(w, shelf, FIELDS.get(w["category"], OTHER)), "prices": histogram(w, shelf),
                     "ways_out": ways_out(w, shelf) if not exact or not results else [],
                     "picks": [{"label": x["label"], "why": x["why"], **card(x["product"])} for x in picks(w, ranked)] if exact else []}
    return {"exact": exact, "total": len(results), "more": page * PAGE < len(results), **help_,
            "results": [card(r["product"], r["broken"]) for r in shown]}


def handler(store):
    """store: db/live.py, which reads Cassandra at every call. The tests give a small one."""
    known, preparing = {"reader": None}, threading.Lock()  # words of the catalogue, to understand sentences; never used to answer

    def reader():
        with preparing:
            if not known["reader"]:
                known["reader"] = Reader(store.everything())
            return known["reader"]

    def reply(path, params):
        if path == "/api/options":
            shelves = store.summary()
            return {"total": sum(s["count"] for s in shelves.values()), "day": "/".join(reversed(store.day.split("-"))),
                    "categories": {c: {"label": LABELS[c], "group": GROUP[c], **shelves[c]} for c in LABELS if c in shelves}}
        if path == "/api/search":
            category = params.get("category", "laptop")
            return answer(params, store.shelf(category) if category in LABELS else [])
        if path == "/api/understand":
            return reader().read(params.get("q", ""), params.get("category"))
        if path == "/api/product":
            category = store.category(params.get("id") or "-")
            return detail(params.get("id"), store.shelf(category) if category else [])
        if path == "/api/base":
            return {**explore.schema(store.session), "nodes": store.nodes()}
        if path == "/api/base/partitions":
            return explore.partitions(store.session, params.get("table"))
        if path == "/api/base/rows":
            return explore.rows(store.session, params.pop("table", None), params)
        if path == "/api/base/select":
            return explore.select(store.session, params.get("q", ""))
        if path == "/api/base/journal":
            nodes = store.nodes()
            with store.lock:
                return {"journal": list(store.journal), "nodes": nodes}
        return None

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            status, kind = 200, "application/json"
            if url.path in PAGES:
                body, kind = (ROOT / "app" / PAGES[url.path]).read_bytes(), "text/html"
            else:
                start = time.perf_counter()
                try:
                    body = reply(url.path, dict(urllib.parse.parse_qsl(url.query)))
                    if body is None:
                        status, body = 404, {"error": "Page inconnue"}
                    elif url.path in ("/api/search", "/api/product"):
                        body["read"] = {"at": time.strftime("%H:%M:%S"), "ms": round(1000 * (time.perf_counter() - start))}
                except ValueError as e:
                    status, body = 400, {"error": f"Valeur incorrecte : {e}"}
                except DOWN as e:  # no copy of the data takes over: without Cassandra there is no answer
                    print("Cassandra:", type(e).__name__, str(e)[:200], flush=True)
                    status, body = 503, {"error": "Cassandra ne répond pas. Nouvel essai automatique"}
                except Exception as e:  # a bug must give a message, not a cut connection
                    print("Erreur:", type(e).__name__, str(e)[:300], flush=True)
                    status, body = 500, {"error": "Erreur interne. Le détail est dans la fenêtre de l’application"}
            body = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass
    Handler.reader = staticmethod(reader)
    return Handler


def prepare(reader):
    """Read the words of the catalogue ahead, so that the first sentence does not wait."""
    try:
        reader()
    except DOWN:
        pass  # done at the first sentence


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    from live import Live
    from connection import answers
    if answers(8000):  # Windows would let two servers share the port, and the old one could answer
        sys.exit("Le port 8000 est déjà utilisé : SoukFlow tourne déjà, ou un autre programme l'occupe.")
    store = Live()
    try:
        n = sum(s["count"] for s in store.summary().values())
        if not n:
            sys.exit("Cassandra est vide. Lance : python collector/listings.py puis python db/reload.py (voir README.md)")
        print(f"{n} produits dans Cassandra, lus en direct à chaque recherche.")
    except DOWN:  # start anyway: the page waits and works as soon as Cassandra answers
        print("Cassandra ne répond pas encore. Si elle est arrêtée : python start.py")
    print("Boutique : http://localhost:8000\nBase de données : http://localhost:8000/base\nCtrl+C pour arrêter", flush=True)
    site = handler(store)
    threading.Thread(target=prepare, args=(site.reader,), daemon=True).start()
    http.server.ThreadingHTTPServer(("127.0.0.1", 8000), site).serve_forever()


if __name__ == "__main__":
    main()
