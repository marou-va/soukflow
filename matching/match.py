"""Decide whether two offers are the same product.

1. Same barcode or manufacturer reference -> same.
2. A clear conflict (condition, brand, model, CPU, RAM, storage...) -> different.
3. Used products rarely have a reference: same model + same configuration -> same.
4. Same specs but different references -> variant (e.g. with or without Windows).
5. Not enough information -> to_check, for a human.
"""
import collections
import math
import functools
import re
import unicodedata

BRANDS = "apple msi lenovo hp dell asus acer xtrmlab samsung huawei microsoft toshiba fujitsu gigabyte".split()
DISKS = {120, 128, 160, 180, 240, 250, 256, 320, 480, 500, 512, 1000, 1024, 2000, 2048, 4000}  # else a typing error: "5256SSD"
RAM = {2, 4, 6, 8, 12, 16, 18, 24, 32, 36, 48, 64, 96}
# Sellers often leave the brand out: the product line gives it away.
LINES = [(r"thinkpad|ideapad|legion|\bloq\b", "lenovo"), (r"vivobook|zenbook|expertbook|\brog\b", "asus"), (r"elitebook|probook|pavill?i?on|elite x2|zbook|\b8[2-4]0 g\d", "hp"),
         (r"latitude|inspiron|\be[57]\d{3}\b", "dell"), (r"lifebook", "fujitsu"), (r"\bmac(book)?\b", "apple")]
MODELS = [r"\b(\d{2}[a-z]{3}\d{1,2}[a-z]?)\b", r"\b(x1 (?:yoga|carbon))\b", r"\b(x360 g\d+)\b", r"\b(elite x2)\b", r"\b((?:elitebook|probook)? ?\d{3} g\d+)\b",
          r"\b(e?[57]\d{3})\b(?! ?(?:u|h|g|mah))", r"\b([tlxep]\d{2,3}s?(?: yoga)?)\b",
          r"\b(macbook (?:air|pro)|mac mini)\b", r"\b(e\d{3})\b", r"\b((?:elitebook|probook) \d{3})\b"]
# A reference names one exact product. "16go-512go" looks like one but is not.
REFS = [r"\b[a-z0-9]{4,8}-\d{3,4}(?!g[bo]|t[bo]|hz)[a-z]{2,5}\b", r"\b15-[a-z]{2}\d{3}[a-z]{2}\b",
        r"\b[a-z]{1,3}\d{3,4}[a-z]{1,4}-[a-z]{1,2}\d{3,4}[a-z]{0,2}\b", r"\b8[0-3][a-z0-9]{2}[a-z0-9]{4}[a-z]{2}\b", r"\b[a-z]\d{3}[a-z]\d{1,2}\b", r"\bmp\d{3}\b"]


@functools.lru_cache(200_000)  # the same names come back at every search
def normalise(name):
    name = re.sub("[”″]", '"', name)  # first: NFKD would cut ″ into two signs
    t = "".join(c for c in unicodedata.normalize("NFKD", name.lower()) if not unicodedata.combining(c))
    return re.sub(r"[”″]|''", '"', re.sub(r"[‐-—]", "-", t)).replace("®", "")


SAME = {"black": "noir", "noire": "noir", "white": "blanc", "blanche": "blanc", "red": "rouge", "blue": "bleu", "pink": "rose", "grey": "gris", "gray": "gris",
        "shampooing": "shampoing", "gelule": "caps", "capsule": "caps", "gel": "gel", "comprime": "cp", "comp": "cp", "cpr": "cp", "gr": "g", "gb": "go", "tb": "to", "wireless": "sansfil"}
SMALL_WORDS = set("a au aux avec d de des du en et for l la le les ou par pour the un une with sans-fil prix maroc nouveau new boite flacon tube".split())


def name_key(name):
    """The same words and the same quantities, in any order: the same product. None when the name says too little.

    Strict on purpose. A missed match only hides an offer; a wrong one compares two different products.
    """
    t = re.sub(r"(\d),(\d)", r"\1.\2", normalise(name).replace("sans fil", "wireless"))
    t = re.sub(r"(\d+(?:\.\d+)?) ?(ml|l|g|gr|mg|kg|cm|mm|m|w|go|gb|to|tb|hz|mhz|ui|iu)\b", lambda m: f" {m[1]}{SAME.get(m[2], m[2])} ", t)
    t = re.sub(r"(\d) ?(gelules?|capsules?|comprimes?|sachets?|pieces?)\b", r"\1 \2", t)
    words = set()
    for w in re.findall(r"[a-z0-9.+%]+", t):
        w = w.strip(".")
        w = w[:-1] if len(w) > 3 and w.endswith("s") and w.isalpha() else w
        if w and w not in SMALL_WORDS:
            words.add(SAME.get(w, w))
    if len(words) < 3 or not any(c.isdigit() for w in words for c in w):
        return None
    return " ".join(sorted(words))


def features(name):
    raw = normalise(name)
    f = {"condition": "used" if re.search(r"recondition|\ba neuf\b|renewed|refurb|occasion|comme neuf", raw) else "new"}
    f["refs"] = {x for p in REFS for x in re.findall(p, raw)}
    t = re.sub(r"\s+", " ", re.sub(r"[-/|+(),]", " ", re.sub(r"(\d),(\d)", r"\1.\2", raw)))

    f["brand"] = next((b for b in BRANDS if re.search(rf"\b{b}\b", t)), None)
    f["brand"] = f["brand"] or next((b for p, b in LINES if re.search(p, t)), None)
    f["model"] = None
    if f["brand"] in ("lenovo", "hp", "dell", "fujitsu", "apple"):
        m = next((m for m in (re.search(p, t) for p in MODELS) if m), None)
        if m:
            f["model"] = re.sub(r"elitebook|probook|\s", "", m.group(1))
            if f["brand"] == "dell":
                f["model"] = f["model"].lstrip("e")

    gpu = re.search(r"\b(rtx|gtx|rx) ?(\d{3,4}) ?(ti)?\b(?: \d+ ?g[ob]?\b)?", t)
    f["gpu"] = "".join(x or "" for x in gpu.groups()) if gpu else None
    if gpu:
        t = t.replace(gpu.group(0), " ")  # else its memory looks like RAM

    t = re.sub(r"\bryaen\b", "ryzen", re.sub(r"\bu([579])\b", r"ultra \1", re.sub(r"\br([3579])\b", r"ryzen \1", t)))  # "R5", "U7": how some sellers write it
    f["cpu"] = f["cpu_family"] = f["gen"] = None
    for p in (r"\b(i[3579])\b", r"\b(ultra ?[579])\b(?: (\d{3}[a-z]{0,2})\b)?",
              r"\b(ryzen (?:ai )?[3579])\b(?: (\d{3,4}[a-z]{0,2})\b)?",
              r"\b(core [3579])\b(?: (\d{3}[a-z])\b)?", r"\b(m\d)\b(?: (pro|max|ultra)\b)?"):
        m = re.search(p, t)
        if m:
            f["cpu_family"] = m.group(1).replace(" ", "")
            if m.lastindex > 1:
                f["cpu"] = f["cpu_family"] + m.group(2)
            elif m.group(1).startswith("m") and f["brand"] == "apple":
                f["cpu"] = f["cpu_family"]
            break
    if f["cpu_family"] and f["cpu_family"].startswith("i"):
        n = re.search(r"\b(1[0-4]\d{3}(?:hx|[uhp])|1[0-4]\d{2}[up]|1[0-4]\d{2}g\d|[2-9]\d{3}(?:hq|[uhm]))\b", t)
        if n:
            f["cpu"] = f["cpu_family"] + n.group(1)
            digits = re.match(r"\d+", n.group(1)).group()
            f["gen"] = int(digits[:2] if digits[0] == "1" else digits[0])
        else:
            g = re.search(r"\b(\d{1,2}) ?(?:eme|e|th) ?gen", t) or re.search(r"\bi[3579] (\d{1,2}) ?e(?:me)?\b", t) \
                or re.search(r"\b(\d{1,2}) ?eme\b", t)
            f["gen"] = int(g.group(1)) if g else None

    disk = re.search(r"\b(\d{3,4}) ?(?:go|gb|g)? ?(ssd|ss|hdd|nvme)\b", t)
    disk = disk or re.search(r"\b(ssd|hdd) (\d{3,4})\b", t)
    sizes = [int(n) * (1000 if u[0] == "t" else 1) for n, u in re.findall(r"\b(\d+) ?(go|gb|g|to|tb)\b", t)]
    f["storage"] = next((s for s in sizes if s >= 120), None)
    f["disk"] = "hdd" if re.search(r"hdd", t) else "ssd" if re.search(r"ssd|nvme|\bss\b", t) else None
    if disk and not f["storage"]:
        f["storage"] = int(next(x for x in disk.groups() if x.isdigit()))
    if f["storage"] not in DISKS:
        f["storage"] = None
    ram = re.search(r"\bram (\d{1,2})\b", t)
    f["ram"] = next((s for s in sizes if s in RAM), None) or (int(ram.group(1)) if ram and int(ram.group(1)) in RAM else None)
    screen = re.search(r"\b(1[0-9](?:\.\d)?) ?(?:\"|pouces|inch)", t)
    f["screen"] = float(screen.group(1)) if screen else None
    return f


def phone_specs(name):
    """RAM and storage of a phone, whatever their order: '32 Go + 3 Go RAM', '12(4+8) RAM + 64 ROM'."""
    t = normalise(name)
    virtual = re.search(r"\b\d+ ?\((\d+) ?\+ ?\d+\)", t)  # 12 = 4 real + 8 borrowed from the storage
    sizes = [int(n) * (1000 if u in ("to", "tb") else 1)
             for n, u in re.findall(r"\b(\d+) ?(go|gb|to|tb|rom)\b", t)]
    storage = max((s for s in sizes if s >= 16), default=None)
    ram = int(virtual.group(1)) if virtual else min((s for s in sizes if s <= 24 and s != storage), default=None)
    return {"ram": ram, "storage": storage}


def phone_key(name):
    """Key shared by all colours of one phone, or None if the name is not clear enough."""
    t, s = normalise(name), phone_specs(name)
    model = re.split(r"\s[-|]\s|,|\(|\b\d+ ?(?:go|gb|to|tb)\b|\b\d[.]\d", t)[0]
    model = re.sub(r"[^a-z0-9+]+", " ", re.sub(r"\b(renewed|smartphone|telephone|portable)\b", " ", model)).split()
    if len(model) < 2 or not any(c.isdigit() for w in model for c in w) or not s["storage"]:
        return None
    network = "5g" if re.search(r"\b5g\b", t) and "5g" not in model else ""
    state = "used" if features(name)["condition"] == "used" else "new"
    return ":".join(["phone", state, "-".join(model), network, str(s["ram"]), str(s["storage"])])


def reference_key(name):
    """Key shared by the offers of one new product, from its manufacturer reference."""
    f = features(name)
    if f["condition"] == "used" or len(f["refs"]) != 1 or not f["brand"] or "bundle" in name.lower():
        return None
    # Some shops reuse one reference for two storage sizes, so the sizes are part of the key.
    return ":".join(["ref", f["brand"], *f["refs"], *(str(f[k]) for k in ("ram", "storage") if f[k])])


def config_key(name):
    """Key shared by all used offers of one model and configuration, or None if incomplete."""
    f = features(name)
    parts = [f["brand"], f["model"], f["cpu_family"], f["gen"], f["ram"], f["storage"], f["disk"]]
    if f["condition"] != "used" or not all(parts):
        return None
    return "used:" + "-".join(str(p) for p in parts)


def conflicts(a, b):
    out = [k for k in ("brand", "model", "cpu_family", "gen", "ram", "storage", "disk", "gpu") if a[k] and b[k] and a[k] != b[k]]
    if "cpu_family" not in out and a["cpu"] and b["cpu"] and a["cpu"] != b["cpu"]:
        out.append("cpu")
    if a["screen"] and b["screen"] and abs(a["screen"] - b["screen"]) > 0.6:
        out.append("screen")
    return out


def similarity(x, y):
    """Cosine of 3-letter pieces: tolerant to spelling and word order."""
    def grams(s):
        s = f" {re.sub(r'[^a-z0-9]+', ' ', normalise(s)).strip()} "
        return collections.Counter(s[i:i + 3] for i in range(len(s) - 2))
    a, b = grams(x), grams(y)
    norm = math.sqrt(sum(v * v for v in a.values()) * sum(v * v for v in b.values()))
    return sum(a[g] * b[g] for g in a) / norm if norm else 0.0


def compare(p, q):
    """Return (verdict, text score, reason)."""
    a, b = features(p["name"]), features(q["name"])
    score = round(similarity(p["name"], q["name"]), 2)
    if a["condition"] != b["condition"]:
        return "different", score, "new vs used"
    if p.get("sku") and p["sku"] == q.get("sku"):
        return "same", score, "barcode"
    bad = conflicts(a, b)
    if bad:
        return "different", score, "conflict: " + ", ".join(bad)
    if a["refs"] & b["refs"]:
        return "same", score, "reference"
    key = config_key(p["name"])
    if key and key == config_key(q["name"]):
        return "same", score, "model + configuration"
    if a["refs"] and b["refs"]:
        known = all(a[k] and b[k] for k in ("cpu", "ram", "storage"))
        return ("variant" if known else "different"), score, "different references"
    if a["model"] and a["model"] == b["model"]:
        return "to_check", score, "same model, details missing"
    return ("to_check" if score >= 0.6 else "different"), score, "text only"
