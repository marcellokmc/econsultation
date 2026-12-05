# Conception de la base de données

PostgreSQL 16 · SQLAlchemy 2 · migrations Alembic (`apps/api/alembic/versions`). 76 tables.

## 1. Principes
- **Multi-entreprise** : chaque table métier porte `tenant_id` (FK `companies.id`) et une politique RLS `tenant_isolation` (`ENABLE` + `FORCE ROW LEVEL SECURITY`) : `tenant_id = current_setting('app.tenant_id')::uuid`. Le paramètre est posé au début de chaque transaction par l'API (`app/core/db.py`), à partir du tenant résolu côté serveur. Le rôle applicatif `asf_app` n'est ni propriétaire ni `BYPASSRLS` ; un test vérifie que **toute** table non globale a sa politique (`tests/test_tenant_isolation.py::test_every_tenant_table_has_rls`).
- **Tables globales** (sans RLS, accès contrôlé par l'application) : `companies`, `users`, `user_memberships`, `roles` (rôles système `tenant_id NULL` + rôles personnalisés), `permissions`, `role_permissions`, `subscriptions`, `refresh_tokens`, `audit_logs`.
- **Clés** UUID v4 ; horodatages `timestamptz` UTC ; quantités `NUMERIC(18,4)` en unité de base de l'article ; montants `NUMERIC(18,2)` dans la devise du tenant (XOF par défaut).
- **Numérotation** sans trou par tenant et préfixe via `document_sequences` (verrou de ligne) : `OF`, `REC`, `BC`, `INV`, `NC`, `CMD`, `BL`, `FAC`, `MNT`, `RCL`, `LOT`…
- **Suppression logique** (`deleted_at`) des référentiels ; aucune suppression physique de données métier par l'application.

## 2. Domaines
| Domaine | Tables |
|---|---|
| Identité & administration | companies, sites, users, user_memberships, roles, permissions, role_permissions, subscriptions, refresh_tokens, audit_logs, document_sequences |
| Référentiels | units, item_unit_conversions, item_categories, items, suppliers, customers, warehouses |
| Stocks | stock_lots, **stock_movements** (journal), receipts, receipt_lines, purchase_orders, purchase_order_lines, inventory_counts, inventory_count_lines |
| Recettes & production | recipes, recipe_versions, recipe_lines, production_lines, production_orders, production_consumptions, production_records, production_losses, production_operators |
| Qualité / HACCP | haccp_points, haccp_monitoring_records, quality_plans, quality_checkpoints, quality_checks, quality_check_results, non_conformities, corrective_actions, lot_release_decisions, customer_complaints, quality_audits |
| Traçabilité | traceability_events (+ liens lot ↔ OF ↔ réception ↔ expédition) |
| Ventes | customer_prices, sales_orders, sales_order_lines, shipments, shipment_lines, invoices, invoice_lines |
| Maintenance | machines, maintenance_plans, maintenance_orders, maintenance_part_usages |
| RH (sans paie) | positions, teams, employees, attendances, trainings, training_participations, qualifications |
| Énergie & déchets | energy_readings, waste_records |
| Documents | documents, document_versions, document_access_logs |
| IA | ai_conversations, ai_messages, ai_audit_logs |
| Plateforme | notifications, sync_operations (idempotence hors ligne), integration_events (outbox) |

## 3. Journal de stock (source de vérité)
- `stock_movements` est **append-only** : le rôle `asf_app` n'a ni `UPDATE` ni `DELETE` (test `test_stock_ledger_is_append_only_for_app_role`). Une correction = mouvement inverse motivé.
- Solde d'un lot/entrepôt = `SUM(quantity)` ; index `ix_stock_movements_balance (tenant_id, item_id, lot_id, warehouse_id)`.
- Sorties : verrou `FOR UPDATE` des lots candidats, allocation FEFO (péremption) ou FIFO (date d'entrée), refus du stock négatif.
- Un lot porte un statut qualité (`quarantine`, `released`, `blocked`, `rejected`) ; seuls les lots libérés sont expédiables ; la libération est une décision humaine tracée (`lot_release_decisions`).

## 4. Recettes confidentielles
Les versions de recette approuvées sont immuables. Les lignes de recette ne sont exposées qu'avec `recipes.read` dans le tenant propriétaire ; aucun outil IA, rapport transverse, webhook ou instantané hors ligne ne contient de formulation.

## 5. Migrations
| Révision | Contenu |
|---|---|
| `e6dd8ca62588` | schéma initial |
| `a1b2c3d4e5f6` | rôles, droits, politiques RLS, journal de stock append-only |
| `01ade198061a` | outbox `integration_events` (RLS, sans DELETE) + FK manquante `stock_lots.production_order_id` |

Règle : toute modification de schéma = nouvelle révision ; toute nouvelle table métier = politique RLS dans la même migration + test d'isolation. Les migrations destructives exigent sauvegarde vérifiée et autorisation.
