"""Tests de fumée de l'étape 01 : environnement et intégrité des sources.

Ces tests ne réalisent aucune analyse des données : ils vérifient seulement
que les bibliothèques s'importent et que les six fichiers sources existent.
"""

from pathlib import Path

import pytest

RACINE_PROJET = Path(__file__).resolve().parents[1]
REPERTOIRE_DONNEES = RACINE_PROJET / "datas"

FICHIERS_SOURCES = [
    "benevoles.csv",
    "associations.csv",
    "postes.csv",
    "orientations.csv",
    "01_CTB_cas_usage.md",
    "02_Consignes_feuille_de_route_ML.md",
]


@pytest.mark.parametrize(
    "nom_module",
    ["pandas", "numpy", "matplotlib", "seaborn", "sklearn", "ctb"],
)
def test_import_des_bibliotheques(nom_module: str) -> None:
    """Chaque dépendance initiale doit pouvoir être importée."""
    __import__(nom_module)


@pytest.mark.parametrize("nom_fichier", FICHIERS_SOURCES)
def test_presence_des_fichiers_sources(nom_fichier: str) -> None:
    """Les fichiers sources restent à leur emplacement d'origine dans datas/."""
    chemin_fichier = REPERTOIRE_DONNEES / nom_fichier
    assert chemin_fichier.is_file(), f"Fichier source manquant : {chemin_fichier}"


@pytest.mark.parametrize("couche", ["bronze", "silver", "gold"])
def test_presence_des_couches_medallion(couche: str) -> None:
    """Les répertoires Bronze, Silver et Gold existent."""
    assert (REPERTOIRE_DONNEES / couche).is_dir()
