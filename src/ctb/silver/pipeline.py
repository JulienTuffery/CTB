"""Orchestration de la construction d'un lot Silver.

Déroulé (docs/10_normalisation_silver.md) :

1. empreintes de **tout** le lot Bronze (preuve de non-modification) ;
2. validation du lot Bronze (manifeste, statut, empreintes, RV-01) ;
3. transformations en mémoire, puis contrôles qualité et réconciliation ;
4. sérialisation déterministe (CSV) et empreintes des sorties ;
5. vérification que le lot Bronze n'a pas changé ;
6. identité du lot Silver (Bronze + versions + configuration des règles) ;
7. **idempotence** : lot existant aux sorties identiques → rien n'est réécrit ;
   lot existant aux sorties différentes → rejet (version à incrémenter) ;
8. écriture dans ``.tmp_<id>_<aléa>/``, relecture et vérification des empreintes,
   manifeste, rapport, puis **renommage atomique**.

En cas de rejet : aucun lot n'est publié, un rapport est écrit dans ``_echecs/``.
"""

from __future__ import annotations

import json
import logging
import os
import stat
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ctb.bronze import controles as ctl
from ctb.bronze.ingestion import supprimer_arborescence
from ctb.bronze.manifeste import ecrire_json, lire_json
from ctb.bronze.provenance import environnement as observer_environnement
from ctb.integrite import calculer_sha256, calculer_sha256_octets

from .controles import executer_controles
from .lecture import empreintes_repertoire, valider_lot_bronze
from .manifeste import (
    NOM_MANIFESTE,
    NOM_RAPPORT,
    calculer_identite,
    composantes_identite,
    construire_manifeste,
    construire_rapport_qualite,
)
from .schemas import ORDRE_TABLES, TABLES, serialiser_csv
from .transformations import transformer

journal = logging.getLogger("ctb.silver")

ISSUE_CREE = "cree"
ISSUE_DEJA_PRESENT = "deja_present"
ISSUE_REJETE = "rejete"
NOM_REGISTRE = "registre_silver.jsonl"
REPERTOIRE_ECHECS = "_echecs"
PREFIXE_TEMPORAIRE = ".tmp_"


@dataclass
class ResultatSilver:
    issue: str
    statut: str
    identifiant: str | None
    repertoire_lot: Path | None
    chemin_rapport: Path | None
    rapport: dict[str, Any]
    manifeste: dict[str, Any] | None = None
    controles: list[ctl.ResultatControle] = field(default_factory=list)

    @property
    def est_valide(self) -> bool:
        return self.statut in (ctl.STATUT_VALIDE, ctl.STATUT_VALIDE_AVEC_RESERVES)


def _horodatage() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _journaliser(controles: list[ctl.ResultatControle]) -> None:
    for c in controles:
        if c.resultat == ctl.CONFORME:
            if c.identifiant.startswith("SIL-ANO-") and c.observe:
                journal.info("%s : %s", c.identifiant, c.message)
            continue
        niveau = {ctl.BLOQUANT: logging.ERROR, ctl.MAJEUR: logging.WARNING}.get(c.gravite, logging.INFO)
        journal.log(niveau, "%s (%s, %s)%s : %s", c.identifiant, c.gravite, c.resultat,
                    f" [{c.fichier}]" if c.fichier else "", c.message)


def _registre(repertoire_silver: Path, entree: dict) -> None:
    with (repertoire_silver / NOM_REGISTRE).open("a", encoding="utf-8") as fichier:
        fichier.write(json.dumps(entree, ensure_ascii=False) + "\n")


def construire_silver(repertoire_bronze: Path, identifiant_bronze: str, repertoire_silver: Path, *,
                      racine_projet: Path | None = None, strict: bool = False,
                      fiche_validation: Path | None = None) -> ResultatSilver:
    """Construit (ou reconnaît) le lot Silver issu d'un lot Bronze identifié."""
    import pandas as pd

    repertoire_bronze = Path(repertoire_bronze).resolve()
    repertoire_silver = Path(repertoire_silver).resolve()
    repertoire_silver.mkdir(parents=True, exist_ok=True)
    horodatage = _horodatage()
    env = observer_environnement(racine_projet)
    env["pandas"] = pd.__version__
    journal.info("Silver — lot Bronze source : %s (mode strict : %s)", identifiant_bronze, strict)

    lot_bronze_dir = repertoire_bronze / identifiant_bronze
    empreintes_bronze_avant = empreintes_repertoire(lot_bronze_dir) if lot_bronze_dir.is_dir() else {}
    lot, controles = valider_lot_bronze(repertoire_bronze, identifiant_bronze, racine_projet=racine_projet,
                                        fiche_validation=fiche_validation)
    _journaliser(controles)

    def rejeter(message: str, identifiant: str | None = None, reconciliation=None) -> ResultatSilver:
        return _rejeter(repertoire_silver, identifiant, identifiant_bronze, horodatage, controles, strict,
                        message, env, reconciliation)

    if lot is None:
        return rejeter("Lot Bronze refusé : aucune transformation réalisée")

    try:
        resultat = transformer(lot)
    except Exception as erreur:  # noqa: BLE001 — un échec de transformation est un rejet tracé
        journal.exception("Échec des transformations")
        controles.append(ctl.ResultatControle("SIL-TRANSFORMATION", "Transformations exécutées", ctl.BLOQUANT,
                                              ctl.NON_CONFORME, f"{type(erreur).__name__} : {erreur}"))
        return rejeter("Échec des transformations")

    qualite, reconciliation = executer_controles(resultat, lot)
    controles += qualite
    sorties = {nom: serialiser_csv(resultat.tables[nom]) for nom in ORDRE_TABLES}

    intact = empreintes_repertoire(lot_bronze_dir) == empreintes_bronze_avant
    controles.append(ctl.ResultatControle("BRZ-INTACT", "Lot Bronze inchangé par Silver", ctl.BLOQUANT,
                                          ctl.CONFORME if intact else ctl.NON_CONFORME,
                                          f"{len(empreintes_bronze_avant)} fichiers du lot Bronze inchangés"
                                          if intact else "Le lot Bronze a changé pendant la construction"))
    _journaliser(qualite + controles[-1:])

    composantes = composantes_identite(lot)
    identifiant, empreinte = calculer_identite(composantes)
    journal.info("Identifiant Silver calculé : %s", identifiant)
    statut = ctl.determiner_statut(controles, strict)
    if statut == ctl.STATUT_REJETE:
        return rejeter("Contrôles qualité Silver en échec : aucun lot publié", identifiant, reconciliation)

    repertoire_lot = repertoire_silver / identifiant
    empreintes_sorties = {nom: calculer_sha256_octets(octets) for nom, octets in sorties.items()}
    if repertoire_lot.exists():
        candidat = construire_manifeste(identifiant=identifiant, empreinte=empreinte, composantes=composantes,
                                        statut=statut, horodatage=horodatage, lot=lot, tables=resultat.tables,
                                        sorties=sorties, environnement=env, reconciliation=reconciliation,
                                        controles=controles)
        defauts = _verifier_lot_existant(repertoire_lot, empreintes_sorties, candidat)
        if defauts:
            controles.append(ctl.ResultatControle(
                "SIL-LOT-EXISTANT", "Lot Silver existant identique aux sorties recalculées", ctl.BLOQUANT,
                ctl.NON_CONFORME, "Un lot de même identifiant existe avec un contenu différent : il n'est pas "
                "réécrit. Si les transformations ont changé, incrémenter VERSION_TRANSFORMATIONS ou "
                "VERSION_SCHEMAS. Défauts : " + " ; ".join(defauts[:8]), observe=defauts))
            _journaliser(controles[-1:])
            return rejeter("Lot Silver existant différent : rien n'est écrasé", identifiant, reconciliation)
        journal.info("Lot %s déjà présent et identique : aucune réécriture", identifiant)
        manifeste = lire_json(repertoire_lot / NOM_MANIFESTE)
        code_identique = manifeste.get("versions", {}).get("empreinte_code_silver") == \
            candidat["versions"]["empreinte_code_silver"]
        controles.append(ctl.ResultatControle(
            "SIL-CODE-MODIFIE", "Code Silver identique à celui qui a créé le lot", ctl.INFO,
            ctl.CONFORME if code_identique else ctl.NON_CONFORME,
            "Code identique" if code_identique else "Le code Silver a changé depuis la création du lot, sans "
            "effet sur les sorties ni sur les métadonnées déterministes : lot réutilisé (vérifier qu'aucune "
            "version n'aurait dû être incrémentée)"))
        _journaliser(controles[-1:])
        _registre(repertoire_silver, {"horodatage_execution_utc": horodatage, "identifiant_silver": identifiant,
                                      "lot_bronze": identifiant_bronze, "issue": ISSUE_DEJA_PRESENT,
                                      "statut": manifeste.get("statut_final"),
                                      "commit": env["git"].get("commit"), "etat_git": env["git"].get("etat")})
        return ResultatSilver(ISSUE_DEJA_PRESENT, manifeste.get("statut_final"), identifiant, repertoire_lot,
                              repertoire_lot / NOM_RAPPORT, lire_json(repertoire_lot / NOM_RAPPORT), manifeste,
                              controles)

    temporaire = repertoire_silver / f"{PREFIXE_TEMPORAIRE}{identifiant}_{uuid.uuid4().hex[:8]}"
    try:
        for nom in ORDRE_TABLES:
            chemin = temporaire / TABLES[nom].categorie / f"{nom}.csv"
            chemin.parent.mkdir(parents=True, exist_ok=True)
            chemin.write_bytes(sorties[nom])
        relus = {nom: calculer_sha256(temporaire / TABLES[nom].categorie / f"{nom}.csv") for nom in ORDRE_TABLES}
        ecrits_ok = relus == empreintes_sorties
        controles.append(ctl.ResultatControle("SIL-ECRITURE", "Sorties écrites et relues à l'identique",
                                              ctl.BLOQUANT, ctl.CONFORME if ecrits_ok else ctl.NON_CONFORME,
                                              f"{len(relus)} tables écrites et vérifiées" if ecrits_ok
                                              else "Écart entre sorties calculées et écrites"))
        if not ecrits_ok:
            supprimer_arborescence(temporaire)
            return rejeter("Échec d'écriture des sorties", identifiant, reconciliation)

        message = ("Lot Silver créé" if statut == ctl.STATUT_VALIDE
                   else "Lot Silver créé avec réserves : contrôles majeurs en échec, revue nécessaire avant Gold")
        manifeste = construire_manifeste(identifiant=identifiant, empreinte=empreinte, composantes=composantes,
                                         statut=statut, horodatage=horodatage, lot=lot, tables=resultat.tables,
                                         sorties=sorties, environnement=env, reconciliation=reconciliation,
                                         controles=controles)
        ecrire_json(temporaire / NOM_MANIFESTE, manifeste)
        relu = lire_json(temporaire / NOM_MANIFESTE)
        complet = (relu.get("identifiant_silver") == identifiant and len(relu.get("sorties", [])) == len(ORDRE_TABLES)
                   and relu.get("lot_bronze", {}).get("identifiant") == identifiant_bronze)
        controles.append(ctl.ResultatControle("SIL-MANIFESTE", "Manifeste écrit, relu et complet", ctl.BLOQUANT,
                                              ctl.CONFORME if complet else ctl.NON_CONFORME,
                                              "Manifeste complet" if complet else "Manifeste incomplet"))
        if not complet:
            supprimer_arborescence(temporaire)
            return rejeter("Manifeste Silver incomplet", identifiant, reconciliation)
        rapport = construire_rapport_qualite(identifiant=identifiant, statut=statut, horodatage=horodatage,
                                             controles=controles, strict=strict, issue=ISSUE_CREE, message=message,
                                             lot_bronze=identifiant_bronze, reconciliation=reconciliation)
        ecrire_json(temporaire / NOM_RAPPORT, rapport)
        for fichier in temporaire.rglob("*"):
            if fichier.is_file():
                fichier.chmod(stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
        os.rename(temporaire, repertoire_lot)
    except Exception as erreur:  # noqa: BLE001
        journal.exception("Incident pendant la création du lot Silver")
        controles.append(ctl.ResultatControle("SIL-FINALISATION", "Création et finalisation du lot",
                                              ctl.BLOQUANT, ctl.NON_CONFORME, f"{type(erreur).__name__} : {erreur}"))
        supprimer_arborescence(temporaire)
        return rejeter("Incident pendant la création du lot Silver : rien n'est publié", identifiant,
                       reconciliation)

    journal.info("Lot %s créé (%s) : %s", identifiant, statut, repertoire_lot)
    _registre(repertoire_silver, {"horodatage_execution_utc": horodatage, "identifiant_silver": identifiant,
                                  "lot_bronze": identifiant_bronze, "issue": ISSUE_CREE, "statut": statut,
                                  "commit": env["git"].get("commit"), "etat_git": env["git"].get("etat")})
    return ResultatSilver(ISSUE_CREE, statut, identifiant, repertoire_lot, repertoire_lot / NOM_RAPPORT, rapport,
                          manifeste, controles)


# Parties du manifeste qui ne dépendent que des données, des versions et du code (pas de l'exécution).
# Toute différence sur un lot de même identifiant signale une modification non versionnée.
CLES_MANIFESTE_DETERMINISTES = ("version_schema_manifeste", "empreinte_identite", "lot_bronze", "entrees", "sorties",
                                "format_stockage", "schemas", "reconciliation", "regles_appliquees",
                                "configuration_regles")


def _normaliser_json(valeur: Any) -> Any:
    """Forme JSON (tuples → listes) pour comparer un manifeste en mémoire à un manifeste relu."""
    return json.loads(json.dumps(valeur, ensure_ascii=False))


def _verifier_lot_existant(repertoire_lot: Path, empreintes_sorties: dict[str, str],
                           candidat: dict[str, Any] | None = None) -> list[str]:
    """Défauts d'un lot Silver existant par rapport aux sorties et au manifeste recalculés (vide si identique)."""
    try:
        manifeste = lire_json(repertoire_lot / NOM_MANIFESTE)
    except (OSError, ValueError) as erreur:
        return [f"manifeste illisible : {erreur}"]
    defauts = []
    if candidat is not None:
        candidat = _normaliser_json(candidat)
        for cle in CLES_MANIFESTE_DETERMINISTES:
            if manifeste.get(cle) != candidat.get(cle):
                defauts.append(f"manifeste : « {cle} » diffère (métadonnée ou schéma modifié sans nouvelle version)")
    declarees = {s["table"]: s for s in manifeste.get("sorties", [])}
    for nom, empreinte in empreintes_sorties.items():
        sortie = declarees.get(nom)
        if sortie is None:
            defauts.append(f"{nom} absente du manifeste")
            continue
        if sortie["sha256"] != empreinte:
            defauts.append(f"{nom} : sortie recalculée différente du lot existant")
        fichier = repertoire_lot / sortie["chemin"]
        if not fichier.is_file() or calculer_sha256(fichier) != sortie["sha256"]:
            defauts.append(f"{nom} : fichier absent ou altéré")
    if not (repertoire_lot / NOM_RAPPORT).is_file():
        defauts.append("quality_report.json absent")
    return defauts


def _rejeter(repertoire_silver: Path, identifiant: str | None, identifiant_bronze: str, horodatage: str,
             controles: list[ctl.ResultatControle], strict: bool, message: str, env: dict,
             reconciliation) -> ResultatSilver:
    rapport = construire_rapport_qualite(identifiant=identifiant, statut=ctl.STATUT_REJETE, horodatage=horodatage,
                                         controles=controles, strict=strict, issue=ISSUE_REJETE, message=message,
                                         lot_bronze=identifiant_bronze, reconciliation=reconciliation)
    rapport["environnement"] = env
    dossier = repertoire_silver / REPERTOIRE_ECHECS
    nom = f"echec_{horodatage.replace(':', '').replace('-', '')}_{identifiant or 'sans_identifiant'}_{uuid.uuid4().hex[:6]}.json"
    chemin: Path | None = dossier / nom
    try:
        dossier.mkdir(parents=True, exist_ok=True)
        ecrire_json(chemin, rapport)
    except OSError:
        journal.exception("Rapport d'échec Silver impossible à écrire")
        chemin = None
    journal.error("Silver REJETÉ : %s. Rapport : %s", message, chemin)
    try:
        _registre(repertoire_silver, {"horodatage_execution_utc": horodatage, "identifiant_silver": identifiant,
                                      "lot_bronze": identifiant_bronze, "issue": ISSUE_REJETE,
                                      "statut": ctl.STATUT_REJETE,
                                      "rapport_echec": f"{REPERTOIRE_ECHECS}/{chemin.name}" if chemin else None,
                                      "commit": env["git"].get("commit"), "etat_git": env["git"].get("etat")})
    except OSError:
        journal.exception("Registre Silver impossible à compléter")
    return ResultatSilver(ISSUE_REJETE, ctl.STATUT_REJETE, identifiant, None, chemin, rapport, None, controles)
