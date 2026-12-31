# SoukFlow

Décrire un produit en une phrase, comparer les prix de boutiques marocaines et savoir si un prix est habituel.
Projet académique : **Apache Cassandra** (base NoSQL orientée colonnes) et **machine learning** (scikit-learn).

![Recherche d'un PC pour programmer à moins de 5 000 MAD : trois choix expliqués et prix habituel estimé](docs/boutique.png)

## Résultats
La base contient **47 834 produits** et **53 219 offres** de 12 boutiques marocaines, dans 74 rayons. 4 513 produits sont vendus par plusieurs boutiques, donc comparables.

| Question | SoukFlow | Point de comparaison |
|---|---|---|
| De combien se trompe l'estimation du prix d'un PC portable ? | **20,2 %** en moyenne | 41,4 % avec le prix médian |
| Et pour les autres produits ? | **21,5 %** d'erreur médiane | 45,1 % avec le prix médian du rayon |
| La recherche trouve-t-elle de bons produits ? | **97 %** de bons résultats dans les 3 premiers | 47 % avec de simples mots-clés |
| Et si un nœud Cassandra sur trois tombe ? | **102 réponses justes sur 102** | Avec deux nœuds arrêtés, la boutique refuse de répondre |

Mesures : 456 PC portables et 47 039 autres produits, chacun estimé par un modèle qui n'a vu ni son prix ni celui de ses variantes. La recherche (12 phrases d'informatique) et les pannes (`docker kill` pendant les recherches) ont été mesurées sur la première base, de 1 221 offres.

**Limites**
- Ce sont des prix demandés, pas des prix de vente. « Habituel » ne veut pas dire « juste » : le modèle lit un nom et une marque, il ne voit pas la qualité.
- Plus de la moitié des offres viennent de parapharmacies ; il y a peu de téléphones et de tablettes.
- L'estimation n'apparaît que dans 34 rayons sur 73, là où l'erreur médiane ne dépasse pas 30 %. Vélos, cuisine ou jouets sont trop variés.
- Les rayons sont attribués par des règles sur les mots : quelques produits sont mal rangés.
- L'historique couvre deux jours de collecte, les 24 et 30 décembre 2026.
- La pertinence de la recherche a été jugée par une IA et reste à contrôler.
- Les trois nœuds tournent sur le même ordinateur.

## Ce que fait l'application
- Recherche par phrase (« pc pour coder moins de 5000 dh ») ou par filtres
- Deux ou trois choix expliqués, et une alternative moins chère quand elle existe
- Prix habituel, avec une fourchette plutôt qu'un chiffre exact, dans les rayons où l'estimation est assez fiable
- Rapprochement des offres d'un même produit entre boutiques

## Comment ça marche
```mermaid
flowchart TD
  A[Boutiques] -->|collecte lente| B[Rapprochement des offres]
  B --> C[(Cassandra<br/>1 ou 3 nœuds)]
  C <-->|lit les produits, écrit les prix habituels| D[Modèle de prix]
  C -->|relue à chaque recherche| E[Application web]
```

- **Une table par question.** Cassandra ne fait pas de jointure : chaque table répond à une question précise, comme « qui vend ce produit ? ». Les offres sont aussi recopiées par rayon : une recherche coûte 4 lectures au lieu d'une par produit.
- **Trois copies, deux réponses.** Avec trois nœuds, chaque donnée est écrite sur chacun et une lecture attend deux réponses : un nœud peut tomber sans perdre le dernier prix.
- **Deux modèles de prix.** Les PC portables sont estimés d'après leurs caractéristiques (processeur, RAM, stockage) par une forêt aléatoire, choisie parmi quatre modèles dont les écarts restent incertains. Les autres produits le sont d'après leur nom, leur marque et leurs quantités, par une régression Ridge.

La page `/base` montre l'intérieur de Cassandra : tables, clés, partitions et requêtes en direct.

![Page Base Cassandra : tables, clé de partition, clé de tri et partitions](docs/base.png)

## Installer et lancer sur n'importe quel ordinateur
Windows, macOS ou Linux. Cassandra est **obligatoire** : chaque recherche la lit en direct. Docker l'installe pour toi.

### 1. Ce qu'il faut
- [Python](https://www.python.org/downloads/) **3.12, 3.13 ou 3.14**, 64 bits (sous Windows, coche « Add Python to PATH »)
- [Git](https://git-scm.com/downloads)
- Une connexion internet pour l'installation et la collecte
- [Docker Desktop](https://www.docker.com/products/docker-desktop/), ouvert, pour Cassandra
- 8 Go de RAM, dont environ 2 Go libres

### 2. Télécharger le projet
Dans un terminal :
```
git clone https://github.com/marou-va/soukflow.git
cd soukflow
```

### 3. Installer
Windows (PowerShell) :
```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```
macOS ou Linux :
```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```
L'installation prend quelques minutes. **Dans la suite, les commandes sont écrites pour Windows. Sur macOS ou Linux, remplace `.venv\Scripts\python` par `.venv/bin/python`.**

### 4. Récupérer des produits
Les catalogues ne sont pas dans le dépôt, car ils appartiennent aux boutiques. Sans cette étape, l'application s'arrête avec « Cassandra est vide ».
```powershell
.venv\Scripts\python collector/listings.py
```
Cette commande lit Decathlon, IKEA, Techspace, King Jouet et Next Level PC, une page toutes les 2 secondes au plus : compte plus d'une heure. Pour un premier essai rapide, une seule boutique suffit :
```powershell
.venv\Scripts\python collector/listings.py techspace
```
Les autres boutiques, en option. Cotepara est la plus longue, plus d'une heure ; une collecte interrompue le même jour reprend où elle s'est arrêtée :
```powershell
.venv\Scripts\python collector/woocommerce.py pcstore
.venv\Scripts\python collector/woocommerce.py paramise paradone parapromo cotepara
.venv\Scripts\python collector/ultrapc.py
.venv\Scripts\python collector/jumia.py
```
Jumia exige un contact : le programme demande ton e-mail, l'envoie seulement à Jumia et ne l'enregistre pas.

### 5. Tout démarrer
Ouvre Docker Desktop, puis :
```powershell
.venv\Scripts\python start.py
```
Cette commande démarre Cassandra, crée les tables, charge les produits si la base est vide, puis ouvre l'application. Le premier lancement télécharge Cassandra et prend plusieurs minutes, les suivants 1 à 2 minutes.

- Boutique : http://localhost:8000
- Base de données : http://localhost:8000/base

Pour arrêter : `Ctrl+C`, puis `docker stop -t 60 soukflow-cassandra`. Les données restent.

Après une nouvelle collecte, recharge la base avec `.venv\Scripts\python db/reload.py` (environ 8 minutes pour 53 000 offres).

### Résister aux pannes : 3 nœuds
```powershell
.venv\Scripts\python start.py --cluster
```
Trois nœuds Cassandra gardent chacun une copie de toutes les données, et chaque recherche attend l'accord de 2 copies sur 3. Un nœud peut donc tomber sans couper la boutique. Il faut environ 3 Go libres pour Docker, et 5 à 8 minutes la première fois.

Avec l'application lancée, ce test coupe de vrais nœuds pendant des recherches (environ 3 minutes) :
```powershell
.venv\Scripts\python tests/check_failure.py
```

| Panne | Ce qui se passe |
|---|---|
| Cassandra plante | Docker la relance, l'application se reconnecte seule |
| 1 nœud sur 3 arrêté | Rien ne change pour l'utilisateur |
| 2 nœuds sur 3 arrêtés, ou le seul nœud | La boutique affiche une erreur et réessaie, plutôt que de montrer un ancien prix |
| Rechargement interrompu | La boutique garde ses produits ; relancer `db/reload.py` termine le travail |

Limite : les trois nœuds sont sur le même ordinateur. Si l'ordinateur s'arrête, tout s'arrête ; en production, chaque nœud serait sur une machine différente.

Pour arrêter : `docker compose -f docker-compose.cluster.yml stop`. Les deux modes gardent chacun leurs données : après une collecte ou un nouveau modèle, lance `db/reload.py` dans le mode utilisé.

### 6. Estimer les prix habituels (facultatif)
Pendant que l'application tourne, dans un autre terminal :
```powershell
.venv\Scripts\python ml/fair_price.py
```
Le programme lit les produits dans Cassandra et y écrit ses estimations : elles apparaissent à la recherche suivante. Compte environ 10 minutes sur un petit PC. Il a besoin de PC portables : collecte au moins PC Store ou Jumia.

### Voir l'intérieur de Cassandra
La page http://localhost:8000/base montre les tables et leurs clés, les partitions, les lignes, et les requêtes que la boutique envoie. On peut y écrire ses propres `SELECT` ; elle refuse toute modification.

En ligne de commande, avec l'outil officiel :
```powershell
docker exec -it soukflow-cassandra cqlsh -k soukflow
```
Avec 3 nœuds, remplace `soukflow-cassandra` par `soukflow-node1`.
Puis `DESCRIBE TABLES;`, `DESCRIBE TABLE offers_by_product;`, `SELECT * FROM offers_by_product LIMIT 5;` et `exit`.

### Vérifier l'installation
```powershell
.venv\Scripts\python tests/test_step2.py
.venv\Scripts\python tests/test_step3.py
.venv\Scripts\python tests/test_form.py
.venv\Scripts\python tests/test_fair_price.py
.venv\Scripts\python tests/test_smart.py
.venv\Scripts\python tests/test_collect.py
.venv\Scripts\python tests/test_shelf_prices.py
.venv\Scripts\python tests/test_write.py
```
Chaque commande doit finir par `OK`. « skipped=1 » est normal sans les données UltraPC.

### En cas de problème
| Message | Solution |
|---|---|
| `python` introuvable | Sous Windows, essaie `py` ; sinon réinstalle Python avec « Add Python to PATH » |
| `No matching distribution found for scikit-learn` | Python trop ancien : installe la version 3.12 ou plus |
| `Cassandra est vide` | Fais l'étape 4, puis relance `start.py` |
| Le port 8000 est déjà utilisé | L'application tourne déjà : ferme l'autre fenêtre |
| `Cassandra ne répond pas` | Vérifie que Docker Desktop est ouvert, puis relance `start.py` |
| `0 products` ou erreur HTTP pendant la collecte | La boutique a changé sa page ou refuse l'accès : n'insiste pas, essaie une autre boutique |
| `Cassandra s'est arrêtée` ou mémoire insuffisante | Ferme les autres programmes et conteneurs, puis relance `start.py` |

## Dossiers
| Dossier | Rôle |
|---|---|
| `collector/` | Collecte lente et identifiée, rangement par rayon, import d'un fichier de boutique |
| `matching/` | Reconnaître un même produit |
| `db/` | Tables, chargement, lecture en direct et exploration de Cassandra |
| `search/` | Comprendre la phrase, classer, conseiller |
| `ml/` | Modèles de prix |
| `app/` | Serveur et page web |
| `tests/` | Tests, sans réseau ni Cassandra, sauf `check_cassandra.py` et `check_failure.py` |
| `docs/` | Captures d'écran |
| `slides/` | Présentation, parties 1 à 8 |

## Données
Les pages et catalogues des boutiques ne sont pas publiés ici : ils leur appartiennent. Lire les conditions de chaque boutique avant toute collecte.

## Aide utilisée
Projet développé avec l'aide d'un assistant IA (Claude) pour le code.
