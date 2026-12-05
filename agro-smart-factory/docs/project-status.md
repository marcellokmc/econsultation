# État du projet — AGRO SMART FACTORY

_Dernière mise à jour : 2026-12-05 · branche `claude/determined-goldberg-rj2wrc`_

## Synthèse
Le backend est complet sur tous les modules du cahier des charges et testé : 135 tests, 88 % de couverture, ruff et mypy sans erreur. L'isolation entre entreprises est vérifiée au niveau API et en SQL direct (RLS). Le frontend Next.js (PWA) est en cours de finalisation. L'infrastructure de déploiement (Docker, Caddy, sauvegardes, CI manuelle) est écrite mais n'a pas pu être exécutée ici, faute de démon Docker (ADR-010).

## Avancement par lot
| Lot | Contenu | Statut |
|---|---|---|
| 0 | Docs, architecture, ADR, agents, backlog | ✅ |
| 1 | Socle : auth JWT + refresh rotatif, RBAC, multi-tenant + RLS, administration centrale et entreprise | ✅ |
| 2 | Référentiels, unités, journal de stock append-only, FEFO/FIFO, inventaires, achats | ✅ |
| 3 | Recettes versionnées confidentielles, OF, consommations, rendements, coûts | ✅ |
| 4 | Qualité/HACCP, NC/CAPA, libération humaine, traçabilité, rappel | ✅ |
| 5 | Ventes/facturation, maintenance (GMAO), coûts de revient, RH (sans paie), énergie, documents, tableau de bord, rapports XLSX/PDF, notifications, recherche | ✅ |
| 6 | Frontend Next.js (toutes les pages, barre latérale par rôle, PWA) | 🟡 finalisation |
| 7 | AGRO AI COPILOT : outils typés en lecture seule, fournisseurs à règles / Anthropic / OpenAI, prévisions, anomalies, audit | ✅ |
| 8 | Hors connexion : instantané, synchro idempotente, conflits, opérations critiques interdites | ✅ API · 🟡 client PWA |
| 9 | Industrialisation : Dockerfiles, compose dev et prod (Caddy TLS), sauvegarde/restauration, CI manuelle, supervision, test de charge, intégrations (outbox, webhooks signés, e-mails) | ✅ écrit · ⬜ non exécuté (Docker indisponible) |
| — | Audit de sécurité interne et corrections | ✅ (`docs/security/audit-report.md`) |

## Commits de la session
| Commit | Contenu |
|---|---|
| aac193b | Phase 0 et fondations backend |
| b35b49e | MVP industriel (catalogue → expédition → traçabilité) |
| 62b5102 | Maintenance, RH, énergie |
| a637b64 | Documents, coûts, tableau de bord, rapports, notifications, recherche |
| a03c794 | Copilote IA |
| 55e7108 | Synchronisation hors ligne |
| ffdc6e3 | DevOps (Docker, Caddy, sauvegardes, CI, charge) |
| a2d4ebf | Intégrations (outbox, webhooks n8n signés, e-mails) |
| 59d2f9b | Documentation (déploiement, base, couverture, README) |
| ca3a6e0 | Corrections de l'audit de sécurité + tests de non-régression |

## Points bloquants / décisions attendues du propriétaire
1. **Clé IA payante** (Anthropic ou OpenAI) : non configurée. Le copilote fonctionne avec le moteur local à règles. Activer un fournisseur est une dépense, qui demande votre accord.
2. **Déploiement réel** : serveur, domaine, SMTP et URL n8n à fournir ; aucune mise en production sans autorisation.
3. **CI GitHub Actions** : déclenchement manuel pour éviter les minutes facturées ; à activer sur push si vous le souhaitez.
4. **Validation Docker** : `docker compose up` à exécuter sur une machine disposant de Docker (préproduction).

## Prochaine tâche
Finaliser et tester le frontend (lot 6) et le client hors ligne (lot 8), puis écrire le guide utilisateur (`docs/product/user-guide.md`) à partir des écrans réels. Ensuite : tests Playwright des parcours critiques et durcissements résiduels de l'audit (limiteur Redis, RLS sur `audit_logs`/`roles`).
