"""Permission catalog and system role definitions (single source of truth, synced to DB)."""

PERMISSIONS: dict[str, tuple[str, str]] = {
    # code: (module, description)
    "company.manage": ("admin", "Gérer les paramètres de l'entreprise"),
    "users.manage": ("admin", "Gérer les utilisateurs et rôles de l'entreprise"),
    "sites.manage": ("admin", "Gérer les sites et entrepôts"),
    "audit.read": ("admin", "Consulter le journal d'audit"),
    "catalog.read": ("catalog", "Consulter les articles, fournisseurs, clients"),
    "catalog.write": ("catalog", "Créer et modifier les articles, fournisseurs, clients"),
    "stock.read": ("stock", "Consulter les stocks et mouvements"),
    "stock.write": ("stock", "Réceptions, sorties, transferts"),
    "stock.adjust": ("stock", "Ajustements et validation d'inventaires"),
    "purchasing.write": ("stock", "Gérer les bons de commande fournisseurs"),
    "recipes.read": ("recipes", "Consulter les recettes (confidentiel)"),
    "recipes.write": ("recipes", "Créer et modifier des recettes brouillon"),
    "recipes.approve": ("recipes", "Approuver une version de recette"),
    "production.read": ("production", "Consulter la production"),
    "production.write": ("production", "Créer et planifier des ordres de fabrication"),
    "production.execute": ("production", "Déclarer consommations, production, pertes"),
    "production.close": ("production", "Clôturer un ordre de fabrication"),
    "quality.read": ("quality", "Consulter la qualité et l'HACCP"),
    "quality.write": ("quality", "Saisir contrôles, non-conformités, actions"),
    "quality.manage": ("quality", "Configurer et valider plans de contrôle et points HACCP"),
    "quality.release": ("quality", "Libérer, rejeter ou bloquer un lot"),
    "traceability.read": ("traceability", "Rechercher la traçabilité, simuler un rappel"),
    "maintenance.read": ("maintenance", "Consulter la maintenance"),
    "maintenance.write": ("maintenance", "Gérer machines et interventions"),
    "sales.read": ("sales", "Consulter les ventes"),
    "sales.write": ("sales", "Gérer clients, commandes, livraisons"),
    "invoices.write": ("sales", "Émettre et encaisser des factures"),
    "finance.read": ("finance", "Consulter coûts de revient et marges"),
    "finance.manage": ("finance", "Paramétrer les taux de coûts"),
    "hr.read": ("hr", "Consulter les ressources humaines"),
    "hr.write": ("hr", "Gérer employés, présences, formations"),
    "energy.read": ("energy", "Consulter l'énergie et l'environnement"),
    "energy.write": ("energy", "Saisir relevés et déchets"),
    "documents.read": ("documents", "Consulter les documents"),
    "documents.write": ("documents", "Déposer et versionner des documents"),
    "dashboard.read": ("dashboard", "Consulter le tableau de bord"),
    "reports.read": ("reports", "Générer et exporter des rapports"),
    "ai.use": ("ai", "Utiliser AGRO AI COPILOT"),
}

ALL = list(PERMISSIONS)


def _module(*modules: str, read_only: bool = False) -> list[str]:
    out = []
    for code, (module, _) in PERMISSIONS.items():
        if module in modules and (not read_only or code.endswith(".read")):
            out.append(code)
    return out


SYSTEM_ROLES: dict[str, tuple[str, list[str]]] = {
    "company_admin": ("Administrateur entreprise", ALL),
    "director": (
        "Direction",
        [c for c in ALL if c.endswith(".read")] + ["ai.use", "reports.read", "dashboard.read"],
    ),
    "production_manager": (
        "Responsable production",
        _module("production", "recipes")
        + _module("catalog", "stock", "quality", "maintenance", "traceability", "energy", "hr", read_only=True)
        + [
            "catalog.write",
            "stock.write",
            "dashboard.read",
            "reports.read",
            "documents.read",
            "ai.use",
            "finance.read",
        ],
    ),
    "quality_manager": (
        "Responsable qualité",
        _module("quality", "traceability")
        + _module("catalog", "stock", "production", "recipes", "sales", read_only=True)
        + ["documents.read", "documents.write", "dashboard.read", "reports.read", "ai.use"],
    ),
    "storekeeper": (
        "Magasinier",
        _module("stock")
        + [
            "catalog.read",
            "catalog.write",
            "traceability.read",
            "production.read",
            "quality.read",
            "dashboard.read",
            "documents.read",
        ],
    ),
    "operator": (
        "Opérateur de production",
        [
            "production.read",
            "production.execute",
            "stock.read",
            "catalog.read",
            "quality.read",
            "quality.write",
            "energy.write",
            "energy.read",
            "documents.read",
        ],
    ),
    "maintenance_tech": (
        "Technicien maintenance",
        _module("maintenance")
        + ["catalog.read", "stock.read", "energy.read", "energy.write", "documents.read", "dashboard.read"],
    ),
    "sales": (
        "Commercial / ADV",
        _module("sales")
        + ["catalog.read", "stock.read", "traceability.read", "dashboard.read", "documents.read", "ai.use"],
    ),
    "finance": (
        "Contrôle de gestion",
        _module("finance")
        + _module("production", "stock", "sales", "maintenance", "energy", read_only=True)
        + ["catalog.read", "dashboard.read", "reports.read", "ai.use", "invoices.write"],
    ),
    "hr": ("Ressources humaines", _module("hr") + ["dashboard.read", "documents.read"]),
    "viewer": ("Lecture seule", [c for c in ALL if c.endswith(".read") and c not in ("recipes.read", "audit.read")]),
}

# Operations that must never happen offline or through the AI copilot.
CRITICAL_PERMISSIONS = {"quality.release", "recipes.approve", "production.close", "stock.adjust"}
