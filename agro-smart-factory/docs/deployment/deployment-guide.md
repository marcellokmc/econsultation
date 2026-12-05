# Guide de déploiement — AGRO SMART FACTORY

> Aucun déploiement sur un environnement réel ne doit être fait sans l'autorisation explicite du propriétaire du projet. Ce guide décrit la procédure ; il ne l'exécute pas.

## 1. Architecture cible (un serveur, PME)
`Caddy` (TLS Let's Encrypt automatique, en-têtes de sécurité) → `web` (Next.js, :3000) et `api` (FastAPI/uvicorn, :8000) ; `postgres` 16 (aucun port publié), `redis` 7, `minio` (stockage S3 des documents), `dispatcher` (livraison des webhooks/e-mails), `migrate` (Alembic, exécuté une fois à chaque démarrage). Fichier : `infrastructure/deployment/docker-compose.prod.yml`.

Ressources minimales conseillées : 2 vCPU, 4 Go RAM, 40 Go SSD, sauvegardes hors site.

## 2. Préparation du serveur
1. Linux à jour, Docker Engine + plugin Compose, pare-feu n'ouvrant que 22 (SSH par clé), 80 et 443.
2. DNS : enregistrement A/AAAA du domaine vers le serveur.
3. Cloner le dépôt dans `/opt/asf`, créer `/opt/asf/agro-smart-factory/.env` (`chmod 600`) à partir de `.env.example`.

## 3. Variables obligatoires en production
| Variable | Rôle | Génération |
|---|---|---|
| `JWT_SECRET` | signature des jetons (≥ 32 caractères ; l'API refuse de démarrer avec la valeur de développement) | `openssl rand -base64 48` |
| `POSTGRES_SUPERUSER_PASSWORD`, `ASF_OWNER_PASSWORD`, `ASF_APP_PASSWORD` | rôles PostgreSQL (superutilisateur, propriétaire du schéma, applicatif sous RLS) | `openssl rand -base64 32` |
| `S3_ACCESS_KEY`, `S3_SECRET_KEY` | MinIO / S3 | idem |
| `DOMAIN`, `ACME_EMAIL` | nom de domaine et contact Let's Encrypt | — |

Optionnelles : `AI_PROVIDER` (`rule-based` par défaut, aucune donnée ne sort), `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` (**service facturé : accord du propriétaire requis**), `WEBHOOK_URL` + `WEBHOOK_SIGNING_SECRET` (n8n), `SMTP_*` (alertes e-mail).

## 4. Premier démarrage
```bash
cd /opt/asf/agro-smart-factory
docker compose -f infrastructure/deployment/docker-compose.prod.yml --env-file .env up -d --build
docker compose -f infrastructure/deployment/docker-compose.prod.yml logs -f migrate api
```
Le script `infrastructure/docker/postgres/01-roles.sh` crée au premier démarrage les rôles `asf_owner` (propriétaire, migrations) et `asf_app` (NOBYPASSRLS). Créer ensuite l'administrateur plateforme (mot de passe lu sans écho) :
```bash
docker compose -f infrastructure/deployment/docker-compose.prod.yml exec api python -m app.scripts.create_platform_admin --email ops@votre-domaine.bf
```
Puis se connecter sur `https://<domaine>`, créer les entreprises (modèle de filière, plan) depuis l'administration centrale. **Ne jamais exécuter `seed_demo` en production** (le script le refuse).

## 5. Mise à jour
1. Sauvegarde : `COMPOSE_FILE=infrastructure/deployment/docker-compose.prod.yml scripts/backup-db.sh`.
2. `git pull` sur la branche validée, relire `alembic/versions` : une migration destructive (suppression de colonne/table) exige une sauvegarde vérifiée **et** une autorisation.
3. `docker compose ... up -d --build` (le service `migrate` applique `alembic upgrade head` avant le démarrage de l'API).
4. Vérifier `https://<domaine>/health/ready` et les journaux.

Retour arrière : redéployer l'image précédente ; si une migration a été appliquée, restaurer la sauvegarde dans une **nouvelle** base (`scripts/restore-db.sh <dump> asf_restore --i-understand`), vérifier, puis basculer.

## 6. Sauvegardes
- `scripts/backup-db.sh` : `pg_dump` format custom, empreinte SHA-256, contrôle `pg_restore --list`, rétention `BACKUP_RETENTION_DAYS` (14 j). Cron quotidien conseillé : `15 2 * * * cd /opt/asf/agro-smart-factory && COMPOSE_FILE=infrastructure/deployment/docker-compose.prod.yml scripts/backup-db.sh >> /var/log/asf-backup.log 2>&1`.
- Copier `BACKUP_DIR` hors site (chiffré). Sauvegarder aussi le volume MinIO (`miniodata`).
- Tester une restauration chaque mois dans une base temporaire.

## 7. Rotation des secrets
| Secret | Procédure | Effet |
|---|---|---|
| `JWT_SECRET` | changer la valeur, redémarrer `api` | toutes les sessions sont invalidées (reconnexion). |
| `ASF_APP_PASSWORD` | `ALTER ROLE asf_app PASSWORD '…'` puis mettre à jour `.env`, redémarrer `api`, `dispatcher` | courte coupure. |
| Clé IA | remplacer la variable, redémarrer `api` | aucun. |
| `WEBHOOK_SIGNING_SECRET` | mettre à jour simultanément n8n et `.env`, redémarrer `dispatcher` | les livraisons échouées sont retentées. |

## 8. Intégration n8n
Dans n8n : nœud *Webhook* (POST) → nœud *Code* qui vérifie `X-ASF-Signature` (HMAC-SHA256 de `timestamp + "." + corps brut`, voir `docs/api-specification.md`) et rejette un horodatage > 5 min → routage par `X-ASF-Event`. Utiliser `X-ASF-Delivery` pour ignorer les doublons.

## 9. Supervision
Voir `infrastructure/monitoring/README.md` (sondes `/health` et `/health/ready`, journaux JSON, requêtes de suivi des coûts IA et seuils d'alerte). Suivre aussi `integration_events` en statut `failed`.

## 10. Hors connexion (sites à réseau instable)
L'application web est une PWA : installer depuis le navigateur sur tablette. Les saisies terrain autorisées sont mises en file locale et synchronisées au retour du réseau ; les décisions critiques (libération de lot, clôture d'OF, approbation de recette, ajustements) exigent une connexion.

## 11. CI/CD
`.github/workflows/agro-smart-factory-ci.yml` (lint, typage, tests backend sur PostgreSQL, tests et build frontend). Déclenchement **manuel** (`workflow_dispatch`) pour éviter toute consommation de minutes facturées sans accord ; passer à `push`/`pull_request` quand le propriétaire le décide.
