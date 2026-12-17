"""Interface en ligne de commande de la construction Silver.

Usage (depuis la racine du projet) :

    uv run python scripts/construire_silver.py --lot-bronze lot_b326805bebd8d8fd
    uv run python scripts/construire_silver.py --lot-bronze <id> --strict

Code retour : 0 si le lot Silver est créé ou déjà présent, 1 s'il est rejeté.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ctb.bronze.__main__ import configurer_journal, trouver_racine_projet

from .pipeline import construire_silver


def main(arguments: list[str] | None = None) -> int:
    racine = trouver_racine_projet(Path.cwd().resolve())
    analyseur = argparse.ArgumentParser(description="Construction Silver du projet CTB")
    analyseur.add_argument("--lot-bronze", required=True, help="identifiant du lot Bronze source (lot_…)")
    analyseur.add_argument("--bronze", type=Path, default=racine / "datas" / "bronze",
                           help="répertoire des lots Bronze (défaut : datas/bronze/)")
    analyseur.add_argument("--silver", type=Path, default=racine / "datas" / "silver",
                           help="répertoire des lots Silver (défaut : datas/silver/)")
    analyseur.add_argument("--fiche-validation", type=Path, default=None,
                           help="fiche de validation humaine d'un lot Bronze VALIDE_AVEC_RESERVES "
                                "(défaut : docs/validations/<lot>.md)")
    analyseur.add_argument("--strict", action="store_true", help="rejeter le lot si un contrôle majeur échoue")
    options = analyseur.parse_args(arguments)
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(errors="replace")
    configurer_journal()

    resultat = construire_silver(options.bronze, options.lot_bronze, options.silver, racine_projet=racine,
                                 strict=options.strict, fiche_validation=options.fiche_validation)
    print()
    print(f"Issue            : {resultat.issue}")
    print(f"Statut           : {resultat.statut}")
    print(f"Identifiant      : {resultat.identifiant}")
    print(f"Lot Bronze       : {options.lot_bronze}")
    print(f"Répertoire       : {resultat.repertoire_lot}")
    print(f"Rapport qualité  : {resultat.chemin_rapport}")
    for gravite, compteurs in resultat.rapport.get("synthese_par_gravite", {}).items():
        print(f"  {gravite:<12} : {compteurs['executes']:>3} exécutés, "
              f"{compteurs['non_conformes']:>2} non conformes, {compteurs['non_evalues']} non évalués")
    return 0 if resultat.est_valide else 1


if __name__ == "__main__":
    sys.exit(main())
