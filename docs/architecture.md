# Architecture

## Isolation entre organisations

Toutes les tables de données (`sales`, `weekly_sales`, `products`, `forecasts`, `stock`, `order_proposals`,
`customer_segments`, `predictability`, `reports`, `job_runs`) portent une colonne `org_id`.
Les fonctions d'accès (`db.py`) filtrent **toujours** sur `org_id`, et l'identifiant vient du jeton de session ou de la
clé d'API, jamais d'un paramètre de la requête. Les clés primaires de `products`, `stock` et `reports` sont composées
`(org_id, sku)` : deux entreprises peuvent avoir le même code produit sans collision.
Remplacer les données d'une organisation (`replace_rows`) est atomique et n'efface rien chez les autres.

## Sécurité

* Mots de passe : `scrypt` salé (bibliothèque standard), vérification en temps constant, même message d'erreur pour
  « e-mail inconnu » et « mot de passe faux ».
* Sessions : jeton JWT signé (HS256) contenant l'utilisateur et l'organisation ; le **rôle est relu en base à chaque requête**.
* Invitations et clés d'API : seul le **hachage SHA-256** est stocké ; la clé n'est montrée qu'une fois à la création.
* Invitations : à usage unique, valables 7 jours, révocables ; une seule invitation active par adresse.
* Fichiers envoyés : extension contrôlée, taille limitée à 100 Mo, nom nettoyé (pas de sortie du dossier d'envoi),
  rangés dans un sous-dossier par organisation.
* Règle métier : une organisation garde toujours au moins un propriétaire ; seul un propriétaire peut inviter un administrateur.

## Tâches de fond

1. L'API enregistre la tâche dans `job_runs` (statut « en attente ») puis la dépose dans la liste Redis `demandia:jobs`.
2. Un worker la prend (`BRPOP`), la passe « en cours », l'exécute sous un **verrou Redis par organisation**, puis
   « réussi » ou « échec » avec un message lisible.
3. Un import réussi enchaîne automatiquement un recalcul.
4. Au démarrage, le worker marque « échec » les tâches restées bloquées après un arrêt brutal.
5. Le planificateur (APScheduler) dépose un recalcul par organisation à 02:00 ; `max_instances=1` et `coalesce` évitent les doublons.

Sous PostgreSQL, les gros fichiers sont écrits avec `COPY` (environ 20 fois plus rapide qu'un `INSERT` ligne à ligne) :
un million de lignes s'importent et se prévoient en une quinzaine de secondes.

## Intelligence artificielle

**Prévision.** Pour chaque produit, trois modèles concourent ; celui qui se trompe le moins sur les 26 dernières semaines
est retenu :

| Modèle | Usage |
|---|---|
| moyenne mobile (8 semaines) | référence |
| lissage exponentiel | demande régulière |
| Croston-SBA | demande intermittente (souvent zéro) |

Les pics exceptionnels (grosse commande de gros) sont plafonnés avant l'apprentissage. L'intervalle à 80 % vient de l'écart-type
σ de l'erreur à un pas ; ce même σ alimente le stock de sécurité.

**Prévisibilité.** Deux mesures par produit : (1) la classification de Syntetos-Boylan (ADI et CV²) ; (2) l'erreur
**hors échantillon** (WAPE) en cachant les 8 dernières semaines. Verdict : prévisible (≤ 35 %), moyennement (≤ 75 %),
peu prévisible, ou historique insuffisant (< 26 semaines).

**Segmentation.** Récence, fréquence, montant par client (log, standardisés) → K-Means à 4 groupes, nommés d'après leur
profil : Champions, Fidèles, À relancer, Inactifs. Les clients non identifiés sont exclus (ils restent utiles aux prévisions).

## Pourquoi ces choix

* **File Redis plutôt que tâches dans l'API** : un import de 45 Mo ne bloque pas les autres utilisateurs, et on peut ajouter des workers.
* **Un worker par organisation à la fois** : évite qu'un import et un recalcul se marchent dessus.
* **SQLite en développement** : la même base de code tourne sans installer PostgreSQL ni Redis.
