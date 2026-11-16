# DemandIA — prévision de la demande et réapprovisionnement

Logiciel en ligne (SaaS) pour commerçants en ligne et grossistes : il **prévoit les ventes** de chaque produit,
**propose les quantités à commander** (stock de sécurité, délai fournisseur) et **segmente les clients**
pour cibler les relances. Projet de fin de module — ENSAM Casablanca, Programmation avancée (Python),
sujet 8, équipe n° 4.

## Ce que fait l'application

| | |
|---|---|
| **Import** | CSV ou Excel (noms de colonnes français ou anglais, `;` ou `,`, dates JJ/MM/AAAA), rapport de qualité qui compte et justifie chaque traitement |
| **Prévision** | hebdomadaire, par produit, recalculée chaque nuit, avec intervalle à 80 % ; 3 modèles dont Croston pour les produits à ventes intermittentes |
| **Prévisibilité** | pour chaque produit : prévisible ou non (erreur mesurée hors échantillon) et nature de la demande (lisse, erratique, intermittente, par à-coups) |
| **Commandes** | stock de sécurité `z × σ × √L`, point de commande `d̄ × L + stock de sécurité`, formule affichée avec les vrais chiffres |
| **Stock** | import du stock réel (CSV/Excel) ou saisie produit par produit ; les commandes se recalculent aussitôt |
| **Clients** | segments RFM (K-Means), actions recommandées, liste exportable par segment (Excel ou CSV) |
| **SaaS** | plusieurs organisations isolées, inscription et connexion, rôles, invitations par e-mail, clés d'API, limites par plan |

Plans : **Gratuit** (100 produits, prévision à 4 semaines) · **Pro** (10 000 produits, 12 semaines, segmentation, commandes, export).

## Architecture

```mermaid
flowchart LR
  B[Navigateur<br/>React] -->|/api| N[nginx]
  N --> A[API FastAPI]
  X[Intégrations] -->|X-API-Key| A
  A --> P[(PostgreSQL)]
  A -->|dépose une tâche| R[(Redis)]
  W[Worker] -->|prend la tâche| R
  W --> P
  S[Planificateur<br/>02:00] -->|une tâche par organisation| R
```

* **API** : authentifie (jeton de session ou clé d'API), contrôle rôle et plan, lit/écrit la base. Elle ne calcule jamais : un import ou un recalcul est **déposé dans Redis** et répond tout de suite.
* **Worker** : exécute les imports et les recalculs, une tâche à la fois par organisation (verrou Redis).
* **Planificateur** : chaque nuit, dépose un recalcul pour chaque organisation qui a des ventes.
* Sans Redis (développement), l'API exécute les tâches elle-même en arrière-plan : tout fonctionne avec SQLite et sans Docker.

Détails : [docs/architecture.md](docs/architecture.md). Correspondance avec le sujet : [docs/couverture_du_sujet.md](docs/couverture_du_sujet.md).

## Démarrage rapide avec Docker

```bash
cp .env.example .env        # puis éditez SECRET_KEY et POSTGRES_PASSWORD
docker compose up --build
```

Ouvrez **http://localhost:8080**, créez votre organisation, puis importez un fichier de ventes.
Documentation interactive de l'API : http://localhost:8000/docs

## Démarrage sans Docker (développement)

Prérequis : Python 3.12, Node.js 20 ou plus. SQLite est utilisé automatiquement ; Redis n'est pas nécessaire.

```bash
python -m venv .venv
.venv\Scripts\activate                      # macOS/Linux : source .venv/bin/activate
pip install -r requirements-dev.txt

uvicorn src.demandia.main:app --port 8000   # terminal 1 : l'API

cd frontend && npm install && npm run dev   # terminal 2 : http://localhost:5173
```

Facultatif : `python run_worker.py scheduler` (terminal 3) pour le recalcul automatique de 02:00.

Données de démonstration (compte `demo@demandia.local`) :

```bash
python scripts/seed_demo.py --file data/raw/online_retail_II.xlsx --plan pro --demo-stock
```

`--demo-stock` génère un stock **fictif** pour la démonstration ; en usage réel, importez le stock du commerçant.

## Configuration (variables d'environnement)

| Variable | Rôle | Défaut |
|---|---|---|
| `DATABASE_URL` | `postgresql://…` en production, SQLite sinon | `sqlite:///data/demandia.db` |
| `REDIS_URL` | active la file de tâches et le worker | *(vide : tâches dans l'API)* |
| `SECRET_KEY` | signature des sessions — **obligatoire en production** | clé de développement |
| `APP_URL` | adresse publique, utilisée dans les liens d'invitation | `http://localhost:5173` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | envoi des invitations | *(vide : lien affiché dans l'interface)* |
| `UPLOAD_DIR`, `TOKEN_MINUTES` | dossier des fichiers envoyés, durée d'une session | `data/uploads`, `720` |

## Rôles

| | Propriétaire | Administrateur | Membre : acheteur | Membre : commercial |
|---|:-:|:-:|:-:|:-:|
| Prévisions, prévisibilité, catalogue | ✅ | ✅ | ✅ | ✅ |
| Commandes, stock (lecture), export des commandes | ✅ | ✅ | ✅ | — |
| Segments clients, export des segments | ✅ | ✅ | — | ✅ |
| Importer des ventes, régler les produits, saisir le stock, recalculer | ✅ | ✅ | — | — |
| Inviter, retirer des membres, clés d'API | ✅ | ✅ (pas d'admin) | — | — |
| Changer de plan, changer les rôles | ✅ | — | — | — |

Un membre « lecture seule » cumule les droits d'acheteur et de commercial. Les droits sont relus **à chaque requête** : retirer ou rétrograder quelqu'un prend effet aussitôt.

## Tests

```bash
pytest                      # 116 tests, SQLite en mémoire + fakeredis
cd frontend && npm test     # 23 tests de l'interface
```

Les mêmes tests tournent sur de vrais PostgreSQL et Redis :

```bash
TEST_DATABASE_URL=postgresql://user:mdp@localhost/demandia_test TEST_REDIS_URL=redis://localhost:6379/0 pytest
```

C'est ce que fait l'intégration continue GitHub (`.github/workflows/ci.yml`). Les tests couvrent notamment l'**isolation entre organisations**, la matrice des rôles, les invitations, les clés d'API, les limites des plans et la file de tâches.

## Structure du dépôt

```
src/demandia/
  api/              routes : connexion, organisation, données
  ingestion/        lecture et nettoyage des fichiers, rapport de qualité
  forecasting/      agrégation hebdomadaire, modèles, intervalles, prévisibilité
  replenishment/    stock de sécurité, point de commande
  segmentation/     RFM et K-Means
  tenancy.py        organisations, utilisateurs, rôles, invitations, clés d'API
  db.py             tables (toutes filtrées par organisation), PostgreSQL/SQLite
  tasks.py, queueing.py, worker.py    file Redis, worker, planificateur
frontend/           interface React (Vite)
docker/, Dockerfile, docker-compose.yml
tests/, docs/, scripts/
```

## Limites connues

* Le **changement de plan est une démonstration** : pas de paiement.
* Pas de réinitialisation de mot de passe par e-mail, pas de limitation des tentatives de connexion, pas de double authentification.
* Les modèles de prévision sont **sans saisonnalité** : ils sous-estiment la montée des ventes avant Noël. C'est la première amélioration à apporter.
* Pas d'outil de migration de schéma (Alembic) : les tables sont créées au démarrage ; un changement de structure demanderait une migration.
* Les fichiers Docker sont écrits et validés (syntaxe, démarrage dans un environnement vierge) ; les images sont construites par l'intégration continue.

## Données et licence

Jeu de données **Online Retail II** (UCI Machine Learning Repository), transactions d'un commerçant en ligne britannique du
01/12/2009 au 09/12/2011, 1 067 371 lignes. DOI 10.24432/C5CG6D, licence CC BY 4.0. Le fichier n'est pas inclus dans le dépôt :
placez `online_retail_II.xlsx` dans `data/raw/`.

## Contribuer

Voir [CONTRIBUTING.md](CONTRIBUTING.md).
