# Couverture du sujet 8 — DemandIA

Pour chaque exigence du sujet : ce qui la réalise et le test qui le vérifie.
✅ réalisé et testé · ⚠️ réalisé avec une réserve (expliquée).

## 1. Utilisateurs et fonctions

| Exigence du sujet | Réalisation | Vérifié par |
|---|---|---|
| Acheteur (membre) : consulte prévisions et propositions de commande | profil `acheteur` : prévisions, prévisibilité, commandes, stock, export des commandes ✅ | `test_api_auth::test_invitation_flow_and_role_matrix` |
| Responsable commercial (membre) : exporte les segments | profil `commercial` : segments clients et leurs exports ✅ | idem |
| Administrateur (propriétaire) : imports, paramètres produits, plan | rôles `owner` (tout, dont le plan) et `admin` (imports, produits, équipe) ✅ | idem, `test_permissions.py` |
| Importer des ventes (Excel ou CSV) avec rapport de qualité | `POST /imports`, écran « Importer » avec score et détail par problème ✅ | `test_api_data::test_import_flow…`, `test_loader.py` |
| Paramétrer un produit (délai fournisseur, niveau de service) | `PATCH /products/{sku}`, écran « Mes produits » ✅ | `test_api_data::test_products_search_and_update` |
| Planificateur : prévoir chaque nuit, par produit et par semaine | `run_worker.py scheduler` (02:00), une tâche par organisation ✅ | `test_queue::test_nightly_enqueues…`, `test_worker.py` |
| Lire une proposition de commande avec la formule affichée | `GET /orders/{sku}`, tiroir de détail avec les deux formules et leurs chiffres ✅ | `test_api_data::test_pro_orders_stock_import_and_formulas` |
| Système : segmenter les clients (récence, fréquence, montant) | `segmentation/rfm.py` : RFM + K-Means, recalcul avec le reste ✅ | `test_segmentation.py` |
| Commercial : exporter un segment (liste CSV) | `GET /export/segments?segment=…` en Excel ou CSV ✅ | `test_api_data::test_pro_segments_and_exports` |

## 2.1 Fonctionnalités du métier

| Exigence | Réalisation | Vérifié par |
|---|---|---|
| Import CSV/Excel « dans le worker » | l'API dépose la tâche dans Redis, le worker lit le fichier ✅ | `test_queue::test_import_job_chains_a_recalculation` |
| Rapport de qualité des données | annulations, quantités négatives, prix nuls, clients manquants, codes hors produit, doublons : comptés et justifiés ✅ | `test_loader.py` |
| Catalogue avec délai fournisseur et niveau de service | table `products` par organisation ✅ | `test_catalog.py`, `test_isolation.py` |
| Prévision hebdomadaire par produit, recalcul de nuit, intervalle | `forecasting/engine.py`, intervalle à 80 % ✅ | `test_forecasting.py` |
| Point de commande, stock de sécurité, formule affichée | `replenishment/policy.py` ✅ | `test_replenishment.py` |
| Segments clients et liste exportable | ✅ | `test_segmentation.py`, `test_exports.py` |

## 2.2 Fonctionnalités SaaS

| Exigence | Réalisation | Vérifié par |
|---|---|---|
| Plusieurs entreprises, chacune ne voit que ses données | `org_id` sur toutes les tables, jamais pris dans la requête ✅ | `test_isolation.py`, `test_api_auth::test_two_organisations_never_see_each_other_over_http`, `…::test_api_key_cannot_reach_another_org` |
| Inscription et connexion | `/auth/register`, `/auth/login`, mots de passe `scrypt`, jeton JWT ✅ | `test_security.py`, `test_api_auth::test_register_login_me` |
| Rôles propriétaire / administrateur / membre | `permissions.py`, relus à chaque requête ✅ | `test_permissions.py`, `…::test_owner_manages_members_and_changes_apply_immediately` |
| Invitation de collègues par e-mail | invitation à usage unique, 7 jours, lien dans l'e-mail ✅ ⚠️ | `test_tenancy.py`, `…::test_invitation_flow…` |
| Clés d'API pour les intégrations | `X-API-Key`, rôle limité, révocables, jamais relisibles ✅ | `…::test_api_keys_authenticate_integrations` |
| Limites d'usage par plan | produits, horizon, fonctions, appliquées **par organisation** ✅ | `test_plans.py`, `test_api_data.py` |

⚠️ *E-mail* : l'envoi SMTP est écrit mais n'a été testé qu'avec un expéditeur simulé. Sans SMTP, le lien d'invitation est affiché à l'administrateur pour qu'il le transmette.

## 2.3 Plans

| Plan | Limites | Vérifié par |
|---|---|---|
| Gratuit | 100 produits (les plus vendus), prévision à 4 semaines | `test_plans::test_pipeline_free_applies_limits` |
| Pro | 10 000 produits, 12 semaines, segmentation, commandes, export | `test_plans::test_pipeline_pro_runs_everything` |

## 3. Intelligence artificielle

| Exigence | Réalisation | Vérifié par |
|---|---|---|
| Prévoir des ventes hebdomadaires dont beaucoup sont intermittentes | Croston-SBA pour les produits à ventes rares, choix du modèle par produit ✅ | `test_forecasting.py` |
| Segmenter les clients | K-Means (scikit-learn) ✅ | `test_segmentation.py` |
| **Montrer quels produits sont prévisibles et lesquels ne le sont pas** | écran « Prévisibilité » : verdict par produit (erreur hors échantillon) et nature de la demande ✅ | `test_predictability.py`, `test_api_data::test_predictability_endpoints` |
| Données Online Retail II | importées, nettoyées, rapport de qualité ✅ | essai de bout en bout sur un fichier d'un million de lignes (voir ci-dessous) |

⚠️ *scikit-learn* est utilisé pour la segmentation ; les modèles de prévision sont écrits en numpy/scipy (ils sont courts et lisibles, et Croston n'existe pas dans scikit-learn).
⚠️ *Données* : l'essai de charge a utilisé un fichier synthétique de même forme que le vrai (1 000 000 de lignes, 84 Mo) ; le fichier réel de l'UCI a été importé auparavant dans la version précédente du projet.

## 4. Environnement technique

| Exigence | État |
|---|---|
| FastAPI | ✅ |
| PostgreSQL | ✅ testé : les 116 tests serveur passent sur PostgreSQL 16 |
| Redis | ✅ testé : file de tâches, verrous et worker sur Redis 7 |
| scikit-learn | ✅ segmentation |
| Docker | ⚠️ `Dockerfile`, `docker-compose.yml` (API, worker, planificateur, PostgreSQL, Redis, nginx) écrits ; syntaxe validée et démarrage dans un environnement vierge vérifié, mais **les images n'ont pas pu être construites dans notre environnement** : l'intégration continue les construit |
| GitHub, travail en équipe | ⚠️ workflow d'intégration continue, modèle de demande de fusion et guide fournis ; **le dépôt, les branches et les commits de chaque membre restent à faire par l'équipe** |

## Essai de bout en bout (processus séparés)

API, worker et PostgreSQL + Redis réels ; fichier de 1 000 000 de lignes envoyé par l'API :

| Étape | Résultat |
|---|---|
| Envoi du fichier (84 Mo) | accepté en moins d'une seconde, le worker travaille en arrière-plan |
| Import, nettoyage, prévisions (plan Gratuit) | environ 13 secondes |
| Passage en Pro : recalcul de 4 900 produits, commandes et segments | environ 12 secondes |
| Import du stock, recalcul des commandes | immédiat |
