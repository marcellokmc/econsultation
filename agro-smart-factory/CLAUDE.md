# CLAUDE.md — Règles permanentes de développement AGRO SMART FACTORY

## Contexte
Plateforme SaaS multi-entreprises pour l'industrie agroalimentaire (Afrique de l'Ouest). Lire d'abord :
`docs/project-status.md` (état et prochaine tâche), `docs/architecture.md`, `docs/decisions-log.md`.

## Commandes
```bash
# Backend (depuis apps/api)
uv sync                                  # dépendances
uv run alembic upgrade head              # migrations (rôle propriétaire)
uv run pytest -q                         # tests (base asf_test recréée)
uv run uvicorn app.main:app --reload     # serveur dev :8000
uv run python -m app.scripts.seed_demo   # données de démonstration (dev uniquement)
# Frontend (depuis apps/web)
npm install && npm run dev               # :3000
npm run test && npm run typecheck && npm run lint
# Base locale
scripts/dev-db.sh                        # crée rôles asf_owner/asf_app + bases
```

## Règles non négociables
1. **Isolation tenant** : toute table métier a `tenant_id`. Le tenant vient de `TenantContext` (résolu serveur via `UserMembership`), jamais du corps de requête. Toute nouvelle table métier ⇒ politique RLS dans la migration + test d'isolation.
2. **Stocks** : jamais de colonne quantité modifiable. Toute variation = `StockMovement` via `app/services/stock.py`. Pas de UPDATE/DELETE sur `stock_movements`.
3. **Qualité** : la libération d'un lot est humaine (`quality.release`). Ni l'IA, ni la synchro hors ligne ne libèrent.
4. **IA** : aucun SQL libre ; seulement des outils typés de `app/ai/tools.py`, filtrés par permission ; lecture seule. Clés API uniquement côté serveur.
5. **Filières** : aucune règle propre à une filière dans le noyau ; elles vont dans `app/sectors/`.
6. **Unités** : conversions explicites via `app/services/units.py` ; masse↔volume seulement avec densité validée.
7. **Secrets** : jamais dans le dépôt. Ajouter toute nouvelle variable à `.env.example` (sans valeur).
8. **Pas de TODO, de fonctions vides ni de boutons factices.** Une action visible doit fonctionner.
9. **Schéma** : toute modification = migration Alembic versionnée. Pas de migration destructive sans sauvegarde et autorisation.
10. **Tests** : aucune fonctionnalité critique sans test. Données synthétiques uniquement.

## Conventions de code
- Python : typage complet, `ruff` + `mypy`, services purs (Session + TenantContext en paramètres), routers fins, erreurs via `app/core/errors.py`.
- Quantités `Decimal` (NUMERIC 18,4), montants `Decimal` (NUMERIC 18,2). Jamais de float pour l'argent ou les stocks.
- TypeScript strict, pas de `any`. Appels API via `apps/web/lib/api.ts`. Textes UI en français centralisés dans `apps/web/lib/i18n`.
- Identifiants en anglais, interface et docs en français.
- Commits : `type(scope): description` (feat, fix, docs, test, chore, refactor).

## Processus par lot
Analyser → fichiers concernés → critères d'acceptation → développer → tester → corriger → relecture (agent spécialisé) → documenter → mettre à jour `docs/development-roadmap.md` et `docs/project-status.md` → commit.

## Autorisations
Demander avant : dépense, service facturé, mise en production, migration destructive, suppression de données réelles, utilisation de secrets externes, opération irréversible distante.
