"""Identité, manifeste et rapport qualité d'un lot Silver.

Identité d'un lot Silver (``silver_`` + 16 caractères hexadécimaux) = SHA-256
de la sérialisation canonique de quatre composantes :

1. l'empreinte de contenu du **lot Bronze** source ;
2. ``VERSION_TRANSFORMATIONS`` ;
3. ``VERSION_SCHEMAS`` ;
4. l'empreinte de ``CONFIGURATION_REGLES``.

Elle ne dépend ni de la date d'exécution, ni du commit Git (une modification
de documentation ne crée pas de nouveau lot). Le commit, l'état Git et une
empreinte du code Silver sont **enregistrés** dans le manifeste (provenance).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd

from ctb.bronze.manifeste import construire_rapport  # format de rapport commun à Bronze et Silver

from .config import (
    CONFIGURATION_REGLES,
    VERSION_SCHEMA_MANIFESTE,
    VERSION_SCHEMAS,
    VERSION_TRANSFORMATIONS,
    empreinte_configuration,
)
from .lecture import LotBronze, lire_csv_bronze
from .schemas import ORDRE_TABLES, TABLES

PREFIXE_SILVER = "silver_"
NOM_MANIFESTE = "manifest.json"
NOM_RAPPORT = "quality_report.json"
METHODE_IDENTITE = "sha256(json canonique des 4 composantes) ; identifiant = silver_ + 16 hexa — v1"
FORMAT_STOCKAGE = {
    "format": "CSV",
    "encodage": "UTF-8 sans BOM",
    "separateur": ",",
    "fins_de_ligne": "LF",
    "valeur_absente": "cellule vide",
    "booleens": "true / false",
    "ordre_des_lignes": "tri par clé primaire",
    "types": "restaurés à la lecture depuis « schemas » (ctb.silver.schemas.lire_table_silver)",
}


def composantes_identite(lot: LotBronze) -> dict[str, str]:
    return {
        "lot_bronze_empreinte_contenu": lot.empreinte_contenu,
        "version_transformations": VERSION_TRANSFORMATIONS,
        "version_schemas": VERSION_SCHEMAS,
        "empreinte_configuration_regles": empreinte_configuration(),
    }


def calculer_identite(composantes: dict[str, str]) -> tuple[str, str]:
    """Renvoie (identifiant, empreinte complète) à partir des composantes."""
    texte = json.dumps(composantes, sort_keys=True, separators=(",", ":"))
    empreinte = hashlib.sha256(texte.encode("utf-8")).hexdigest()
    return PREFIXE_SILVER + empreinte[:16], empreinte


def empreinte_code_silver() -> str:
    """Empreinte des fichiers source du paquet ctb.silver (information de provenance)."""
    dossier = Path(__file__).resolve().parent
    texte = "\n".join(f"{p.name}\t{hashlib.sha256(p.read_bytes()).hexdigest()}"
                      for p in sorted(dossier.glob("*.py")))
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


def regles_appliquees(tables: dict[str, pd.DataFrame]) -> list[dict[str, Any]]:
    """Règles appliquées, avec l'effectif réellement concerné."""
    b, p = tables["benevoles"], tables["postes"]
    return [
        {"id": "SE-01", "regle": "Lecture exclusive d'un lot Bronze vérifié (manifeste, statut, empreintes)"},
        {"id": "SE-09 / HT-01", "regle": "Lecture en texte puis typage explicite ; codes en texte (zéros initiaux)"},
        {"id": "RM-04", "regle": "Véhicule déclaré sans permis déclaré → autorisation de conduire supposée "
                                  "(pas une vérification juridique) ; originaux conservés",
         "effectif": int(b["regle_rm04_appliquee"].sum())},
        {"id": "SE-07 / HT-S01", "regle": "Colonnes 0/1 : 1 lu « oui », 0 lu « non_ou_non_renseigne » ; "
                                           "jamais converti en faux ni en manquant"},
        {"id": "SE-07", "regle": "0 des tailles et de type_permis : statut « ambigue » ; "
                                 "inconnue_ou_hors31 : statut « sentinelle »",
         "effectif": {"taille_salaries_0": int((tables["associations"]["taille_salaries"] == "0").sum()),
                      "taille_benevoles_0": int((tables["associations"]["taille_benevoles"] == "0").sum()),
                      "type_permis_0": int((b["type_permis"] == "0").sum()),
                      "zone_residence_sentinelle": int((b["zone_residence_statut"] == "sentinelle").sum())}},
        {"id": "PC-11", "regle": "Incohérence permis_conduire = 0 / type_permis ≠ 0 signalée, non corrigée",
         "effectif": int(b["incoherence_permis_type_permis"].sum())},
        {"id": "SE-08", "regle": "statut_actuel renommé statut_au_dump ; aucune disponibilité historique"},
        {"id": "SE-04 / PC-13", "regle": "Postes identiques hors poste_id conservés et regroupés (doublons potentiels)",
         "effectif": {"postes_concernes": int(p["groupe_caracteristiques_identiques"].notna().sum()),
                      "groupes": int(p["groupe_caracteristiques_identiques"].nunique())}},
        {"id": "COH-STATUT", "regle": "Poste au statut 1 dans une association au statut 0 : signalé",
         "effectif": int(p["statut_poste_1_association_0"].sum())},
        {"id": "SE-03 / HT-07", "regle": "Orientations multiples conservées ; aucune suppression, aucun label",
         "effectif": len(tables["orientations"])},
        {"id": "SE-05 / RV-08", "regle": "Valeurs et libellés officiels conservés ; libellés d'affichage distincts"},
        {"id": "SE-06", "regle": "Seuls les 4 référentiels directement utiles sont chargés"},
        {"id": "SE-10 / RV-07", "regle": "Jointures aux référentiels par code, jamais par id"},
        {"id": "RV-01 à RV-06", "regle": "Conformité officielle, unicité, codes connus, libellés, codes actifs"},
        {"id": "HT-10", "regle": "famille_mode : 001–003 postes, 004–015 disponibilités ponctuelles, 016 autre ; "
                                 "aucune correspondance entre familles"},
    ]


def construire_manifeste(*, identifiant: str, empreinte: str, composantes: dict[str, str], statut: str,
                         horodatage: str, lot: LotBronze, tables: dict[str, pd.DataFrame],
                         sorties: dict[str, bytes], environnement: dict[str, Any],
                         reconciliation: list[dict], controles: list) -> dict[str, Any]:
    """Assemble le manifeste du lot Silver."""
    entrees = []
    for chemin, octets in sorted(lot.contenus.items()):
        lignes = len(lire_csv_bronze(octets)) if chemin.endswith(".csv") else None
        entrees.append({"chemin_dans_lot_bronze": f"sources/{chemin}", "sha256": hashlib.sha256(octets).hexdigest(),
                        "lignes_donnees": lignes})
    description_sorties = []
    for nom in ORDRE_TABLES:
        table = TABLES[nom]
        description_sorties.append({
            "table": nom, "categorie": table.categorie, "chemin": f"{table.categorie}/{nom}.csv",
            "lignes": len(tables[nom]), "colonnes": len(table.colonnes),
            "octets": len(sorties[nom]), "sha256": hashlib.sha256(sorties[nom]).hexdigest(),
        })
    anomalies = [c.en_dict() for c in controles
                 if c.resultat != "conforme" or (c.identifiant.startswith("SIL-ANO-") and c.observe)]
    return {
        "version_schema_manifeste": VERSION_SCHEMA_MANIFESTE,
        "identifiant_silver": identifiant,
        "empreinte_identite": {"algorithme": "sha256", "valeur": empreinte, "methode": METHODE_IDENTITE,
                               "composantes": composantes},
        "statut_final": statut,
        "lot_bronze": {
            "identifiant": lot.identifiant, "empreinte_contenu": lot.empreinte_contenu, "statut": lot.statut,
            "validation_humaine": lot.validation_humaine,
            "date_export_metier": lot.manifeste.get("fourni", {}).get("date_export_metier", {}).get("valeur"),
            "date_extraction_referentiels": lot.manifeste.get("fourni", {}).get(
                "date_extraction_referentiels", {}).get("valeur"),
        },
        "horodatage_creation_utc": horodatage,
        "entrees": entrees,
        "sorties": description_sorties,
        "format_stockage": FORMAT_STOCKAGE,
        "schemas": {nom: TABLES[nom].description_json() for nom in ORDRE_TABLES},
        "reconciliation": reconciliation,
        "regles_appliquees": regles_appliquees(tables),
        "configuration_regles": {"empreinte": empreinte_configuration(), "contenu": CONFIGURATION_REGLES},
        "versions": {
            "transformations": VERSION_TRANSFORMATIONS, "schemas": VERSION_SCHEMAS,
            "pandas": pd.__version__, "empreinte_code_silver": empreinte_code_silver(),
        },
        "environnement": environnement,
        "anomalies": anomalies,
        "rapport": NOM_RAPPORT,
    }


def construire_rapport_qualite(*, identifiant: str | None, statut: str, horodatage: str, controles: list,
                               strict: bool, issue: str, message: str, lot_bronze: str | None,
                               reconciliation: list[dict] | None) -> dict[str, Any]:
    rapport = construire_rapport(identifiant_lot=identifiant, statut_global=statut, horodatage_utc=horodatage,
                                 controles=controles, strict=strict, issue=issue, message=message)
    rapport["couche"] = "silver"
    # Anomalies : contrôles non conformes ou non évalués, et anomalies connues signalées (SIL-ANO-*)
    rapport["anomalies"] = [c.en_dict() for c in controles
                            if c.resultat != "conforme" or (c.identifiant.startswith("SIL-ANO-") and c.observe)]
    rapport["lot_bronze"] = lot_bronze
    rapport["reconciliation"] = reconciliation
    return rapport
