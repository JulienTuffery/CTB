"""Validation et lecture d'un lot Bronze (règles SE-01, SE-02, RV-01).

Silver ne lit **jamais** les CSV de la racine de ``datas/`` : uniquement les
copies d'un lot Bronze identifié, après vérification de son manifeste, de son
statut et des empreintes de chaque fichier. Le lot Bronze n'est jamais modifié.
"""

from __future__ import annotations

import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from ctb.bronze import controles as ctl
from ctb.bronze.lot import calculer_empreinte_contenu, identifiant_depuis_empreinte
from ctb.integrite import calculer_sha256, calculer_sha256_octets

FICHIERS_METIER = ("benevoles.csv", "associations.csv", "postes.csv", "orientations.csv")
REFERENTIELS_UTILES = {  # nom de table Silver → fichier du lot Bronze
    "ref_types_poste": "parametres_ctb/types_poste.csv",
    "ref_modes_benevolat": "parametres_ctb/modes_benevolat.csv",
    "ref_domaines": "parametres_ctb/domaines.csv",
    "ref_types_public": "parametres_ctb/types_public.csv",
}
MANIFESTE_OFFICIEL = "parametres_ctb/verification.json"
FICHIERS_NECESSAIRES = (*FICHIERS_METIER, *REFERENTIELS_UTILES.values(), MANIFESTE_OFFICIEL)
REPERTOIRE_FICHES_VALIDATION = Path("docs") / "validations"
MOTIF_LIGNE_DECISION = re.compile(r"^\W*d[ée]cision\W*:\W*(.*)$", re.IGNORECASE | re.MULTILINE)
MOTIF_IDENTIFIANT_LOT = re.compile(r"\blot_[0-9a-f]{16}\b")


@dataclass
class LotBronze:
    """Lot Bronze validé, avec le contenu (octets) des fichiers nécessaires à Silver."""

    identifiant: str
    repertoire: Path
    manifeste: dict
    contenus: dict[str, bytes] = field(repr=False)
    validation_humaine: dict | None = None

    @property
    def empreinte_contenu(self) -> str:
        return self.manifeste["empreinte_contenu_lot"]["valeur"]

    @property
    def statut(self) -> str:
        return self.manifeste["statut_final"]

    def empreintes_entrees(self) -> dict[str, str]:
        return {chemin: calculer_sha256_octets(octets) for chemin, octets in sorted(self.contenus.items())}


def _controle(identifiant, libelle, conforme, message, fichier=None, observe=None, attendu=None,
              gravite=ctl.BLOQUANT) -> ctl.ResultatControle:
    return ctl.ResultatControle(identifiant, libelle, gravite, ctl.CONFORME if conforme else ctl.NON_CONFORME,
                                message, fichier, observe, attendu)


def empreintes_repertoire(repertoire: Path) -> dict[str, str]:
    """Empreintes de tous les fichiers d'un répertoire (pour prouver qu'il n'a pas changé)."""
    return {p.relative_to(repertoire).as_posix(): calculer_sha256(p)
            for p in sorted(Path(repertoire).rglob("*")) if p.is_file()}


def verifier_fiche_validation(chemin: Path, identifiant_lot: str) -> tuple[bool, str]:
    """Fiche de validation humaine d'un lot VALIDE_AVEC_RESERVES (docs/09 §11, SE-02).

    La fiche n'est acceptée que si, à la fois :

    - elle s'appelle ``<identifiant_lot>.md`` (pas de fiche réutilisée d'un autre lot) ;
    - elle cite l'identifiant du lot et **aucun autre** identifiant de lot ;
    - elle contient **une seule** ligne « Décision : … » ;
    - cette décision commence par « accepté » et ne mentionne pas « refus » (décision
      explicite, ni absente, ni contradictoire, ni modèle non rempli « accepté / refusé »).
    """
    if not chemin.is_file():
        return False, f"fiche de validation humaine absente : {chemin.as_posix()}"
    if chemin.name != f"{identifiant_lot}.md":
        return False, f"la fiche doit s'appeler {identifiant_lot}.md (reçu : {chemin.name})"
    texte = chemin.read_text(encoding="utf-8")
    cites = set(MOTIF_IDENTIFIANT_LOT.findall(texte))
    if identifiant_lot not in cites:
        return False, "la fiche ne cite pas l'identifiant du lot"
    if cites != {identifiant_lot}:
        return False, f"la fiche cite d'autres lots ({', '.join(sorted(cites - {identifiant_lot}))}) : ambiguë"
    decisions = [d.strip().lower() for d in MOTIF_LIGNE_DECISION.findall(texte)]
    if not decisions:
        return False, "la fiche ne contient aucune ligne « Décision : … »"
    if len(decisions) > 1:
        return False, f"la fiche contient {len(decisions)} lignes « Décision » : ambiguë"
    decision = decisions[0]
    if not decision.startswith("accept") or "refus" in decision:
        return False, f"décision non favorable ou ambiguë : « {decision} »"
    return True, "fiche de validation humaine présente et favorable"


def valider_lot_bronze(repertoire_bronze: Path, identifiant_lot: str, *, racine_projet: Path | None = None,
                       fiche_validation: Path | None = None
                       ) -> tuple[LotBronze | None, list[ctl.ResultatControle]]:
    """Vérifie un lot Bronze et charge les octets des fichiers nécessaires.

    Renvoie (lot, contrôles). ``lot`` vaut None si un contrôle bloquant échoue.
    """
    repertoire = Path(repertoire_bronze) / identifiant_lot
    controles: list[ctl.ResultatControle] = []

    existe = repertoire.is_dir()
    controles.append(_controle("BRZ-LOT-EXISTE", "Lot Bronze présent", existe,
                               "Présent" if existe else "Lot Bronze introuvable", identifiant_lot))
    if not existe:
        return None, controles

    try:
        manifeste = json.loads((repertoire / "manifest.json").read_text(encoding="utf-8"))
        lisible = manifeste.get("identifiant_lot") == identifiant_lot and isinstance(manifeste.get("fichiers"), list)
        message = "Manifeste lisible et cohérent avec le nom du lot" if lisible else \
            "Manifeste incohérent (identifiant ou liste des fichiers)"
    except (OSError, ValueError) as erreur:
        manifeste, lisible, message = None, False, f"Manifeste illisible : {erreur}"
    controles.append(_controle("BRZ-MANIFESTE", "Manifeste Bronze exploitable", lisible, message, "manifest.json"))
    if not lisible:
        return None, controles

    fichiers = {f["chemin_relatif"]: f for f in manifeste["fichiers"]}
    empreinte_declaree = manifeste.get("empreinte_contenu_lot", {}).get("valeur")
    try:
        recalculee = calculer_empreinte_contenu((c, f["observe"]["sha256"]) for c, f in fichiers.items())
    except (KeyError, ValueError):
        recalculee = None
    coherente = recalculee == empreinte_declaree and identifiant_depuis_empreinte(recalculee or "") == identifiant_lot
    controles.append(_controle("BRZ-EMPREINTE-CONTENU", "Empreinte de contenu cohérente avec le manifeste", coherente,
                               "Identifiant et empreinte de contenu cohérents" if coherente
                               else "Empreinte de contenu incohérente", "manifest.json", recalculee,
                               empreinte_declaree))

    statut = manifeste.get("statut_final")
    validation_humaine = None
    if statut == ctl.STATUT_VALIDE:
        controles.append(_controle("BRZ-STATUT", "Statut du lot acceptable", True, "Statut VALIDE", observe=statut))
    elif statut == ctl.STATUT_VALIDE_AVEC_RESERVES:
        chemin_fiche = fiche_validation or (
            (racine_projet / REPERTOIRE_FICHES_VALIDATION / f"{identifiant_lot}.md") if racine_projet else None)
        if chemin_fiche is None:
            accepte, raison = False, "aucune fiche de validation humaine fournie"
        else:
            accepte, raison = verifier_fiche_validation(Path(chemin_fiche), identifiant_lot)
        if accepte:
            validation_humaine = {"fiche": Path(chemin_fiche).name,
                                  "sha256": calculer_sha256(Path(chemin_fiche))}
        controles.append(_controle("BRZ-STATUT", "Statut du lot acceptable", accepte,
                                   f"VALIDE_AVEC_RESERVES : {raison}", observe=statut,
                                   attendu="VALIDE, ou VALIDE_AVEC_RESERVES avec validation humaine"))
    else:
        controles.append(_controle("BRZ-STATUT", "Statut du lot acceptable", False,
                                   f"Statut refusé : {statut}", observe=statut, attendu=ctl.STATUT_VALIDE))

    contenus: dict[str, bytes] = {}
    for chemin_relatif, description in sorted(fichiers.items()):
        copie = repertoire / description.get("chemin_dans_lot", "")
        attendu = description.get("observe", {}).get("sha256")
        if not copie.is_file():
            controles.append(_controle("BRZ-EMPREINTE-FICHIER", "Copie présente et conforme au manifeste", False,
                                       "Copie absente du lot", chemin_relatif))
            continue
        octets = copie.read_bytes()
        conforme = calculer_sha256_octets(octets) == attendu
        controles.append(_controle("BRZ-EMPREINTE-FICHIER", "Copie présente et conforme au manifeste", conforme,
                                   "Empreinte conforme au manifeste Bronze" if conforme
                                   else "Empreinte différente du manifeste Bronze (copie altérée)",
                                   chemin_relatif, calculer_sha256_octets(octets), attendu))
        if chemin_relatif in FICHIERS_NECESSAIRES and conforme:
            contenus[chemin_relatif] = octets

    manquants = [f for f in FICHIERS_NECESSAIRES if f not in fichiers]
    controles.append(_controle("BRZ-FICHIERS-NECESSAIRES", "Fichiers nécessaires à Silver décrits dans le lot",
                               not manquants, f"Manquants : {manquants}" if manquants
                               else f"{len(FICHIERS_NECESSAIRES)} fichiers nécessaires présents",
                               observe=manquants or None))

    # RV-01 : les référentiels utilisés sont conformes au manifeste officiel copié dans le lot.
    if MANIFESTE_OFFICIEL in contenus:
        tables_officielles = json.loads(contenus[MANIFESTE_OFFICIEL].decode("utf-8")).get("tables", {})
        for chemin in REFERENTIELS_UTILES.values():
            if chemin not in contenus:
                continue
            officiel = tables_officielles.get(Path(chemin).stem, {})
            lignes = lire_csv_bronze(contenus[chemin]).shape[0]
            conforme = (calculer_sha256_octets(contenus[chemin]) == officiel.get("sha256")
                        and lignes == officiel.get("lignes"))
            controles.append(_controle("RV-01", "Référentiel conforme à verification.json (empreinte, lignes)",
                                       conforme, "Conforme" if conforme else "Non conforme au manifeste officiel",
                                       chemin, lignes, officiel.get("lignes")))

    bloque = any(c.est_echec and c.gravite == ctl.BLOQUANT for c in controles)
    if bloque:
        return None, controles
    return LotBronze(identifiant_lot, repertoire, manifeste, contenus, validation_humaine), controles


def lire_csv_bronze(contenu: bytes) -> pd.DataFrame:
    """Lit un CSV du lot **entièrement en texte** : aucune conversion, aucun manquant deviné."""
    return pd.read_csv(io.BytesIO(contenu), dtype=str, keep_default_na=False, na_filter=False,
                       encoding="utf-8-sig")
