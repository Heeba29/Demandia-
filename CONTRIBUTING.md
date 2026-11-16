# Travailler à trois sur ce dépôt

## Branches et demandes de fusion

* `main` est toujours fonctionnel : on n'y pousse jamais directement.
* Une branche par sujet : `feature/stock-import`, `fix/export-colonnes`, `docs/readme`.
* Une demande de fusion (Pull Request) par branche, **relue par une autre personne** de l'équipe avant la fusion.
* L'intégration continue doit être verte (tests serveur, tests interface, construction des images).

## Commits

Petits et explicites, à l'impératif : `Ajoute l'import du stock`, `Corrige le plafond des pics`.
Évitez « maj », « test », « ça marche ».

## Avant d'ouvrir une demande

```bash
pytest
cd frontend && npm test && npm run build
```

## Règle d'équipe

Chacune doit pouvoir **expliquer et relancer** ce qu'elle a fusionné. Une demande que personne d'autre que son auteure
ne comprend n'est pas prête.
