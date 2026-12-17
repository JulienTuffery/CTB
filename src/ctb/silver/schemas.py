"""Schémas explicites des 11 tables Silver, sérialisation CSV et relecture typée.

Chaque table déclare son grain, sa clé primaire, ses clés étrangères et, pour
chaque colonne, un **type logique**, une **origine** et une description.

Types logiques → types pandas :

=============  ==========  ==================================================
type logique   pandas      usage
=============  ==========  ==================================================
identifiant    string      identifiants pseudonymisés (jamais numériques)
code           string      codes catégoriels ; zéros initiaux préservés
texte          string      libellés, descriptions, champs multivalués d'origine
categorie      string      modalités d'un domaine fermé (``domaine``) ; jamais
                           converties en nombres ni en ordinal
annee          Int64       années (entier nullable)
booleen        boolean     constats établis par une règle (vrai / faux)
entier         Int64       comptages et positions
=============  ==========  ==================================================

Origine d'une colonne : ``source:<colonne Bronze>`` (valeur d'origine, typage
sans perte), ``renommee:<colonne Bronze>`` (valeur d'origine, nom explicite),
``derivee`` (calculée par une règle documentée) ou ``referentiel:<fichier>``.

Format de stockage : CSV UTF-8, séparateur « , », fins de ligne LF, lignes
triées par clé primaire (sérialisation déterministe). Une cellule vide
représente une valeur absente (NA). Les types sont restaurés à la lecture à
partir du schéma (``lire_table_silver``).
"""

from __future__ import annotations

import io
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pandas as pd

from .config import (
    DOMAINE_AUTORISATION_CONDUIRE,
    DOMAINE_LECTURE_BINAIRE,
    DOMAINE_STATUT_VALEUR,
    FAMILLE_MODE_AUTRE,
    FAMILLE_MODE_PONCTUEL,
    FAMILLE_MODE_POSTE,
)

DTYPES = {"identifiant": "string", "code": "string", "texte": "string", "categorie": "string",
          "annee": "Int64", "booleen": "boolean", "entier": "Int64"}

CATEGORIE_TABLE = "tables"
CATEGORIE_REFERENTIEL = "referentiels"
CATEGORIE_LIAISON = "liaisons"


@dataclass(frozen=True)
class Colonne:
    nom: str
    type_logique: str
    origine: str
    description: str
    nullable: bool = False
    domaine: tuple[str, ...] | None = None


@dataclass(frozen=True)
class ForeignKey:
    colonnes: tuple[str, ...]
    table_cible: str
    colonnes_cible: tuple[str, ...]
    gravite: str = "bloquant"   # « majeur » pour les codes multivalués (RV-04)
    condition: str | None = None  # colonne booléenne : la clé n'est contrôlée que si elle vaut vrai


@dataclass(frozen=True)
class TableSilver:
    nom: str
    categorie: str
    grain: str
    cle_primaire: tuple[str, ...]
    colonnes: tuple[Colonne, ...]
    cles_etrangeres: tuple[ForeignKey, ...] = field(default_factory=tuple)
    source_bronze: str | None = None

    @property
    def noms_colonnes(self) -> list[str]:
        return [c.nom for c in self.colonnes]

    def description_json(self) -> dict:
        contenu = asdict(self)
        contenu["chemin"] = f"{self.categorie}/{self.nom}.csv"
        return contenu


def C(nom, type_logique, origine, description, nullable=False, domaine=None) -> Colonne:  # noqa: N802
    return Colonne(nom, type_logique, origine, description, nullable,
                   tuple(domaine) if domaine is not None else None)


BINAIRE = ("0", "1")


def _binaire(nom: str, sens_du_1: str) -> list[Colonne]:
    """Colonne 0/1 d'origine + sa lecture prudente (le 0 n'est pas lu « non »)."""
    return [
        C(nom, "code", f"source:{nom}", f"Valeur d'origine 0/1 ({sens_du_1} si 1)", domaine=BINAIRE),
        C(f"{nom}_lecture", "categorie", "derivee",
          "Lecture : « oui » si 1 ; « non_ou_non_renseigne » si 0 (sens du 0 non confirmé, PC-11)",
          domaine=DOMAINE_LECTURE_BINAIRE),
    ]


def _statut(nom: str, regle: str) -> Colonne:
    return C(f"{nom}_statut", "categorie", "derivee", f"Statut de la valeur de {nom} : {regle}",
             domaine=DOMAINE_STATUT_VALEUR)


def _referentiel(nom: str, fichier: str, avec_famille: bool = False) -> TableSilver:
    colonnes = [
        C("code", "code", "source:code", "Code officiel (clé de jointure, texte)"),
        C("libelle_officiel", "texte", "renommee:libelle", "Libellé officiel, inchangé (espaces compris)"),
        C("libelle_affichage", "texte", "derivee", "Libellé normalisé pour l'affichage (espaces réduits)"),
        C("description", "texte", "source:description", "Description officielle (NA si NULL SQL)", nullable=True),
        C("is_active", "code", "source:is_active", "Valeur d'origine de is_active", domaine=BINAIRE),
        C("est_actif", "booleen", "derivee", "Vrai si is_active = 1 (colonne booléenne SQL)"),
        C("id_source", "code", "renommee:id", "Identifiant interne du référentiel (traçabilité ; jamais de jointure)"),
    ]
    if avec_famille:
        colonnes.append(C("famille_mode", "categorie", "derivee",
                          "Famille du mode : 001–003 modes de poste ; 004–015 disponibilités ponctuelles "
                          "(CLAUDE.md §5, HT-10) ; 016 autre. Aucune correspondance entre familles (PC-17)",
                          domaine=(FAMILLE_MODE_POSTE, FAMILLE_MODE_PONCTUEL, FAMILLE_MODE_AUTRE)))
    colonnes += [
        C("fichier_source", "texte", "derivee", "Fichier du lot Bronze d'où provient la ligne"),
        C("date_extraction", "texte", "derivee", "Date d'extraction fournie (17/12/2026), format ISO"),
    ]
    return TableSilver(nom, CATEGORIE_REFERENTIEL, f"une ligne = une modalité du référentiel {fichier}",
                       ("code",), tuple(colonnes), source_bronze=f"parametres_ctb/{fichier}.csv")


def _liaison(nom: str, entite: str, cle_entite: str, code: str, referentiel: str, source: str) -> TableSilver:
    return TableSilver(
        nom, CATEGORIE_LIAISON,
        f"une ligne = un code distinct présent dans {source} pour une ligne de {entite}",
        (cle_entite, code),
        (
            C(cle_entite, "identifiant", f"source:{cle_entite}", f"Clé de {entite}"),
            C(code, "code", f"derivee", f"Code élémentaire issu de l'éclatement de {source} (texte)"),
            C("rang_source", "entier", "derivee", "Position (à partir de 1) de la première occurrence dans le champ"),
            C("occurrences_source", "entier", "derivee", "Nombre d'occurrences du code dans le champ (doublon interne si > 1)"),
            C("code_reconnu", "booleen", "derivee", f"Vrai si le code existe dans {referentiel} (RV-04)"),
        ),
        (ForeignKey((cle_entite,), entite, (cle_entite,)),
         ForeignKey((code,), referentiel, ("code",), gravite="majeur", condition="code_reconnu")),
        source_bronze=f"{entite}.csv:{source}",
    )


TABLES: dict[str, TableSilver] = {}


def _declarer(table: TableSilver) -> None:
    TABLES[table.nom] = table


# --- Référentiels -----------------------------------------------------------
_declarer(_referentiel("ref_types_poste", "types_poste"))
_declarer(_referentiel("ref_modes_benevolat", "modes_benevolat", avec_famille=True))
_declarer(_referentiel("ref_domaines", "domaines"))
_declarer(_referentiel("ref_types_public", "types_public"))

# --- Bénévoles --------------------------------------------------------------
_declarer(TableSilver(
    "benevoles", CATEGORIE_TABLE, "une ligne = une fiche bénévole au 9/10/2026", ("benevole_id",),
    (
        C("benevole_id", "identifiant", "source:benevole_id", "Identifiant pseudonymisé (édition courante)"),
        C("annee_accueil", "annee", "source:annee_accueil", "Année d'accueil au CTB"),
        C("types_souhaites", "texte", "source:types_souhaites",
          "Ensemble d'origine (codes séparés par |) ; éclaté dans benevoles_types_souhaites"),
        C("modes_souhaites", "texte", "source:modes_souhaites",
          "Ensemble d'origine ; éclaté dans benevoles_modes_souhaites"),
        *_binaire("permis_conduire", "permis déclaré"),
        C("type_permis", "code", "source:type_permis", "Code d'origine du type de permis (non documenté)"),
        _statut("type_permis", "0 = ambigue (291 titulaires d'un permis ont 0) ; 1, 2 = codes non documentés"),
        C("incoherence_permis_type_permis", "booleen", "derivee",
          "Vrai si permis_conduire = 0 et type_permis ≠ 0 (signalée, non corrigée ; PC-11)"),
        *_binaire("vehicule_personnel", "véhicule déclaré"),
        C("autorisation_conduire_supposee", "categorie", "derivee",
          "RM-04 : « oui_permis_declare » si permis = 1 ; « oui_supposee_vehicule_declare » si permis = 0 et "
          "véhicule = 1 ; sinon « non_etablie ». Supposition métier, PAS une vérification juridique",
          domaine=DOMAINE_AUTORISATION_CONDUIRE),
        C("regle_rm04_appliquee", "booleen", "derivee",
          "Vrai si l'autorisation résulte uniquement de la règle RM-04 (véhicule sans permis déclaré)"),
        *_binaire("experience_benevolat_declaree", "expérience déclarée"),
        C("zone_residence", "categorie", "source:zone_residence", "Zone d'origine",
          domaine=("31", "inconnue_ou_hors31")),
        _statut("zone_residence", "« inconnue_ou_hors31 » = sentinelle (manquants et hors département)"),
    ),
    source_bronze="benevoles.csv",
))

# --- Associations -----------------------------------------------------------
_TAILLES = ("0", "1-9", "10-49", "50+")
_declarer(TableSilver(
    "associations", CATEGORIE_TABLE, "une ligne = une association partenaire", ("association_id",),
    (
        C("association_id", "identifiant", "source:association_id", "Identifiant pseudonymisé"),
        C("association_alias", "texte", "source:association_alias",
          "Alias fictif dérivé de l'identifiant (affichage ; jamais une variable)"),
        C("domaine_code", "code", "source:domaine_code", "Code du domaine (ref_domaines)"),
        C("domaine_libelle", "texte", "source:domaine_libelle", "Libellé d'origine (contrôlé RV-05)"),
        C("domaine_libelle_affichage", "texte", "referentiel:domaines", "Libellé d'affichage du référentiel"),
        C("taille_salaries", "categorie", "source:taille_salaries", "Classe d'effectif salarié (non ordinale en Silver)",
          domaine=_TAILLES),
        _statut("taille_salaries", "« 0 » = ambigue (zéro ou non renseigné)"),
        C("taille_benevoles", "categorie", "source:taille_benevoles", "Classe d'effectif bénévole", domaine=_TAILLES),
        _statut("taille_benevoles", "« 0 » = ambigue"),
        *_binaire("cotisation_benevole_demandee", "cotisation demandée"),
        C("zone_siege", "categorie", "source:zone_siege", "Zone d'origine du siège",
          domaine=("31", "inconnue_ou_hors31")),
        _statut("zone_siege", "« inconnue_ou_hors31 » = sentinelle"),
        C("statut_au_dump", "code", "renommee:statut_actuel",
          "Statut observé au 9/10/2026 (sens 0/1 non documenté) ; jamais une disponibilité historique (SE-08)",
          domaine=BINAIRE),
    ),
    (ForeignKey(("domaine_code",), "ref_domaines", ("code",)),),
    source_bronze="associations.csv",
))

# --- Postes -----------------------------------------------------------------
_declarer(TableSilver(
    "postes", CATEGORIE_TABLE, "une ligne = un poste (mission) d'une association", ("poste_id",),
    (
        C("poste_id", "identifiant", "source:poste_id", "Identifiant pseudonymisé"),
        C("association_id", "identifiant", "source:association_id", "Association propriétaire"),
        C("type_code", "code", "source:type_code", "Type de mission (ref_types_poste)"),
        C("type_libelle", "texte", "source:type_libelle", "Libellé d'origine (contrôlé RV-05)"),
        C("type_libelle_affichage", "texte", "referentiel:types_poste", "Libellé d'affichage"),
        C("mode_code", "code", "source:mode_code", "Mode de bénévolat (ref_modes_benevolat)"),
        C("mode_libelle", "texte", "source:mode_libelle", "Libellé d'origine (contrôlé RV-05)"),
        C("mode_libelle_affichage", "texte", "referentiel:modes_benevolat", "Libellé d'affichage"),
        C("publics_codes", "texte", "source:publics_codes", "Ensemble d'origine ; éclaté dans postes_publics"),
        *_binaire("contact_public", "contact avec le public"),
        *_binaire("competence_pro_souhaitee", "compétence souhaitée"),
        *_binaire("permis_requis", "permis requis"),
        C("type_permis_requis", "code", "source:type_permis_requis", "Code d'origine (constant à 0, non documenté)"),
        _statut("type_permis_requis", "0 = ambigue ; autres codes non documentés"),
        *_binaire("vehicule_requis", "véhicule requis"),
        *_binaire("formation_assuree", "formation assurée"),
        *_binaire("frais_rembourses", "frais remboursés"),
        C("capacite_postes", "categorie", "source:capacite_postes", "Classe de capacité (non ordinale en Silver)",
          domaine=("1-9", "10-49", "50+")),
        C("statut_au_dump", "code", "renommee:statut_actuel",
          "Statut observé au 9/10/2026 (sens non documenté) ; jamais une disponibilité historique", domaine=BINAIRE),
        C("statut_poste_1_association_0", "booleen", "derivee",
          "Vrai si le poste est au statut 1 et son association au statut 0 (signalé, non corrigé)"),
        C("groupe_caracteristiques_identiques", "code", "derivee",
          "Identifiant de groupe des postes identiques hors poste_id (doublons métier POTENTIELS, conservés) ; "
          "NA si le poste est unique", nullable=True),
        C("taille_groupe_caracteristiques_identiques", "entier", "derivee",
          "Nombre de postes du groupe (1 si unique)"),
    ),
    (ForeignKey(("association_id",), "associations", ("association_id",)),
     ForeignKey(("type_code",), "ref_types_poste", ("code",)),
     ForeignKey(("mode_code",), "ref_modes_benevolat", ("code",))),
    source_bronze="postes.csv",
))

# --- Orientations -----------------------------------------------------------
_declarer(TableSilver(
    "orientations", CATEGORIE_TABLE,
    "une ligne = un événement d'orientation (proposition acceptée par le bénévole ; pas une prise de poste)",
    ("orientation_id",),
    (
        C("orientation_id", "identifiant", "source:orientation_id", "Identifiant pseudonymisé de l'événement"),
        C("benevole_id", "identifiant", "source:benevole_id", "Bénévole orienté"),
        C("poste_id", "identifiant", "source:poste_id", "Poste proposé"),
        C("association_id", "identifiant", "source:association_id", "Association (redondante, contrôlée)"),
        C("annee_orientation", "annee", "source:annee_orientation", "Année de l'orientation (pas d'horodatage)"),
        C("association_concorde_avec_poste", "booleen", "derivee",
          "Vrai si association_id = association du poste (RM-14)"),
    ),
    (ForeignKey(("benevole_id",), "benevoles", ("benevole_id",)),
     ForeignKey(("poste_id",), "postes", ("poste_id",)),
     ForeignKey(("association_id",), "associations", ("association_id",))),
    source_bronze="orientations.csv",
))

# --- Liaisons ---------------------------------------------------------------
_declarer(_liaison("benevoles_types_souhaites", "benevoles", "benevole_id", "type_code",
                   "ref_types_poste", "types_souhaites"))
_declarer(_liaison("benevoles_modes_souhaites", "benevoles", "benevole_id", "mode_code",
                   "ref_modes_benevolat", "modes_souhaites"))
_declarer(_liaison("postes_publics", "postes", "poste_id", "public_code", "ref_types_public", "publics_codes"))

ORDRE_TABLES = ("ref_types_poste", "ref_modes_benevolat", "ref_domaines", "ref_types_public",
                "benevoles", "associations", "postes", "orientations",
                "benevoles_types_souhaites", "benevoles_modes_souhaites", "postes_publics")
assert set(ORDRE_TABLES) == set(TABLES)


# =============================================================================
# Conformité, sérialisation, relecture
# =============================================================================
def conformer(df: pd.DataFrame, table: TableSilver) -> pd.DataFrame:
    """Ordonne les colonnes, applique les types et trie par clé primaire.

    Lève ValueError si une colonne manque ou est en trop (schéma non conforme).
    """
    manquantes = [c for c in table.noms_colonnes if c not in df.columns]
    en_trop = [c for c in df.columns if c not in table.noms_colonnes]
    if manquantes or en_trop:
        raise ValueError(f"{table.nom} : colonnes manquantes {manquantes}, en trop {en_trop}")
    resultat = df[table.noms_colonnes].copy()
    for colonne in table.colonnes:
        resultat[colonne.nom] = resultat[colonne.nom].astype(DTYPES[colonne.type_logique])
    return resultat.sort_values(list(table.cle_primaire), kind="mergesort").reset_index(drop=True)


def serialiser_csv(df: pd.DataFrame) -> bytes:
    """CSV déterministe : UTF-8, LF, NA → cellule vide, booléens « true » / « false »."""
    copie = df.copy()
    for nom in copie.columns:
        if str(copie[nom].dtype) == "boolean":
            copie[nom] = copie[nom].map({True: "true", False: "false"}).astype("string")
    return copie.to_csv(index=False, lineterminator="\n", na_rep="").encode("utf-8")


def relire_csv(contenu: bytes, table: TableSilver) -> pd.DataFrame:
    """Relit un CSV Silver en appliquant les types du schéma."""
    brut = pd.read_csv(io.BytesIO(contenu), dtype=str, keep_default_na=False, na_filter=False, encoding="utf-8")
    if list(brut.columns) != table.noms_colonnes:
        raise ValueError(f"{table.nom} : en-tête différent du schéma")
    for colonne in table.colonnes:
        serie = brut[colonne.nom].replace("", pd.NA)
        if colonne.type_logique == "booleen":
            serie = serie.map({"true": True, "false": False}, na_action="ignore")
        brut[colonne.nom] = serie.astype(DTYPES[colonne.type_logique])
    return brut


def lire_table_silver(repertoire_lot: Path, nom_table: str) -> pd.DataFrame:
    """Lit une table d'un lot Silver, vérifie son empreinte dans le manifeste et restaure les types."""
    import json

    from ctb.integrite import calculer_sha256_octets

    table = TABLES[nom_table]
    manifeste = json.loads((Path(repertoire_lot) / "manifest.json").read_text(encoding="utf-8"))
    sortie = next(s for s in manifeste["sorties"] if s["table"] == nom_table)
    contenu = (Path(repertoire_lot) / sortie["chemin"]).read_bytes()
    if calculer_sha256_octets(contenu) != sortie["sha256"]:
        raise ValueError(f"{nom_table} : empreinte différente du manifeste Silver")
    return relire_csv(contenu, table)
