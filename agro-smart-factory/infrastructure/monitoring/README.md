# Supervision — AGRO SMART FACTORY

## Signaux disponibles dans l'application
| Signal | Où | Usage |
|---|---|---|
| `GET /health` | API | vivacité du processus (HEALTHCHECK Docker) |
| `GET /health/ready` | API | base de données joignable (sonde de disponibilité / load balancer) |
| Journaux JSON | stdout de l'API | une ligne par requête : `request_id`, `tenant_id`, `user_id`, `path`, `status`, `duration_ms` |
| `X-Request-Id` | en-tête de réponse | corrélation incident ↔ journal |
| `audit_logs` | base | actions sensibles (connexion, libération de lot, clôture d'OF, rapports, documents) |
| `ai_audit_logs` | base | chaque question IA : outils appelés/refusés, fournisseur, jetons, latence, erreurs |

## Mise en place recommandée (petite infrastructure)
1. **Disponibilité** : sonde externe (Uptime Kuma auto-hébergé, ou équivalent) sur `https://<domaine>/health/ready` toutes les minutes, alerte SMS/e-mail.
2. **Journaux** : `docker compose logs` → collecteur (Loki + Grafana, ou Vector vers un stockage) ; alertes sur `status >= 500` et `duration_ms > 2000`.
3. **Base** : surveiller espace disque, connexions, durée des sauvegardes (`scripts/backup-db.sh` en cron quotidien, copie hors site).
4. **Coûts IA** : requête périodique sur `ai_audit_logs` (somme de `input_tokens`/`output_tokens` par tenant et par jour).

```sql
-- Erreurs IA et volume de jetons des 7 derniers jours
SELECT date_trunc('day', created_at) AS jour, provider, count(*) AS questions,
       sum(input_tokens) AS jetons_entree, sum(output_tokens) AS jetons_sortie,
       count(*) FILTER (WHERE status = 'error') AS erreurs
FROM ai_audit_logs WHERE created_at > now() - interval '7 days' GROUP BY 1, 2 ORDER BY 1 DESC;
```

## Seuils d'alerte suggérés
- `/health/ready` KO > 2 minutes → critique.
- Taux de 5xx > 1 % sur 5 minutes → critique.
- p95 des lectures > 1 s sur 15 minutes → avertissement.
- Sauvegarde quotidienne absente → critique.
- Disque base > 80 % → avertissement.
