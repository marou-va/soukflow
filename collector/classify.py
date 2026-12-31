"""Find the shelf of a product from its name, when the shop mixes several kinds on one page.

Plain rules rather than a model: they are easy to read, to test and to correct. The first rule that matches wins.
"""
import re
import unicodedata


def plain(text):
    text = unicodedata.normalize("NFD", text.lower())
    text = re.sub(r"[^a-z0-9]+", " ", "".join(c for c in text if unicodedata.category(c) != "Mn")).strip()
    return re.sub(r"(?<=\d)(?=[a-z]{4})", " ", text)  # "30gelules" -> "30 gelules"


def rules(*pairs):
    return [(shelf, re.compile(rf"\b(?:{words})\b")) for shelf, words in pairs]


PHARMACY = rules(
    ("makeup", r"mascaras?|lipsticks?|rouges? a levres|fonds? de teint|foundation|palettes?|eye ?liners?|vernis|pinceaux?|brush|concealer|anti cernes teinte|correcteurs?|blush|gloss|fards?|sourcils|eyebrow|crayons?|highlighter|enlumineur|poudre (?:compacte|libre|matifiante|bronzante)|compact powder|faux cils|lip tint|kajal|khol|maquillage|makeup"),
    ("nutrition", r"gainer|bcaa|eaa|carnitine|whey|creatine|energy drink|pre ?workout|isotonic|hydra zero|226ers|protein\w* bar|barres? proteinee?s?"),
    ("medical", r"tensiometres?|thermometres?|glucometres?|bandelettes?|oxymetres?|nebuliseurs?|inhalateurs?|attelles?|chevilleres?|genouilleres?|ceintures? (?:lombaires?|abdominales?)|bas de contention|pansements?|compresses?|sparadraps?|seringues?|masques? chirurgica\w+|tests? de grossesse|orthese|semelles?|nicorette|spray nasal|physiologique|collier cervical|poignet"),
    ("sun", r"solaires?|spf ?\d*|sunscreen|photoderm|anthelios|ecrans?|uv ?mune|heliocare|bronz\w+|autobronzants?|apres soleil|ip ?50|sun"),
    ("baby", r"bebes?|baby|nourrissons?|biberons?|sucettes?|tetines?|couches?|poussettes?|tire lait|allaitement|anneau de dentition|liniment|erytheme fessier|mustela|dodie|avent|chicco|babe pediatric|abcderm|grossesse|maternite|vergetures"),
    ("dental", r"dentifrices?|brosses? a dents?|bains? de bouche|fils? dentaires?|brossettes?|interdentaires?|gencives?|dentaires?|dents|bucco|elgydium|gum|sensodyne|oral b|haleine"),
    ("hair", r"shampo\w+|shamp|apres shampo\w+|conditioner|conditionneur|cheveux|capillaires?|hair|anti ?chute|antichute|anti ?pelliculaire|pelliculaire|colorations?|minoxidil|alopexy|keratine|lissage|brushing|seche cheveux|poux"),
    ("supplement", r"gelules?|capsules?|caps|comprimes?|cps|cpr|softgels?|gummies|gommes?|sachets?|ampoules? buvables?|sirop|complements?(?: alimentaires?)?|magnesium|omega ?\d*|probiotiques?|melatonine|spiruline|ashwagandha|tisanes?|sticks? orodispersibles?|draineur"),
    ("body", r"corps|body|douche|deodorants?|deo|anti ?transpirants?|savons?|pain|mains?|pieds?|hand|foot|epilat\w+|cire|rasoirs?|rasage|intimes?|gel moussant|gel lavant|creme lavante|huile lavante|serviettes? hygieniques?|tampons?|massage|parfums?|eau de (?:toilette|parfum|cologne)|lait hydratant|lait corporel|gommage corps|talons?|ongles?|baume emollient|emollient\w*|atoderm|lipikar|xemose|trixera"),
    ("face", r"visage|face|serums?|contour|yeux|eye|micellaires?|nettoyants?|demaquillants?|cleanser|masques?|mask|levres?|lip|lips|anti ?ages?|anti ?rides?|anti ?taches?|depigment\w+|eclaircissant\w*|acne|imperfections?|gommages?|peeling|exfoliants?|toniques?|tonic|lotion|eau thermale|mousse|cremes?|cream|fluides?|gel|hydratante?s?|matifiante?s?|retinol|niacinamide|hyaluron\w+|cernes|rosacee|rougeurs|emulsion|baumes?|jour|nuit|teintee?|toner|ampoules?|essence"),
    ("supplement", r"vitamin\w*|multivitamin\w*|zinc|collagen\w*|calcium|acid|minceur"),  # after the creams: "sérum vitamine C" is not a supplement
)
# Medicines that need a prescription are left out of the shop.
MEDICINE = re.compile(r"\b(?:clobetasol|betamethasone|dexamethasone|hydrocortisone|mometasone|tretinoine?|isotretinoine?|hydroquinone|antibiotiques?|clindamycine?)\b")
# First-aid goods: "masque de protection" is not a face mask, nor "sérum physiologique" a face serum.
FIRST_AID = re.compile(r"\b(?:gazes?|gaz \d|hydrophile|ffp\d|masques? (?:de protection|chirurgica\w+|covid|enfant en tissu|en tissu)|masque covid|tegaderm|steri ?strip|sparadraps?|compresses?|pansements?|seringues?|serum physiologi\w+|emplatres?|dermaplast)\b")
# Shelf names of the shops, used when the product name says nothing.
SHELVES = rules(
    ("sun", r"ecrans?.*|solaires?|protections? solaires?"), ("baby", r"bebes?|maman|puericulture|biberons?"), ("dental", r"dentifrices?|brossettes?|dentaires?|bouche"),
    ("hair", r"shampo\w+|cheveux|chute|pelliculaire|colorations?"), ("supplement", r"complements?.*|vitamines?|minceur"), ("medical", r"para medical|materiel medical|orthopedie"),
    ("body", r"corps|douche|deodorants?|savons?|mains|pieds|hygiene"), ("face", r"visage|nettoyants?|serums?|cremes?|acne|anti age|pigment|peau.*|contour.*|soins?|masques?"))


def match(found, text):
    return next((shelf for shelf, pattern in found if pattern.search(text)), None)


def pharmacy(name, shelves=()):
    """None for a medicine: it is not collected."""
    if MEDICINE.search(plain(name)):
        return None
    if FIRST_AID.search(plain(name)):
        return "medical"
    return match(PHARMACY, plain(name)) or match(SHELVES, plain(" ".join(shelves))) or "beauty"


NAMED = rules(  # accessories, which shops also put on the shelf of the machine they go with
    ("backpack", r"sacs?|sacoches?|backpack|housse"), ("peripheral", r"supports?|refroidisseur pc portable|chargeurs?|adaptateurs?|docking|dock|station d accueil|hub|cables?"))
CERTAIN = rules(  # these words leave no doubt, whatever the shelf
    ("cooling", r"pate thermique|thermal (?:paste|grease)|polartherm|tm30"), ("desktop", r"^(?:pc gamer|setup complete?)"), ("memory", r"so ?dimm"),
    ("psu", r"^(?!.*(?:ryzen|core|i[3579]|rtx)\b).*\d{3,4} ?w\b.*(?:gold|bronze|platinum|80 ?plus)"))
COMPUTING = rules(
    ("laptop", r"pc portables?.*|laptops?"), ("monitor", r"moniteurs?.*|ecrans?"), ("chair", r"chaises? .*|fauteuils?"), ("table", r"bureaux? gam\w+|mobilier.*"),
    ("headphones", r"casques? .*|ecouteurs?"), ("speaker", r"enceintes?|haut parleurs?"), ("disk", r"stockage.*|ssd.*|disques? durs?|cles? usb"),
    ("cooling", r"refroidissement.*|ventirads?.*|watercooling.*|ventilateurs?.*|pates? thermiques?"), ("graphics", r"cartes? graphiques?.*"), ("motherboard", r"cartes? meres?"),
    ("memory", r"memoire ram|memoire vive|ram pour .*"), ("processor", r"processeurs?.*"), ("psu", r"blocs? d alimentation.*|alimentations?"), ("case", r"boitiers?.*"),
    ("desktop", r"pc gamer|pc (?:de )?bureau|setup complet|workstation|pc montes?|mini pc"), ("games", r"console.*|manettes?|volants?|jeux video"),
    ("mouse", r"souris.*"), ("keyboard", r"claviers?.*"), ("mousepad", r"tapis.*"), ("camera", r"microphones?.*|webcams?.*"),
    ("component", r"composants"), ("peripheral", r"peripheriques?|streaming.*|accessoires.*|convertisseur.*|cable.*|reseau.*|wifi"))


def computing(name, shelves=()):
    words = plain(name).split()
    found = match(CERTAIN, plain(name))
    if found:
        return found
    shelf = match(NAMED, " ".join(words[:2])) or match(COMPUTING, " | ".join(plain(s) for s in shelves)) or match(COMPUTING, plain(name)) or "peripheral"
    if shelf == "laptop" and not re.search(r"\b(?:i[3579]|r[3579]|m[1-5]|n\d{3}|ryzen|ryaen|core|ultra|snapdragon|celeron|pentium|athlon|intel|amd)\b", plain(name)):
        return "memory" if re.search(r"\bddr\d", plain(name)) else "peripheral"  # a laptop always names its processor
    return shelf


SPORT = rules(  # the start of a Decathlon name says what it is, so these words are searched in the first four words
    ("bedding", r"serviettes?"), ("sport", r"casques?|masques? de (?:piscine|plongee|snorkeling)|palmes?|sets? de \d* ?protections?|protections?|coudieres?|protege tibias?"), ("watch", r"montres?|chronometres?"),
    ("sleeping", r"sacs? de couchage|matelas|oreillers?|hamacs?|sursacs?"), ("tent", r"tentes?|tarp|abris?|tonnelles?"),
    ("socks", r"chaussettes?|mi bas|protege pieds"), ("gloves", r"gants?|moufles?|sous gants?|mitaines?"),
    ("swimwear", r"maillots? de bain|bikinis?|boxers? de (?:bain|natation)|slips? de (?:bain|natation)|boardshorts?|combinaisons? (?:de )?(?:natation|surf|neoprene)|jammer|tankini|shorts? de bain|burkini|haut de maillot|bas de maillot|culotte de maillot"),
    ("underwear", r"brassieres?|boxers?|slips?|culottes?|soutiens? gorge|calecons?|strings?|sous vetements?|shorty"),
    ("racket", r"raquettes?|palas?|volants?|cordages?|surgrips?|tables? de ping pong|ping pong"),
    ("skate", r"rollers?|skateboards?|longboards?|cruisers?|waveboards?|patins?|quads?|roues? (?:de )?(?:skate|roller)|trucks?|trottinettes? freestyle"),
    ("nutrition", r"proteines?|protein|gainer|mass\w*|masstech|iso|amino|nuts bar|yoghurt bar|xtend|pre ?workout|whey|creatine|gels? energetiques?|barres? (?:de cereales|energetiques?|prot\w*|aux|cereal\w*|chocolat\w*)|boissons? (?:isotonique|energetique)|poudre|isotonique|electrolytes?|bcaa|complements?|compotes?|pate de fruits?|gommes?"),
    ("ball", r"ballons?|mini ballon|balles?|ball"), ("bottle", r"gourdes?|bidons?|flasques?|bouteilles?|thermos|isotherme|poches? a eau|shakers?"),
    ("sunglasses", r"lunettes?|masques? de (?:ski|natation)"),
    ("backpack", r"sacs?|sacoches?|valises?|cartables?|bananes?|ceintures? porte|pochettes?|duffel|gilet (?:de )?trail"),
    ("shoes", r"chaussures?|baskets?|bottes?|sandales?|claquettes?|tongs?|crampons|aquashoes|sabots?|chaussons?|boots|shoes?|apres ski|sneakers?"),
    ("hat", r"bonnets?|casquettes?|chapeaux?|bobs?|visieres?|cagoules?|tours? de cou|bandeaux?|echarpes?|cache cou"),
    ("scooter", r"trottinettes?"), ("bike", r"velos?|vtt|draisiennes?|vtc|vae"),
    ("shorts", r"shorts?|bermudas?|cuissards?|jupes?|jupe short|cyclistes?"),
    ("pants", r"pantalons?|leggings?|collants?|joggings?|corsaires?|surpantalons?|salopettes?|bas de (?:survetement|jogging)|sous pantalon|treillis"),
    ("jacket", r"vestes?|doudounes?|manteaux?|parkas?|coupe vent|blousons?|impermeables?|ponchos?|softshell|gilets? (?:matelasse|sans manches|doudoune)|capes?"),
    ("sweater", r"sweats?|sweatshirts?|pulls?|polaires?|hoodies?|gilets?|sous pulls?|survetements?|ensembles? (?:de )?(?:survetement|jogging|sport)"),
    ("tshirt", r"t shirts?|tee shirts?|tshirts?|maillots?|debardeurs?|polos?|tops?|chemises?|chemisettes?|baselayers?|sous vetement haut|haut|hauts"),
    ("fashion", r"robes?|combinaisons?|peignoirs?|kimonos?|justaucorps|tuniques?|legging|guetres?|manchettes?|manchons?|ceintures?|body"),
    ("camping", r"lampes?|frontales?|lanternes?|rechauds?|popotes?|gamelles?|tables?|chaises?|fauteuils?|glacieres?|tabourets?|couverts?|couteaux?|batons?|boussoles?|jumelles?|douche|gonfleurs?|pompes?|eclairages?|vaisselle|mousquetons?|tasses?|assiettes?|bougies?"),
    ("fitness", r"tapis|halteres?|bancs?|rouleaux? de massage|pistolet de massage|elastiques?|bandes? elastiques?|kettlebells?|cordes?|poids|disques?|barre de traction|swiss ball|barres? fixes?|traction|dips|bench|resistance|hand grips?|grips?|tapis roulant|yoga|trampolines?|rameurs?|musculation"),
)


HOME = rules(  # IKEA writes the name of the range, then what it is
    ("bed", r"(?:cadre (?:de )?|structure de |tete de )?lit|matelas|surmatelas|sommier|structure divan|berceau"), ("sofa", r"canape|fauteuil|pouf|repose pieds?|convertible|meridienne|banquette"),
    ("chair", r"chaise|tabouret|banc|siege"), ("table", r"tables?|bureau|desserte"), ("light", r"lampe|lampadaire|suspension|plafonnier|ampoule|spot|guirlande|applique|abat jour|baguette lum|eclairage"),
    ("bedding", r"couette|oreiller|housse de couette|drap|taie|plaid|couverture|serviette|rideaux?|voilages?|tapis|coussin|housse de coussin|store|protege matelas|jete"),
    ("kitchen", r"poele|casserole|assiette|bol|verre|tasse|mug|couteau|couvert|plat|bocal|pichet|carafe|cocotte|faitout|wok|theiere|passoire|saladier"),
    ("storage", r"etagere|armoire|commode|bibliotheque|meuble|buffet|boite|panier|rangement|caisson|vitrine|bac|patere|combi\w*|element"),
    ("home", r"miroir|cadre|vase|pot|cache pot|plante|horloge|tableau|bougie|bougeoir|affiche|abattant|crochet"))


def home(name, shelf):
    """The first words after the range (in capitals). Otherwise the shelf where the shop shows it."""
    kind = plain(re.sub(r"^(?:[^a-zà-ÿ]*\b(?![A-ZÀ-ÝÅÄÖ]?[a-zà-ÿ]))+", "", name))
    return next((c for c, p in HOME if p.match(kind)), None) or shelf


CLOTHES = {"tshirt", "shorts", "swimwear", "underwear", "socks", "pants", "sweater", "jacket", "shoes", "backpack", "bottle", "gloves"}


def shelf_of(shop, name, shelf):
    """The shelf of the shop, corrected where the shop mixes: clothes beside the fitness machines, chairs beside the tables."""
    if shop == "ikea":
        return home(name, shelf)
    if shop != "decathlon":
        return shelf
    named = sport(name)
    return named if not shelf or shelf == "fitness" and named in CLOTHES else shelf


def sport(name):
    words = plain(name).split()
    return match(SPORT, " ".join(words[:4])) or match(SPORT, " ".join(words)) or "sport"


WORN = CLOTHES | {"hat", "sunglasses", "watch", "fashion"}
APPLIANCE = re.compile(r"\b(?:mixeurs?|blenders?|cafetieres? (?:electrique|expresso)|machines? a (?:cafe|laver|coudre|pain)|expresso|bouilloires?|fours?|refrigerateurs?|congelateurs?|lave (?:linge|vaisselle)"
                       r"|seche linge|aspirateurs?|fers? a repasser|defroisseurs?|friteuses?|air ?fryer|climatiseurs?|ventilateurs?|radiateurs?|chauffages?|chauffe eau|hottes?|plaques? (?:de cuisson|electrique|a gaz)"
                       r"|micro ondes?|grille pain|hachoirs?|centrifugeuses?|extracteurs?|petrin|robots? (?:de cuisine|patissier|multifonction|cuiseur)|batteurs?|cuisinieres?|humidificateurs?|purificateurs?)\b")
TOY = re.compile(r"\b(?:jouets?|jeux?|jeu|blocs?|lego|poupees?|peluches?|puzzles?|figurines?|voitures? (?:telecommandee|miniature|radiocommandee)|dinosaures?|construction|playmobil|pate a modeler|toys?)\b")
TV_PARTS = re.compile(r"^(?:\w+ ){0,2}(?:supports?|telecommandes?|antennes?|cables?|adaptateurs?|box|recepteurs?|meuble)\b")


def market(name, shelf):
    """Jumia sells everything on wide shelves (fashion, home...): the name says which of ours it belongs to."""
    text = plain(name)
    if shelf == "fashion":
        found = sport(name)
        return found if found in WORN else "fashion"
    if shelf == "sport":
        return sport(name)
    if shelf == "beauty":
        return pharmacy(name) or "medicine"  # not a shelf of the shop: it is left out
    if shelf == "baby":
        return "toy" if TOY.search(text) else "baby"
    if shelf == "tv" and TV_PARTS.search(text):
        return "accessory"
    if shelf == "home":
        return "appliance" if APPLIANCE.search(text) else next((c for c, p in sorted(HOME, key=lambda x: x[0] not in ("bedding", "kitchen")) if re.search(rf"\b(?:{p.pattern[5:-3]})s?\b", text)), "home")
    return shelf
