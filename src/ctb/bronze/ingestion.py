"""Orchestration de l'ingestion Bronze : contrôles, copie fidèle, manifeste, rapport.

Déroulé (voir docs/09_ingestion_bronze.md) :

1. **Mesure** de chaque source déclarée (lecture binaire seule).
2. **Contrôles avant copie** : présence, lisibilité, taille, encodage, schéma,
   volumes, empreintes (officielles et projet), dates fournies, relations,
   anomalies connues.
3. **Identification du lot** par le contenu (``lot.py``).
4. **Idempotence** : si le lot existe déjà et qu'il est intact, rien n'est
   réécrit ; s'il existe mais diffère, l'ingestion est rejetée (jamais
   d'écrasement silencieux).
5. **Copie dans un répertoire temporaire** ``.tmp_<lot>_<aléa>``, vérification
   octet par octet (SHA-256 de chaque copie), vérification que les sources
   n'ont pas changé pendant la copie.
6. Écriture et validation du **manifeste**, puis du **rapport**.
7. **Finalisation atomique** : renommage du répertoire temporaire en
   ``<lot>``. Un lot visible sous son nom définitif est donc toujours complet.

En cas de rejet, le répertoire temporaire est supprimé et seul un rapport
d'échec est écrit dans ``_echecs/`` : un lot partiel n'est jamais publié.
Les fichiers sources ne sont jamais modifiés, déplacés ni supprimés.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import stat
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ctb.integrite import calculer_sha256

from . import controles as ctl
from .catalogue import CATALOGUE_CTB, DATE_EXPORT_METIER, DATE_EXTRACTION_REFERENTIELS, SourceAttendue
from .lot import calculer_empreinte_contenu, identifiant_depuis_empreinte
from .manifeste import (
    NOM_MANIFESTE,
    NOM_RAPPORT,
    REPERTOIRE_COPIES,
    construire_manifeste,
    construire_rapport,
    ecrire_json,
    lire_json,
    valider_manifeste,
)
from .provenance import environnement as observer_environnement

journal = logging.getLogger("ctb.bronze")

ISSUE_CREE = "cree"
ISSUE_DEJA_PRESENT = "deja_present"
ISSUE_REJETE = "rejete"

REPERTOIRE_ECHECS = "_echecs"
NOM_REGISTRE = "registre_ingestions.jsonl"
PREFIXE_TEMPORAIRE = ".tmp_"

FonctionCopie = Callable[[Path, Path], Any]


@dataclass
class ResultatIngestion:
    """Résultat d'une exécution de l'ingestion."""

    issue: str
    statut: str
    identifiant_lot: str | None
    repertoire_lot: Path | None
    chemin_rapport: Path | None
    rapport: dict[str, Any]
    manifeste: dict[str, Any] | None = None
    controles: list[ctl.ResultatControle] = field(default_factory=list)

    @property
    def est_valide(self) -> bool:
        return self.statut in (ctl.STATUT_VALIDE, ctl.STATUT_VALIDE_AVEC_RESERVES)


# =============================================================================
# Utilitaires
# =============================================================================
def _horodatage_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _rendre_lecture_seule(chemin: Path) -> None:
    """Protège une copie Bronze contre une modification accidentelle."""
    chemin.chmod(stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)


def _forcer_ecriture_et_reessayer(fonction, chemin, _erreur) -> None:
    os.chmod(chemin, stat.S_IWRITE | stat.S_IREAD)
    fonction(chemin)


def supprimer_arborescence(chemin: Path) -> None:
    """Supprime un répertoire, y compris ses fichiers en lecture seule (Windows)."""
    if chemin.exists():
        shutil.rmtree(chemin, onexc=_forcer_ecriture_et_reessayer)


def _journaliser_controles(controles: list[ctl.ResultatControle]) -> None:
    for controle in controles:
        if controle.resultat == ctl.CONFORME:
            if controle.identifiant.startswith("ANO-") and controle.observe:
                journal.info("%s : %s", controle.identifiant, controle.message)
            continue
        niveau = logging.ERROR if controle.gravite == ctl.BLOQUANT else (
            logging.WARNING if controle.gravite == ctl.MAJEUR else logging.INFO)
        cible = f" [{controle.fichier}]" if controle.fichier else ""
        journal.log(niveau, "%s (%s, %s)%s : %s", controle.identifiant, controle.gravite,
                    controle.resultat, cible, controle.message)


def _ajouter_au_registre(repertoire_bronze: Path, entree: dict[str, Any]) -> None:
    """Ajoute une ligne au registre des exécutions (fichier en ajout seul).

    Le registre distingue l'**identité du lot** (contenu) des **exécutions**
    (horodatées) : une ré-exécution sur les mêmes sources y laisse une trace
    sans modifier le lot.
    """
    with (repertoire_bronze / NOM_REGISTRE).open("a", encoding="utf-8") as registre:
        registre.write(json.dumps(entree, ensure_ascii=False) + "\n")


def verifier_lot_existant(repertoire_lot: Path, empreinte_contenu: str,
                          mesures: dict[str, ctl.MesureSource]) -> list[str]:
    """Défauts d'un lot existant par rapport aux sources courantes (vide si intact et identique)."""
    chemin_manifeste = repertoire_lot / NOM_MANIFESTE
    if not chemin_manifeste.is_file():
        return ["manifest.json absent"]
    try:
        manifeste = lire_json(chemin_manifeste)
    except (OSError, ValueError) as erreur:
        return [f"manifest.json illisible : {erreur}"]
    defauts = []
    if manifeste.get("empreinte_contenu_lot", {}).get("valeur") != empreinte_contenu:
        defauts.append("empreinte de contenu du manifeste différente des sources courantes")
    decrits = {f["chemin_relatif"]: f for f in manifeste.get("fichiers", [])}
    if set(decrits) != set(mesures):
        defauts.append("liste des fichiers du manifeste différente du catalogue")
    for chemin_relatif, description in decrits.items():
        copie = repertoire_lot / description.get("chemin_dans_lot", "")
        attendu = description.get("observe", {}).get("sha256")
        if not copie.is_file():
            defauts.append(f"copie absente : {chemin_relatif}")
        elif calculer_sha256(copie) != attendu:
            defauts.append(f"copie altérée : {chemin_relatif}")
        elif chemin_relatif in mesures and mesures[chemin_relatif].sha256 != attendu:
            defauts.append(f"source différente de la copie : {chemin_relatif}")
    if not (repertoire_lot / NOM_RAPPORT).is_file():
        defauts.append("ingestion_report.json absent")
    return defauts


# =============================================================================
# Contrôles avant copie
# =============================================================================
def executer_controles_sources(repertoire_sources: Path, catalogue: tuple[SourceAttendue, ...],
                               controles_metier: bool = True
                               ) -> tuple[dict[str, ctl.MesureSource], dict | None,
                                          list[ctl.ResultatControle]]:
    """Mesure les sources et exécute tous les contrôles qui précèdent la copie."""
    mesures = {s.chemin_relatif: ctl.mesurer_source(repertoire_sources, s) for s in catalogue}
    controles: list[ctl.ResultatControle] = []
    for mesure in mesures.values():
        controles += ctl.controler_fichier(mesure)
    controles += ctl.controler_fichiers_inattendus(repertoire_sources, catalogue)
    manifeste_officiel, lecture = ctl.lire_manifeste_officiel(mesures)
    controles += lecture
    controles += ctl.controler_referentiels(mesures, manifeste_officiel, catalogue)
    controles.append(ctl.controler_date_fournie("META-DATE-EXPORT", DATE_EXPORT_METIER, mesures))
    controles.append(ctl.controler_date_fournie("META-DATE-REFERENTIELS", DATE_EXTRACTION_REFERENTIELS,
                                                mesures))
    if controles_metier:
        controles += ctl.controler_relations(mesures)
        controles += ctl.controler_anomalies_connues(mesures)
    return mesures, manifeste_officiel, controles


# =============================================================================
# Ingestion
# =============================================================================
def ingerer_bronze(repertoire_sources: Path, repertoire_bronze: Path, *,
                   catalogue: tuple[SourceAttendue, ...] = CATALOGUE_CTB,
                   racine_projet: Path | None = None, strict: bool = False,
                   controles_metier: bool = True,
                   fonction_copie: FonctionCopie = shutil.copyfile) -> ResultatIngestion:
    """Ingère les sources déclarées dans un lot Bronze identifié par leur contenu.

    Paramètres :
        repertoire_sources : répertoire contenant les sources (``datas/``), lu seulement.
        repertoire_bronze : répertoire des lots (``datas/bronze/``).
        catalogue : sources attendues (par défaut, les 19 fichiers du CTB).
        racine_projet : racine du dépôt (provenance Git et uv.lock) ; None si inconnue.
        strict : si vrai, un contrôle majeur en échec rejette le lot.
        controles_metier : exécute les contrôles relationnels et les anomalies connues.
        fonction_copie : fonction de copie octet à octet (injectable pour les tests).
    """
    repertoire_sources = Path(repertoire_sources).resolve()
    repertoire_bronze = Path(repertoire_bronze).resolve()
    repertoire_bronze.mkdir(parents=True, exist_ok=True)
    horodatage = _horodatage_utc()
    env = observer_environnement(racine_projet)
    parametres = {"strict": strict, "controles_metier": controles_metier,
                  "nombre_sources_declarees": len(catalogue)}
    journal.info("Ingestion Bronze — %d sources déclarées, mode strict : %s", len(catalogue), strict)

    mesures, manifeste_officiel, controles = executer_controles_sources(
        repertoire_sources, catalogue, controles_metier)
    _journaliser_controles(controles)

    identifiant = empreinte = None
    if all(m.sha256 for m in mesures.values()):
        empreinte = calculer_empreinte_contenu((c, m.sha256) for c, m in mesures.items())
        identifiant = identifiant_depuis_empreinte(empreinte)
        journal.info("Identifiant de lot calculé : %s", identifiant)

    def rejeter(message: str) -> ResultatIngestion:
        return _rejeter(repertoire_bronze, identifiant, horodatage, controles, strict, message, env)

    statut = ctl.determiner_statut(controles, strict)
    if statut == ctl.STATUT_REJETE:
        return rejeter("Contrôles avant copie en échec : aucun lot n'est créé")

    repertoire_lot = repertoire_bronze / identifiant
    # --- Idempotence --------------------------------------------------------
    if repertoire_lot.exists():
        defauts = verifier_lot_existant(repertoire_lot, empreinte, mesures)
        if defauts:
            controles.append(ctl.ResultatControle(
                "LOT-EXISTANT", "Lot existant intact et identique aux sources", ctl.BLOQUANT,
                ctl.NON_CONFORME, "Un lot de même identifiant existe mais diffère ou est altéré : "
                "il n'est pas réécrit. Défauts : " + " ; ".join(defauts[:10]), observe=defauts))
            _journaliser_controles(controles[-1:])
            return rejeter("Lot existant incohérent : intervention manuelle requise, rien n'est écrasé")
        manifeste = lire_json(repertoire_lot / NOM_MANIFESTE)
        rapport = lire_json(repertoire_lot / NOM_RAPPORT)
        journal.info("Lot %s déjà présent et intact : aucune copie, aucune réécriture", identifiant)
        _ajouter_au_registre(repertoire_bronze, {
            "horodatage_execution_utc": horodatage, "identifiant_lot": identifiant,
            "issue": ISSUE_DEJA_PRESENT, "statut_lot": manifeste.get("statut_final"),
            "commit": env["git"].get("commit"), "etat_git": env["git"].get("etat")})
        return ResultatIngestion(ISSUE_DEJA_PRESENT, manifeste.get("statut_final"), identifiant,
                                 repertoire_lot, repertoire_lot / NOM_RAPPORT, rapport, manifeste, controles)

    # --- Copie dans un répertoire temporaire --------------------------------
    temporaire = repertoire_bronze / f"{PREFIXE_TEMPORAIRE}{identifiant}_{uuid.uuid4().hex[:8]}"
    try:
        copies_verifiees = _copier_et_verifier(temporaire, mesures, controles, fonction_copie)
        controles += _controler_stabilite_sources(mesures)
        _journaliser_controles([c for c in controles if c.identifiant.startswith(("CPY-", "SRC-STAB"))])
        statut = ctl.determiner_statut(controles, strict)
        if statut == ctl.STATUT_REJETE:
            supprimer_arborescence(temporaire)
            return rejeter("Échec de copie ou de vérification : le lot temporaire est supprimé")

        manifeste = construire_manifeste(
            identifiant_lot=identifiant, empreinte_contenu=empreinte, statut_final=statut,
            horodatage_utc=horodatage, environnement=env, catalogue=catalogue, mesures=mesures,
            manifeste_officiel=manifeste_officiel, controles=controles,
            copies_verifiees=copies_verifiees, parametres=parametres)
        ecrire_json(temporaire / NOM_MANIFESTE, manifeste)
        defauts = valider_manifeste(lire_json(temporaire / NOM_MANIFESTE), len(catalogue))
        controles.append(ctl.ResultatControle(
            "MAN-ECRITURE", "Manifeste écrit, relu et complet", ctl.BLOQUANT,
            ctl.NON_CONFORME if defauts else ctl.CONFORME,
            "Manifeste complet" if not defauts else "Manifeste incomplet : " + " ; ".join(defauts[:10]),
            NOM_MANIFESTE, defauts or None))
        if defauts:
            _journaliser_controles(controles[-1:])
            supprimer_arborescence(temporaire)
            return rejeter("Impossible de produire un manifeste complet")

        message = ("Lot créé" if statut == ctl.STATUT_VALIDE else
                   "Lot créé avec réserves : contrôles majeurs en échec, à examiner avant Silver")
        rapport = construire_rapport(identifiant_lot=identifiant, statut_global=statut,
                                     horodatage_utc=horodatage, controles=controles, strict=strict,
                                     issue=ISSUE_CREE, message=message)
        ecrire_json(temporaire / NOM_RAPPORT, rapport)
        _rendre_lecture_seule(temporaire / NOM_MANIFESTE)
        _rendre_lecture_seule(temporaire / NOM_RAPPORT)

        # --- Finalisation atomique ------------------------------------------
        os.rename(temporaire, repertoire_lot)
    except Exception as erreur:  # noqa: BLE001 — tout incident rejette le lot, sans lot partiel
        journal.exception("Incident pendant la création du lot")
        controles.append(ctl.ResultatControle(
            "LOT-FINALISATION", "Création et finalisation du lot", ctl.BLOQUANT, ctl.NON_CONFORME,
            f"{type(erreur).__name__} : {erreur}"))
        supprimer_arborescence(temporaire)
        return rejeter("Incident pendant la création du lot : rien n'est publié")

    journal.info("Lot %s créé (%s) : %s", identifiant, statut, repertoire_lot)
    _ajouter_au_registre(repertoire_bronze, {
        "horodatage_execution_utc": horodatage, "identifiant_lot": identifiant, "issue": ISSUE_CREE,
        "statut_lot": statut, "commit": env["git"].get("commit"), "etat_git": env["git"].get("etat")})
    return ResultatIngestion(ISSUE_CREE, statut, identifiant, repertoire_lot,
                             repertoire_lot / NOM_RAPPORT, rapport, manifeste, controles)


def _copier_et_verifier(temporaire: Path, mesures: dict[str, ctl.MesureSource],
                        controles: list[ctl.ResultatControle],
                        fonction_copie: FonctionCopie) -> dict[str, bool]:
    """Copie chaque source dans ``<temporaire>/sources/<chemin_relatif>`` et vérifie son empreinte."""
    copies_verifiees: dict[str, bool] = {}
    for chemin_relatif, mesure in sorted(mesures.items()):
        destination = temporaire / REPERTOIRE_COPIES / chemin_relatif
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            fonction_copie(mesure.chemin, destination)
        except OSError as erreur:
            controles.append(ctl.ResultatControle("CPY-COPIE", "Copie réussie", ctl.BLOQUANT,
                                                  ctl.NON_CONFORME, f"Échec de copie : {erreur}",
                                                  chemin_relatif))
            copies_verifiees[chemin_relatif] = False
            continue
        controles.append(ctl.ResultatControle("CPY-COPIE", "Copie réussie", ctl.BLOQUANT, ctl.CONFORME,
                                              "Copié", chemin_relatif))
        empreinte_copie = calculer_sha256(destination) if destination.is_file() else None
        identique = empreinte_copie == mesure.sha256
        controles.append(ctl.ResultatControle(
            "CPY-EMPREINTE", "Empreinte de la copie identique à la source", ctl.BLOQUANT,
            ctl.CONFORME if identique else ctl.NON_CONFORME,
            "Copie identique à l'octet près" if identique else "Copie différente de la source",
            chemin_relatif, empreinte_copie, mesure.sha256))
        copies_verifiees[chemin_relatif] = identique
        if destination.is_file():
            _rendre_lecture_seule(destination)
    return copies_verifiees


def _controler_stabilite_sources(mesures: dict[str, ctl.MesureSource]) -> list[ctl.ResultatControle]:
    """Vérifie que les sources n'ont pas changé entre la mesure et la fin de la copie."""
    modifiees = [c for c, m in sorted(mesures.items())
                 if not m.chemin.is_file() or calculer_sha256(m.chemin) != m.sha256]
    return [ctl.ResultatControle(
        "SRC-STABILITE", "Sources inchangées pendant l'ingestion", ctl.BLOQUANT,
        ctl.NON_CONFORME if modifiees else ctl.CONFORME,
        f"Sources modifiées pendant l'ingestion : {modifiees}" if modifiees
        else f"{len(mesures)} sources inchangées (empreintes recalculées après copie)",
        observe=modifiees or None)]


def _rejeter(repertoire_bronze: Path, identifiant: str | None, horodatage: str,
             controles: list[ctl.ResultatControle], strict: bool, message: str,
             env: dict[str, Any]) -> ResultatIngestion:
    """Écrit un rapport d'échec dans ``_echecs/`` (aucune donnée copiée) et journalise."""
    rapport = construire_rapport(identifiant_lot=identifiant, statut_global=ctl.STATUT_REJETE,
                                 horodatage_utc=horodatage, controles=controles, strict=strict,
                                 issue=ISSUE_REJETE, message=message)
    rapport["environnement"] = env
    dossier = repertoire_bronze / REPERTOIRE_ECHECS
    horodatage_fichier = horodatage.replace(":", "").replace("-", "")
    chemin: Path | None = (
        dossier / f"echec_{horodatage_fichier}_{identifiant or 'sans_identifiant'}_{uuid.uuid4().hex[:6]}.json")
    try:
        dossier.mkdir(parents=True, exist_ok=True)
        ecrire_json(chemin, rapport)
    except OSError:
        # Le rejet reste effectif même si le rapport d'échec ne peut pas être écrit.
        journal.exception("Rapport d'échec impossible à écrire : le rejet est seulement journalisé")
        chemin = None
    bloquants = sum(1 for c in controles if c.est_echec and c.gravite == ctl.BLOQUANT)
    journal.error("Ingestion REJETÉE (%d contrôle(s) bloquant(s) en échec) : %s. Rapport : %s",
                  bloquants, message, chemin)
    try:
        _ajouter_au_registre(repertoire_bronze, {
            "horodatage_execution_utc": horodatage, "identifiant_lot": identifiant, "issue": ISSUE_REJETE,
            "statut_lot": ctl.STATUT_REJETE,
            "rapport_echec": f"{REPERTOIRE_ECHECS}/{chemin.name}" if chemin else None,
            "commit": env["git"].get("commit"), "etat_git": env["git"].get("etat")})
    except OSError:
        journal.exception("Registre des ingestions impossible à compléter")
    return ResultatIngestion(ISSUE_REJETE, ctl.STATUT_REJETE, identifiant, None, chemin, rapport, None,
                             controles)
