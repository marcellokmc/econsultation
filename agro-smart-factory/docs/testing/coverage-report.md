# Rapport de tests et de couverture — 2026-12-05

Commande : `cd apps/api && uv run pytest -q -p no:logging --cov=app` (base `asf_test` recréée par Alembic à chaque exécution, connexion applicative `asf_app` sous RLS, données synthétiques `@example.com`).

**Résultat : 135 tests réussis, 0 échec. Couverture backend : 88 %.** `ruff` et `mypy app` : aucune erreur.

| Fichier de tests | Tests | Ce qui est vérifié |
|---|---|---|
| test_auth_admin.py | 19 | auth, rotation des refresh tokens, verrouillage après échecs, administration centrale et entreprise, rôles personnalisés |
| test_tenant_isolation.py | 13 | en-tête tenant forgé, IDs étrangers, RLS en SQL direct (lecture, insertion, mise à jour), rôle sans BYPASSRLS, **toutes** les tables métier sous RLS, journal de stock append-only |
| test_units.py | 4 | conversions, densité obligatoire masse↔volume |
| test_stock.py | 14 | réception, FEFO/FIFO, refus du négatif, concurrence, inventaire, transferts |
| test_production.py | 10 | recettes versionnées, OF, consommations, rendement, coûts, clôture |
| test_quality.py | 9 | HACCP validé, NC automatiques, blocage CCP, libération humaine seule, rejet motivé définitif, isolation |
| test_e2e_flow.py | 1 | réception → production → contrôle → libération → expédition → traçabilité amont/aval → rappel |
| test_operations.py | 7 | maintenance (préventif, pièces, KPI MTBF/MTTR), RH (salaire masqué sans `hr.read`), énergie, isolation |
| test_insights.py | 9 | documents (versions, journal, archive), coûts, tableau de bord filtré par permission, rapports JSON/XLSX/PDF, notifications, recherche |
| test_ai.py | 13 (30 avec paramètres) | outils filtrés par permission, lecture seule (savepoint annulé), pas de recette, repli local, boucles Anthropic et OpenAI avec clients simulés, chaque intention du moteur à règles, prévisions « données insuffisantes » |
| test_sync.py | 6 | idempotence, opérations interdites hors ligne, permissions, conflits, ordre, horodatage futur |
| test_security_regressions.py | 9 | non-régression de l'audit de sécurité (voir `docs/security/audit-report.md`) |
| test_integrations.py | 6 | outbox transactionnel, webhook signé vérifié, signature falsifiée/expirée rejetée, back-off puis abandon, e-mail lot rejeté, isolation |

## Couverture par zone (extraits)
| Zone | Couverture |
|---|---|
| services métier (stock, production, qualité, ventes, opérations, sync, intégrations) | 82 – 97 % |
| API v1 | 54 – 100 % (catalogue 54 %, ventes 66 % : routes de liste/lecture simples) |
| IA | service 100 %, outils 78 %, Anthropic 82 %, OpenAI 81 % (clients simulés, aucun appel facturé), prévisions 73 %, moteur à règles 70 % |

## Limites connues
- Pas de test réel contre un fournisseur IA (facturé ; requiert l'accord du propriétaire).
- Docker indisponible dans l'environnement de développement : images et compose validés syntaxiquement, non exécutés (ADR-010).
- Test de charge fourni (`tests/load/locustfile.py`) mais non exécuté contre un environnement de préproduction.
- Tests frontend : voir `apps/web` (`npm run test`).
