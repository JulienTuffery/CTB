"""Règles de normalisation Silver : fonctions pures, testables isolément.

Chaque règle **ajoute** une colonne dérivée ; la valeur d'origine est toujours
conservée (SE-05). Aucune règle n'impute une valeur ni ne supprime une ligne.
"""

from __future__ import annotations

import hashlib
import re

import pandas as pd

from .config import (
    AUTORISATION_NON_ETABLIE,
    AUTORISATION_PERMIS_DECLARE,
    AUTORISATION_SUPPOSEE_VEHICULE,
    FAMILLE_MODE_AUTRE,
    FAMILLE_MODE_PONCTUEL,
    FAMILLE_MODE_POSTE,
    LECTURE_ABSENTE,
    LECTURE_INVALIDE,
    LECTURE_NON_OU_NON_RENSEIGNE,
    LECTURE_OUI,
    SEPARATEUR_ENSEMBLE,
    STATUT_ABSENTE,
    STATUT_AMBIGUE,
    STATUT_INVALIDE,
    STATUT_RENSEIGNEE,
    STATUT_SENTINELLE,
)

ESPACES = re.compile(r"\s+")


def lire_binaire(serie: pd.Series) -> pd.Series:
    """Lecture prudente d'une colonne 0/1 (SE-07) : le 0 n'est jamais lu « non »."""
    correspondance = {"1": LECTURE_OUI, "0": LECTURE_NON_OU_NON_RENSEIGNE, "": LECTURE_ABSENTE}
    return serie.map(lambda v: correspondance.get(v, LECTURE_INVALIDE)).astype("string")


def statut_valeur(serie: pd.Series, renseignees: set[str], ambigues: set[str] = frozenset(),
                  sentinelles: set[str] = frozenset()) -> pd.Series:
    """Statut d'une valeur selon les modalités connues de la colonne."""
    def statut(valeur: str) -> str:
        if valeur == "":
            return STATUT_ABSENTE
        if valeur in sentinelles:
            return STATUT_SENTINELLE
        if valeur in ambigues:
            return STATUT_AMBIGUE
        if valeur in renseignees:
            return STATUT_RENSEIGNEE
        return STATUT_INVALIDE
    return serie.map(statut).astype("string")


def statut_code_non_documente(serie: pd.Series, ambigues: set[str]) -> pd.Series:
    """Codes sans référentiel (type_permis) : 0 ambigu ; tout autre code numérique est « renseignee »
    au sens « présent », sans signification documentée."""
    return serie.map(lambda v: STATUT_ABSENTE if v == "" else STATUT_AMBIGUE if v in ambigues
                     else STATUT_RENSEIGNEE if v.isdigit() else STATUT_INVALIDE).astype("string")


def appliquer_rm04(permis_conduire: pd.Series, vehicule_personnel: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Règle métier RM-04 : un véhicule déclaré vaut autorisation de conduire **supposée**.

    Ce n'est pas une vérification juridique du permis. Les colonnes d'origine
    sont conservées ; on ne déduit rien lorsque ni permis ni véhicule ne sont déclarés.
    """
    permis = permis_conduire == "1"
    vehicule = vehicule_personnel == "1"
    autorisation = pd.Series(AUTORISATION_NON_ETABLIE, index=permis_conduire.index, dtype="string")
    autorisation[permis] = AUTORISATION_PERMIS_DECLARE
    autorisation[~permis & vehicule] = AUTORISATION_SUPPOSEE_VEHICULE
    regle_appliquee = (~permis & vehicule).astype("boolean")
    return autorisation, regle_appliquee


def incoherence_permis_type(permis_conduire: pd.Series, type_permis: pd.Series) -> pd.Series:
    """Signale permis_conduire = 0 avec type_permis ≠ 0 (distinct de RM-04 ; non corrigé)."""
    return ((permis_conduire == "0") & (type_permis != "0")).astype("boolean")


def normaliser_libelle(libelle: str | None) -> str | None:
    """Libellé d'affichage : espaces multiples réduits à un, espaces de bord retirés (RV-08)."""
    if libelle is None or pd.isna(libelle):
        return libelle
    return ESPACES.sub(" ", libelle).strip()


def famille_mode(code: str) -> str:
    """Famille d'un mode (CLAUDE.md §5) — classement, pas une correspondance entre modes."""
    if code in {"001", "002", "003"}:
        return FAMILLE_MODE_POSTE
    if code.isdigit() and 4 <= int(code) <= 15 and len(code) == 3:
        return FAMILLE_MODE_PONCTUEL
    return FAMILLE_MODE_AUTRE


def eclater_ensemble(df: pd.DataFrame, cle: str, colonne: str, nom_code: str,
                     codes_connus: set[str]) -> tuple[pd.DataFrame, dict]:
    """Éclate un champ multivalué « a|b|c » en table de liaison (une ligne par code distinct).

    - jetons vides (« a||b », champ vide) : ignorés et comptés ;
    - code répété dans un même champ : une seule ligne, ``occurrences_source`` > 1 ;
    - code inconnu du référentiel : ligne conservée, ``code_reconnu`` = faux (RV-04).
    """
    lignes = []
    jetons_vides = 0
    doublons_internes = 0
    for identifiant, valeur in zip(df[cle], df[colonne], strict=True):
        jetons = valeur.split(SEPARATEUR_ENSEMBLE) if valeur != "" else [""]
        vus: dict[str, list] = {}
        for position, jeton in enumerate(jetons, start=1):
            if jeton == "":
                jetons_vides += 1
                continue
            if jeton in vus:
                vus[jeton][1] += 1
                doublons_internes += 1
            else:
                vus[jeton] = [position, 1]
        for code, (rang, occurrences) in vus.items():
            lignes.append({cle: identifiant, nom_code: code, "rang_source": rang,
                           "occurrences_source": occurrences, "code_reconnu": code in codes_connus})
    liaison = pd.DataFrame(lignes, columns=[cle, nom_code, "rang_source", "occurrences_source", "code_reconnu"])
    return liaison, {"jetons_vides": jetons_vides, "doublons_internes": doublons_internes}


def groupes_identiques(df: pd.DataFrame, cle: str) -> tuple[pd.Series, pd.Series]:
    """Groupes de lignes identiques sur toutes les colonnes sauf la clé (doublons métier POTENTIELS).

    L'identifiant de groupe est dérivé du contenu (« GPI- » + 10 caractères
    hexadécimaux) : il est stable et ne dépend pas de l'ordre des lignes.
    """
    colonnes = [c for c in df.columns if c != cle]
    signatures = df[colonnes].astype(str).agg("\x1f".join, axis=1)
    tailles = signatures.map(signatures.value_counts())
    groupes = signatures.map(lambda s: "GPI-" + hashlib.sha256(s.encode("utf-8")).hexdigest()[:10])
    groupes = groupes.where(tailles > 1, pd.NA).astype("string")
    return groupes, tailles.astype("Int64")
