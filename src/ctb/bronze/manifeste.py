"""Construction, écriture et validation du manifeste et du rapport d'ingestion Bronze.

Le manifeste (``manifest.json``) décrit **ce que contient le lot** ; le rapport
(``ingestion_report.json``) décrit **comment le lot a été contrôlé**.

Le manifeste sépare explicitement trois natures d'information :

- ``observe`` : mesuré pendant l'exécution (empreintes, tailles, versions, Git) ;
- ``fourni`` : métadonnées attestées par un document fourni (dates, volumes,
  empreintes officielles) ;
- ``non_disponible`` : informations utiles mais absentes, avec la raison.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .catalogue import (
    CATEGORIES,
    CHEMIN_MANIFESTE_OFFICIEL,
    DATE_EXPORT_METIER,
    DATE_EXTRACTION_REFERENTIELS,
    ORIGINE_EMPREINTES_PROJET,
    ORIGINE_VOLUMES,
    SourceAttendue,
)
from .controles import GRAVITES, NON_CONFORME, NON_EVALUE, MesureSource, ResultatControle
from .lot import METHODE_IDENTIFIANT

VERSION_SCHEMA_MANIFESTE = "1.0.0"
VERSION_SCHEMA_RAPPORT = "1.0.0"
NOM_MANIFESTE = "manifest.json"
NOM_RAPPORT = "ingestion_report.json"
REPERTOIRE_COPIES = "sources"

# Clés obligatoires : le manifeste est refusé (contrôle bloquant) s'il en manque une.
CLES_OBLIGATOIRES_MANIFESTE = (
    "version_schema_manifeste", "identifiant_lot", "empreinte_contenu_lot", "statut_final",
    "observe", "fourni", "non_disponible", "fichiers", "resume",
)
CLES_OBSERVE = ("horodatage_ingestion_utc", "environnement")
CLES_FICHIER = ("chemin_relatif", "chemin_dans_lot", "categorie", "observe", "references", "verification")

NON_DISPONIBLES = (
    {"element": "Empreintes officielles des 4 CSV métier",
     "raison": "verification.json ne couvre que les 11 référentiels ; seules des références projet "
               "locales existent (PC-07)"},
    {"element": "Heure exacte de l'export métier et de l'extraction des référentiels",
     "raison": "seules les dates sont indiquées dans les documents fournis"},
    {"element": "Vérification de l'empreinte du dump source (backup/ctb_repo.sql)",
     "raison": "dump non transmis (données identifiantes) : l'empreinte déclarée est reprise sans vérification"},
    {"element": "Signification des valeurs 0/1/2 de type_permis, statuts, tailles, zones",
     "raison": "aucun référentiel ne les documente (PC-11) ; Bronze ne les interprète pas"},
    {"element": "Historique de disponibilité des postes",
     "raison": "statut_actuel décrit l'état au 9/10/2026 uniquement (RM-08)"},
)


def _verification_fichier(source: SourceAttendue, mesure: MesureSource,
                          controles: list[ResultatControle]) -> dict[str, Any]:
    """Synthèse de vérification d'un fichier à partir des contrôles qui le concernent."""
    propres = [c for c in controles if c.fichier == source.chemin_relatif]
    echecs = [c.identifiant for c in propres if c.resultat == NON_CONFORME]
    if source.cle_manifeste_officiel is not None:
        officiel = [c for c in propres if c.identifiant.startswith("REF-OFFICIEL-")]
        nature = "conforme_officiel" if officiel and not any(
            c.resultat == NON_CONFORME for c in officiel) else "non_conforme_officiel"
    elif source.empreinte_reference_projet is not None:
        projet = next((c for c in propres if c.identifiant == "EMP-PROJET"), None)
        nature = ("conforme_reference_projet_non_officielle"
                  if projet and projet.resultat != NON_CONFORME else "ecart_reference_projet")
    else:
        nature = "aucune_reference_disponible"
    return {"nature": nature, "controles_en_echec": echecs,
            "controles_executes": sorted({c.identifiant for c in propres})}


def _description_fichier(source: SourceAttendue, mesure: MesureSource, manifeste_officiel: dict | None,
                         controles: list[ResultatControle], copie_verifiee: bool) -> dict[str, Any]:
    entree_officielle = None
    if source.cle_manifeste_officiel and manifeste_officiel:
        entree_officielle = manifeste_officiel.get("tables", {}).get(source.cle_manifeste_officiel)
    structure = mesure.structure
    return {
        "chemin_relatif": source.chemin_relatif,
        "chemin_dans_lot": f"{REPERTOIRE_COPIES}/{source.chemin_relatif}",
        "categorie": source.categorie,
        "role": source.role,
        "perimetre_usage": source.perimetre,
        "observe": {
            "taille_octets": mesure.taille_octets,
            "sha256": mesure.sha256,
            "lignes_donnees": structure.nombre_lignes_donnees if structure else None,
            "colonnes": list(structure.en_tete) if structure else None,
            "fins_de_ligne": structure.fins_de_ligne if structure else None,
            "bom_utf8": structure.bom_utf8 if structure else None,
            "utf8_valide": mesure.utf8_valide,
            "copie_verifiee_octet_pres": copie_verifiee,
        },
        "references": {
            "officielle": None if entree_officielle is None else {
                "sha256": entree_officielle.get("sha256"),
                "lignes": entree_officielle.get("lignes"),
                "source": CHEMIN_MANIFESTE_OFFICIEL,
            },
            "projet_non_officielle": None if source.empreinte_reference_projet is None else {
                "sha256": source.empreinte_reference_projet,
                "taille_octets": source.taille_reference_projet,
                "source": ORIGINE_EMPREINTES_PROJET,
            },
            "volume_fourni": None if source.lignes_attendues is None else {
                "lignes": source.lignes_attendues, "source": ORIGINE_VOLUMES,
            },
        },
        "verification": _verification_fichier(source, mesure, controles),
    }


def _date_fournie(date, controles: list[ResultatControle], identifiant: str) -> dict[str, Any]:
    controle = next((c for c in controles if c.identifiant == identifiant), None)
    return {
        "valeur": date.valeur_iso,
        "description": date.description,
        "origine": f"datas/{date.fichier_origine} (texte « {date.texte_attendu} »)",
        "attestee_dans_la_source_ingeree": None if controle is None else controle.resultat != NON_CONFORME,
    }


def construire_manifeste(*, identifiant_lot: str, empreinte_contenu: str, statut_final: str,
                         horodatage_utc: str, environnement: dict[str, Any],
                         catalogue: tuple[SourceAttendue, ...], mesures: dict[str, MesureSource],
                         manifeste_officiel: dict | None, controles: list[ResultatControle],
                         copies_verifiees: dict[str, bool], parametres: dict[str, Any]) -> dict[str, Any]:
    """Assemble le manifeste du lot (dictionnaire sérialisable en JSON)."""
    fichiers = [_description_fichier(s, mesures[s.chemin_relatif], manifeste_officiel, controles,
                                     copies_verifiees.get(s.chemin_relatif, False))
                for s in sorted(catalogue, key=lambda s: s.chemin_relatif)]
    par_categorie = {
        categorie: {
            "fichiers": sum(1 for f in fichiers if f["categorie"] == categorie),
            "octets": sum(f["observe"]["taille_octets"] or 0 for f in fichiers if f["categorie"] == categorie),
        } for categorie in CATEGORIES
    }
    return {
        "version_schema_manifeste": VERSION_SCHEMA_MANIFESTE,
        "identifiant_lot": identifiant_lot,
        "empreinte_contenu_lot": {"algorithme": "sha256", "valeur": empreinte_contenu,
                                  "methode": METHODE_IDENTIFIANT},
        "statut_final": statut_final,
        "observe": {
            "horodatage_ingestion_utc": horodatage_utc,
            "environnement": environnement,
            "parametres_execution": parametres,
        },
        "fourni": {
            "date_export_metier": _date_fournie(DATE_EXPORT_METIER, controles, "META-DATE-EXPORT"),
            "date_extraction_referentiels": _date_fournie(DATE_EXTRACTION_REFERENTIELS, controles,
                                                          "META-DATE-REFERENTIELS"),
            "manifeste_officiel_referentiels": None if manifeste_officiel is None else {
                "chemin": CHEMIN_MANIFESTE_OFFICIEL,
                "perimetre": "11 référentiels uniquement (pas les 4 CSV métier)",
                "source_declaree": manifeste_officiel.get("source"),
                "sha256_source_declaree_non_verifiable": manifeste_officiel.get("source_sha256"),
                "codes_dupliques_declares": manifeste_officiel.get("codes_dupliques"),
                "compatibilite_declaree": manifeste_officiel.get("compatibilite_csv_pedagogiques"),
            },
        },
        "non_disponible": list(NON_DISPONIBLES),
        "resume": {
            "nombre_fichiers": len(fichiers),
            "octets_total": sum(f["observe"]["taille_octets"] or 0 for f in fichiers),
            "par_categorie": par_categorie,
            "copies_verifiees": sum(1 for f in fichiers if f["observe"]["copie_verifiee_octet_pres"]),
        },
        "fichiers": fichiers,
        "rapport": NOM_RAPPORT,
    }


def construire_rapport(*, identifiant_lot: str | None, statut_global: str, horodatage_utc: str,
                       controles: list[ResultatControle], strict: bool, issue: str,
                       message: str) -> dict[str, Any]:
    """Rapport structuré des contrôles exécutés."""
    synthese = {gravite: {"executes": 0, "conformes": 0, "non_conformes": 0, "non_evalues": 0}
                for gravite in GRAVITES}
    for controle in controles:
        compteur = synthese[controle.gravite]
        compteur["executes"] += 1
        cle = {NON_CONFORME: "non_conformes", NON_EVALUE: "non_evalues"}.get(controle.resultat, "conformes")
        compteur[cle] += 1
    anomalies = [c.en_dict() for c in controles
                 if c.resultat in (NON_CONFORME, NON_EVALUE)
                 or (c.identifiant.startswith("ANO-") and c.observe)]
    return {
        "version_schema_rapport": VERSION_SCHEMA_RAPPORT,
        "identifiant_lot": identifiant_lot,
        "horodatage_execution_utc": horodatage_utc,
        "issue": issue,
        "statut_global": statut_global,
        "message": message,
        "mode_strict": strict,
        "regle_de_statut": ("REJETE si un contrôle bloquant échoue (ou majeur en mode strict) ; "
                            "VALIDE_AVEC_RESERVES si un contrôle majeur échoue ; VALIDE sinon. "
                            "Les contrôles mineurs et informatifs n'affectent pas le statut."),
        "synthese_par_gravite": synthese,
        "nombre_controles": len(controles),
        "anomalies": anomalies,
        "controles": [c.en_dict() for c in controles],
    }


def ecrire_json(chemin: Path, contenu: dict[str, Any]) -> None:
    """Écrit un JSON lisible (UTF-8, indenté), via un fichier temporaire puis remplacement atomique."""
    temporaire = chemin.with_name(chemin.name + ".tmp")
    temporaire.write_text(json.dumps(contenu, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporaire, chemin)


def valider_manifeste(manifeste: dict[str, Any], nombre_fichiers_attendus: int) -> list[str]:
    """Liste des défauts de complétude du manifeste (vide si complet)."""
    defauts = [f"clé manquante : {cle}" for cle in CLES_OBLIGATOIRES_MANIFESTE if cle not in manifeste]
    defauts += [f"observe.{cle} manquant" for cle in CLES_OBSERVE if cle not in manifeste.get("observe", {})]
    fichiers = manifeste.get("fichiers", [])
    if len(fichiers) != nombre_fichiers_attendus:
        defauts.append(f"{len(fichiers)} fichiers décrits au lieu de {nombre_fichiers_attendus}")
    for fichier in fichiers:
        defauts += [f"{fichier.get('chemin_relatif')} : {cle} manquant" for cle in CLES_FICHIER
                    if cle not in fichier]
        if not fichier.get("observe", {}).get("sha256"):
            defauts.append(f"{fichier.get('chemin_relatif')} : empreinte absente")
    for cle in ("date_export_metier", "date_extraction_referentiels"):
        if not manifeste.get("fourni", {}).get(cle, {}).get("valeur"):
            defauts.append(f"fourni.{cle} manquant")
    return defauts


def lire_json(chemin: Path) -> dict[str, Any]:
    return json.loads(Path(chemin).read_text(encoding="utf-8"))


__all__ = [
    "NOM_MANIFESTE", "NOM_RAPPORT", "REPERTOIRE_COPIES", "VERSION_SCHEMA_MANIFESTE",
    "construire_manifeste", "construire_rapport", "ecrire_json", "lire_json", "valider_manifeste",
]
