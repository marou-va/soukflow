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

## Lancer (Windows, PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python collector\listings.py
.venv\Scripts\python ml\fair_price.py
.venv\Scripts\python app\server.py --files
```
Puis ouvrir http://localhost:8000. Sans `--files`, l'application lit Cassandra : `docker compose up -d`, créer les tables de `db/schema.cql`, puis `python db/reload.py`.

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
