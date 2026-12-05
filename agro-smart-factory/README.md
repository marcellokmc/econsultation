# AGRO SMART FACTORY

Plateforme SaaS multi-entreprises de pilotage industriel pour l'agroalimentaire (Burkina Faso, Afrique de l'Ouest) : production, stocks par lots (FEFO/FIFO), qualité/HACCP, recettes confidentielles, traçabilité et rappel, maintenance, ventes, coûts de revient, RH (sans paie), énergie, documents, copilote IA en lecture seule, saisie hors connexion.

## Structure
```
apps/api      FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL (RLS)   → docs/api-specification.md
apps/web      Next.js · TypeScript strict · Tailwind · TanStack Query · PWA
infrastructure docker (init rôles PostgreSQL), deployment (compose prod + Caddy), monitoring
scripts       dev-db.sh, backup-db.sh, restore-db.sh
tests/load    locustfile.py (charge)
docs          architecture, base de données, API, sécurité, tests, déploiement, état du projet
```

## Démarrage local (sans Docker)
Prérequis : Python 3.12 + `uv`, Node 20+, PostgreSQL 16 local.
```bash
scripts/dev-db.sh                         # rôles asf_owner / asf_app, bases asf_dev et asf_test
cp .env.example .env                      # valeurs de développement, aucun secret réel
cd apps/api && uv sync && uv run alembic upgrade head
uv run python -m app.scripts.create_platform_admin --email admin@example.com
uv run python -m app.scripts.seed_demo    # entreprise fictive « Saveurs du Sahel (démo) »
uv run uvicorn app.main:app --reload      # http://localhost:8000/docs
cd ../web && npm install && npm run dev   # http://localhost:3000
```

## Avec Docker
```bash
docker compose up -d --build              # postgres, redis, minio, api, web
```
Production : `docs/deployment/deployment-guide.md` (aucun déploiement réel sans autorisation).

## Qualité
```bash
cd apps/api && uv run pytest -q && uv run ruff check . && uv run mypy app
cd apps/web && npm run test && npm run typecheck && npm run lint
```

## Principes non négociables
Isolation par entreprise (tenant résolu côté serveur + RLS PostgreSQL), journal de stock append-only, libération des lots exclusivement humaine, IA limitée à des outils typés en lecture seule filtrés par permission, aucun secret dans le dépôt. Voir `CLAUDE.md` et `docs/security-plan.md`.

## Documentation
- État d'avancement : `docs/project-status.md`
- Architecture : `docs/architecture.md` · décisions : `docs/decisions-log.md`
- Base de données : `docs/database/database-design.md`
- API : `docs/api-specification.md`, `docs/api/openapi.json`
- Sécurité : `docs/security-plan.md`, `docs/security/audit-report.md`
- Tests : `docs/test-strategy.md`, `docs/testing/coverage-report.md`
- Utilisateurs : `docs/product/user-guide.md`
