"""Garde-fous de confidentialité : aucune donnée métier ne doit être suivie par Git.

Ces tests interrogent Git (fichiers suivis ou indexés). Ils sont ignorés si
Git n'est pas disponible ou si le projet n'est pas un dépôt Git.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RACINE_PROJET = Path(__file__).resolve().parents[1]
EXTENSIONS_DONNEES = {".csv", ".tsv", ".parquet", ".feather", ".xlsx", ".xls", ".pkl", ".pickle",
                      ".joblib", ".onnx", ".sql", ".dump", ".zip", ".db", ".sqlite", ".npy", ".npz", ".h5"}
FICHIERS_AUTORISES_DANS_DATAS = {"datas/bronze/.gitkeep", "datas/silver/.gitkeep", "datas/gold/.gitkeep"}
MOTIF_IDENTIFIANT = re.compile(r"\b[BAPO]_[0-9a-f]{32}\b|Association [0-9a-f]{8}\b")


def fichiers_suivis_ou_indexes() -> list[str]:
    """Fichiers suivis par Git ou ajoutés à l'index (chemins relatifs, séparateur /)."""
    if shutil.which("git") is None:
        pytest.skip("Git indisponible")
    resultat = subprocess.run(["git", "ls-files", "--cached"], cwd=RACINE_PROJET,
                              capture_output=True, text=True, encoding="utf-8")
    if resultat.returncode != 0:
        pytest.skip("Le projet n'est pas un dépôt Git")
    return [ligne for ligne in resultat.stdout.splitlines() if ligne]


def test_aucun_fichier_de_donnees_suivi() -> None:
    """Aucun fichier au format de données ne doit être suivi."""
    suivis = fichiers_suivis_ou_indexes()
    interdits = [f for f in suivis if Path(f).suffix.lower() in EXTENSIONS_DONNEES]
    assert not interdits, f"Fichiers de données suivis par Git : {interdits}"


def test_seuls_les_gitkeep_suivis_dans_datas() -> None:
    """Dans datas/, seuls les .gitkeep des couches Bronze/Silver/Gold sont versionnés."""
    suivis = fichiers_suivis_ou_indexes()
    dans_datas = {f for f in suivis if f.startswith("datas/")}
    assert dans_datas <= FICHIERS_AUTORISES_DANS_DATAS, f"Fichiers inattendus : {dans_datas - FICHIERS_AUTORISES_DANS_DATAS}"


def test_notebooks_suivis_sans_sorties() -> None:
    """Les notebooks versionnés ne contiennent aucune sortie d'exécution."""
    suivis = fichiers_suivis_ou_indexes()
    for chemin in [f for f in suivis if f.endswith(".ipynb")]:
        notebook = json.loads((RACINE_PROJET / chemin).read_text(encoding="utf-8"))
        cellules_avec_sortie = [i for i, c in enumerate(notebook["cells"])
                                if c.get("cell_type") == "code" and c.get("outputs")]
        assert not cellules_avec_sortie, f"{chemin} : sorties présentes (cellules {cellules_avec_sortie[:5]}…)"


def test_aucun_identifiant_pseudonymise_dans_les_textes_suivis() -> None:
    """Aucun identifiant pseudonymisé (B_/A_/P_/O_ + 32 hexa) ni alias d'association dans les fichiers texte."""
    suivis = fichiers_suivis_ou_indexes()
    fichiers_texte = [f for f in suivis if Path(f).suffix in {".md", ".py", ".ipynb", ".toml", ".txt", ".json"}]
    trouves = [f for f in fichiers_texte
               if MOTIF_IDENTIFIANT.search((RACINE_PROJET / f).read_text(encoding="utf-8", errors="ignore"))]
    assert not trouves, f"Identifiants pseudonymisés trouvés dans : {trouves}"
