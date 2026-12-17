"""Catalogue déclaratif des sources attendues par l'ingestion Bronze du CTB.

Ce module ne contient **que des déclarations** (aucun accès disque). Chaque
valeur de référence est accompagnée de son **origine** pour distinguer :

- les **métadonnées fournies** par le formateur ou le métier (dates, volumes) ;
- les **références projet** calculées localement à l'étape 02 (empreintes des
  4 CSV principaux), qui ne sont **pas** des empreintes officielles ;
- les **références officielles** (empreintes des 11 référentiels), qui ne sont
  pas recopiées ici : elles sont lues à chaque ingestion dans
  ``parametres_ctb/verification.json``.
"""

from __future__ import annotations

from dataclasses import dataclass

# --- Catégories de fichiers (distinguées dans le manifeste) -----------------
CATEGORIE_DONNEES_METIER = "donnees_metier"
CATEGORIE_REFERENTIEL = "referentiel"
CATEGORIE_DOCUMENT_ASSOCIE = "document_associe"
CATEGORIES = (CATEGORIE_DONNEES_METIER, CATEGORIE_REFERENTIEL, CATEGORIE_DOCUMENT_ASSOCIE)

# --- Périmètre d'usage des référentiels (docs/08_referentiels_metier.md §3) --
PERIMETRE_UTILE = "directement_utile"
PERIMETRE_POTENTIEL = "potentiellement_utile"
PERIMETRE_HORS = "hors_perimetre"

CHEMIN_MANIFESTE_OFFICIEL = "parametres_ctb/verification.json"

ORIGINE_VOLUMES = (
    "datas/01_CTB_cas_usage.md §1 et §6 ; datas/02_Consignes_feuille_de_route_ML.md §1 "
    "(effectifs de référence 911 / 158 / 277 / 1 749)"
)
ORIGINE_EMPREINTES_PROJET = (
    "docs/06_rapport_qualite_donnees.md §1 : empreintes calculées localement par le projet "
    "à l'étape 02 (non officielles, aucun manifeste du formateur ne couvre ces fichiers)"
)


@dataclass(frozen=True)
class SourceAttendue:
    """Description d'un fichier source attendu.

    Attributs :
        chemin_relatif : chemin relatif au répertoire des sources (séparateur « / »).
            Il est conservé tel quel dans le lot Bronze.
        categorie : donnees_metier, referentiel ou document_associe.
        role : rôle du fichier, en clair.
        est_csv : vrai pour les fichiers tabulaires (en-tête, volumes contrôlés).
        en_tete_attendu : colonnes attendues (None si non applicable).
        lignes_attendues : volume de référence fourni (hors en-tête) ou None.
        empreinte_reference_projet : SHA-256 local de l'étape 02 (non officiel) ou None.
        taille_reference_projet : taille en octets relevée à l'étape 02 ou None.
        cle_manifeste_officiel : nom de la table dans verification.json, ou None
            si le fichier n'est pas couvert par le manifeste officiel.
        perimetre : périmètre d'usage pour un référentiel (None sinon).
    """

    chemin_relatif: str
    categorie: str
    role: str
    est_csv: bool = False
    en_tete_attendu: tuple[str, ...] | None = None
    lignes_attendues: int | None = None
    empreinte_reference_projet: str | None = None
    taille_reference_projet: int | None = None
    cle_manifeste_officiel: str | None = None
    perimetre: str | None = None


# --- En-têtes attendus (docs/05_dictionnaire_donnees.md, docs/08 §1) ---------
EN_TETE_BENEVOLES = ("benevole_id", "annee_accueil", "types_souhaites", "modes_souhaites",
                     "permis_conduire", "type_permis", "vehicule_personnel",
                     "experience_benevolat_declaree", "zone_residence")
EN_TETE_ASSOCIATIONS = ("association_id", "association_alias", "domaine_code", "domaine_libelle",
                        "taille_salaries", "taille_benevoles", "cotisation_benevole_demandee",
                        "zone_siege", "statut_actuel")
EN_TETE_POSTES = ("poste_id", "association_id", "type_code", "type_libelle", "mode_code",
                  "mode_libelle", "publics_codes", "contact_public", "competence_pro_souhaitee",
                  "permis_requis", "type_permis_requis", "vehicule_requis", "formation_assuree",
                  "frais_rembourses", "capacite_postes", "statut_actuel")
EN_TETE_ORIENTATIONS = ("orientation_id", "benevole_id", "poste_id", "association_id",
                        "annee_orientation")
EN_TETE_REFERENTIEL_STANDARD = ("id", "code", "libelle", "description", "is_active")
EN_TETE_TRANCHES_AGE = EN_TETE_REFERENTIEL_STANDARD + ("trancheInferieure", "trancheSuperieure")
EN_TETE_ANNEES_COTISATION = ("id", "annee")


def _referentiel(nom: str, role: str, perimetre: str,
                 en_tete: tuple[str, ...] = EN_TETE_REFERENTIEL_STANDARD) -> SourceAttendue:
    """Déclare un référentiel de parametres_ctb/ couvert par verification.json."""
    return SourceAttendue(
        chemin_relatif=f"parametres_ctb/{nom}.csv",
        categorie=CATEGORIE_REFERENTIEL,
        role=role,
        est_csv=True,
        en_tete_attendu=en_tete,
        cle_manifeste_officiel=nom,
        perimetre=perimetre,
    )


CATALOGUE_CTB: tuple[SourceAttendue, ...] = (
    # --- 4 CSV de données métier (export du 9 octobre 2026) ---
    SourceAttendue("benevoles.csv", CATEGORIE_DONNEES_METIER, "Fiches bénévoles", True,
                   EN_TETE_BENEVOLES, 911,
                   "5fcf6764579b61c873a2c710245356bc9aaa85377f82b2dbd78dc04418fbcffc", 68311),
    SourceAttendue("associations.csv", CATEGORIE_DONNEES_METIER, "Associations partenaires", True,
                   EN_TETE_ASSOCIATIONS, 158,
                   "e82965375ee63025343a220adcae528ac864ac83a69281b151a84ee069360240", 14554),
    SourceAttendue("postes.csv", CATEGORIE_DONNEES_METIER, "Postes (missions)", True,
                   EN_TETE_POSTES, 277,
                   "c8ceb7690695c6af7bb02f694c7550198ad03a0fcf4b7496eee150f2614645a0", 40825),
    SourceAttendue("orientations.csv", CATEGORIE_DONNEES_METIER, "Événements d'orientation", True,
                   EN_TETE_ORIENTATIONS, 1749,
                   "b1907ecb72906ded4ad466792bd12be0b31c935b513f37324fc539ee145fe0d8", 255424),
    # --- 11 référentiels (extraction du 17 décembre 2026) ---
    _referentiel("types_poste", "Types de mission", PERIMETRE_UTILE),
    _referentiel("modes_benevolat", "Modes de bénévolat", PERIMETRE_UTILE),
    _referentiel("types_public", "Publics des postes", PERIMETRE_UTILE),
    _referentiel("domaines", "Domaines des associations", PERIMETRE_UTILE),
    _referentiel("mots_cles", "Mots clés (sans table de liaison exportée)", PERIMETRE_POTENTIEL),
    _referentiel("annees_cotisation", "Années de cotisation", PERIMETRE_POTENTIEL,
                 EN_TETE_ANNEES_COTISATION),
    _referentiel("categorie_professionnelle", "Attribut personnel exclu de l'export", PERIMETRE_HORS),
    _referentiel("niveau_etude", "Attribut personnel exclu de l'export", PERIMETRE_HORS),
    _referentiel("situation_sociale", "Attribut personnel exclu de l'export", PERIMETRE_HORS),
    _referentiel("tranches_age", "Attribut personnel exclu de l'export", PERIMETRE_HORS,
                 EN_TETE_TRANCHES_AGE),
    _referentiel("prescripteur", "Attribut personnel exclu de l'export", PERIMETRE_HORS),
    # --- 4 documents associés ---
    SourceAttendue("01_CTB_cas_usage.md", CATEGORIE_DOCUMENT_ASSOCIE,
                   "Cas d'usage (formateur) : contexte métier et date de l'export"),
    SourceAttendue("02_Consignes_feuille_de_route_ML.md", CATEGORIE_DOCUMENT_ASSOCIE,
                   "Consignes du formateur (référence principale)"),
    SourceAttendue("parametres_ctb/README.md", CATEGORIE_DOCUMENT_ASSOCIE,
                   "Notice des référentiels : date d'extraction et périmètre"),
    SourceAttendue(CHEMIN_MANIFESTE_OFFICIEL, CATEGORIE_DOCUMENT_ASSOCIE,
                   "Manifeste officiel : empreintes et volumes des 11 référentiels uniquement"),
)


# --- Métadonnées fournies (dates) -------------------------------------------
@dataclass(frozen=True)
class DateFournie:
    """Date fournie par un document, avec le fichier et le texte qui l'attestent."""

    valeur_iso: str
    fichier_origine: str
    texte_attendu: str
    description: str


DATE_EXPORT_METIER = DateFournie(
    valeur_iso="2026-10-09",
    fichier_origine="01_CTB_cas_usage.md",
    texte_attendu="9 octobre 2026",
    description="Instantané de la base métier dont proviennent les 4 CSV (cas d'usage §1)",
)
DATE_EXTRACTION_REFERENTIELS = DateFournie(
    valeur_iso="2026-12-17",
    fichier_origine="parametres_ctb/README.md",
    texte_attendu="17 décembre 2026",
    description="Extraction des 11 référentiels depuis le dump (titre du README des référentiels)",
)


# --- Anomalies métier connues (docs/06 §2, docs/04 PC-11 à PC-13) -----------
# Elles sont **mesurées et tracées**, jamais corrigées en Bronze.
@dataclass(frozen=True)
class AnomalieConnue:
    """Anomalie déjà documentée, avec l'effectif relevé à l'étape 02."""

    identifiant: str
    description: str
    effectif_connu: int
    reference: str


ANOMALIES_CONNUES: tuple[AnomalieConnue, ...] = (
    AnomalieConnue("ANO-ORI-MULTI-ASSO",
                   "Orientations supplémentaires d'un même bénévole vers une association déjà orientée "
                   "(événements distincts, conservés)", 44,
                   "docs/06 DUP-METIER-ORI-BA ; consignes §2 ; HT-07"),
    AnomalieConnue("ANO-COH-PERMIS", "Fiches avec permis_conduire = 0 et type_permis ≠ 0", 2,
                   "docs/06 COH-PERMIS ; PC-11"),
    AnomalieConnue("ANO-COH-STATUT", "Postes au statut 1 dans une association au statut 0", 1,
                   "docs/06 COH-STATUT ; PC-11"),
    AnomalieConnue("ANO-POSTES-IDENTIQUES",
                   "Postes identiques hors poste_id (lignes en surplus par rapport aux groupes distincts)",
                   17, "docs/06 DUP-METIER-POS ; PC-13"),
    AnomalieConnue("ANO-ESPACE-DOUBLE-POSTES",
                   "Postes dont type_libelle contient un double espace (conforme au référentiel officiel)",
                   40, "docs/06 ESP-DOUBLE-POS ; docs/08 §5"),
)
