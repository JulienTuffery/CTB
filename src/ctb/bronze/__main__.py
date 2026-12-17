"""Interface en ligne de commande de l'ingestion Bronze.

Usage (depuis la racine du projet) :

    uv run python scripts/ingerer_bronze.py            # mode standard
    uv run python scripts/ingerer_bronze.py --strict   # un contrôle majeur rejette le lot

Code retour : 0 si le lot est créé ou déjà présent (VALIDE ou VALIDE_AVEC_RESERVES),
1 si l'ingestion est rejetée.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .ingestion import ingerer_bronze


def trouver_racine_projet(point_depart: Path) -> Path:
    """Remonte jusqu'au dossier contenant pyproject.toml et datas/."""
    for dossier in [point_depart, *point_depart.parents]:
        if (dossier / "pyproject.toml").is_file() and (dossier / "datas").is_dir():
            return dossier
    raise FileNotFoundError(f"Racine du projet CTB introuvable depuis {point_depart}")


def configurer_journal(niveau: int = logging.INFO) -> None:
    """Journalisation lisible en console."""
    logging.basicConfig(level=niveau, format="%(asctime)s | %(levelname)-7s | %(message)s",
                        datefmt="%H:%M:%S", force=True)


def main(arguments: list[str] | None = None) -> int:
    racine = trouver_racine_projet(Path.cwd().resolve())
    analyseur = argparse.ArgumentParser(description="Ingestion Bronze du projet CTB")
    analyseur.add_argument("--sources", type=Path, default=racine / "datas",
                           help="répertoire des sources (défaut : datas/)")
    analyseur.add_argument("--bronze", type=Path, default=racine / "datas" / "bronze",
                           help="répertoire des lots Bronze (défaut : datas/bronze/)")
    analyseur.add_argument("--strict", action="store_true",
                           help="rejeter le lot si un contrôle majeur échoue")
    options = analyseur.parse_args(arguments)
    # Console Windows : un caractère non affichable est remplacé au lieu de provoquer une erreur.
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(errors="replace")
    configurer_journal()

    resultat = ingerer_bronze(options.sources, options.bronze, racine_projet=racine, strict=options.strict)
    synthese = resultat.rapport.get("synthese_par_gravite", {})
    print()
    print(f"Issue          : {resultat.issue}")
    print(f"Statut du lot  : {resultat.statut}")
    print(f"Identifiant    : {resultat.identifiant_lot}")
    print(f"Répertoire     : {resultat.repertoire_lot}")
    print(f"Rapport        : {resultat.chemin_rapport}")
    for gravite, compteurs in synthese.items():
        print(f"  {gravite:<12} : {compteurs['executes']:>3} exécutés, "
              f"{compteurs['non_conformes']:>2} non conformes, {compteurs['non_evalues']} non évalués")
    return 0 if resultat.est_valide else 1


if __name__ == "__main__":
    sys.exit(main())
