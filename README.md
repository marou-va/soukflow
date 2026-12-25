# SoukFlow

Décrire un produit en une phrase, comparer les prix de boutiques marocaines et savoir si un prix est habituel.
Projet académique NoSQL : **Apache Cassandra** (base orientée colonnes) et **machine learning**.

## Ce que fait l'application
- Recherche par phrase (« pc pour coder moins de 5000 dh ») ou par filtres
- Deux ou trois choix expliqués, et une alternative moins chère quand elle existe
- Prix habituel d'un PC estimé par un modèle scikit-learn
- Rapprochement des offres d'un même produit entre boutiques

## Résultats du 24/12/2026
| Mesure | Résultat | Référence |
|---|---|---|
| Erreur moyenne du prix estimé (198 PC, validation croisée par configuration) | 17,3 % | 40,2 % (prix médian) |
| Précision de la recherche dans le top 3 (12 phrases d'informatique) | 97 % | 47 % (mots-clés) |

Limites : prix demandés d'un seul jour ; pertinence de la recherche jugée par une IA, à contrôler ; environ 70 % du catalogue vient de Decathlon.

## Installer et lancer sur n'importe quel ordinateur
Windows, macOS ou Linux. L'application marche **sans Cassandra ni Docker** : commence par là.

### 1. Ce qu'il faut
- [Python](https://www.python.org/downloads/) **3.12, 3.13 ou 3.14**, 64 bits (sous Windows, coche « Add Python to PATH »)
- [Git](https://git-scm.com/downloads)
- Une connexion internet pour l'installation et la collecte
- Seulement pour Cassandra : [Docker Desktop](https://www.docker.com/products/docker-desktop/) et 8 Go de RAM

### 2. Télécharger le projet
Le dépôt est privé : il faut un compte GitHub invité par son propriétaire.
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
Les catalogues ne sont pas dans le dépôt, car ils appartiennent aux boutiques. Sans cette étape, l'application s'arrête avec « Aucun produit ».
```powershell
.venv\Scripts\python collector/listings.py
```
Compte 2 à 3 minutes : une page toutes les 2 secondes, chez Decathlon et Next Level PC. En option :
```powershell
.venv\Scripts\python collector/ultrapc.py
.venv\Scripts\python collector/jumia.py
```
Jumia exige un contact : le programme demande ton e-mail, l'envoie seulement à Jumia et ne l'enregistre pas.

### 5. Estimer les prix habituels (facultatif)
```powershell
.venv\Scripts\python ml/fair_price.py
```
Quelques minutes sur un petit PC. Sans cette étape, tout marche sauf l'avis sur le prix. Les chiffres varient selon le jour et les boutiques collectées. Sans Jumia, il n'y a pas de PC reconditionnés : le programme affiche alors `nan` et un `RuntimeWarning`, sans conséquence.

### 6. Ouvrir l'application
```powershell
.venv\Scripts\python app/server.py --files
```
Ouvre http://localhost:8000. Pour arrêter : `Ctrl+C`.

### 7. Avec Cassandra (facultatif)
Ouvre Docker Desktop, puis lance ces commandes une par une :
```powershell
docker compose up -d
docker cp db/schema.cql soukflow-cassandra:/tmp/schema.cql
docker exec soukflow-cassandra cqlsh -f /tmp/schema.cql
.venv\Scripts\python db/reload.py
.venv\Scripts\python app/server.py
```
Le premier démarrage de Cassandra prend 1 à 2 minutes. Si `cqlsh` répond « Connection refused », attends un peu et relance cette commande. Pour arrêter Cassandra sans perdre les données : `docker stop soukflow-cassandra`.

### Vérifier l'installation
```powershell
.venv\Scripts\python tests/test_step2.py
.venv\Scripts\python tests/test_step3.py
.venv\Scripts\python tests/test_form.py
.venv\Scripts\python tests/test_fair_price.py
.venv\Scripts\python tests/test_smart.py
```
Chaque commande doit finir par `OK`. « skipped=1 » est normal sans les données UltraPC.

### En cas de problème
| Message | Solution |
|---|---|
| `python` introuvable | Sous Windows, essaie `py` ; sinon réinstalle Python avec « Add Python to PATH » |
| `No matching distribution found for scikit-learn` | Python trop ancien : installe la version 3.12 ou plus |
| `Aucun produit` | Fais l'étape 4 |
| Le port 8000 est déjà utilisé | L'application tourne déjà : ferme l'autre fenêtre |
| `NoHostAvailable` | Cassandra n'est pas prête : attends, ou lance l'application avec `--files` |
| `0 products` ou erreur HTTP pendant la collecte | La boutique a changé sa page ou refuse l'accès : n'insiste pas, essaie une autre boutique |
| Mémoire insuffisante | Ferme les autres programmes, ou reste sans Cassandra |

## Dossiers
| Dossier | Rôle |
|---|---|
| `collector/` | Collecte lente et identifiée, import d'un fichier de boutique |
| `matching/` | Reconnaître un même produit |
| `db/` | Tables Cassandra et chargement |
| `search/` | Comprendre la phrase, classer, conseiller |
| `ml/` | Modèle de prix |
| `app/` | Serveur et page web |
| `tests/` | Tests, sans réseau ni Cassandra sauf `check_cassandra.py` |
| `slides/` | Présentation, parties 1 à 6 |

## Données
Les pages et catalogues des boutiques ne sont pas publiés ici : ils leur appartiennent. Lire les conditions de chaque boutique avant toute collecte.

## Aide utilisée
Projet développé avec l'aide d'un assistant IA (Claude) pour le code.
