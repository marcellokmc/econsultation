"""Modèles de configuration par filière (données déclaratives, sans accès base).

Ces modèles sont des POINTS DE DÉPART proposés à l'activation d'une filière pour une entreprise.
Ils ne contiennent que des paramètres (unités, catégories, points HACCP, plans de contrôle,
attributs d'articles) ; aucune règle universelle du noyau n'est codée ici.

AVERTISSEMENT : les limites critiques, valeurs cibles et seuils de contrôle sont indicatifs et
prudents. Ils DOIVENT être revus et validés par le responsable qualité de l'entreprise (au regard
de son procédé, de ses produits, de la réglementation nationale et des exigences clients) avant
toute utilisation. Toute donnée importée depuis ces modèles est créée au statut ``draft`` et le
reste jusqu'à validation humaine explicite.

Structure d'un modèle de filière (``SectorTemplate``) :

- ``label`` (str) : libellé français de la filière.
- ``description`` (str) : une phrase de description en français.
- ``default_stock_strategy`` (str) : ``"FEFO"`` ou ``"FIFO"``.
- ``units`` (list) : ``{"code", "name", "dimension", "factor_to_base"}`` ; ``dimension`` parmi
  ``mass`` (base kg), ``volume`` (base L), ``count`` (base u) ; ``factor_to_base`` en ``Decimal``.
- ``item_categories`` (list) : ``{"name", "kind"}`` ; ``kind`` parmi ``raw_material``,
  ``packaging``, ``semi_finished``, ``finished_product``, ``consumable``, ``spare_part``.
- ``haccp_points`` (list) : ``{"code", "name", "point_type" (CCP|PRPo), "process_step",
  "hazard_type" (biological|chemical|physical|allergen), "hazard_description", "parameter",
  "unit", "critical_min", "critical_max", "target_value", "monitoring_frequency",
  "monitoring_method", "corrective_action", "verification_method"}``.
- ``quality_plans`` (list) : ``{"code", "name", "stage" (reception|in_process|finished_product),
  "checkpoints": [{"name", "value_type" (numeric|boolean|text), "unit", "min_value",
  "max_value", "expected_bool", "is_critical"}]}``.
- ``item_attributes`` (list) : ``{"key", "label", "unit"}`` (attributs propres à la filière).
- ``requires_quality_release_default`` (bool) : produits finis en quarantaine jusqu'à
  libération humaine.
"""

from decimal import Decimal
from typing import Any

SectorTemplate = dict[str, Any]


def _unit(code: str, name: str, dimension: str, factor: str) -> dict[str, Any]:
    return {"code": code, "name": name, "dimension": dimension, "factor_to_base": Decimal(factor)}


def _num(
    name: str,
    unit: str | None,
    min_value: str | None = None,
    max_value: str | None = None,
    *,
    critical: bool = False,
) -> dict[str, Any]:
    return {
        "name": name,
        "value_type": "numeric",
        "unit": unit,
        "min_value": Decimal(min_value) if min_value is not None else None,
        "max_value": Decimal(max_value) if max_value is not None else None,
        "expected_bool": None,
        "is_critical": critical,
    }


def _bool(name: str, expected: bool = True, *, critical: bool = False) -> dict[str, Any]:
    return {
        "name": name,
        "value_type": "boolean",
        "unit": None,
        "min_value": None,
        "max_value": None,
        "expected_bool": expected,
        "is_critical": critical,
    }


def _text(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "value_type": "text",
        "unit": None,
        "min_value": None,
        "max_value": None,
        "expected_bool": None,
        "is_critical": False,
    }


# Unités communes à toutes les filières (bases : kg, L, u).
_CORE_UNITS: list[dict[str, Any]] = [
    _unit("kg", "Kilogramme", "mass", "1"),
    _unit("g", "Gramme", "mass", "0.001"),
    _unit("L", "Litre", "volume", "1"),
    _unit("mL", "Millilitre", "volume", "0.001"),
    _unit("u", "Unité", "count", "1"),
]

_METAL_DETECTION_ACTION = (
    "Arrêter la ligne, isoler les produits depuis le dernier contrôle conforme, repasser au "
    "détecteur après réglage, rechercher l'origine du corps étranger et ouvrir une non-conformité."
)


SECTORS: dict[str, SectorTemplate] = {
    # ------------------------------------------------------------------ Épices
    "spices": {
        "label": "Épices et condiments",
        "description": (
            "Transformation d'épices et condiments (piment, gingembre, soumbala, poivre, mélanges) "
            "par séchage, broyage, tamisage et conditionnement."
        ),
        "default_stock_strategy": "FEFO",
        "units": [
            *_CORE_UNITS,
            _unit("mg", "Milligramme", "mass", "0.000001"),
            _unit("t", "Tonne", "mass", "1000"),
            _unit("sac25", "Sac de 25 kg", "mass", "25"),
            _unit("sac50", "Sac de 50 kg", "mass", "50"),
        ],
        "item_categories": [
            {"name": "Épices brutes", "kind": "raw_material"},
            {"name": "Ingrédients (sel, additifs)", "kind": "raw_material"},
            {"name": "Épices séchées en vrac", "kind": "semi_finished"},
            {"name": "Poudres et mélanges conditionnés", "kind": "finished_product"},
            {"name": "Sachets et pots", "kind": "packaging"},
            {"name": "Étiquettes et cartons", "kind": "packaging"},
            {"name": "Produits de nettoyage", "kind": "consumable"},
            {"name": "Pièces de broyeurs et tamis", "kind": "spare_part"},
        ],
        "haccp_points": [
            {
                "code": "SPI-CCP1",
                "name": "Séchage — humidité finale",
                "point_type": "CCP",
                "process_step": "Séchage",
                "hazard_type": "biological",
                "hazard_description": (
                    "Humidité résiduelle favorisant le développement de moisissures et la "
                    "production de mycotoxines."
                ),
                "parameter": "Humidité du produit séché",
                "unit": "%",
                "critical_min": None,
                "critical_max": Decimal("12"),
                "target_value": Decimal("10"),
                "monitoring_frequency": "Chaque lot de séchage",
                "monitoring_method": "Humidimètre ou dessiccateur sur échantillon représentatif",
                "corrective_action": (
                    "Prolonger le séchage et recontrôler ; bloquer le lot tant que l'humidité "
                    "dépasse la limite."
                ),
                "verification_method": "Étalonnage mensuel de l'humidimètre, revue des enregistrements",
            },
            {
                "code": "SPI-PRP1",
                "name": "Tamisage — intégrité du tamis",
                "point_type": "PRPo",
                "process_step": "Tamisage après broyage",
                "hazard_type": "physical",
                "hazard_description": "Corps étrangers (pierres, fragments, fils) dans la poudre.",
                "parameter": "Ouverture de maille du tamis",
                "unit": "mm",
                "critical_min": None,
                "critical_max": Decimal("1.0"),
                "target_value": Decimal("0.5"),
                "monitoring_frequency": "Début et fin de poste",
                "monitoring_method": "Inspection visuelle de l'intégrité du tamis et contrôle de la maille",
                "corrective_action": (
                    "Remplacer le tamis endommagé et retamiser la production depuis le dernier "
                    "contrôle conforme."
                ),
                "verification_method": "Revue hebdomadaire des fiches de contrôle par le responsable qualité",
            },
            {
                "code": "SPI-CCP2",
                "name": "Détection des métaux",
                "point_type": "CCP",
                "process_step": "Conditionnement",
                "hazard_type": "physical",
                "hazard_description": "Particules métalliques issues de l'usure du broyeur.",
                "parameter": "Diamètre de la sphère test ferreuse détectée",
                "unit": "mm",
                "critical_min": None,
                "critical_max": Decimal("2.0"),
                "target_value": Decimal("1.5"),
                "monitoring_frequency": "Début de poste, toutes les 2 heures et fin de poste",
                "monitoring_method": "Passage des sphères test Fe, non-Fe et inox",
                "corrective_action": _METAL_DETECTION_ACTION,
                "verification_method": "Vérification annuelle du détecteur par un prestataire",
            },
        ],
        "quality_plans": [
            {
                "code": "SPI-REC",
                "name": "Réception des épices brutes",
                "stage": "reception",
                "checkpoints": [
                    _num("Humidité", "%", None, "14", critical=True),
                    _bool("Absence de moisissures visibles", critical=True),
                    _bool("Absence d'insectes vivants", critical=True),
                    _num("Impuretés (matières étrangères)", "%", None, "1"),
                    _bool("Sacs propres et intacts"),
                    _text("Observations"),
                ],
            },
            {
                "code": "SPI-PF",
                "name": "Contrôle produit fini épices",
                "stage": "finished_product",
                "checkpoints": [
                    _num("Humidité", "%", None, "12", critical=True),
                    _num("Aflatoxines totales", "µg/kg", None, "10", critical=True),
                    _bool("Absence de Salmonella dans 25 g", critical=True),
                    _bool("Couleur et odeur caractéristiques"),
                    _bool("Étiquetage conforme (lot, DLUO, poids)", critical=True),
                    _num("Poids net (écart à l'annoncé)", "%", "-2", "2"),
                ],
            },
        ],
        "item_attributes": [
            {"key": "moisture_pct", "label": "Humidité", "unit": "%"},
            {"key": "granulometry", "label": "Granulométrie", "unit": "mm"},
            {"key": "pungency_shu", "label": "Piquant (Scoville)", "unit": "SHU"},
            {"key": "origin", "label": "Origine", "unit": None},
        ],
        "requires_quality_release_default": True,
    },
    # ------------------------------------------------------------------ Céréales
    "cereals": {
        "label": "Céréales et farines",
        "description": (
            "Transformation de céréales locales (maïs, mil, sorgho, fonio, riz) en grains "
            "nettoyés, farines, semoules et couscous."
        ),
        "default_stock_strategy": "FIFO",
        "units": [
            *_CORE_UNITS,
            _unit("t", "Tonne", "mass", "1000"),
            _unit("q", "Quintal (100 kg)", "mass", "100"),
            _unit("sac25", "Sac de 25 kg", "mass", "25"),
            _unit("sac50", "Sac de 50 kg", "mass", "50"),
            _unit("sac100", "Sac de 100 kg", "mass", "100"),
        ],
        "item_categories": [
            {"name": "Céréales en grains", "kind": "raw_material"},
            {"name": "Grains nettoyés et décortiqués", "kind": "semi_finished"},
            {"name": "Farines et semoules", "kind": "finished_product"},
            {"name": "Couscous et produits précuits", "kind": "finished_product"},
            {"name": "Sacs et sachets", "kind": "packaging"},
            {"name": "Produits de fumigation et de nettoyage", "kind": "consumable"},
            {"name": "Pièces de moulins et décortiqueuses", "kind": "spare_part"},
        ],
        "haccp_points": [
            {
                "code": "CER-CCP1",
                "name": "Réception — aflatoxines",
                "point_type": "CCP",
                "process_step": "Réception des grains",
                "hazard_type": "chemical",
                "hazard_description": "Contamination des grains par les aflatoxines (maïs, sorgho).",
                "parameter": "Aflatoxines totales",
                "unit": "µg/kg",
                "critical_min": None,
                "critical_max": Decimal("10"),
                "target_value": Decimal("4"),
                "monitoring_frequency": "Chaque livraison",
                "monitoring_method": "Test rapide (bandelette ou ELISA) sur échantillon composite",
                "corrective_action": (
                    "Refuser ou isoler la livraison ; confirmation par laboratoire ; information "
                    "du fournisseur."
                ),
                "verification_method": "Analyse de confirmation en laboratoire accrédité (périodique)",
            },
            {
                "code": "CER-PRP1",
                "name": "Stockage — humidité des grains",
                "point_type": "PRPo",
                "process_step": "Réception et stockage",
                "hazard_type": "biological",
                "hazard_description": "Humidité excessive favorisant moisissures, mycotoxines et insectes.",
                "parameter": "Humidité des grains",
                "unit": "%",
                "critical_min": None,
                "critical_max": Decimal("13"),
                "target_value": Decimal("12"),
                "monitoring_frequency": "Chaque livraison puis mensuellement en stock",
                "monitoring_method": "Humidimètre à grains",
                "corrective_action": "Séchage complémentaire avant stockage ; isoler les lots humides.",
                "verification_method": "Étalonnage de l'humidimètre, revue des relevés",
            },
            {
                "code": "CER-CCP2",
                "name": "Détection des métaux après mouture",
                "point_type": "CCP",
                "process_step": "Mouture / ensachage",
                "hazard_type": "physical",
                "hazard_description": "Particules métalliques issues des meules et marteaux.",
                "parameter": "Diamètre de la sphère test ferreuse détectée",
                "unit": "mm",
                "critical_min": None,
                "critical_max": Decimal("2.5"),
                "target_value": Decimal("2.0"),
                "monitoring_frequency": "Début de poste, toutes les 2 heures et fin de poste",
                "monitoring_method": "Passage des sphères test (ou contrôle de l'aimant de ligne)",
                "corrective_action": _METAL_DETECTION_ACTION,
                "verification_method": "Vérification annuelle du détecteur ou de l'aimant",
            },
        ],
        "quality_plans": [
            {
                "code": "CER-REC",
                "name": "Réception des céréales",
                "stage": "reception",
                "checkpoints": [
                    _num("Humidité", "%", None, "13", critical=True),
                    _num("Aflatoxines totales", "µg/kg", None, "10", critical=True),
                    _num("Impuretés et grains étrangers", "%", None, "2"),
                    _num("Grains cassés ou attaqués", "%", None, "5"),
                    _bool("Absence d'insectes vivants", critical=True),
                    _text("Variété et origine"),
                ],
            },
            {
                "code": "CER-PF",
                "name": "Contrôle produit fini farine",
                "stage": "finished_product",
                "checkpoints": [
                    _num("Humidité", "%", None, "13", critical=True),
                    _num("Refus au tamis", "%", None, "5"),
                    _bool("Absence de corps étrangers", critical=True),
                    _bool("Odeur et couleur normales"),
                    _bool("Étiquetage conforme (lot, DLUO, poids)", critical=True),
                ],
            },
        ],
        "item_attributes": [
            {"key": "moisture_pct", "label": "Humidité", "unit": "%"},
            {"key": "granulometry", "label": "Granulométrie", "unit": "µm"},
            {"key": "variety", "label": "Variété", "unit": None},
            {"key": "extraction_rate_pct", "label": "Taux d'extraction", "unit": "%"},
        ],
        "requires_quality_release_default": False,
    },
    # ------------------------------------------------------------------ Lait
    "dairy": {
        "label": "Lait et produits laitiers",
        "description": (
            "Collecte et transformation du lait (lait pasteurisé, yaourt, lait caillé, fromage "
            "local) en mini-laiterie."
        ),
        "default_stock_strategy": "FEFO",
        "units": [
            *_CORE_UNITS,
            _unit("cL", "Centilitre", "volume", "0.01"),
            _unit("hL", "Hectolitre", "volume", "100"),
            _unit("bid20", "Bidon de 20 L", "volume", "20"),
        ],
        "item_categories": [
            {"name": "Lait cru", "kind": "raw_material"},
            {"name": "Ingrédients (sucre, ferments, poudre de lait)", "kind": "raw_material"},
            {"name": "Lait pasteurisé en cuve", "kind": "semi_finished"},
            {"name": "Lait et produits fermentés conditionnés", "kind": "finished_product"},
            {"name": "Pots, bouteilles et sachets", "kind": "packaging"},
            {"name": "Produits de nettoyage et désinfection", "kind": "consumable"},
            {"name": "Réactifs de laboratoire", "kind": "consumable"},
            {"name": "Pièces de pasteurisateur et conditionneuse", "kind": "spare_part"},
        ],
        "haccp_points": [
            {
                "code": "DAI-CCP1",
                "name": "Pasteurisation — température",
                "point_type": "CCP",
                "process_step": "Pasteurisation",
                "hazard_type": "biological",
                "hazard_description": (
                    "Survie de pathogènes (Brucella, Listeria, Salmonella, E. coli) en cas de "
                    "traitement thermique insuffisant."
                ),
                "parameter": "Température de pasteurisation (HTST, maintien 15 s)",
                "unit": "°C",
                "critical_min": Decimal("72"),
                "critical_max": None,
                "target_value": Decimal("75"),
                "monitoring_frequency": "En continu, relevé à chaque lot",
                "monitoring_method": "Thermomètre enregistreur étalonné en sortie de chambreur",
                "corrective_action": (
                    "Recycler ou repasteuriser le lait ; isoler le lot ; vérifier l'équipement."
                ),
                "verification_method": "Test phosphatase alcaline sur produit, étalonnage des sondes",
            },
            {
                "code": "DAI-CCP2",
                "name": "Pasteurisation — durée de maintien",
                "point_type": "CCP",
                "process_step": "Pasteurisation",
                "hazard_type": "biological",
                "hazard_description": "Durée de maintien insuffisante pour détruire les pathogènes.",
                "parameter": "Durée de maintien à température",
                "unit": "s",
                "critical_min": Decimal("15"),
                "critical_max": None,
                "target_value": Decimal("20"),
                "monitoring_frequency": "Chaque lot (ou chaque changement de débit)",
                "monitoring_method": "Chronométrage (procédé en cuve) ou contrôle du débit (HTST)",
                "corrective_action": "Repasteuriser le lot ; isoler et ouvrir une non-conformité.",
                "verification_method": "Test phosphatase alcaline, revue des enregistrements",
            },
            {
                "code": "DAI-PRP1",
                "name": "Refroidissement et stockage froid",
                "point_type": "PRPo",
                "process_step": "Refroidissement / chambre froide",
                "hazard_type": "biological",
                "hazard_description": "Multiplication microbienne en cas de rupture de froid.",
                "parameter": "Température du produit",
                "unit": "°C",
                "critical_min": None,
                "critical_max": Decimal("6"),
                "target_value": Decimal("4"),
                "monitoring_frequency": "Deux fois par jour",
                "monitoring_method": "Thermomètre étalonné, enregistreur de chambre froide",
                "corrective_action": (
                    "Évaluer la durée de dépassement ; isoler les produits ; réparer le froid."
                ),
                "verification_method": "Étalonnage des thermomètres, revue des relevés",
            },
            {
                "code": "DAI-PRP2",
                "name": "Fermentation — acidité du yaourt",
                "point_type": "PRPo",
                "process_step": "Fermentation",
                "hazard_type": "biological",
                "hazard_description": "Acidification insuffisante permettant la croissance de pathogènes.",
                "parameter": "pH en fin de fermentation",
                "unit": "pH",
                "critical_min": None,
                "critical_max": Decimal("4.6"),
                "target_value": Decimal("4.4"),
                "monitoring_frequency": "Chaque cuve de fermentation",
                "monitoring_method": "pH-mètre étalonné",
                "corrective_action": "Prolonger la fermentation ; à défaut, isoler et détruire le lot.",
                "verification_method": "Étalonnage quotidien du pH-mètre",
            },
        ],
        "quality_plans": [
            {
                "code": "DAI-REC",
                "name": "Réception du lait cru",
                "stage": "reception",
                "checkpoints": [
                    _bool("Test antibiotiques négatif", critical=True),
                    _bool("Test à l'alcool négatif (stabilité)", critical=True),
                    _num("Température du lait", "°C", None, "10", critical=True),
                    _num("Acidité Dornic", "°D", "14", "18", critical=True),
                    _num("Densité à 20 °C", "g/mL", "1.028", "1.034"),
                    _num("Matière grasse", "%", "3.0", None),
                    _bool("Odeur, couleur et aspect normaux"),
                ],
            },
            {
                "code": "DAI-PF",
                "name": "Contrôle produit fini laitier",
                "stage": "finished_product",
                "checkpoints": [
                    _bool("Test phosphatase alcaline négatif", critical=True),
                    _num("Température à l'expédition", "°C", None, "6", critical=True),
                    _num("pH (produits fermentés)", "pH", None, "4.6", critical=True),
                    _bool("Fermeture des emballages étanche", critical=True),
                    _bool("Étiquetage conforme (lot, DLC)", critical=True),
                    _bool("Goût et texture conformes"),
                ],
            },
        ],
        "item_attributes": [
            {"key": "fat_pct", "label": "Matière grasse", "unit": "%"},
            {"key": "protein_pct", "label": "Protéines", "unit": "%"},
            {"key": "dornic_acidity", "label": "Acidité Dornic", "unit": "°D"},
            {"key": "storage_temp_max_c", "label": "Température de conservation maximale", "unit": "°C"},
        ],
        "requires_quality_release_default": True,
    },
    # ------------------------------------------------------------------ Boissons
    "beverages": {
        "label": "Boissons et jus",
        "description": (
            "Production de jus et boissons locales (bissap, gingembre, tamarin, baobab, jus de "
            "fruits) pasteurisés et embouteillés."
        ),
        "default_stock_strategy": "FEFO",
        "units": [
            *_CORE_UNITS,
            _unit("cL", "Centilitre", "volume", "0.01"),
            _unit("hL", "Hectolitre", "volume", "100"),
            _unit("t", "Tonne", "mass", "1000"),
            _unit("sac50", "Sac de 50 kg", "mass", "50"),
        ],
        "item_categories": [
            {"name": "Fruits et matières végétales", "kind": "raw_material"},
            {"name": "Sucre et ingrédients", "kind": "raw_material"},
            {"name": "Eau de process", "kind": "raw_material"},
            {"name": "Sirops et concentrés", "kind": "semi_finished"},
            {"name": "Boissons conditionnées", "kind": "finished_product"},
            {"name": "Bouteilles, bouchons et étiquettes", "kind": "packaging"},
            {"name": "Produits de nettoyage et désinfection", "kind": "consumable"},
            {"name": "Pièces de remplisseuse et pasteurisateur", "kind": "spare_part"},
        ],
        "haccp_points": [
            {
                "code": "BEV-CCP1",
                "name": "Pasteurisation de la boisson",
                "point_type": "CCP",
                "process_step": "Pasteurisation / remplissage à chaud",
                "hazard_type": "biological",
                "hazard_description": "Survie de pathogènes et de levures/moisissures d'altération.",
                "parameter": "Température de pasteurisation (maintien ≥ 1 min)",
                "unit": "°C",
                "critical_min": Decimal("85"),
                "critical_max": None,
                "target_value": Decimal("90"),
                "monitoring_frequency": "Chaque lot",
                "monitoring_method": "Thermomètre étalonné au cœur de la cuve ou en sortie d'échangeur",
                "corrective_action": (
                    "Repasteuriser ; isoler les bouteilles remplies depuis le dernier contrôle."
                ),
                "verification_method": "Étalonnage des thermomètres, analyses microbiologiques périodiques",
            },
            {
                "code": "BEV-CCP2",
                "name": "Acidité de la boisson",
                "point_type": "CCP",
                "process_step": "Formulation avant pasteurisation",
                "hazard_type": "biological",
                "hazard_description": (
                    "pH trop élevé rendant la pasteurisation insuffisante (risque Clostridium botulinum)."
                ),
                "parameter": "pH de la boisson",
                "unit": "pH",
                "critical_min": None,
                "critical_max": Decimal("4.2"),
                "target_value": Decimal("3.8"),
                "monitoring_frequency": "Chaque lot",
                "monitoring_method": "pH-mètre étalonné",
                "corrective_action": (
                    "Ajuster l'acidité (acide citrique) avant pasteurisation ; sinon bloquer."
                ),
                "verification_method": "Étalonnage quotidien du pH-mètre",
            },
            {
                "code": "BEV-PRP1",
                "name": "Traitement de l'eau de process",
                "point_type": "PRPo",
                "process_step": "Traitement de l'eau",
                "hazard_type": "biological",
                "hazard_description": "Eau contaminée (coliformes, pathogènes).",
                "parameter": "Chlore libre résiduel",
                "unit": "mg/L",
                "critical_min": Decimal("0.2"),
                "critical_max": Decimal("0.5"),
                "target_value": Decimal("0.3"),
                "monitoring_frequency": "Quotidienne",
                "monitoring_method": "Kit DPD (comparateur colorimétrique)",
                "corrective_action": "Ajuster la chloration ; ne pas utiliser l'eau hors limites.",
                "verification_method": "Analyse microbiologique de l'eau en laboratoire (trimestrielle)",
            },
        ],
        "quality_plans": [
            {
                "code": "BEV-REC",
                "name": "Réception des matières premières boissons",
                "stage": "reception",
                "checkpoints": [
                    _bool("Absence de moisissures et de pourriture", critical=True),
                    _bool("Absence de corps étrangers"),
                    _num("Humidité (calices et matières sèches)", "%", None, "12"),
                    _bool("Emballages des ingrédients intacts"),
                    _text("Fournisseur et origine"),
                ],
            },
            {
                "code": "BEV-PF",
                "name": "Contrôle produit fini boissons",
                "stage": "finished_product",
                "checkpoints": [
                    _num("pH", "pH", None, "4.2", critical=True),
                    _num("Degré Brix", "°Bx", "8", "14"),
                    _bool("Bouchage étanche", critical=True),
                    _num("Volume de remplissage (écart)", "%", "-2", "2"),
                    _bool("Absence de particules étrangères", critical=True),
                    _bool("Étiquetage conforme (lot, DLUO)", critical=True),
                ],
            },
        ],
        "item_attributes": [
            {"key": "brix", "label": "Degré Brix", "unit": "°Bx"},
            {"key": "ph", "label": "pH", "unit": "pH"},
            {"key": "volume_ml", "label": "Volume unitaire", "unit": "mL"},
        ],
        "requires_quality_release_default": True,
    },
    # ------------------------------------------------------------------ Fruits et légumes
    "fruits_vegetables": {
        "label": "Fruits et légumes transformés",
        "description": (
            "Transformation de fruits et légumes (mangue séchée, oignon, tomate, moringa) par "
            "lavage, découpe, séchage et conditionnement."
        ),
        "default_stock_strategy": "FEFO",
        "units": [
            *_CORE_UNITS,
            _unit("t", "Tonne", "mass", "1000"),
            _unit("sac25", "Sac de 25 kg", "mass", "25"),
            _unit("sac50", "Sac de 50 kg", "mass", "50"),
        ],
        "item_categories": [
            {"name": "Fruits et légumes frais", "kind": "raw_material"},
            {"name": "Fruits et légumes découpés", "kind": "semi_finished"},
            {"name": "Produits séchés en vrac", "kind": "semi_finished"},
            {"name": "Produits séchés conditionnés", "kind": "finished_product"},
            {"name": "Sachets et cartons", "kind": "packaging"},
            {"name": "Produits de lavage et désinfection", "kind": "consumable"},
            {"name": "Pièces de séchoirs et trancheuses", "kind": "spare_part"},
        ],
        "haccp_points": [
            {
                "code": "FV-PRP1",
                "name": "Lavage désinfectant",
                "point_type": "PRPo",
                "process_step": "Lavage",
                "hazard_type": "biological",
                "hazard_description": "Contamination de surface par des pathogènes (terre, manipulation).",
                "parameter": "Chlore libre dans l'eau de lavage",
                "unit": "mg/L",
                "critical_min": Decimal("50"),
                "critical_max": Decimal("100"),
                "target_value": Decimal("75"),
                "monitoring_frequency": "Toutes les 2 heures",
                "monitoring_method": "Bandelettes ou kit DPD haute concentration",
                "corrective_action": "Ajuster la concentration et relaver les produits concernés.",
                "verification_method": "Analyses microbiologiques périodiques sur produit lavé",
            },
            {
                "code": "FV-CCP1",
                "name": "Séchage — activité de l'eau",
                "point_type": "CCP",
                "process_step": "Séchage",
                "hazard_type": "biological",
                "hazard_description": (
                    "Activité de l'eau trop élevée permettant la croissance de moisissures et de pathogènes."
                ),
                "parameter": "Activité de l'eau (aw) du produit séché",
                "unit": "aw",
                "critical_min": None,
                "critical_max": Decimal("0.65"),
                "target_value": Decimal("0.60"),
                "monitoring_frequency": "Chaque lot de séchage",
                "monitoring_method": "Mesure aw (aw-mètre) ou humidité corrélée validée",
                "corrective_action": "Prolonger le séchage ; bloquer le lot jusqu'à conformité.",
                "verification_method": "Étalonnage de l'aw-mètre, revue des enregistrements",
            },
            {
                "code": "FV-CCP2",
                "name": "Détection des métaux",
                "point_type": "CCP",
                "process_step": "Conditionnement",
                "hazard_type": "physical",
                "hazard_description": "Fragments métalliques (lames de découpe, claies de séchage).",
                "parameter": "Diamètre de la sphère test ferreuse détectée",
                "unit": "mm",
                "critical_min": None,
                "critical_max": Decimal("2.5"),
                "target_value": Decimal("2.0"),
                "monitoring_frequency": "Début de poste, toutes les 2 heures et fin de poste",
                "monitoring_method": "Passage des sphères test Fe, non-Fe et inox",
                "corrective_action": _METAL_DETECTION_ACTION,
                "verification_method": "Vérification annuelle du détecteur",
            },
        ],
        "quality_plans": [
            {
                "code": "FV-REC",
                "name": "Réception des fruits et légumes",
                "stage": "reception",
                "checkpoints": [
                    _bool("Fruits sains (sans pourriture)", critical=True),
                    _num("Taux de produits abîmés", "%", None, "5"),
                    _num("Maturité (Brix pour fruits)", "°Bx", "12", None),
                    _bool("Absence de corps étrangers"),
                    _text("Origine et producteur"),
                ],
            },
            {
                "code": "FV-PF",
                "name": "Contrôle produit fini séché",
                "stage": "finished_product",
                "checkpoints": [
                    _num("Activité de l'eau", "aw", None, "0.65", critical=True),
                    _num("Humidité", "%", None, "18"),
                    _bool("Absence de moisissures", critical=True),
                    _bool("Couleur et texture conformes"),
                    _bool("Emballage scellé et étiquetage conforme", critical=True),
                ],
            },
        ],
        "item_attributes": [
            {"key": "water_activity", "label": "Activité de l'eau", "unit": "aw"},
            {"key": "moisture_pct", "label": "Humidité", "unit": "%"},
            {"key": "variety", "label": "Variété", "unit": None},
            {"key": "brix", "label": "Degré Brix", "unit": "°Bx"},
        ],
        "requires_quality_release_default": False,
    },
    # ------------------------------------------------------------------ Produits conditionnés
    "packaged_food": {
        "label": "Produits alimentaires conditionnés",
        "description": (
            "Fabrication de produits secs conditionnés (biscuits, pâte d'arachide, farines "
            "infantiles, snacks) avec maîtrise des allergènes."
        ),
        "default_stock_strategy": "FEFO",
        "units": [
            *_CORE_UNITS,
            _unit("mg", "Milligramme", "mass", "0.000001"),
            _unit("t", "Tonne", "mass", "1000"),
            _unit("sac25", "Sac de 25 kg", "mass", "25"),
            _unit("sac50", "Sac de 50 kg", "mass", "50"),
        ],
        "item_categories": [
            {"name": "Matières premières alimentaires", "kind": "raw_material"},
            {"name": "Additifs et prémix vitaminiques", "kind": "raw_material"},
            {"name": "Préparations intermédiaires", "kind": "semi_finished"},
            {"name": "Produits finis conditionnés", "kind": "finished_product"},
            {"name": "Sachets, pots et films", "kind": "packaging"},
            {"name": "Étiquettes et cartons", "kind": "packaging"},
            {"name": "Produits de nettoyage", "kind": "consumable"},
            {"name": "Pièces de machines", "kind": "spare_part"},
        ],
        "haccp_points": [
            {
                "code": "PKG-CCP1",
                "name": "Cuisson / torréfaction",
                "point_type": "CCP",
                "process_step": "Cuisson ou torréfaction",
                "hazard_type": "biological",
                "hazard_description": "Survie de pathogènes (Salmonella) en cas de cuisson insuffisante.",
                "parameter": "Température à cœur en fin de cuisson",
                "unit": "°C",
                "critical_min": Decimal("75"),
                "critical_max": None,
                "target_value": Decimal("85"),
                "monitoring_frequency": "Chaque fournée ou toutes les heures en continu",
                "monitoring_method": "Sonde thermique étalonnée",
                "corrective_action": "Prolonger la cuisson ; isoler les produits non conformes.",
                "verification_method": "Étalonnage des sondes, analyses microbiologiques périodiques",
            },
            {
                "code": "PKG-CCP2",
                "name": "Détection des métaux",
                "point_type": "CCP",
                "process_step": "Conditionnement",
                "hazard_type": "physical",
                "hazard_description": "Corps étrangers métalliques issus des équipements.",
                "parameter": "Diamètre de la sphère test ferreuse détectée",
                "unit": "mm",
                "critical_min": None,
                "critical_max": Decimal("2.0"),
                "target_value": Decimal("1.5"),
                "monitoring_frequency": "Début de poste, toutes les 2 heures et fin de poste",
                "monitoring_method": "Passage des sphères test Fe, non-Fe et inox",
                "corrective_action": _METAL_DETECTION_ACTION,
                "verification_method": "Vérification annuelle du détecteur",
            },
            {
                "code": "PKG-CCP3",
                "name": "Étiquetage des allergènes",
                "point_type": "CCP",
                "process_step": "Étiquetage",
                "hazard_type": "allergen",
                "hazard_description": (
                    "Allergène non déclaré (arachide, gluten, lait, sésame) par erreur d'étiquette."
                ),
                "parameter": "Conformité étiquette / recette (1 = conforme, 0 = non conforme)",
                "unit": None,
                "critical_min": Decimal("1"),
                "critical_max": None,
                "target_value": Decimal("1"),
                "monitoring_frequency": "Chaque démarrage de lot et changement de bobine d'étiquettes",
                "monitoring_method": "Comparaison visuelle étiquette / fiche recette",
                "corrective_action": "Arrêter, réétiqueter ou bloquer les produits concernés.",
                "verification_method": "Revue des enregistrements par le responsable qualité",
            },
            {
                "code": "PKG-PRP1",
                "name": "Activité de l'eau du produit fini",
                "point_type": "PRPo",
                "process_step": "Refroidissement avant conditionnement",
                "hazard_type": "biological",
                "hazard_description": "Développement de moisissures pendant la conservation.",
                "parameter": "Activité de l'eau (aw)",
                "unit": "aw",
                "critical_min": None,
                "critical_max": Decimal("0.60"),
                "target_value": Decimal("0.50"),
                "monitoring_frequency": "Chaque lot",
                "monitoring_method": "aw-mètre",
                "corrective_action": "Bloquer le lot ; ajuster le procédé (cuisson, refroidissement).",
                "verification_method": "Étalonnage de l'aw-mètre",
            },
        ],
        "quality_plans": [
            {
                "code": "PKG-REC",
                "name": "Réception des matières premières",
                "stage": "reception",
                "checkpoints": [
                    _bool("Certificat ou fiche technique fournisseur présent"),
                    _num("Aflatoxines (arachide, maïs)", "µg/kg", None, "10", critical=True),
                    _num("Humidité", "%", None, "13"),
                    _bool("Allergènes identifiés et étiquetés", critical=True),
                    _bool("Emballages intacts, sans nuisibles", critical=True),
                ],
            },
            {
                "code": "PKG-PF",
                "name": "Contrôle produit fini conditionné",
                "stage": "finished_product",
                "checkpoints": [
                    _num("Activité de l'eau", "aw", None, "0.60", critical=True),
                    _bool("Soudure des sachets étanche", critical=True),
                    _bool("Liste d'allergènes conforme à la recette", critical=True),
                    _num("Poids net (écart à l'annoncé)", "%", "-2", "2"),
                    _bool("Aspect, goût et odeur conformes"),
                    _bool("Lot et DLUO lisibles", critical=True),
                ],
            },
        ],
        "item_attributes": [
            {"key": "allergens", "label": "Allergènes", "unit": None},
            {"key": "water_activity", "label": "Activité de l'eau", "unit": "aw"},
            {"key": "net_weight_g", "label": "Poids net unitaire", "unit": "g"},
            {"key": "shelf_life_days", "label": "Durée de conservation", "unit": "jours"},
        ],
        "requires_quality_release_default": True,
    },
    # ------------------------------------------------------------------ Huiles
    "edible_oils": {
        "label": "Huiles et beurres alimentaires",
        "description": (
            "Production d'huiles et beurres alimentaires (arachide, sésame, coton, karité) par "
            "pressage, clarification, filtration et conditionnement."
        ),
        "default_stock_strategy": "FEFO",
        "units": [
            *_CORE_UNITS,
            _unit("t", "Tonne", "mass", "1000"),
            _unit("sac50", "Sac de 50 kg", "mass", "50"),
            _unit("sac100", "Sac de 100 kg", "mass", "100"),
            _unit("hL", "Hectolitre", "volume", "100"),
            _unit("fut200", "Fût de 200 L", "volume", "200"),
        ],
        "item_categories": [
            {"name": "Graines et amandes oléagineuses", "kind": "raw_material"},
            {"name": "Huile brute", "kind": "semi_finished"},
            {"name": "Tourteaux (coproduits)", "kind": "semi_finished"},
            {"name": "Huiles et beurres conditionnés", "kind": "finished_product"},
            {"name": "Bidons, bouteilles et pots", "kind": "packaging"},
            {"name": "Adjuvants de filtration et nettoyage", "kind": "consumable"},
            {"name": "Pièces de presses et filtres", "kind": "spare_part"},
        ],
        "haccp_points": [
            {
                "code": "OIL-CCP1",
                "name": "Réception — aflatoxines des graines",
                "point_type": "CCP",
                "process_step": "Réception des graines",
                "hazard_type": "chemical",
                "hazard_description": "Aflatoxines dans les arachides, transférables à l'huile non raffinée.",
                "parameter": "Aflatoxines totales des graines",
                "unit": "µg/kg",
                "critical_min": None,
                "critical_max": Decimal("10"),
                "target_value": Decimal("4"),
                "monitoring_frequency": "Chaque livraison",
                "monitoring_method": "Test rapide sur échantillon composite, tri des graines",
                "corrective_action": "Refuser ou isoler la livraison ; trier ; confirmer en laboratoire.",
                "verification_method": "Analyse de confirmation en laboratoire (périodique)",
            },
            {
                "code": "OIL-CCP2",
                "name": "Oxydation — indice de peroxyde",
                "point_type": "CCP",
                "process_step": "Huile avant conditionnement",
                "hazard_type": "chemical",
                "hazard_description": (
                    "Oxydation de l'huile (surchauffe, stockage) formant des composés nocifs."
                ),
                "parameter": "Indice de peroxyde",
                "unit": "meq O2/kg",
                "critical_min": None,
                "critical_max": Decimal("10"),
                "target_value": Decimal("5"),
                "monitoring_frequency": "Chaque lot",
                "monitoring_method": "Titrage iodométrique ou kit rapide",
                "corrective_action": "Bloquer le lot ; analyser la cause (température, stockage).",
                "verification_method": "Analyse en laboratoire extérieur (périodique)",
            },
            {
                "code": "OIL-PRP1",
                "name": "Température de cuisson / torréfaction",
                "point_type": "PRPo",
                "process_step": "Torréfaction ou chauffage avant pressage",
                "hazard_type": "chemical",
                "hazard_description": "Surchauffe générant oxydation et composés de dégradation.",
                "parameter": "Température maximale de chauffe",
                "unit": "°C",
                "critical_min": None,
                "critical_max": Decimal("120"),
                "target_value": Decimal("100"),
                "monitoring_frequency": "Chaque fournée",
                "monitoring_method": "Thermomètre étalonné",
                "corrective_action": "Réduire la chauffe ; isoler le lot pour analyse de peroxyde.",
                "verification_method": "Étalonnage des thermomètres",
            },
            {
                "code": "OIL-PRP2",
                "name": "Humidité et matières volatiles",
                "point_type": "PRPo",
                "process_step": "Décantation / filtration",
                "hazard_type": "biological",
                "hazard_description": "Eau résiduelle favorisant hydrolyse, rancissement et moisissures.",
                "parameter": "Humidité et matières volatiles",
                "unit": "%",
                "critical_min": None,
                "critical_max": Decimal("0.2"),
                "target_value": Decimal("0.1"),
                "monitoring_frequency": "Chaque lot",
                "monitoring_method": "Étuvage à 103 °C ou méthode validée",
                "corrective_action": "Prolonger décantation ou chauffage de séchage ; refiltrer.",
                "verification_method": "Revue des enregistrements",
            },
        ],
        "quality_plans": [
            {
                "code": "OIL-REC",
                "name": "Réception des graines oléagineuses",
                "stage": "reception",
                "checkpoints": [
                    _num("Aflatoxines totales", "µg/kg", None, "10", critical=True),
                    _num("Humidité", "%", None, "8", critical=True),
                    _num("Impuretés", "%", None, "2"),
                    _bool("Absence de moisissures visibles", critical=True),
                    _text("Origine et fournisseur"),
                ],
            },
            {
                "code": "OIL-PF",
                "name": "Contrôle produit fini huile",
                "stage": "finished_product",
                "checkpoints": [
                    _num("Indice de peroxyde", "meq O2/kg", None, "10", critical=True),
                    _num("Indice d'acide", "mg KOH/g", None, "4", critical=True),
                    _num("Humidité et matières volatiles", "%", None, "0.2"),
                    _bool("Limpidité, odeur et goût conformes"),
                    _bool("Emballage propre, étanche et étiqueté", critical=True),
                ],
            },
        ],
        "item_attributes": [
            {"key": "peroxide_value", "label": "Indice de peroxyde", "unit": "meq O2/kg"},
            {"key": "acid_value", "label": "Indice d'acide", "unit": "mg KOH/g"},
            {"key": "density_kg_l", "label": "Densité (à valider)", "unit": "kg/L"},
            {"key": "oil_type", "label": "Type d'huile", "unit": None},
        ],
        "requires_quality_release_default": True,
    },
}

SECTOR_CODES: tuple[str, ...] = tuple(SECTORS)


def get_sector(code: str) -> SectorTemplate:
    """Retourne le modèle de filière ``code`` ; lève ``KeyError`` si la filière est inconnue."""
    try:
        return SECTORS[code]
    except KeyError:
        raise KeyError(
            f"Filière inconnue : {code!r}. Filières disponibles : {', '.join(SECTOR_CODES)}"
        ) from None
