# Spécification API — AGRO SMART FACTORY

- Base : `/api/v1`. Documentation interactive : `/api/docs` (Swagger), schéma : `/api/openapi.json` (copie : `docs/api/openapi.json`).
- Authentification : `Authorization: Bearer <access_token>` (JWT 15 min). Renouvellement : `POST /auth/refresh`.
- Entreprise active : en-tête `X-Tenant-Id: <company_id>` — **sélection uniquement**, validée côté serveur contre les adhésions de l'utilisateur (403 sinon). Sans en-tête : entreprise par défaut.
- Erreurs : `{"error": {"code", "message", "details"}}` — codes `validation_failed` (422), `unauthorized` (401), `permission_denied` (403, `details.missing`), `not_found` (404 — aussi pour les ressources d'une autre entreprise), `conflict` / `insufficient_stock` (409), `rate_limited` (429).
- Listes paginées : `?page=1&page_size=50` → `{items, total, page, page_size}`.
- Quantités et montants : chaînes décimales (`"12.5000"`). Quantités en unité de base de l'article.

## Modules livrés (Lots 1–4)

| Préfixe | Permission | Principales routes |
|---|---|---|
| `/auth` | — | `login`, `refresh`, `logout`, `me`, `change-password` |
| `/platform` | admin plateforme | `companies` (CRUD, `suspend`, `activate`, `subscription`, `users`), `sectors` |
| `/company` | `company.manage`, `users.manage`, `sites.manage`, `audit.read` | entreprise, `settings`, `users`, `roles`, `permissions`, `sites`, `audit-logs`, `subscription` |
| `/catalog` | `catalog.*`, `sales.write` (clients) | `units`, `categories`, `items` (+`density`, `conversions`), `suppliers`, `customers`, `warehouses` |
| `/stock` | `stock.read/write/adjust`, `purchasing.write` | `summary`, `balances`, `lots`, `movements`, `receipts`, `issues`, `transfers`, `adjustments`, `opening-balances`, `inventories` (+`counts`, `validate`), `alerts`, `purchase-orders` (+`send`, `cancel`) |
| `/recipes`, `/recipe-versions` | `recipes.read/write/approve` | recettes, versions, `approve`, `cost`, `scale` |
| `/production` | `production.read/write/execute/close` | `lines`, `orders` (+`start`, `consumptions`, `backflush`, `outputs`, `losses`, `operators`, `times`, `complete`, `close`, `cancel`, `report`) |
| `/quality` | `quality.read/write/manage/release` | `haccp-points` (+`validate`), `monitoring`, `plans` (+`validate`), `checks`, `non-conformities` (+`actions`, `close`), `actions/{id}`, `lots/{id}/release-readiness`, `lots/{id}/decision`, `lots/{id}/decisions`, `complaints`, `audits` |
| `/traceability` | `traceability.read` | `search`, `lots/{id}/backward`, `forward`, `timeline`, `recall-simulation`, `qrcode.svg`, `barcode.svg` |
| `/sales` | `sales.read/write`, `invoices.write` | `prices`, `orders` (+`confirm`, `cancel`, `shipments`), `shipments` (+`invoice`), `invoices` (+`payments`), `analytics` |

## Modules avancés (Lots 5, 7, 8) — contrat

### Tableau de bord — `dashboard.read`
`GET /dashboard/summary?days=30` →
```json
{"period": {"from": "date", "to": "date"},
 "production": {"orders_open": 0, "orders_completed": 0, "produced_by_day": [{"date": "2026-12-01", "quantity": "0"}], "avg_yield_pct": 0.0},
 "stock": {"low_stock_count": 0, "expiring_count": 0, "stock_value": "0", "lots_in_quarantine": 0},
 "quality": {"open_nc": 0, "critical_nc": 0, "checks_pass_rate_pct": 0.0, "haccp_deviations": 0},
 "maintenance": {"open_orders": 0, "downtime_minutes": 0},
 "sales": {"revenue": "0", "orders_open": 0, "revenue_by_day": [{"date": "…", "amount": "0"}]},
 "alerts": [{"level": "warning|critical|info", "category": "stock|expiry|quality|maintenance", "title": "", "message": "", "link": "/stock"}],
 "currency": "XOF"}
```
Les sections dont l'utilisateur n'a pas la permission de lecture valent `null`.

### Maintenance — `maintenance.read/write`
- `GET/POST /maintenance/machines`, `GET/PUT /maintenance/machines/{id}` — champs : `code, name, category, manufacturer, model, serial_number, line_id, site_id, power_kw, status, commissioned_at, notes`.
- `GET/POST /maintenance/plans`, `PUT /maintenance/plans/{id}` — `machine_id, title, frequency_days, instructions, next_due_at, is_active`. `POST /maintenance/plans/generate` crée les ordres préventifs échus.
- `GET /maintenance/orders?status=&machine_id=` (paginé), `POST /maintenance/orders` — `machine_id, order_type (corrective|preventive|improvement), priority (low|normal|high|urgent), title, description, failure_mode, planned_for, assigned_to`.
- `POST /maintenance/orders/{id}/start`, `POST /maintenance/orders/{id}/complete` `{downtime_minutes, labor_hours, labor_cost, external_cost, resolution_notes}`, `POST /maintenance/orders/{id}/parts` `{item_id, warehouse_id, quantity, lot_id?}`, `POST /maintenance/orders/{id}/cancel`.
- `GET /maintenance/kpis?days=90` → `[{machine_id, code, name, failures, downtime_minutes, mtbf_hours, mttr_hours, availability_pct, total_cost}]`.

### Ressources humaines — `hr.read/write`
- `GET/POST /hr/employees` (paginé, `q`), `GET/PUT /hr/employees/{id}` — `matricule, first_name, last_name, position_id, team_id, phone, email, hire_date, contract_type, hourly_cost, status`.
- `GET/POST /hr/positions`, `GET/POST /hr/teams` (`name, site_id, shift, shift_start, shift_end`).
- `GET /hr/attendances?work_date=`, `POST /hr/attendances` (upsert par employé/jour) — `employee_id, work_date, status (present|absent|late|leave|sick), check_in, check_out, hours_worked, notes`.
- `GET/POST /hr/trainings`, `POST /hr/trainings/{id}/participants` `{employee_id, result, valid_until}`.
- `GET /hr/qualifications?employee_id=&expiring_days=`, `POST /hr/qualifications` `{employee_id, name, issuer, issued_at, expires_at}`.

### Énergie & environnement — `energy.read/write`
- `GET/POST /energy/readings` — `resource_type (electricity|water|diesel|gas|firewood|other_fuel), quantity, unit, cost, period_start, period_end, site_id, machine_id, source, notes`.
- `GET/POST /energy/waste` — `waste_type, quantity_kg, destination, recorded_on, notes`.
- `GET /energy/indicators?date_from=&date_to=` → `{by_resource: [{resource_type, unit, quantity, cost}], produced: [{unit, quantity}], intensity: [{resource_type, unit, product_unit, per_unit_produced}], by_machine: [{machine_id, name, resource_type, quantity}], waste: {total_kg, by_type: [{waste_type, quantity_kg}], recovery_rate_pct}}`.

### Documents — `documents.read/write`
- `GET /documents?q=&doc_type=` (paginé), `POST /documents` (multipart : `code, title, doc_type, description, file`), `GET /documents/{id}`.
- `POST /documents/{id}/versions` (multipart : `file, change_notes`), `GET /documents/{id}/versions/{version}/download` (journalisé), `GET /documents/{id}/access-logs`, `POST /documents/{id}/archive`.

### Finance (coûts de revient) — `finance.read`
- `GET /finance/summary?date_from=&date_to=` → `{materials, labor, energy, machine, overhead, maintenance, production_total, revenue, cost_of_goods_sold, gross_margin, gross_margin_pct, currency}`.
- `GET /finance/product-costs?date_from=&date_to=` → `[{item_id, code, name, unit, produced_quantity, theoretical_unit_cost, actual_unit_cost, variance_pct, sale_price, unit_margin, margin_pct}]`.
- `GET /finance/order-costs?date_from=&date_to=` → OF clôturés avec coûts.
*Coûts industriels de gestion — ne remplace pas la comptabilité générale (SYSCOHADA).*

### Rapports — `reports.read`
`GET /reports/{type}?date_from=&date_to=&format=json|xlsx|pdf`, `type ∈ daily, weekly, monthly, production, quality, stock, maintenance, management`. JSON : `{title, period, generated_at, sections: [{title, kpis: [{label, value, unit}], table: {columns: [], rows: [[]]} | null}]}`.

### AGRO AI COPILOT — `ai.use`
- `POST /ai/chat` `{message, conversation_id?}` → `{conversation_id, answer, sources: [{tool, label}], missing_data: [], data: {}, provider}`.
- `GET /ai/conversations`, `GET /ai/conversations/{id}` → `{id, title, messages: [{role, content, data, created_at}]}`.
- `GET /ai/suggestions` → questions types filtrées selon les permissions.
- `GET /ai/forecast/{kind}?item_id=&horizon_days=30`, `kind ∈ sales, material_needs, stock` ; `GET /ai/anomalies?days=90`.

### Notifications & recherche
- `GET /notifications?unread=true`, `POST /notifications/{id}/read`, `POST /notifications/read-all`, `POST /notifications/refresh` (génère alertes stock/péremption/maintenance/NC).
- `GET /search?q=` → `[{type, id, label, sublabel, link}]` (articles, lots, OF, clients, fournisseurs, NC).

### Synchronisation hors ligne
- `GET /sync/snapshot` → `{generated_at, units, items, warehouses, lots, open_orders, quality_plans, haccp_points, employees, machines}`.
- `POST /sync/operations` `{operations: [{client_op_id (uuid), op_type, payload, client_timestamp}]}` (≤ 100) → `{results: [{client_op_id, status: "applied"|"duplicate"|"rejected", error_code, error_message, result}]}`.
- `op_type` autorisés : `stock.receipt`, `stock.transfer`, `production.consume` (`order_id` + consommation), `production.output`, `production.loss`, `quality.check`, `quality.monitoring`, `energy.reading`, `hr.attendance`. Interdits hors ligne : libération qualité, approbation recette, clôture d'OF, ajustements.
- Chaque opération est traitée dans sa propre transaction ; `duplicate` renvoie le résultat d'origine (idempotence).
- Codes d'erreur de synchro (`error_code`) : `forbidden_offline` (opération critique interdite hors ligne), `unknown_op_type`, `permission_denied`, `invalid_timestamp` (horodatage client > 10 min dans le futur), `validation_failed`, `not_found`, `insufficient_stock`, `conflict` (contrainte d'unicité, ex. n° de lot déjà utilisé). Les opérations sont appliquées dans l'ordre de `client_timestamp`.

### Intégrations sortantes (n8n, ERP, messagerie)
Les événements métier sont écrits dans une table d'outbox (`integration_events`) **dans la même transaction** que le changement : un changement annulé n'émet rien. Le processus `python -m app.scripts.dispatch_events` (service `dispatcher` en production) les livre.

| Événement | Émis par | Données principales |
|---|---|---|
| `quality.nc_created` | création de non-conformité | `nc_id, number, severity, source, title, lot_id, production_order_id` |
| `quality.lot_decision` | libération / rejet / blocage de lot | `lot_id, lot_number, item_id, decision, previous, reason, automatic` |
| `production.order_closed` | clôture d'OF | `order_id, number, product_item_id, actual_cost, theoretical_cost` (coûts agrégés de l'OF, sans détail de formulation) |
| `sales.shipment_created` | expédition | `shipment_id, number, order_number, customer_id, lines [{item_id, lot_id, quantity}]` |

Webhook : `POST WEBHOOK_URL`, corps `{"id", "type", "occurred_at", "tenant": {"id", "name"}, "data"}`. En-têtes : `X-ASF-Event`, `X-ASF-Delivery` (identifiant unique, à utiliser pour dédupliquer), `X-ASF-Timestamp` (secondes Unix), `X-ASF-Signature: sha256=<hex>` = HMAC-SHA256(`WEBHOOK_SIGNING_SECRET`, `"<timestamp>.<corps brut>"`). Le récepteur doit recalculer la signature en temps constant et refuser un horodatage de plus de 5 minutes (référence : `app.services.integrations.verify`). Réponse ≥ 300 ⇒ nouvelle tentative avec attente exponentielle (2, 4, 8… minutes), abandon (`failed`) après 8 essais.

E-mail (si `SMTP_*` configuré) : NC **critique** et lot **rejeté** ⇒ message aux administrateurs et responsables qualité de l'entreprise. Les charges utiles ne contiennent ni formulation de recette ni salaire.
