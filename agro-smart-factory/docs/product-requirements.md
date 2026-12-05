# Cahier des charges produit — AGRO SMART FACTORY

**Slogan** : Produire intelligemment. Contrôler efficacement. Optimiser durablement.

## 1. Mission
Plateforme SaaS multi-entreprises de gestion intégrale des opérations des industries agroalimentaires (PME), marché initial Burkina Faso / Afrique de l'Ouest.

## 2. Filières cibles
Épices et condiments · Céréales et farines · Lait et produits laitiers · Jus et boissons · Fruits et légumes · Produits alimentaires emballés · Huiles alimentaires.

## 3. Personas
| Persona | Besoins clés |
|---|---|
| Administrateur plateforme (éditeur) | Créer/suspendre des entreprises, gérer abonnements. |
| Directeur / administrateur entreprise | Tableau de bord, utilisateurs, paramètres, rapports de direction. |
| Responsable production | Recettes, OF, planification, rendements, écarts. |
| Responsable qualité | Plans de contrôle, HACCP, NC, libération des lots, audits. |
| Magasinier | Réceptions, sorties, transferts, inventaires, lots, péremption. |
| Opérateur | Déclarer consommations, production, pertes, mesures (souvent sur tablette, connexion instable). |
| Technicien maintenance | Demandes d'intervention, préventif, temps d'arrêt. |
| Commercial / ADV | Clients, commandes, livraisons, factures. |
| Contrôleur de gestion | Coûts de revient, marges, prévisionnel vs réel. |
| RH | Employés, équipes, présences, formations, habilitations. |

## 4. Exigences fonctionnelles (résumé, détail dans `development-roadmap.md`)
- **F-ADM** Administration : entreprises, sites, abonnements, utilisateurs, rôles, permissions, filière, unités.
- **F-PRD** Production : produits, recettes versionnées, lignes, OF, affectation opérateurs, consommations, production, pertes, temps, rendement, clôture, historique des lots, comparaison prévu/réel.
- **F-STK** Stocks : matières premières, emballages, semi-finis, produits finis, fournisseurs, réceptions, sorties, transferts, inventaires, lots, péremption, FIFO/FEFO, alertes, bons de commande. Journal de mouvements = source de vérité.
- **F-QUA** Qualité/HACCP : plans de contrôle, réception, en cours, produits finis, CCP, PRPo, limites critiques paramétrables et validées, surveillance, NC, actions correctives, vérifications, documents, réclamations, audits. L'IA ne libère jamais un produit.
- **F-REC** Recettes : bibliothèque ingrédients, formulations, calcul des quantités, versions, historique, validation, coût théorique vs réel, unités et conversions explicites (densités validées).
- **F-MNT** Maintenance : parc, fiches, pannes, demandes, préventif, correctif, pièces, coûts, arrêts, disponibilité.
- **F-VEN** Ventes : clients, commandes, tarifs, bons de livraison, factures, historique, commerciaux, analyses.
- **F-FIN** Coûts de revient : matières, emballages, main-d'œuvre, énergie, maintenance, frais indirects, coût unitaire, marges, prévisionnel/réel. *Ne remplace pas la comptabilité générale réglementaire (SYSCOHADA).*
- **F-RH** Employés, équipes, postes, horaires, présences, affectations, formations, habilitations. *Pas de paie réglementaire.*
- **F-TRA** Traçabilité amont/aval, QR codes / codes-barres, simulation de rappel.
- **F-ENE** Électricité, eau, combustibles, déchets, par équipement, par unité produite, indicateurs.
- **F-DOC** Bibliothèque documentaire versionnée, historique des consultations.
- **F-IA** Copilote conversationnel, outils métier, rapports (jour/semaine/mois, production, qualité, stocks, maintenance, direction), export PDF/Excel, prévisions, anomalies.
- **F-OFF** PWA installable, consultation et saisie hors connexion, synchronisation idempotente, conflits.

## 5. Exigences non fonctionnelles
| Code | Exigence | Critère mesurable |
|---|---|---|
| NF-1 | Isolation tenant | 0 fuite sur la suite de tests inter-entreprises (API + RLS). |
| NF-2 | Performance | p95 < 500 ms sur les listes paginées avec 100k mouvements. |
| NF-3 | Connexion instable | Saisie hors ligne des opérations autorisées, resynchronisation sans doublon. |
| NF-4 | Responsive | Utilisable de 360 px (smartphone) à 1920 px. |
| NF-5 | Sécurité | OWASP ASVS niveau 2 visé ; secrets uniquement via variables d'environnement. |
| NF-6 | Traçabilité | Tout changement de stock rattaché à une opération, un utilisateur et une date. |
| NF-7 | Langue | Français par défaut ; textes UI centralisés pour i18n (anglais ensuite). |
| NF-8 | Coût | Fonctionne sur un VPS 2 vCPU / 4 Go pour ~20 entreprises. |

## 6. Hors périmètre initial
Paie réglementaire, comptabilité générale, télédéclarations fiscales, intégration machines (IoT/SCADA) — prévue en phase ultérieure via API.

## 7. Critères d'acceptation de la livraison
Voir PARTIE N du master prompt, repris dans `test-strategy.md` § 6 (scénario de démonstration bout en bout).
