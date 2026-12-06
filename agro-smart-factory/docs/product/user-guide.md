# Guide utilisateur — AGRO SMART FACTORY

Ce guide décrit l'usage courant de l'application web (ordinateur, tablette, téléphone). Le menu de gauche n'affiche que les modules autorisés par votre rôle.

## 1. Connexion et entreprise
- Connectez-vous avec votre e-mail et votre mot de passe. Après plusieurs échecs, le compte est bloqué quelques minutes.
- Si vous travaillez pour plusieurs entreprises, choisissez l'entreprise active dans la barre du haut : vous ne voyez que ses données.
- La recherche globale, en haut de l'écran, trouve articles, lots, ordres de fabrication (OF), clients, fournisseurs et non-conformités.

## 2. Rôles types
| Rôle | Usage principal |
|---|---|
| Administrateur d'entreprise | utilisateurs, rôles, sites, entrepôts, unités, paramètres, journal d'audit |
| Responsable production | recettes, OF, consommations, déclarations, clôture |
| Responsable qualité | HACCP, plans de contrôle, NC, **libération des lots**, réclamations, audits |
| Magasinier | réceptions, sorties, transferts, inventaires, commandes fournisseurs |
| Opérateur | exécution des OF, contrôles, relevés de CCP et d'énergie (aussi hors connexion) |
| Commercial | clients, tarifs, commandes, expéditions, factures |
| Finance | coûts de revient, marges, rapports |
| Technicien maintenance | machines, interventions, plans préventifs |
| RH | employés, présences, formations, habilitations (sans paie) |

## 3. Stocks
- **Réception** : fournisseur, entrepôt, puis une ligne par article (quantité, prix, n° de lot, date de péremption). Un lot dont l'article exige une libération qualité entre en **quarantaine**.
- **Sorties et transferts** : les lots sont proposés automatiquement selon la règle FEFO (première péremption) ou FIFO. Le stock négatif est refusé.
- **Inventaire** : créez un comptage, saisissez les quantités, puis validez. Les écarts deviennent des ajustements motivés et tracés.
- **Alertes** : stock sous le minimum, lots proches de la péremption.
- Les quantités sont stockées dans l'unité de base de l'article. Une conversion masse↔volume exige une densité validée.

## 4. Recettes
Une recette a des versions. Une version **approuvée** ne peut plus être modifiée : pour la changer, créez une nouvelle version. L'écran affiche le coût théorique et la mise à l'échelle pour une quantité donnée. Les formulations ne sont visibles qu'avec le droit « recettes » de votre entreprise.

## 5. Production
1. Créez l'OF (produit, quantité, recette approuvée, entrepôts) puis démarrez-le.
2. Saisissez les consommations : automatiques selon la recette, ou par lot choisi.
3. Déclarez la production, ce qui crée le lot produit, et les pertes.
4. Renseignez les temps et les opérateurs, puis terminez et **clôturez** l'OF. La clôture fige les coûts réels, le rendement et les écarts.
Le rapport d'OF compare le prévu et le réel. Les coûts n'apparaissent qu'aux utilisateurs ayant le droit finance.

## 6. Qualité / HACCP
- **Points HACCP** : un CCP (point critique) a des limites validées. Un relevé hors limite bloque le lot concerné et crée automatiquement une non-conformité (NC).
- **Contrôles** : appliquez un plan de contrôle à un lot. Un contrôle non conforme crée une NC.
- **NC et actions correctives (CAPA)** : analyse de cause, actions avec responsable, vérification, clôture. Seul un responsable qualité peut changer la gravité d'une NC.
- **Libération d'un lot** : l'écran de décision liste les éventuels blocages (NC ouvertes, contrôle manquant). Seul un utilisateur habilité peut libérer, rejeter (motif obligatoire, décision définitive) ou bloquer. **Ni l'IA ni le mode hors connexion ne peuvent libérer un lot.**

## 7. Traçabilité et rappel
Recherchez un lot pour afficher l'arbre amont (matières et fournisseurs), l'arbre aval (produits et clients) et la chronologie. La **simulation de rappel** liste les lots, les clients et les quantités concernés. Un QR code et un code-barres sont imprimables pour chaque lot.

## 8. Ventes
Commande (confirmation), expédition (lots **libérés** et non périmés uniquement), facture issue du bon de livraison, puis encaissements. L'onglet Analyse présente le chiffre d'affaires par période, par client et par produit.

## 9. Maintenance, RH, énergie, documents
- **Maintenance** :
  - fiches machines ;
  - interventions correctives ou préventives : démarrage, pièces prélevées sur le stock, clôture avec arrêt et coûts ;
  - plans préventifs, avec le bouton « Générer les interventions échues » ;
  - indicateurs MTBF (temps moyen entre pannes), MTTR (temps moyen de réparation) et disponibilité.
- **RH** :
  - employés, postes et équipes ;
  - présences du jour ;
  - formations et habilitations, avec les échéances en évidence ;
  - le coût horaire n'est visible qu'avec le droit RH.
- **Énergie** : relevés (électricité, eau, gasoil, bois…), déchets, consommation par unité produite et par machine.
- **Documents** : dépôt d'un fichier (types autorisés), versions, téléchargement journalisé, archivage.

## 10. Tableau de bord, finance et rapports
Le tableau de bord présente les indicateurs, courbes et alertes de votre périmètre ; le bouton « Actualiser les alertes » recalcule les notifications. Le module Finance donne les coûts de revient par produit et par OF ainsi que la marge brute : ce sont des coûts de gestion, pas une comptabilité SYSCOHADA. Les rapports quotidiens, hebdomadaires, mensuels et thématiques se téléchargent en Excel ou en PDF.

## 11. Copilote IA
Posez vos questions en français, par exemple « Quels lots arrivent à péremption ? », « Rapport de l'OF-2026-00012 » ou « Pannes machines ce trimestre ». Le copilote :
- ne fait que **lire** les données que votre rôle vous autorise à voir ;
- cite ses sources et signale les données manquantes ;
- ne modifie jamais rien.

Il est indisponible hors connexion.

## 12. Travail hors connexion (tablettes d'atelier)
1. En ligne, installez l'application depuis le navigateur (« Ajouter à l'écran d'accueil »).
2. Ouvrez une fois les écrans utilisés sur le terrain et cliquez sur « Préparer le mode hors ligne » (page Synchronisation), pour garder les listes en mémoire.
3. Hors réseau, saisissez réceptions, consommations, déclarations, pertes, contrôles, relevés de CCP et d'énergie, présences : les opérations sont mises en file sur l'appareil.
4. Au retour du réseau, la synchronisation est automatique. La page Synchronisation montre les opérations en attente, rejetées (avec le motif) et synchronisées, et permet de réessayer.

Restent impossibles hors connexion : libération de lot, approbation de recette, clôture d'OF, validation d'inventaire et ajustements.
