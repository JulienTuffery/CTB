"""Construction des 11 tables Silver à partir des CSV d'un lot Bronze (lus en texte).

Aucune ligne n'est supprimée, aucune valeur n'est imputée, aucun label n'est créé.
Les fonctions renvoient des DataFrames conformes aux schémas de ``schemas.py``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from . import regles
from .config import DATE_EXTRACTION_REFERENTIELS
from .lecture import REFERENTIELS_UTILES, LotBronze, lire_csv_bronze
from .schemas import TABLES, conformer

ZONES = {"31"}
SENTINELLES_ZONE = {"inconnue_ou_hors31"}
TAILLES_RENSEIGNEES = {"1-9", "10-49", "50+"}


@dataclass
class ResultatTransformation:
    """Tables Silver conformes, sources lues en texte et constats des règles."""

    tables: dict[str, pd.DataFrame]
    sources: dict[str, pd.DataFrame]
    constats: dict[str, dict] = field(default_factory=dict)


def _annee(serie: pd.Series) -> pd.Series:
    """Conversion d'une année texte en entier nullable (valeur non numérique → NA, contrôlé ensuite)."""
    return pd.to_numeric(serie.where(serie.str.fullmatch(r"\d{4}"), None), errors="coerce").astype("Int64")


def construire_referentiel(brut: pd.DataFrame, nom_table: str, fichier: str) -> pd.DataFrame:
    df = pd.DataFrame({
        "code": brut["code"],
        "libelle_officiel": brut["libelle"],
        "libelle_affichage": brut["libelle"].map(regles.normaliser_libelle),
        "description": brut["description"].replace("", pd.NA),
        "is_active": brut["is_active"],
        "est_actif": (brut["is_active"] == "1").astype("boolean"),
        "id_source": brut["id"],
    })
    if nom_table == "ref_modes_benevolat":
        df["famille_mode"] = brut["code"].map(regles.famille_mode)
    df["fichier_source"] = fichier
    df["date_extraction"] = DATE_EXTRACTION_REFERENTIELS
    return conformer(df, TABLES[nom_table])


def construire_benevoles(brut: pd.DataFrame) -> pd.DataFrame:
    autorisation, regle_appliquee = regles.appliquer_rm04(brut["permis_conduire"], brut["vehicule_personnel"])
    df = pd.DataFrame({
        "benevole_id": brut["benevole_id"],
        "annee_accueil": _annee(brut["annee_accueil"]),
        "types_souhaites": brut["types_souhaites"],
        "modes_souhaites": brut["modes_souhaites"],
        "permis_conduire": brut["permis_conduire"],
        "permis_conduire_lecture": regles.lire_binaire(brut["permis_conduire"]),
        "type_permis": brut["type_permis"],
        "type_permis_statut": regles.statut_code_non_documente(brut["type_permis"], {"0"}),
        "incoherence_permis_type_permis": regles.incoherence_permis_type(brut["permis_conduire"],
                                                                         brut["type_permis"]),
        "vehicule_personnel": brut["vehicule_personnel"],
        "vehicule_personnel_lecture": regles.lire_binaire(brut["vehicule_personnel"]),
        "autorisation_conduire_supposee": autorisation,
        "regle_rm04_appliquee": regle_appliquee,
        "experience_benevolat_declaree": brut["experience_benevolat_declaree"],
        "experience_benevolat_declaree_lecture": regles.lire_binaire(brut["experience_benevolat_declaree"]),
        "zone_residence": brut["zone_residence"],
        "zone_residence_statut": regles.statut_valeur(brut["zone_residence"], ZONES, sentinelles=SENTINELLES_ZONE),
    })
    return conformer(df, TABLES["benevoles"])


def construire_associations(brut: pd.DataFrame, ref_domaines: pd.DataFrame) -> pd.DataFrame:
    affichage = dict(zip(ref_domaines["code"], ref_domaines["libelle_affichage"], strict=True))
    df = pd.DataFrame({
        "association_id": brut["association_id"],
        "association_alias": brut["association_alias"],
        "domaine_code": brut["domaine_code"],
        "domaine_libelle": brut["domaine_libelle"],
        "domaine_libelle_affichage": brut["domaine_code"].map(affichage),
        "taille_salaries": brut["taille_salaries"],
        "taille_salaries_statut": regles.statut_valeur(brut["taille_salaries"], TAILLES_RENSEIGNEES, {"0"}),
        "taille_benevoles": brut["taille_benevoles"],
        "taille_benevoles_statut": regles.statut_valeur(brut["taille_benevoles"], TAILLES_RENSEIGNEES, {"0"}),
        "cotisation_benevole_demandee": brut["cotisation_benevole_demandee"],
        "cotisation_benevole_demandee_lecture": regles.lire_binaire(brut["cotisation_benevole_demandee"]),
        "zone_siege": brut["zone_siege"],
        "zone_siege_statut": regles.statut_valeur(brut["zone_siege"], ZONES, sentinelles=SENTINELLES_ZONE),
        "statut_au_dump": brut["statut_actuel"],
    })
    return conformer(df, TABLES["associations"])


def construire_postes(brut: pd.DataFrame, associations_brut: pd.DataFrame, ref_types: pd.DataFrame,
                      ref_modes: pd.DataFrame) -> pd.DataFrame:
    affichage_type = dict(zip(ref_types["code"], ref_types["libelle_affichage"], strict=True))
    affichage_mode = dict(zip(ref_modes["code"], ref_modes["libelle_affichage"], strict=True))
    statut_association = dict(zip(associations_brut["association_id"], associations_brut["statut_actuel"],
                                  strict=True))
    groupes, tailles = regles.groupes_identiques(brut, "poste_id")
    df = pd.DataFrame({
        "poste_id": brut["poste_id"],
        "association_id": brut["association_id"],
        "type_code": brut["type_code"],
        "type_libelle": brut["type_libelle"],
        "type_libelle_affichage": brut["type_code"].map(affichage_type),
        "mode_code": brut["mode_code"],
        "mode_libelle": brut["mode_libelle"],
        "mode_libelle_affichage": brut["mode_code"].map(affichage_mode),
        "publics_codes": brut["publics_codes"],
    })
    for colonne in ("contact_public", "competence_pro_souhaitee", "permis_requis"):
        df[colonne] = brut[colonne]
        df[f"{colonne}_lecture"] = regles.lire_binaire(brut[colonne])
    df["type_permis_requis"] = brut["type_permis_requis"]
    df["type_permis_requis_statut"] = regles.statut_code_non_documente(brut["type_permis_requis"], {"0"})
    for colonne in ("vehicule_requis", "formation_assuree", "frais_rembourses"):
        df[colonne] = brut[colonne]
        df[f"{colonne}_lecture"] = regles.lire_binaire(brut[colonne])
    df["capacite_postes"] = brut["capacite_postes"]
    df["statut_au_dump"] = brut["statut_actuel"]
    df["statut_poste_1_association_0"] = ((brut["statut_actuel"] == "1")
                                          & (brut["association_id"].map(statut_association) == "0")
                                          ).astype("boolean")
    df["groupe_caracteristiques_identiques"] = groupes
    df["taille_groupe_caracteristiques_identiques"] = tailles
    return conformer(df, TABLES["postes"])


def construire_orientations(brut: pd.DataFrame, postes_brut: pd.DataFrame) -> pd.DataFrame:
    association_du_poste = dict(zip(postes_brut["poste_id"], postes_brut["association_id"], strict=True))
    df = pd.DataFrame({
        "orientation_id": brut["orientation_id"],
        "benevole_id": brut["benevole_id"],
        "poste_id": brut["poste_id"],
        "association_id": brut["association_id"],
        "annee_orientation": _annee(brut["annee_orientation"]),
        "association_concorde_avec_poste": (brut["poste_id"].map(association_du_poste)
                                            == brut["association_id"]).astype("boolean"),
    })
    return conformer(df, TABLES["orientations"])


def transformer(lot: LotBronze) -> ResultatTransformation:
    """Construit les 11 tables Silver à partir d'un lot Bronze validé."""
    sources = {chemin: lire_csv_bronze(octets) for chemin, octets in lot.contenus.items()
               if chemin.endswith(".csv")}
    tables: dict[str, pd.DataFrame] = {}
    for nom_table, chemin in REFERENTIELS_UTILES.items():
        tables[nom_table] = construire_referentiel(sources[chemin], nom_table, chemin)

    tables["benevoles"] = construire_benevoles(sources["benevoles.csv"])
    tables["associations"] = construire_associations(sources["associations.csv"], tables["ref_domaines"])
    tables["postes"] = construire_postes(sources["postes.csv"], sources["associations.csv"],
                                         tables["ref_types_poste"], tables["ref_modes_benevolat"])
    tables["orientations"] = construire_orientations(sources["orientations.csv"], sources["postes.csv"])

    constats: dict[str, dict] = {}
    for nom_table, entite, cle, colonne, code, referentiel in (
        ("benevoles_types_souhaites", "benevoles.csv", "benevole_id", "types_souhaites", "type_code",
         "ref_types_poste"),
        ("benevoles_modes_souhaites", "benevoles.csv", "benevole_id", "modes_souhaites", "mode_code",
         "ref_modes_benevolat"),
        ("postes_publics", "postes.csv", "poste_id", "publics_codes", "public_code", "ref_types_public"),
    ):
        liaison, constat = regles.eclater_ensemble(sources[entite], cle, colonne, code,
                                                   set(tables[referentiel]["code"]))
        tables[nom_table] = conformer(liaison, TABLES[nom_table])
        constats[nom_table] = constat
    return ResultatTransformation(tables, sources, constats)
