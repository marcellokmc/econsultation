# Architecture technique — AGRO SMART FACTORY

> Statut : v1 (Phase 0). Toute modification structurante doit être consignée dans `decisions-log.md`.

## 1. Vue d'ensemble

```
            ┌───────────────────────────────────────────────┐
            │  Navigateur / PWA (Next.js, React, TS)        │
            │  - Service Worker (cache ressources)          │
            │  - IndexedDB (données synchronisées + file)   │
            └──────────────┬────────────────────────────────┘
                           │ HTTPS / JSON (JWT Bearer)
            ┌──────────────▼────────────────────────────────┐
            │  API FastAPI (apps/api)                       │
            │  - Auth / RBAC / Tenant resolver              │
            │  - Modules métier (services + routers)        │
            │  - Sync endpoint idempotent                   │
            │  - AGRO AI COPILOT (outils typés)             │
            └───┬──────────────┬──────────────┬─────────────┘
                │              │              │
        ┌───────▼──────┐ ┌─────▼─────┐ ┌──────▼──────────────┐
        │ PostgreSQL   │ │  Redis    │ │ Stockage S3 / local │
        │ + RLS        │ │ cache/jobs│ │ (documents)         │
        └──────────────┘ └───────────┘ └─────────────────────┘
                │
        ┌───────▼───────────────┐   ┌───────────────────────────┐
        │ background-jobs       │   │ Fournisseurs IA externes  │
        │ (alertes, rapports)   │   │ (Anthropic / OpenAI)      │
        └───────────────────────┘   │ via interface Provider    │
                                    └───────────────────────────┘
        Webhooks sortants → n8n → e-mail / WhatsApp Business
```

## 2. Choix technologiques argumentés

| Domaine | Choix | Justification |
|---|---|---|
| Frontend | Next.js (App Router) + React + TypeScript strict | Écosystème mature, SSR/CSR, PWA possible, recrutement facile en Afrique de l'Ouest. |
| UI | Tailwind CSS + composants style shadcn/ui (copiés dans le code) | Pas de dépendance runtime lourde, personnalisable aux couleurs de la marque. |
| Données côté client | TanStack Query + IndexedDB (`idb`) | Cache, invalidation, mode hors connexion. |
| Formulaires | React Hook Form + Zod | Validation typée partagée. |
| Graphiques | Recharts | Simple, léger. |
| Backend | Python 3.12+ / FastAPI / SQLAlchemy 2 (sync, psycopg 3) / Pydantic v2 | Typage, OpenAPI automatique, écosystème data/IA (pandas, scikit-learn) dans le même langage. SQLAlchemy **synchrone** : plus simple à tester et à raisonner ; FastAPI exécute les endpoints sync dans un pool de threads, largement suffisant pour une PME. |
| Migrations | Alembic | Schéma versionné et reproductible. |
| Base | PostgreSQL 16 + Row Level Security | Intégrité transactionnelle (stocks), RLS pour l'isolation multi-tenant en défense en profondeur. |
| Cache / jobs | Redis (optionnel en dev) | Rate limiting, cache, file de tâches. |
| Fichiers | Interface `StorageBackend` (local FS en dev, S3 compatible en prod : MinIO, Scaleway, AWS) | Hébergement flexible et économique. |
| IA | Interface `LLMProvider` (Anthropic, OpenAI, `rule-based` hors ligne) | Indépendance fournisseur ; fonctionnement dégradé sans clé API. |
| Prévisions | pandas + scikit-learn (régression / lissage) | Modèles légers, explicables, exécutables sur un petit serveur. |
| Automatisation | Webhooks signés HMAC → n8n | n8n auto-hébergeable, pas de coût de licence. |

## 3. Organisation du monorepo

```
agro-smart-factory/
├── apps/api            # Backend FastAPI (domaines métier, auth, IA, sync)
│   ├── app/core        # config, sécurité, base de données, erreurs, logs
│   ├── app/models      # modèles SQLAlchemy (un fichier par domaine)
│   ├── app/schemas     # schémas Pydantic (entrée/sortie API)
│   ├── app/services    # logique métier pure (testable sans HTTP)
│   ├── app/api/v1      # routers FastAPI (fins : validation → service)
│   ├── app/ai          # copilote : providers, outils, orchestrateur
│   ├── app/sectors     # modèles de configuration par filière (données)
│   ├── alembic         # migrations
│   └── tests           # pytest (unitaires, intégration, sécurité)
├── apps/web            # Frontend Next.js (PWA)
├── packages/shared-types  # types TS générés depuis l'OpenAPI
├── packages/validation    # schémas Zod partagés
├── services/ai-engine     # moteur de prévision (pandas/sklearn), importé par l'API
├── services/background-jobs  # tâches planifiées (alertes stock, péremption, rapports)
├── services/integrations  # webhooks, n8n, e-mail, WhatsApp
├── infrastructure      # Docker, déploiement, monitoring
└── docs
```

Adaptation justifiée : `packages/ui` n'est pas créé séparément au départ ; les composants UI vivent dans `apps/web/components/ui` tant qu'une seule application les consomme (évite une complexité de build inutile). Il sera extrait si une seconde application apparaît (voir ADR-007).

## 4. Architecture backend en couches

1. **Router** (`app/api/v1/*.py`) : désérialisation, dépendances (`CurrentContext`), permission requise, appel du service, sérialisation.
2. **Service** (`app/services/*.py`) : règles métier, transactions, invariants (stock non négatif, recette approuvée immuable, libération qualité…). Les services reçoivent une `Session` et un `TenantContext` explicites.
3. **Modèles** : SQLAlchemy 2 déclaratif, mixins `TenantMixin`, `TimestampMixin`, `SoftDeleteMixin`.
4. **Erreurs** : exceptions métier (`DomainError`, `NotFound`, `PermissionDenied`, `Conflict`, `ValidationFailed`) traduites centralement en JSON `{ "error": {code, message, details} }`.
5. **Logs** : JSON structurés (request_id, tenant_id, user_id, path, durée).

## 5. Multi-tenant

- Chaque table métier porte `tenant_id UUID NOT NULL` + index.
- Le tenant actif est **résolu côté serveur** : le client envoie `X-Tenant-Id` uniquement comme *sélection* ; le serveur vérifie qu'il existe une `UserMembership` active de l'utilisateur pour ce tenant et que l'entreprise n'est pas suspendue. Sinon → 403. Sans en-tête, le tenant par défaut de l'utilisateur est utilisé.
- Chaque requête ouvre une transaction et exécute `set_config('app.tenant_id', <uuid>, true)` (portée transaction).
- **RLS** : politique `tenant_isolation` sur toutes les tables métier :
  `USING (tenant_id = current_setting('app.tenant_id', true)::uuid) WITH CHECK (idem)`.
  L'application se connecte avec un rôle **non propriétaire, sans BYPASSRLS** (`asf_app`) ; les migrations utilisent le rôle propriétaire (`asf_owner`).
- Tables globales (sans RLS) : `companies`, `users`, `user_memberships`, `roles`, `permissions`, `role_permissions`, `subscriptions`, `refresh_tokens`, `audit_logs` (filtrées explicitement dans le code). Les rôles personnalisés sont portés par tenant (`roles.tenant_id` nullable = rôle système).
- Double barrière : les services filtrent aussi par `tenant_id` (défense en profondeur) ; les tests vérifient les deux couches séparément.

## 6. Authentification et autorisations

- Mots de passe : Argon2id.
- Access token JWT (HS256, 15 min) + refresh token opaque (30 j) stocké haché, rotation à chaque usage, révocation à la déconnexion.
- RBAC : `Permission` (code `module.action`, ex. `stock.write`, `quality.release`), `Role` → permissions, `UserMembership(user, company, role)`.
- Rôles système : `platform_admin` (administration centrale, hors tenant), `company_admin`, `production_manager`, `quality_manager`, `storekeeper`, `operator`, `maintenance_tech`, `sales`, `finance`, `hr`, `viewer`.
- La navigation frontend est filtrée selon les permissions renvoyées par `/auth/me`, mais **toute** vérification fait foi côté API.

## 7. Domaines métier clés

### Stocks — journal comme source de vérité
- `stock_movements` est **append-only** (aucune mise à jour/suppression applicative). Quantité signée en unité de base de l'article.
- Le stock disponible = somme des mouvements par (article, lot, entrepôt). Index composite pour l'agrégation.
- Toute sortie verrouille la ligne du lot (`SELECT … FOR UPDATE`) puis vérifie le solde → pas de stock négatif même en concurrence.
- Allocation automatique FEFO (péremption) ou FIFO (réception) selon le paramètre de l'article / de la filière.
- Corrections = mouvement d'ajustement motivé, jamais une modification de quantité.

### Production
- `ProductionOrder` lié à une `RecipeVersion` **approuvée** (figée).
- Consommations, productions (création de lots de produits finis) et pertes sont des enregistrements qui génèrent des mouvements.
- Rapport d'écart : prévu vs réel (quantités, matières théoriques vs consommées, pertes, rendement, coût théorique vs réel).

### Qualité / HACCP
- Plans de contrôle et points HACCP (CCP / PRPo) avec limites critiques paramétrables, validées par un responsable (`validated_by`).
- Une mesure hors limite crée automatiquement une non-conformité.
- Les lots produits sont créés en statut `quarantine` si l'article l'exige ; la **libération** (`released`) est une action humaine avec permission `quality.release`, refusée si une non-conformité critique est ouverte. L'IA et la synchronisation hors ligne ne peuvent jamais libérer.

### Traçabilité
- Graphe dérivé des données : réception (fournisseur) → lot → consommations → OF → lots produits → expéditions → clients.
- Parcours amont/aval récursif, simulation de rappel (quantités en stock, expédiées, clients à contacter).
- `traceability_events` : journal chronologique horodaté des événements de lot.

### Unités
- `units` par tenant : dimension (`mass`, `volume`, `count`) et facteur vers l'unité de base de la dimension (kg, L, unité).
- Conversion dans une même dimension : explicite via facteurs. Conversion masse↔volume : **uniquement** si l'article a une densité validée (`density_kg_per_l`), sinon erreur.
- Unités spécifiques (carton, sac de 50 kg) : conversions propres à l'article (`item_unit_conversions`).

### Filières
- `app/sectors/*.py` : données déclaratives (unités par défaut, catégories d'articles, points HACCP types, paramètres de contrôle, stratégie FEFO/FIFO). Appliquées à la création de l'entreprise — **aucune règle de filière n'est codée dans le noyau**.

## 8. AGRO AI COPILOT

```
Question → Orchestrateur → (1) contexte tenant/permissions
                         → (2) LLMProvider.chat(messages, tools=outils autorisés)
                         → (3) appel d'outils métier typés (lecture seule, filtrés par tenant)
                         → (4) réponse + sources + données manquantes
                         → (5) AIConversation + AIAuditLog
```
- Aucune requête SQL libre : les outils sont des fonctions Python appelant les services, avec schéma JSON d'entrée.
- La liste d'outils exposée dépend des permissions de l'utilisateur.
- Clés API uniquement en variables d'environnement serveur. Sans clé : provider `rule-based` (routage par intentions) — le copilote reste utile et testable.
- Prévisions : uniquement si l'historique est suffisant (seuil configurable) ; la réponse indique la période et l'incertitude.

## 9. Mode hors connexion

- Service worker : cache des ressources statiques et pages essentielles (stale-while-revalidate pour les GET API listés).
- IndexedDB : instantanés des référentiels (articles, lots, entrepôts, OF en cours) + file `outbox`.
- Chaque opération a un `client_op_id` (UUID v4) et `client_timestamp`. Endpoint `POST /sync/operations` : traitement idempotent (table `sync_operations` unique sur `(tenant_id, client_op_id)`), réponse par opération : `applied`, `duplicate`, `rejected` (avec raison), `conflict`.
- Opérations autorisées hors ligne : réception, consommation, déclaration de production, perte, mesure qualité, relevé énergie, présence. Interdites : libération qualité, approbation recette, clôture OF.

## 10. Sécurité transverse
Voir `security-plan.md` : en-têtes HTTP, CORS restreint, rate limiting login, validation stricte, journal d'audit, secrets via env, dépendances auditées (pip-audit, npm audit).

## 11. Observabilité
Logs JSON, endpoint `/health` et `/health/ready`, métriques Prometheus (`/metrics`) optionnelles, request-id propagé.
