"""Turn one sentence into a category and criteria, for every category of the shop.

"veste imperméable femme moins de 300 dh" -> jacket, femme, max 300, text "impermeable"
Rules, not a neural network: each decision can be shown to the user and corrected with a click.
"""
import collections
import difflib
import re

from catalog import ACTIVITIES, COMPUTING
from match import normalise
from search import USAGES, blank, understand

KINDS = (  # the first match wins: "sac de couchage" must come before "sac"
    ("appliance", r"electromenager|aspirateurs?|refrigerateurs?|frigo|machine a laver|lave.linge|mixeurs?|blender|bouilloire|micro.ondes?|cafetiere|climatiseurs?|air ?fryer|friteuse"),
    ("makeup", r"maquillage|mascara|rouge a levres|fond de teint|vernis"), ("sun", r"creme solaire|ecran solaire|ecran total|spf ?\d*"), ("hair", r"shampo\w+|cheveux|anti ?chute|coloration"), ("dental", r"dentifrices?|brosses? a dents?|bain de bouche"),
    ("supplement", r"complements? alimentaires?|vitamines?|magnesium|collagene|omega ?3"), ("medical", r"tensiometres?|thermometres?|pansements?|genouilleres?"),
    ("sleeping", r"sacs? de couchage|duvets?|hamacs?"), ("bed", r"lits?|matelas|sommiers?"), ("bedding", r"couettes?|oreillers?|draps?|rideaux?|tapis de (?:sol|salon|bain)|coussins?|serviettes?"),
    ("toy", r"jouets?|jeux? de societe|poupees?|peluches?|puzzles?|lego|playmobil"), ("face", r"serums?|contour des yeux|nettoyant visage|creme (?:visage|hydratante|anti ?rides?)|visage|acne|demaquillant|eau micellaire"), ("body", r"gel douche|deodorants?|savons?|creme (?:mains?|pieds?|corps)"),
    ("disk", r"disques? durs?|cles? usb|disque ssd"), ("graphics", r"cartes? graphiques?"), ("motherboard", r"cartes? meres?"), ("memory", r"barrettes?"), ("processor", r"^processeurs?|processeur seul"), ("case", r"boitiers? pc"),
    ("cooling", r"watercooling|ventirads?|pates? thermiques?"), ("mousepad", r"tapis de souris"), ("keyboard", r"claviers?"), ("mouse", r"souris"), ("camera", r"webcams?|microphones?|micros?"),
    ("desktop", r"(?:pc|ordinateurs?) (?:de )?bureau|pc fixe|tour gamer"), ("table", r"bureau|tables?|tables? basses?"), ("chair", r"chaises?|tabourets?"), ("sofa", r"canapes?|fauteuils?|poufs?"),
    ("storage", r"etageres?|armoires?|commodes?|bibliotheques?|meubles? tv|buffets?|rangements?"), ("light", r"lampes?|lampadaires?|luminaires?|ampoules?|suspensions?"), ("kitchen", r"casseroles?|poeles?|assiettes?|verres?|couverts|mugs?"),
    ("swimwear", r"maillots? de bain|bikinis?"), ("racket", r"raquettes?"), ("skate", r"rollers?|skateboards?|skate"), ("nutrition", r"proteines?|whey|barres? energetiques?"),
    ("underwear", r"brassieres?|boxers?|sous.vetements?|slips?"), ("fitness", r"velos? d.?appartement|tapis (?:de course|roulant)|musculation|halteres?|banc|rack"),
    ("portable_monitor", r"ecrans? portables?"), ("monitor", r"ecrans?|moniteurs?|monitor"), ("mini_pc", r"mini ?pc|mac mini"), ("powerbank", r"power ?banks?|batteries? externes?"),
    ("tablet", r"tablettes?|tablets?|ipads?"), ("watch", r"montres?|smart ?watch|chronometres?"),
    ("headphones", r"ecouteurs?|casques? (?:audio|bluetooth|sans fil)|airpods|earbuds|buds|headphones?"),
    ("laptop", r"pcs?|ordinateurs?|ordis?|laptops?|macbooks?|notebooks?|thinkpads?|elitebooks?|probooks?|latitude|ideapad|vivobook"),
    ("phone", r"telephones?|smartphones?|portables?|iphones?|galaxy|redmi|phones?|gsm|tilifoun"), ("tv", r"televisions?|televiseurs?|tele|tv"),
    ("speaker", r"enceintes?|haut.?parleurs?"), ("games", r"consoles?|playstation|ps[45]|xbox|nintendo|manettes?"),
    ("scooter", r"trottinettes?"), ("bike", r"velos?|vtt|vtc|draisiennes?|bicyclettes?"), ("tent", r"tentes?"), ("ball", r"ballons?"),
    ("bottle", r"gourdes?|bouteilles?|shakers?"), ("sunglasses", r"lunettes?"), ("gloves", r"gants?|moufles?"),
    ("hat", r"bonnets?|casquettes?|chapeaux?|bobs?|chapkas?"), ("socks", r"chaussettes?"), ("pants", r"leggings?|pantalons?|collants?|joggings?"),
    ("tshirt", r"t.?shirts?|debardeurs?|polos?|maillots?"), ("shorts", r"shorts?|bermudas?|cuissards?"),
    ("sweater", r"pulls?|polaires?|sweats?(?:-?shirts?)?|gilets?"), ("jacket", r"vestes?|doudounes?|manteaux?|blousons?|parkas?|coupe.vent"),
    ("shoes", r"chaussures?|baskets?|sneakers?|bottes?|sandales?|claquettes?|sebbat"), ("backpack", r"sacs?|cartables?|sac a dos"),
    ("fashion", r"vetements?|robes?|chemises?"), ("beauty", r"beaute|parfums?|creme"), ("baby", r"bebes?|poussettes?|couches"), ("home", r"maison|cuisine|meubles?"))
HARDWARE = {"graphics", "processor", "motherboard", "memory", "psu", "case", "cooling", "component", "desktop", "monitor", "disk"}
# Words that only name the shelf: few products write them, so they must not filter.
WEAK = {**dict.fromkeys(HARDWARE, set("carte cartes graphique graphiques mere meres processeur processeurs ecran ecrans moniteur disque disques dur durs barrette barrettes memoire boitier boitiers pc fixe bureau alimentation".split())),
        "keyboard": {"clavier", "claviers"}, "mouse": {"souris"}, "camera": {"micro", "micros"}, "sun": {"creme", "solaire", "solaires", "ecran", "total"},
        "toy": {"jouet", "jouets", "jeu", "jeux"}, "face": {"visage"}, "makeup": {"maquillage"}, "supplement": {"complement", "complements", "alimentaire", "alimentaires"},
        "appliance": {"electromenager"}, "baby": {"bebe", "bebes"}}
PEOPLE = {"homme": r"hommes?|garcon adulte|mari|pere|papa|men", "femme": r"femmes?|mere|maman|epouse|women", "enfant": r"enfants?|filles?|garcons?|fils|kids?|junior"}
LIGHT, TOUCH, CHEAP = r"leger|legere|light|transportable|compact|petit", r"tactile|touch", r"(?:pas|moins) chere?s?|cheap|economique|petit prix|rkhi[sc]a?"
STOP = set("""un une des le la les de du d l a au aux et ou en pour par avec sans sur dans mon ma mes ton son sa ce cette qui que je j tu il on veux veut voudrais cherche
chercher besoin trouve trouver moi me m bon bonne bons bonnes meilleur meilleure meilleurs top super bien tres plus max maximum minimum min budget prix dh dhs mad dirhams
dirham moins entre jusqu sous environ acheter offrir cadeau produit modele marque processeur ram memoire stockage disque ssd hdd go gb to tb pouces portable portables i the for
with of and my want need buy good best under less than bghit wahed chi neuf neuve neufs new occasion reconditionne reconditionnee remis used gen generation taille grand grande
faire usage qualite rapport grande adulte adultes km est c s qu n ne pas ans intel amd core""".split())
STOP |= {"dos", "fil"}  # "sac à dos", "sans fil"
LINES = r"thinkpad|elitebook|probook|latitude|ideapad|vivobook"  # a range of laptops: kept as a word to find
COLOURS = {"noire": "noir", "blanche": "blanc", "bleue": "bleu", "grise": "gris", "verte": "vert", "violette": "violet"}
# Words that only repeat the name of the shelf. "doudoune" or "casquette" are more precise: they filter.
SHELF_NAMES = set("""chaussure sac vetement telephone smartphone phone tablette montre lunette gant tente velo ballon pc ecouteur trottinette veste manteau blouson
pull sweat gourde bouteille legging collant""".split())


def correct(text, vocabulary):
    """'chausures' -> 'chaussures'. Only long words the catalogue does not know."""
    fixed = {}
    for word in set(re.findall(r"[a-z]{5,}", text)) - vocabulary:
        if word.rstrip("s") in vocabulary:  # a plural is not a mistake
            continue
        near = difflib.get_close_matches(word, vocabulary, 1, 0.84)
        if near:
            fixed[word] = near[0]
            text = re.sub(rf"\b{word}\b", near[0], text)
    return text, fixed


class Reader:
    """Prepared once: the words and brands of the catalogue."""

    def __init__(self, products):
        self.words, self.brands = collections.defaultdict(collections.Counter), collections.defaultdict(set)
        seen = collections.Counter(x for p in products for x in set(re.findall(r"[a-z]{5,}", normalise(p["name"]))))
        for p in products:
            self.words[p["category"]].update(set(re.findall(r"[a-z0-9]+", normalise(p["name"]))))
            if p["brand"]:
                self.brands[p["category"]].add(p["brand"])
        rules = " ".join([p for _, p in KINDS] + list(PEOPLE.values()) + list(ACTIVITIES.values()) + list(USAGES.values()) + [LIGHT, TOUCH, CHEAP])
        plain = re.findall(r"[a-z]{4,}", re.sub(r"\(\?:|\?|\\b|\\w\*", " ", rules))
        self.vocabulary = set(plain) | {x + "s" for x in plain} | STOP | {x for x, n in seen.items() if n > 3} | {b for bs in self.brands.values() for b in bs}

    def read(self, sentence, current=None):
        text, fixed = correct(normalise(sentence[:200]), self.vocabulary)
        w = understand(text)
        rest = " " + text + " "
        rest = re.sub(r"(?:entre|de)\s+[\d .]+\s*(?:k|mille)?\s*(?:dhs?|mad|dirhams?)?\s+(?:et|a)\s+[\d .]+\s*(?:k|mille)?\s*(?:dhs?|mad|dirhams?)?", " ", rest) if w["min_price"] else rest
        category = next((c for c, p in KINDS if re.search(rf"\b(?:{p})\b", text) and self.words[c]), None)
        named = category is not None
        if not category and (w["cpu_family"] or w["gpu"] or w["model"] or w["usage"] in ("gaming", "coding", "creation")):
            category = "laptop"
        people = "|".join(PEOPLE.values())
        free = lambda t: [x for x in re.findall(r"[a-z0-9]+", t) if x not in STOP and not x.isdigit() and not re.fullmatch(people, x)]
        unsure = False
        if not category:  # no name of product: where do these words appear most?
            found = {c: sum(x in ws for x in free(text)) for c, ws in self.words.items()}
            best = max(found.values(), default=0)
            unsure = not best or best < len(free(text))
            category = current if current in found and found[current] == best else max(found, key=lambda c: (found[c], sum(self.words[c][x] for x in free(text)))) if best else current or "laptop"
        out = {"category": category, **{k: w[k] for k in ("min_price", "max_price") if w[k]}}
        used = [LIGHT, TOUCH, CHEAP] if category == "laptop" else [CHEAP]
        if w["cheap"] or re.search(CHEAP, text):
            out["cheap"] = 1
        if category in COMPUTING:
            keys = ("usage", "condition", "brand", "model", "ram", "storage", "disk", "screen", "cpu_family", "gpu", "light", "touch")
            out.update({k: w[k] for k in keys if w[k] and (category == "laptop" or k in ("brand", "ram", "storage", "screen"))})
            if w["usage"]:
                used.append(USAGES[w["usage"]])
        else:
            for word, pattern in PEOPLE.items():
                if re.search(rf"\b(?:{pattern})\b", text):
                    if category not in ("toy", "baby", *HARDWARE):  # these shops do not say for whom
                        out["audience"] = word
                    used.append(pattern)
                    break
            for activity, pattern in ACTIVITIES.items():
                if category not in ("fitness", "bike", "phone", "tablet") and re.search(pattern, text):
                    out["activity"] = activity
                    used.append(rf"\w*(?:{pattern})\w*")
                    break
            if category in ("phone", "tablet"):
                out.update({k: w[k] for k in ("ram", "storage") if w[k]})
        brand = out.get("brand") or next((b for b in sorted(self.brands[category], key=len, reverse=True) if re.search(rf"\b{re.escape(b)}\b", text)), None)
        if not brand and category == "phone":
            brand = next((b for b, p in (("apple", r"iphone"), ("samsung", r"galaxy"), ("xiaomi", r"redmi")) if re.search(p, text) and b in self.brands["phone"]), None)
        if brand and brand in self.brands[category]:
            out["brand"] = brand
            used.append(re.escape(brand))
        # "doudoune", "casquette": more precise than the category, so keep the word as a filter.
        kinds = dict(KINDS)[category] if category in dict(KINDS) else ""
        for pattern in used:
            rest = re.sub(rf"\b(?:{pattern})\b", " ", rest)
        rest = re.sub(r"\b\d+\s*(?:go|gb|to|tb|k|dhs?|mad|pouces|eme|e)\b|\b(?:i[3579]|m\d|rtx|gtx|rx|ryzen|ultra)\b|\b\d+\b", " ", rest)
        if category == "laptop" and w["model"]:
            rest = re.sub(re.escape(w["model"]), " ", rest)
        keep, ignored = [], []
        for x in dict.fromkeys(free(rest)):
            is_kind = bool(re.fullmatch(rf"(?:{kinds})", x)) if kinds else False
            x = COLOURS.get(x.rstrip("s"), x)
            stem = x[:-1] if x.endswith("s") and len(x) > 4 else x
            if category == "laptop" and re.fullmatch(LINES, x):
                keep.append(x)
                continue
            if stem in SHELF_NAMES or is_kind and category in COMPUTING | {"phone", "headphones", "powerbank", "fitness", "home", "beauty", "baby", "games", "tv"}:
                continue
            if any(y.startswith(stem) for y in self.words[category]) and (is_kind or len(stem) > 2):
                keep.append(x if x in self.words[category] else stem)
            elif not is_kind:
                ignored.append(x)
        if category == "laptop":  # "elitebook 840": a model number, not a price
            keep += [x for x in re.findall(r"\b[6-9]\d\d\b", re.sub(r"\d+\s*(?:go|gb|dhs?|mad|k)\b", " ", text)) if x in self.words["laptop"] and int(x) not in (w["min_price"], w["max_price"])]
            if out.get("model") in keep:
                del out["model"]
        keep = [x for x in keep if x not in WEAK.get(category, ())]
        if category in HARDWARE:  # "rtx 5060", "ddr5 32": here the numbers are the name of the product
            prices = {str(w[k]) for k in ("min_price", "max_price") if w[k]}
            keep = [x for x in dict.fromkeys(re.findall(r"[a-z0-9]+", text)) if x in self.words[category] and x not in prices and x not in WEAK[category]
                    and (x in keep or re.search(r"\d", x) or x in ("rtx", "gtx", "rx", "ryzen", "core", "ultra"))]
        if keep:
            out["text"] = " ".join(keep[:4])
        return {"category": category, "unsure": unsure and not named, "criteria": {k: (1 if v is True else v) for k, v in out.items() if k != "category"},
                "fixed": fixed, "ignored": ignored}
