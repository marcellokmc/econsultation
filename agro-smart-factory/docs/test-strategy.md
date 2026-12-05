# Stratégie de test

## 1. Pyramide
| Niveau | Outil | Portée |
|---|---|---|
| Unitaire backend | pytest | Conversions d'unités, calculs de coûts/rendement, allocation FEFO/FIFO, règles qualité, outils IA. |
| Intégration backend | pytest + PostgreSQL réel + `TestClient` | API complète, transactions, RLS, flux métier bout en bout. |
| Sécurité | pytest | Accès inter-tenant, IDs manipulés, en-tête tenant forgé, permissions, jetons. |
| Frontend unitaire | Vitest + Testing Library | Composants, formulaires, file hors ligne, navigation par rôle. |
| E2E | Playwright | Connexion, navigation, responsive (360 px / 1280 px). |
| Charge | Locust | Listes paginées, synchronisation. |

## 2. Données de test
Uniquement synthétiques (fabriques `tests/factories.py`). Deux entreprises de filières différentes (épices et laiterie) sont créées pour chaque test d'isolation.

## 3. Base de test
Une base `asf_test` est recréée par migrations Alembic au début de la session de test (vérifie aussi que les migrations sont reproductibles). Chaque test s'exécute dans une transaction annulée ou sur des tenants uniques. L'application se connecte avec le rôle `asf_app` (soumis au RLS) pour que les tests reflètent la production.

## 4. Tests de sécurité obligatoires
1. Utilisateur A lit/modifie/supprime une ressource de l'entreprise B par ID → 404.
2. `X-Tenant-Id` d'une entreprise sans adhésion → 403.
3. Requête SQL directe sous rôle `asf_app` avec `app.tenant_id` = A ne voit aucune ligne de B (RLS).
4. Insertion avec `tenant_id` de B sous contexte A → refusée par RLS.
5. Permission manquante → 403 ; opérateur ne peut pas libérer un lot.
6. Jeton expiré / refresh révoqué → 401.
7. Entreprise suspendue → 403.
8. Copilote : ne renvoie jamais de données d'un autre tenant, refuse les outils non autorisés.

## 5. Tests hors connexion
Saisie locale (outbox), synchronisation, rejeu de la même opération (doublon → `duplicate`), conflit de stock (→ `rejected`), reprise après coupure (file conservée), opérations interdites hors ligne refusées.

## 6. Scénario d'acceptation bout en bout
1. Créer deux entreprises (épices, laiterie) et leurs administrateurs.
2. Vérifier l'isolation.
3. Créer articles, fournisseurs, entrepôts, recette approuvée.
4. Réceptionner des matières (lots, péremption) → contrôle réception.
5. Créer un OF, consommer (FEFO), déclarer production et pertes.
6. Contrôle produit fini → libération par le responsable qualité.
7. Commande client, expédition, facture.
8. Traçabilité amont/aval et simulation de rappel.
9. Rapport d'écart OF (rendement, coût réel vs théorique).
10. Copilote : bilan de production, réapprovisionnement.
11. Synchronisation hors ligne sans doublon.

Implémenté dans `apps/api/tests/test_e2e_flow.py`.

## 7. Couverture
Objectif ≥ 80 % sur `app/services` ; rapport dans `docs/testing/coverage-report.md`.
