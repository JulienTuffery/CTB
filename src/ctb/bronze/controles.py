"""Contrôles de l'ingestion Bronze : mesures des sources et règles de conformité.

Principes :

- un contrôle **mesure et compare** ; il ne corrige jamais une valeur ;
- chaque contrôle a un identifiant stable, une gravité, un résultat et un message ;
- la gravité décrit la conséquence d'un échec (voir ``GRAVITES``), et le statut
  du lot se déduit des échecs (voir ``determiner_statut``).

Les contrôles relationnels et les anomalies connues lisent les CSV **en texte**
(aucune conversion de type) uniquement pour compter ; rien n'est réécrit.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from ctb.integrite import (
    StructureCsv,
    analyser_structure_csv,
    calculer_sha256_octets,
    lire_csv_en_texte_depuis_octets,
)

from .catalogue import (
    ANOMALIES_CONNUES,
    CATEGORIE_DONNEES_METIER,
    CHEMIN_MANIFESTE_OFFICIEL,
    DateFournie,
    SourceAttendue,
)

# --- Gravités ---------------------------------------------------------------
BLOQUANT = "bloquant"   # le lot est rejeté : aucun lot n'est publié
MAJEUR = "majeur"       # le lot est publié « valide avec réserves » (rejeté en mode strict)
MINEUR = "mineur"       # tracé dans le rapport, sans effet sur le statut
INFO = "information"    # constat tracé pour mémoire
GRAVITES = (BLOQUANT, MAJEUR, MINEUR, INFO)

# --- Résultats --------------------------------------------------------------
CONFORME = "conforme"
NON_CONFORME = "non_conforme"
NON_EVALUE = "non_evalue"

# --- Statuts du lot ---------------------------------------------------------
STATUT_VALIDE = "VALIDE"
STATUT_VALIDE_AVEC_RESERVES = "VALIDE_AVEC_RESERVES"
STATUT_REJETE = "REJETE"


@dataclass
class ResultatControle:
    """Résultat d'un contrôle, sérialisable en JSON."""

    identifiant: str
    libelle: str
    gravite: str
    resultat: str
    message: str
    fichier: str | None = None
    observe: Any = None
    attendu: Any = None

    def en_dict(self) -> dict[str, Any]:
        return asdict(self)

    @property
    def est_echec(self) -> bool:
        return self.resultat == NON_CONFORME


def determiner_statut(controles: list[ResultatControle], strict: bool = False) -> str:
    """Statut du lot : REJETE si un contrôle bloquant échoue (ou majeur en mode strict)."""
    gravites_en_echec = {c.gravite for c in controles if c.est_echec}
    if BLOQUANT in gravites_en_echec or (strict and MAJEUR in gravites_en_echec):
        return STATUT_REJETE
    if MAJEUR in gravites_en_echec:
        return STATUT_VALIDE_AVEC_RESERVES
    return STATUT_VALIDE


# =============================================================================
# Mesure d'une source
# =============================================================================
@dataclass
class MesureSource:
    """Faits observés sur un fichier source (aucune interprétation métier)."""

    source: SourceAttendue
    chemin: Path
    present: bool = False
    lisible: bool = False
    erreur: str | None = None
    taille_octets: int | None = None
    sha256: str | None = None
    utf8_valide: bool | None = None
    structure: StructureCsv | None = None
    erreur_structure: str | None = None
    contenu: bytes | None = field(default=None, repr=False)


def mesurer_source(repertoire_sources: Path, source: SourceAttendue) -> MesureSource:
    """Lit une source en binaire et mesure taille, empreinte, encodage et structure CSV.

    Les fichiers du CTB sont petits (< 1 Mo) : le contenu est lu en une fois et
    conservé en mémoire le temps de l'ingestion, ce qui garantit que l'empreinte,
    les comptages et la copie portent sur **les mêmes octets**.
    """
    chemin = repertoire_sources / source.chemin_relatif
    mesure = MesureSource(source=source, chemin=chemin)
    if not chemin.is_file():
        return mesure
    mesure.present = True
    try:
        contenu = chemin.read_bytes()
    except OSError as erreur:
        mesure.erreur = f"{type(erreur).__name__} : {erreur}"
        return mesure
    mesure.lisible = True
    mesure.contenu = contenu
    mesure.taille_octets = len(contenu)
    mesure.sha256 = calculer_sha256_octets(contenu)
    try:
        contenu.decode("utf-8")
        mesure.utf8_valide = True
    except UnicodeDecodeError:
        mesure.utf8_valide = False
    if source.est_csv and mesure.utf8_valide:
        try:
            mesure.structure = analyser_structure_csv(contenu)
        except Exception as erreur:  # noqa: BLE001 — tout échec d'analyse est tracé
            mesure.erreur_structure = f"{type(erreur).__name__} : {erreur}"
    return mesure


# =============================================================================
# Contrôles par fichier
# =============================================================================
def controler_fichier(mesure: MesureSource) -> list[ResultatControle]:
    """Présence, lisibilité, taille, encodage, en-tête, structure, volume, empreinte projet."""
    source = mesure.source
    nom = source.chemin_relatif
    resultats: list[ResultatControle] = []

    def ajouter(identifiant, libelle, gravite, conforme, message, observe=None, attendu=None):
        resultats.append(ResultatControle(identifiant, libelle, gravite,
                                          CONFORME if conforme else NON_CONFORME,
                                          message, nom, observe, attendu))

    ajouter("SRC-PRESENCE", "Fichier obligatoire présent", BLOQUANT, mesure.present,
            "Présent" if mesure.present else "Fichier obligatoire absent")
    if not mesure.present:
        return resultats
    ajouter("SRC-LISIBLE", "Fichier lisible", BLOQUANT, mesure.lisible,
            "Lisible" if mesure.lisible else f"Illisible : {mesure.erreur}")
    if not mesure.lisible:
        return resultats
    ajouter("SRC-TAILLE", "Fichier non vide", BLOQUANT, mesure.taille_octets > 0,
            f"{mesure.taille_octets} octets", mesure.taille_octets, "> 0")
    ajouter("SRC-ENCODAGE", "Contenu UTF-8 valide", MAJEUR, bool(mesure.utf8_valide),
            "UTF-8 valide" if mesure.utf8_valide else "Contenu non décodable en UTF-8 (copié tel quel)")

    if source.est_csv:
        structure = mesure.structure
        if structure is None:
            ajouter("CSV-STRUCTURE", "Structure CSV analysable", MAJEUR, False,
                    mesure.erreur_structure or "Structure non analysable (encodage invalide)")
        else:
            if structure.bom_utf8:
                resultats.append(ResultatControle("CSV-BOM", "Absence de BOM UTF-8", INFO, NON_CONFORME,
                                                  "BOM UTF-8 présent (conservé tel quel)", nom))
            if source.en_tete_attendu is not None:
                conforme = structure.en_tete == source.en_tete_attendu
                manquantes = [c for c in source.en_tete_attendu if c not in structure.en_tete]
                en_trop = [c for c in structure.en_tete if c not in source.en_tete_attendu]
                message = "En-tête conforme" if conforme else (
                    f"En-tête différent : colonnes manquantes {manquantes}, inattendues {en_trop}"
                    + (" ; ordre différent" if not manquantes and not en_trop else ""))
                ajouter("CSV-ENTETE", "En-tête conforme au schéma attendu", MAJEUR, conforme, message,
                        list(structure.en_tete), list(source.en_tete_attendu))
            rectangulaire = len(structure.nombres_de_champs) == 1
            ajouter("CSV-CHAMPS", "Nombre de champs constant sur toutes les lignes", MAJEUR, rectangulaire,
                    "Constant" if rectangulaire else "Nombre de champs variable",
                    sorted(structure.nombres_de_champs), len(structure.en_tete))
            if source.lignes_attendues is not None:
                ajouter("CSV-VOLUME", "Volume conforme à la référence fournie", MAJEUR,
                        structure.nombre_lignes_donnees == source.lignes_attendues,
                        f"{structure.nombre_lignes_donnees} lignes de données "
                        f"(référence fournie : {source.lignes_attendues})",
                        structure.nombre_lignes_donnees, source.lignes_attendues)

    if source.empreinte_reference_projet is not None:
        conforme = mesure.sha256 == source.empreinte_reference_projet
        ajouter("EMP-PROJET", "Empreinte égale à la référence projet (locale, non officielle)", MAJEUR,
                conforme,
                "Identique à l'empreinte relevée à l'étape 02 (référence projet, non officielle)" if conforme
                else "Différente de l'empreinte relevée à l'étape 02 : nouvel export ou fichier altéré, "
                     "à analyser (référence non officielle)",
                mesure.sha256, source.empreinte_reference_projet)
    return resultats


def controler_fichiers_inattendus(repertoire_sources: Path,
                                  catalogue: tuple[SourceAttendue, ...]) -> list[ResultatControle]:
    """Signale les fichiers présents dans les répertoires sources mais absents du catalogue.

    Ils ne sont **pas** ingérés : le lot ne contient que les sources déclarées.
    Seuls les répertoires qui contiennent des sources déclarées sont examinés,
    sans descendre dans les sous-répertoires (bronze/, silver/, gold/ sont ignorés).
    """
    attendus = {s.chemin_relatif for s in catalogue}
    repertoires = sorted({str(Path(s.chemin_relatif).parent) for s in catalogue})
    inattendus: list[str] = []
    for repertoire in repertoires:
        dossier = repertoire_sources / repertoire
        if not dossier.is_dir():
            continue
        for chemin in sorted(dossier.iterdir()):
            relatif = chemin.relative_to(repertoire_sources).as_posix()
            if chemin.is_file() and not chemin.name.startswith(".") and relatif not in attendus:
                inattendus.append(relatif)
    return [ResultatControle(
        "SRC-INATTENDU", "Aucun fichier non déclaré à côté des sources", MINEUR,
        NON_CONFORME if inattendus else CONFORME,
        f"{len(inattendus)} fichier(s) non déclaré(s), non ingéré(s)" if inattendus
        else "Aucun fichier non déclaré", observe=inattendus or None)]


# =============================================================================
# Manifeste officiel des référentiels
# =============================================================================
def lire_manifeste_officiel(mesures: dict[str, MesureSource]) -> tuple[dict | None, list[ResultatControle]]:
    """Analyse verification.json à partir des octets déjà mesurés."""
    mesure = mesures.get(CHEMIN_MANIFESTE_OFFICIEL)
    if mesure is None:
        return None, []
    if not mesure.lisible:
        return None, [ResultatControle("REF-MANIFESTE-LECTURE", "Manifeste officiel exploitable", BLOQUANT,
                                       NON_CONFORME, "verification.json absent ou illisible",
                                       CHEMIN_MANIFESTE_OFFICIEL)]
    try:
        manifeste = json.loads(mesure.contenu.decode("utf-8"))
        tables = manifeste["tables"]
        if not isinstance(tables, dict):
            raise TypeError("« tables » n'est pas un objet")
    except Exception as erreur:  # noqa: BLE001
        return None, [ResultatControle("REF-MANIFESTE-LECTURE", "Manifeste officiel exploitable", BLOQUANT,
                                       NON_CONFORME, f"verification.json inexploitable : {erreur}",
                                       CHEMIN_MANIFESTE_OFFICIEL)]
    return manifeste, [ResultatControle("REF-MANIFESTE-LECTURE", "Manifeste officiel exploitable", BLOQUANT,
                                        CONFORME, f"{len(tables)} tables décrites",
                                        CHEMIN_MANIFESTE_OFFICIEL, len(tables))]


def controler_referentiels(mesures: dict[str, MesureSource], manifeste: dict | None,
                           catalogue: tuple[SourceAttendue, ...]) -> list[ResultatControle]:
    """Compare chaque référentiel aux empreintes et volumes officiels de verification.json."""
    if manifeste is None:
        return []
    tables = manifeste["tables"]
    resultats: list[ResultatControle] = []
    cles_catalogue = set()
    for source in catalogue:
        if source.cle_manifeste_officiel is None:
            continue
        cle = source.cle_manifeste_officiel
        cles_catalogue.add(cle)
        mesure = mesures[source.chemin_relatif]
        entree = tables.get(cle)
        if entree is None:
            resultats.append(ResultatControle("REF-OFFICIEL-EMPREINTE", "Empreinte officielle conforme",
                                              BLOQUANT, NON_CONFORME,
                                              f"Table « {cle} » absente de verification.json : "
                                              "vérification officielle impossible", source.chemin_relatif))
            continue
        if not mesure.lisible:
            continue  # déjà bloqué par SRC-PRESENCE / SRC-LISIBLE
        attendu_sha = str(entree.get("sha256", "")).lower()
        resultats.append(ResultatControle(
            "REF-OFFICIEL-EMPREINTE", "Empreinte officielle conforme", BLOQUANT,
            CONFORME if mesure.sha256 == attendu_sha else NON_CONFORME,
            "Conforme à verification.json" if mesure.sha256 == attendu_sha
            else "Empreinte différente de verification.json : référentiel altéré ou d'une autre extraction",
            source.chemin_relatif, mesure.sha256, attendu_sha))
        lignes = mesure.structure.nombre_lignes_donnees if mesure.structure else None
        resultats.append(ResultatControle(
            "REF-OFFICIEL-LIGNES", "Nombre de lignes officiel conforme", BLOQUANT,
            CONFORME if lignes == entree.get("lignes") else NON_CONFORME,
            f"{lignes} lignes (officiel : {entree.get('lignes')})",
            source.chemin_relatif, lignes, entree.get("lignes")))
    en_trop = sorted(set(tables) - cles_catalogue)
    resultats.append(ResultatControle(
        "REF-OFFICIEL-COUVERTURE", "Tables du manifeste officiel toutes déclarées", MINEUR,
        NON_CONFORME if en_trop else CONFORME,
        f"Tables officielles non déclarées au catalogue : {en_trop}" if en_trop
        else f"{len(cles_catalogue)} référentiels déclarés, tous décrits par le manifeste officiel",
        CHEMIN_MANIFESTE_OFFICIEL, en_trop or None))
    dupliques = manifeste.get("codes_dupliques") or {}
    if dupliques:
        resultats.append(ResultatControle(
            "ANO-REF-CODES-DUPLIQUES", "Codes dupliqués déclarés par le manifeste officiel", INFO,
            NON_CONFORME, f"Déclarés par verification.json (fait fourni, non corrigé) : {dupliques}",
            CHEMIN_MANIFESTE_OFFICIEL, dupliques))
    return resultats


# =============================================================================
# Dates fournies
# =============================================================================
def controler_date_fournie(identifiant: str, date: DateFournie,
                           mesures: dict[str, MesureSource]) -> ResultatControle:
    """Vérifie que le document d'origine mentionne bien la date fournie."""
    mesure = mesures.get(date.fichier_origine)
    texte = mesure.contenu.decode("utf-8", errors="replace") if mesure and mesure.lisible else ""
    trouve = date.texte_attendu in texte
    return ResultatControle(
        identifiant, f"Date fournie attestée par {date.fichier_origine}", MINEUR,
        CONFORME if trouve else NON_CONFORME,
        f"« {date.texte_attendu} » trouvé dans {date.fichier_origine}" if trouve
        else f"« {date.texte_attendu} » introuvable dans {date.fichier_origine} : date non attestée",
        date.fichier_origine, trouve, date.valeur_iso)


# =============================================================================
# Contrôles relationnels et anomalies connues (lecture en texte, comptages seuls)
# =============================================================================
def _tables_metier(mesures: dict[str, MesureSource]) -> dict[str, list[dict[str, str]]] | None:
    """Charge les 4 tables métier en texte si elles sont présentes et au bon schéma."""
    tables = {}
    for chemin, mesure in mesures.items():
        source = mesure.source
        if source.categorie != CATEGORIE_DONNEES_METIER:
            continue
        if not (mesure.lisible and mesure.structure and source.en_tete_attendu
                and mesure.structure.en_tete == source.en_tete_attendu):
            return None
        tables[Path(chemin).stem] = lire_csv_en_texte_depuis_octets(mesure.contenu)
    attendues = {"benevoles", "associations", "postes", "orientations"}
    return tables if attendues <= set(tables) else None


def controler_relations(mesures: dict[str, MesureSource]) -> list[ResultatControle]:
    """Clés primaires, clés étrangères et concordance de l'association (docs/06, docs/07).

    Contrôles **bloquants** : une jointure cassée rendrait le lot inutilisable
    pour Silver et Gold.
    """
    tables = _tables_metier(mesures)
    if tables is None:
        return [ResultatControle("REL-NON-EVALUE", "Contrôles relationnels", BLOQUANT, NON_EVALUE,
                                 "Non évalués : une table métier est absente, illisible ou hors schéma "
                                 "(déjà signalé par un autre contrôle)")]
    resultats = []
    cles = {"benevoles": "benevole_id", "associations": "association_id",
            "postes": "poste_id", "orientations": "orientation_id"}
    for table, cle in cles.items():
        valeurs = [ligne[cle] for ligne in tables[table]]
        vides = sum(1 for v in valeurs if not v.strip())
        doublons = len(valeurs) - len(set(valeurs))
        resultats.append(ResultatControle(
            f"REL-PK-{table.upper()}", f"Clé primaire {cle} unique et non vide", BLOQUANT,
            CONFORME if vides == 0 and doublons == 0 else NON_CONFORME,
            f"{len(valeurs)} valeurs, {doublons} doublon(s), {vides} vide(s)",
            f"{table}.csv", {"doublons": doublons, "vides": vides}, {"doublons": 0, "vides": 0}))

    ids = {table: {ligne[cle] for ligne in tables[table]} for table, cle in cles.items()}
    relations = [
        ("REL-FK-ORI-BEN", "orientations", "benevole_id", "benevoles"),
        ("REL-FK-ORI-POS", "orientations", "poste_id", "postes"),
        ("REL-FK-ORI-ASS", "orientations", "association_id", "associations"),
        ("REL-FK-POS-ASS", "postes", "association_id", "associations"),
    ]
    for identifiant, table, colonne, cible in relations:
        orphelins = sum(1 for ligne in tables[table] if ligne[colonne] not in ids[cible])
        resultats.append(ResultatControle(
            identifiant, f"{table}.{colonne} → {cible}", BLOQUANT,
            CONFORME if orphelins == 0 else NON_CONFORME,
            f"{orphelins} référence(s) orpheline(s)", f"{table}.csv", orphelins, 0))

    association_du_poste = {ligne["poste_id"]: ligne["association_id"] for ligne in tables["postes"]}
    discordances = sum(1 for ligne in tables["orientations"]
                       if association_du_poste.get(ligne["poste_id"]) != ligne["association_id"])
    resultats.append(ResultatControle(
        "REL-CONC-ORI-POS-ASS", "Association de l'orientation = association du poste", BLOQUANT,
        CONFORME if discordances == 0 else NON_CONFORME,
        f"{discordances} discordance(s) sur {len(tables['orientations'])} orientations",
        "orientations.csv", discordances, 0))
    return resultats


def mesurer_anomalies_connues(mesures: dict[str, MesureSource]) -> dict[str, int] | None:
    """Compte les anomalies métier connues, **sans rien corriger**."""
    tables = _tables_metier(mesures)
    if tables is None:
        return None
    benevoles, associations = tables["benevoles"], tables["associations"]
    postes, orientations = tables["postes"], tables["orientations"]

    couples = {(o["benevole_id"], o["association_id"]) for o in orientations}
    statut_association = {a["association_id"]: a["statut_actuel"] for a in associations}
    colonnes_hors_id = [c for c in (postes[0].keys() if postes else []) if c != "poste_id"]
    signatures = Counter(tuple(p[c] for c in colonnes_hors_id) for p in postes)
    return {
        "ANO-ORI-MULTI-ASSO": len(orientations) - len(couples),
        "ANO-COH-PERMIS": sum(1 for b in benevoles
                              if b["permis_conduire"] == "0" and b["type_permis"] != "0"),
        "ANO-COH-STATUT": sum(1 for p in postes
                              if p["statut_actuel"] == "1"
                              and statut_association.get(p["association_id"]) == "0"),
        "ANO-POSTES-IDENTIQUES": sum(n - 1 for n in signatures.values() if n > 1),
        "ANO-ESPACE-DOUBLE-POSTES": sum(1 for p in postes if "  " in p["type_libelle"]),
    }


def controler_anomalies_connues(mesures: dict[str, MesureSource]) -> list[ResultatControle]:
    """Trace chaque anomalie connue : effectif mesuré comparé à l'effectif de l'étape 02.

    L'anomalie elle-même n'est jamais corrigée. Le contrôle est « conforme » si
    l'effectif est inchangé (anomalie connue, stable) ; un écart est mineur et
    signale une évolution des données à analyser avant Silver.
    """
    effectifs = mesurer_anomalies_connues(mesures)
    resultats = []
    for anomalie in ANOMALIES_CONNUES:
        if effectifs is None:
            resultats.append(ResultatControle(anomalie.identifiant, anomalie.description, MINEUR, NON_EVALUE,
                                              "Non mesurée : tables métier indisponibles"))
            continue
        effectif = effectifs[anomalie.identifiant]
        stable = effectif == anomalie.effectif_connu
        resultats.append(ResultatControle(
            anomalie.identifiant, anomalie.description, MINEUR,
            CONFORME if stable else NON_CONFORME,
            (f"Anomalie connue tracée, non corrigée : {effectif} (effectif inchangé ; {anomalie.reference})"
             if stable else
             f"Effectif {effectif} différent de l'effectif connu {anomalie.effectif_connu} "
             f"({anomalie.reference}) : évolution à analyser, rien n'est corrigé"),
            None, effectif, anomalie.effectif_connu))
    return resultats
