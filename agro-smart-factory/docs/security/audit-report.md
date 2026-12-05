# Rapport d'audit de sécurité — 2026-12-05

**Périmètre :** backend `apps/api` (services, routeurs, RLS, IA, synchro, documents, rapports, intégrations).
**Méthode :** relecture indépendante du code par un agent spécialisé, sans modification. Chaque constat a été vérifié dans le code ; la plupart ont été reproduits sur la base de test. Les corrections ont ensuite été appliquées. Chacune est couverte par `apps/api/tests/test_security_regressions.py` (9 tests).

**Conclusion :** aucune lecture ni écriture de **données métier** entre entreprises n'a été trouvée : RLS, `TenantContext` et `get_owned` tiennent. Les constats concernaient surtout le cloisonnement **entre rôles d'une même entreprise** et une fuite de profils utilisateurs entre entreprises. Ils sont tous corrigés, sauf les points résiduels listés en fin de document.

## Constats et corrections
| # | Gravité | Constat | Correction | Test |
|---|---|---|---|---|
| 1 | Moyenne | Un admin d'entreprise rattachait un compte existant d'une autre entreprise, y compris un admin plateforme. La réponse divulguait nom, téléphone et dernière connexion. | Le rattachement d'un compte existant est réservé à l'administration plateforme ; un admin plateforme n'est jamais rattachable ; la réponse est un 409 sans profil. | `test_company_admin_cannot_attach_or_profile_foreign_users` |
| 2a | Moyenne | Un opérateur (`quality.write`) pouvait abaisser la gravité d'une NC critique, ce qui levait le blocage de libération. | La modification de gravité exige `quality.manage` et est auditée. | `test_nc_severity_change_requires_quality_manage` |
| 2b | Moyenne | Un contrôle « conforme » daté dans le futur restait le dernier contrôle et masquait les échecs ultérieurs (aussi via la synchro). | Les contrôles datés de plus de 10 min dans le futur sont refusés. | `test_future_dated_quality_check_is_refused` |
| 3 | Moyenne | Un magasinier (`catalog.write`) pouvait désactiver la libération qualité d'un article : les lots suivants naissaient « libérés ». | La désactivation exige `quality.manage` et est auditée. | `test_only_quality_manager_disables_quality_release` |
| 4 | Moyenne | Le rapport d'OF montrait les coûts aux rôles `recipes.read` (resp. qualité). Avec un seul opérateur, coût main-d'œuvre ÷ heures donnait son taux horaire. | Coûts réservés à `finance.read`. | `test_order_costs_hidden_without_finance_read` |
| 5 | Moyenne-faible | Coûts matière par ligne du rapport, et coûts de l'OF (`OrderOut`), visibles sans `finance.read`. | Masquage unique `redact_order_report`, partagé par l'API et l'IA ; coûts de l'OF à `null` sans `finance.read` sur toutes les routes. | idem |
| 6 | Faible-moyenne | Les besoins matières prévisionnels (`stock.read` seul) permettaient de déduire les ratios de recette. | Exigent aussi `recipes.read` (API et outil IA). La sémantique des permissions d'outil devient « toutes requises » au lieu de « une suffit ». | `test_material_needs_forecast_requires_recipes_read` |
| 7 | Faible-moyenne | Injection de formule dans les exports Excel : un texte saisi commençant par `=` devenait une formule. | Préfixe `'` pour les textes commençant par `= + @ \t \r`, ou par `-` non suivi d'un chiffre. | `test_xlsx_export_neutralises_formulas` |
| 8 | Faible | Un lot choisi explicitement à l'expédition n'était pas contrôlé pour la péremption. | Lot périmé refusé (409). | `test_expired_lot_cannot_be_shipped_explicitly` |
| 9 | Faible | Courses possibles : double facturation, sur-expédition, paiement perdu. | Verrou de ligne `FOR UPDATE` sur la commande (expédition), le BL (facturation) et la facture (paiement). | suite existante |
| 10 | Faible | Les champs utilisateur (commercial, responsable d'action, technicien) acceptaient un utilisateur d'une autre entreprise. | `check_member` : il doit être membre actif de l'entreprise. | `test_user_references_must_be_company_members` |

## Points résiduels acceptés (à traiter avant montée en charge)
- **Limiteur de connexion en mémoire, par processus.**
  - Chaque worker compte séparément ; l'utiliser avec Redis en multi-instance.
  - Clé : l'IP vue par uvicorn (`--proxy-headers`). En production l'API n'est joignable que via Caddy, qui réécrit `X-Forwarded-For` : à conserver tel quel, ne jamais publier le port 8000.
- **Verrouillage de compte après échecs.** Un tiers connaissant l'e-mail peut bloquer temporairement le compte (`LOGIN_LOCK_MINUTES`). Compromis assumé contre la force brute.
- **Durée de vie du jeton d'accès.** Il reste valide au plus 15 min après un changement de rôle ou de mot de passe. Les refresh tokens, eux, sont révoqués immédiatement.
- **Tables sans RLS.** `audit_logs` et `roles` portent un `tenant_id` sans politique RLS ; toutes les requêtes filtrent par entreprise. Durcissement prévu : politique RLS autorisant aussi les lignes système (`tenant_id IS NULL`).
- **Coût main-d'œuvre visible par la finance.** Un utilisateur `finance.read` voit le coût main-d'œuvre agrégé d'un OF, et donc le taux d'un opérateur s'il est seul. C'est conforme au périmètre « coûts de revient » de ce rôle.
- **Webhook global unique.** `WEBHOOK_URL` reçoit les événements de toutes les entreprises de l'instance. L'opérateur doit maîtriser ce récepteur ; une destination par entreprise est à prévoir pour un hébergement mutualisé avec des destinataires distincts.

## Contrôles vérifiés et jugés solides
- **Résolution de l'entreprise :** côté serveur via `UserMembership` ; entreprise suspendue refusée ; `app.tenant_id` réappliqué à chaque transaction.
- **Base de données :** rôle `asf_app` sans BYPASSRLS ; FORCE RLS sur toutes les tables métier.
- **Tables append-only :** journal de stock, journal d'audit, traçabilité, décisions de libération et audit IA.
- **Identifiants :** `get_owned` appliqué de façon systématique.
- **Mouvements de stock :** passent tous par `post_movement`, avec verrou du lot et solde revérifié.
- **Synchro hors ligne :** liste blanche, mêmes services et permissions qu'en ligne, idempotence.
- **IA :** outils typés en lecture seule, savepoint annulé, aucun outil d'écriture ni de recette.
- **Authentification :** Argon2id, rotation des refresh tokens avec détection de réutilisation, algorithme JWT figé, secret imposé en production.
- **Documents :** clés de stockage générées côté serveur, protection contre la traversée de chemin, liste blanche d'extensions, `Content-Disposition` encodé, `nosniff`.
