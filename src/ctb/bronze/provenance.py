"""Provenance technique d'une ingestion : Python, uv, uv.lock, Git.

Chaque information est **observée** au moment de l'exécution. Si elle ne peut
pas l'être (outil absent, hors dépôt Git), la valeur est ``None`` et la raison
est donnée : aucune valeur n'est inventée.
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from ctb.integrite import calculer_sha256


def _executer(commande: list[str], repertoire: Path | None = None) -> tuple[str | None, str | None]:
    """Exécute une commande ; renvoie (sortie, None) ou (None, raison de l'échec)."""
    try:
        resultat = subprocess.run(commande, cwd=repertoire, capture_output=True, text=True,
                                  encoding="utf-8", timeout=30, check=False)
    except (OSError, subprocess.SubprocessError) as erreur:
        return None, f"{type(erreur).__name__} : {erreur}"
    if resultat.returncode != 0:
        return None, (resultat.stderr or resultat.stdout).strip() or f"code retour {resultat.returncode}"
    return resultat.stdout.strip(), None


def version_uv() -> dict[str, Any]:
    """Version de uv : exécutable indiqué par la variable UV (posée par « uv run »), sinon le PATH."""
    executable = os.environ.get("UV") or shutil.which("uv")
    if not executable:
        return {"valeur": None, "raison": "exécutable uv introuvable"}
    sortie, erreur = _executer([executable, "--version"])
    return {"valeur": sortie, "raison": erreur}


def etat_git(racine_projet: Path | None) -> dict[str, Any]:
    """Commit, branche et état (propre / modifié) du dépôt Git du code d'ingestion.

    « modifié » signifie que des fichiers suivis ou non ignorés diffèrent du
    commit : le code réellement exécuté peut alors différer du commit indiqué.
    Les données (ignorées par .gitignore) n'entrent pas dans ce calcul.
    """
    if racine_projet is None:
        return {"commit": None, "branche": None, "etat": None, "raison": "racine du projet non fournie"}
    if shutil.which("git") is None:
        return {"commit": None, "branche": None, "etat": None, "raison": "git introuvable"}
    commit, erreur = _executer(["git", "rev-parse", "HEAD"], racine_projet)
    if commit is None:
        return {"commit": None, "branche": None, "etat": None, "raison": erreur}
    branche, _ = _executer(["git", "rev-parse", "--abbrev-ref", "HEAD"], racine_projet)
    statut, erreur_statut = _executer(["git", "status", "--porcelain"], racine_projet)
    fichiers_modifies = [ligne[3:] for ligne in (statut or "").splitlines() if ligne.strip()]
    return {
        "commit": commit,
        "branche": branche,
        "etat": None if statut is None else ("modifie" if fichiers_modifies else "propre"),
        "nombre_fichiers_modifies_ou_non_suivis": None if statut is None else len(fichiers_modifies),
        "raison": erreur_statut,
    }


def environnement(racine_projet: Path | None) -> dict[str, Any]:
    """Environnement d'exécution observé."""
    fichier_verrou = racine_projet / "uv.lock" if racine_projet else None
    if fichier_verrou is not None and fichier_verrou.is_file():
        verrou = {"chemin": "uv.lock", "sha256": calculer_sha256(fichier_verrou), "raison": None}
    else:
        verrou = {"chemin": "uv.lock", "sha256": None, "raison": "uv.lock introuvable"}
    return {
        "python": {"version": platform.python_version(), "implementation": platform.python_implementation(),
                   "executable_dans_venv": sys.prefix != sys.base_prefix},
        "uv": version_uv(),
        "uv_lock": verrou,
        "systeme": platform.system(),
        "git": etat_git(racine_projet),
    }
