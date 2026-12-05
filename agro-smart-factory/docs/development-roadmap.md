# Feuille de route et backlog technique

Légende statut : ✅ terminé · 🟡 en cours · ⬜ à faire. Chaque lot n'est « terminé » qu'avec ses tests verts.

## Jalons
| Jalon | Contenu | Critère de sortie |
|---|---|---|
| J0 | Phase 0 — audit, docs, agents, backlog | Docs créés, architecture validée. |
| J1 | Phase 1 — fondations | Auth, multi-tenant + RLS testés, admin centrale, shell UI + login. |
| J2 | Phase 2 — MVP industriel | Flux réception → OF → qualité → expédition → traçabilité, testé de bout en bout. |
| J3 | Phase 3 — modules avancés | Maintenance, ventes, finance, RH, énergie, documents, rapports. |
| J4 | Phase 4 — IA | Copilote avec outils, rapports, prévisions, anomalies. |
| J5 | Phase 5 — hors connexion | PWA, IndexedDB, synchro idempotente, conflits. |
| J6 | Phase 6 — industrialisation | Docker prod, CI/CD, sauvegardes, monitoring, staging. |

## Backlog par lots

### Lot 1 — Socle backend (J1)
- L1.1 Configuration (pydantic-settings), logs JSON, erreurs centralisées, health.
- L1.2 Base : engine, session par requête, mixins, `set_config` tenant.
- L1.3 Modèles identité : Company, Site, User, Role, Permission, RolePermission, UserMembership, Subscription, RefreshToken, AuditLog.
- L1.4 Auth : login, refresh (rotation), logout, me, changement de mot de passe, rate limiting.
- L1.5 RBAC : catalogue de permissions, rôles système, dépendance `require(permission)`.
- L1.6 Administration centrale : CRUD entreprises, suspension/activation, abonnements, utilisateurs d'une entreprise.
- L1.7 Administration entreprise : sites, utilisateurs, rôles personnalisés, unités, paramètres filière.
- L1.8 Migrations Alembic + rôles DB + politiques RLS.
- **Acceptation** : tests auth, permissions, isolation API & RLS passent.

### Lot 2 — Référentiels & stocks (J2)
- L2.1 Unités & conversions (densité validée pour masse↔volume).
- L2.2 Articles (Item) multi-types, catégories, seuils de réapprovisionnement, stratégie FEFO/FIFO.
- L2.3 Fournisseurs, entrepôts.
- L2.4 Lots (péremption, statut qualité) et journal de mouvements append-only.
- L2.5 Réceptions, sorties, transferts, ajustements, inventaires (comptage → écarts → ajustements).
- L2.6 Allocation FEFO/FIFO, verrouillage concurrentiel, interdiction du négatif.
- L2.7 Alertes (stock bas, péremption proche), bons de commande fournisseurs.
- **Acceptation** : tests de soldes, FEFO, concurrence, inventaire, isolation.

### Lot 3 — Recettes & production (J2)
- L3.1 Recettes, versions, lignes, validation (approbation immuable), coût théorique.
- L3.2 Lignes de production, OF (cycle de vie), planification, affectation opérateurs.
- L3.3 Consommations (auto FEFO ou lot choisi), déclarations de production (création de lots), pertes, temps.
- L3.4 Rapport d'écart prévu/réel, rendement, coût réel, clôture.
- **Acceptation** : tests de calcul (rendement, coûts), cycle de vie, cohérence stock.

### Lot 4 — Qualité/HACCP & traçabilité (J2)
- L4.1 Points HACCP (CCP/PRPo), plans de contrôle et points de contrôle, validation des limites.
- L4.2 Contrôles (réception, en cours, produit fini), conformité automatique, NC auto, actions correctives, vérification.
- L4.3 Libération/rejet/blocage des lots (permission, garde-fous).
- L4.4 Traçabilité amont/aval, journal d'événements, QR/codes-barres, simulation de rappel.
- L4.5 Réclamations clients, audits.
- **Acceptation** : test d'intégration complet réception → expédition → traçabilité.

### Lot 5 — Ventes, maintenance, finance, RH, énergie, documents (J3)
- L5.1 Clients, tarifs, commandes, expéditions (lots libérés uniquement), factures.
- L5.2 Machines, ordres de maintenance, préventif périodique, pièces, arrêts, disponibilité.
- L5.3 Coûts de revient par OF et par produit, marges, prévisionnel vs réel, paramètres de taux.
- L5.4 Employés, équipes, présences, formations, habilitations.
- L5.5 Relevés énergie/eau/combustibles/déchets, indicateurs par unité produite.
- L5.6 Documents versionnés, stockage, journal des consultations.
- L5.7 Tableau de bord et rapports, export Excel/PDF.

### Lot 6 — Frontend (J1→J3, en parallèle de l'API)
- L6.1 Shell : thème, barre latérale par rôle, sélection d'entreprise, login, recherche globale.
- L6.2 Composants : DataTable (filtres, pagination, export CSV), formulaires RHF+Zod, dialogues de confirmation, toasts, états vides/chargement/erreur.
- L6.3 Pages de chaque module.
- L6.4 Tests (Vitest + Testing Library ; Playwright pour parcours critiques).

### Lot 7 — AGRO AI COPILOT (J4)
- L7.1 Interface provider (Anthropic, OpenAI, rule-based).
- L7.2 Outils métier typés filtrés par permissions.
- L7.3 Orchestrateur, conversations, audit.
- L7.4 Rapports automatiques, prévisions (ventes, besoins matières), anomalies.

### Lot 8 — Hors connexion (J5)
- L8.1 Manifest, service worker, cache.
- L8.2 IndexedDB, file outbox, statut de synchro.
- L8.3 Endpoint `/sync/operations` idempotent, conflits.
- L8.4 Tests de reprise.

### Lot 9 — Industrialisation (J6)
- Dockerfiles prod, docker-compose, CI GitHub Actions, sauvegardes `pg_dump`, monitoring, guide de déploiement, tests de charge (Locust).

## Statut au 2026-12-05
Lots 0–5 et 7 : ✅ · Lot 6 (frontend) : 🟡 · Lot 8 : ✅ API, 🟡 client PWA · Lot 9 : ✅ écrit, ⬜ exécution Docker en préproduction. Détail dans `project-status.md`.
