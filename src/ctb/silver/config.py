"""Versions et configuration des règles de la couche Silver.

L'identifiant d'un lot Silver dépend de :

- l'empreinte de contenu du lot Bronze source ;
- ``VERSION_TRANSFORMATIONS`` : à incrémenter dès qu'une transformation change
  le contenu produit (sinon le pipeline refuse de réutiliser un lot existant
  dont les sorties diffèrent, voir ``pipeline.py``) ;
- ``VERSION_SCHEMAS`` : à incrémenter dès qu'une table, une colonne ou un type change ;
- l'empreinte de ``CONFIGURATION_REGLES`` (paramètres des règles métier).
"""

from __future__ import annotations

import hashlib
import json

VERSION_TRANSFORMATIONS = "1.0.0"
VERSION_SCHEMAS = "1.0.0"
VERSION_SCHEMA_MANIFESTE = "1.0.0"

SEPARATEUR_ENSEMBLE = "|"
DATE_EXPORT_METIER = "2026-10-09"
DATE_EXTRACTION_REFERENTIELS = "2026-12-17"

# --- Vocabulaire de lecture d'une valeur 0/1 (règle SE-07) ------------------
# Le 1 est lu « oui » (déclaré / exigé / assuré), lecture naturelle du nom de
# colonne (hypothèse HT-S01). Le 0 n'est PAS lu « non » : le métier n'a pas
# confirmé s'il signifie « non » ou « non renseigné » (PC-11).
LECTURE_OUI = "oui"
LECTURE_NON_OU_NON_RENSEIGNE = "non_ou_non_renseigne"
LECTURE_INVALIDE = "invalide"
LECTURE_ABSENTE = "absente"
DOMAINE_LECTURE_BINAIRE = (LECTURE_OUI, LECTURE_NON_OU_NON_RENSEIGNE, LECTURE_INVALIDE, LECTURE_ABSENTE)

# --- Statut d'une valeur (distinction demandée à l'étape 04) ----------------
STATUT_RENSEIGNEE = "renseignee"            # valeur présente, valide, au sens documenté
STATUT_NEGATIVE = "negative"                # réponse négative confirmée (aucune colonne ne la permet ici)
STATUT_AMBIGUE = "ambigue"                  # valeur présente dont le sens n'est pas documenté (ex. 0 des tailles)
STATUT_SENTINELLE = "sentinelle"            # valeur conventionnelle qui regroupe plusieurs situations
STATUT_NON_APPLICABLE = "non_applicable"    # aucune règle validée ne l'établit dans ce jeu
STATUT_ABSENTE = "absente"                  # cellule vide
STATUT_INVALIDE = "invalide"                # hors du domaine attendu
DOMAINE_STATUT_VALEUR = (STATUT_RENSEIGNEE, STATUT_NEGATIVE, STATUT_AMBIGUE, STATUT_SENTINELLE,
                         STATUT_NON_APPLICABLE, STATUT_ABSENTE, STATUT_INVALIDE)

# --- Règle RM-04 : autorisation de conduire supposée -------------------------
AUTORISATION_PERMIS_DECLARE = "oui_permis_declare"
AUTORISATION_SUPPOSEE_VEHICULE = "oui_supposee_vehicule_declare"
AUTORISATION_NON_ETABLIE = "non_etablie"
DOMAINE_AUTORISATION_CONDUIRE = (AUTORISATION_PERMIS_DECLARE, AUTORISATION_SUPPOSEE_VEHICULE,
                                 AUTORISATION_NON_ETABLIE)

# --- Familles de modes (CLAUDE.md §5, HT-10 ; aucune correspondance entre familles) ---
FAMILLE_MODE_POSTE = "mode_de_poste"
FAMILLE_MODE_PONCTUEL = "disponibilite_ponctuelle"
FAMILLE_MODE_AUTRE = "autre_non_documente"

CONFIGURATION_REGLES: dict = {
    "lecture_csv": {"dtype": "texte", "valeurs_manquantes_devinees": False, "encodage": "utf-8"},
    "annees": {"minimum": 2015, "maximum": 2026},
    "binaire": {"1": LECTURE_OUI, "0": LECTURE_NON_OU_NON_RENSEIGNE},
    "zones": {"31": STATUT_RENSEIGNEE, "inconnue_ou_hors31": STATUT_SENTINELLE},
    "tailles": {"modalites": ["0", "1-9", "10-49", "50+"], "0": STATUT_AMBIGUE},
    "capacite": {"modalites": ["1-9", "10-49", "50+"]},
    "type_permis": {"0": STATUT_AMBIGUE, "autres_codes": "code_non_documente"},
    "rm04": {"actif": True, "regle": "vehicule_personnel = 1 => autorisation de conduire supposée",
             "colonnes_originales_conservees": True},
    "ensembles": {"separateur": SEPARATEUR_ENSEMBLE, "jeton_vide": "ignore_et_signale",
                  "doublon_interne": "une_ligne_avec_nombre_occurrences"},
    "libelle_affichage": "espaces multiples réduits à un, espaces de bord retirés ; officiel conservé",
    "familles_modes": {"001-003": FAMILLE_MODE_POSTE, "004-015": FAMILLE_MODE_PONCTUEL,
                       "016": FAMILLE_MODE_AUTRE},
    "referentiels_charges": ["types_poste", "modes_benevolat", "types_public", "domaines"],
    "orientations": {"suppression_orientations_multiples": False, "labels_crees": False},
    "postes_identiques": {"suppression": False, "signalement": "groupe_caracteristiques_identiques"},
    "statut_actuel": {"renomme_en": "statut_au_dump", "interpretation": None},
}


def empreinte_configuration() -> str:
    """SHA-256 de la configuration des règles, sérialisée de façon canonique."""
    texte = json.dumps(CONFIGURATION_REGLES, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()
