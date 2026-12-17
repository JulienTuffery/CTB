"""Fonctions d'intégrité de fichiers, réutilisables par toutes les couches (Bronze, Silver, Gold).

Ces fonctions lisent les fichiers en **lecture seule** et ne les modifient jamais.
Elles n'interprètent pas le contenu métier : elles mesurent des octets, des
lignes et des champs.
"""

from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass
from pathlib import Path

TAILLE_BLOC = 1024 * 1024
BOM_UTF8 = b"\xef\xbb\xbf"


def calculer_sha256(chemin: Path) -> str:
    """Empreinte SHA-256 (hexadécimale, minuscules) d'un fichier, lue par blocs."""
    empreinte = hashlib.sha256()
    with Path(chemin).open("rb") as fichier:
        for bloc in iter(lambda: fichier.read(TAILLE_BLOC), b""):
            empreinte.update(bloc)
    return empreinte.hexdigest()


def calculer_sha256_octets(contenu: bytes) -> str:
    """Empreinte SHA-256 d'une suite d'octets."""
    return hashlib.sha256(contenu).hexdigest()


@dataclass(frozen=True)
class StructureCsv:
    """Structure mesurée d'un CSV, sans interprétation métier.

    Attributs :
        en_tete : noms des colonnes de la première ligne, tels quels.
        nombre_lignes_donnees : nombre d'enregistrements hors en-tête (convention
            identique au champ « lignes » de verification.json).
        nombres_de_champs : ensemble des nombres de champs rencontrés par
            enregistrement (un seul élément si le fichier est rectangulaire).
        fins_de_ligne : « CRLF », « LF », « mixte » ou « aucune ».
        bom_utf8 : vrai si le fichier commence par un BOM UTF-8.
    """

    en_tete: tuple[str, ...]
    nombre_lignes_donnees: int
    nombres_de_champs: frozenset[int]
    fins_de_ligne: str
    bom_utf8: bool


def decrire_fins_de_ligne(contenu: bytes) -> str:
    """Type de fins de ligne observé dans un contenu binaire."""
    nb_crlf = contenu.count(b"\r\n")
    nb_lf_seul = contenu.count(b"\n") - nb_crlf
    if nb_crlf and nb_lf_seul:
        return "mixte"
    if nb_crlf:
        return "CRLF"
    if nb_lf_seul:
        return "LF"
    return "aucune"


def analyser_structure_csv(contenu: bytes, separateur: str = ",") -> StructureCsv:
    """Mesure la structure d'un CSV à partir de ses octets (UTF-8 attendu).

    Lève UnicodeDecodeError si le contenu n'est pas de l'UTF-8 valide.
    Le module csv gère les champs entre guillemets contenant un séparateur ou
    un retour à la ligne : on compte des **enregistrements**, pas des lignes
    physiques.
    """
    bom = contenu.startswith(BOM_UTF8)
    texte = contenu.decode("utf-8-sig")
    lecteur = csv.reader(io.StringIO(texte, newline=""), delimiter=separateur)
    en_tete: tuple[str, ...] = ()
    nombre_lignes = 0
    nombres_de_champs: set[int] = set()
    for position, enregistrement in enumerate(lecteur):
        if position == 0:
            en_tete = tuple(enregistrement)
            nombres_de_champs.add(len(enregistrement))
            continue
        if not enregistrement:  # ligne totalement vide (ex. fin de fichier) : ignorée
            continue
        nombre_lignes += 1
        nombres_de_champs.add(len(enregistrement))
    return StructureCsv(
        en_tete=en_tete,
        nombre_lignes_donnees=nombre_lignes,
        nombres_de_champs=frozenset(nombres_de_champs),
        fins_de_ligne=decrire_fins_de_ligne(contenu),
        bom_utf8=bom,
    )


def lire_csv_en_texte(chemin: Path, separateur: str = ",") -> list[dict[str, str]]:
    """Lit un CSV en liste de dictionnaires, **toutes les valeurs en texte**.

    Aucune conversion de type (les codes gardent leurs zéros initiaux), aucune
    valeur manquante devinée : une cellule vide reste une chaîne vide.
    Utilisé en Bronze uniquement pour **compter** (contrôles), jamais pour réécrire.
    """
    return lire_csv_en_texte_depuis_octets(Path(chemin).read_bytes(), separateur)


def lire_csv_en_texte_depuis_octets(contenu: bytes, separateur: str = ",") -> list[dict[str, str]]:
    """Même lecture que ``lire_csv_en_texte``, à partir d'octets déjà lus (et déjà hachés)."""
    texte = contenu.decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(texte, newline=""), delimiter=separateur))
