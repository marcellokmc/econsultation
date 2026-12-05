# Journal des décisions (ADR)

| ID | Date | Décision | Raison | Alternatives écartées |
|---|---|---|---|---|
| ADR-001 | 2026-12-05 | Monorepo placé dans `agro-smart-factory/` à la racine du dépôt Git existant. | Le dépôt contient une application Flutter (e-consultation) de l'utilisateur ; ne rien écraser. | Écraser le dépôt ; nouveau dépôt (pas d'autorisation de créer un dépôt distant). |
| ADR-002 | 2026-12-05 | SQLAlchemy 2 **synchrone** + psycopg 3. | Simplicité, robustesse des transactions et des verrous `FOR UPDATE`, tests plus simples. Charge PME compatible. | Async (complexité accrue sans gain réel ici). |
| ADR-003 | 2026-12-05 | Isolation : `tenant_id` + filtres applicatifs + RLS PostgreSQL avec rôle applicatif non propriétaire. | Défense en profondeur. | Schéma par tenant (migrations lourdes), base par tenant (coût). |
| ADR-004 | 2026-12-05 | Un seul modèle `Item` (articles) avec `kind` ∈ {raw_material, packaging, semi_finished, finished_product, consumable, spare_part}. `Product` et `Ingredient` du cahier des charges sont des vues logiques de `Item`. | Une matière peut être ingrédient d'une recette et article stocké ; évite la duplication de la logique stock/lot. | Tables séparées Product/Ingredient (duplication). |
| ADR-005 | 2026-12-05 | Stock disponible calculé par agrégation du journal `stock_movements` (pas de colonne quantité modifiable). | Source de vérité unique, auditabilité. Index composite suffisant pour le volume PME ; cache matérialisé possible plus tard. | Table de soldes mise à jour (risque d'incohérence). |
| ADR-006 | 2026-12-05 | Copilote IA : interface `LLMProvider` avec implémentations Anthropic, OpenAI et `rule-based` (sans clé). | Indépendance fournisseur, fonctionnement et tests sans service payant. | Dépendance directe à un SDK. |
| ADR-007 | 2026-12-05 | Composants UI dans `apps/web/components/ui` (style shadcn/ui écrit dans le code), pas de package `ui` séparé pour l'instant. | Une seule application consommatrice ; évite un build de package. | Package partagé immédiat. |
| ADR-008 | 2026-12-05 | Quantités `NUMERIC(18,4)` en unité de base, montants `NUMERIC(18,2)` en devise du tenant (XOF par défaut). | Précision décimale, pas d'erreurs flottantes. | Float. |
| ADR-009 | 2026-12-05 | Synchronisation hors ligne par file d'opérations idempotentes (`client_op_id`) et non par réplication de base. | Contrôle métier à la synchro (stock, permissions), simplicité. | CRDT / réplication (surdimensionné). |
| ADR-010 | 2026-12-05 | Développement et tests sur PostgreSQL local (daemon Docker indisponible dans l'environnement de développement) ; Docker Compose fourni et documenté pour les autres environnements. | Contrainte d'environnement. | — |
