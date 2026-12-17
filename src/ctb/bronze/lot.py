"""Identification des lots Bronze par le contenu des sources.

L'identité d'un lot ne dépend **que des octets des sources** et de leur chemin
relatif : ni de la date d'exécution, ni de la machine, ni du code d'ingestion.

- mêmes sources (mêmes chemins, mêmes octets) → même identifiant → pas de nouveau lot ;
- un seul octet modifié, un fichier renommé, ajouté ou retiré → nouvel identifiant.

Méthode (version ``METHODE_IDENTIFIANT``) :

1. pour chaque source, la ligne ``<chemin_relatif>\\t<sha256>`` ;
2. lignes triées par chemin relatif, jointes par ``\\n`` (UTF-8) ;
3. SHA-256 de ce texte = **empreinte de contenu du lot** (64 caractères) ;
4. identifiant lisible = ``lot_`` + 16 premiers caractères hexadécimaux (64 bits).

L'empreinte complète est conservée dans le manifeste ; l'identifiant court sert
de nom de répertoire. Une collision sur 64 bits est négligeable à l'échelle du
projet, et serait de toute façon détectée : un lot existant n'est réutilisé que
si son empreinte complète est identique.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable

METHODE_IDENTIFIANT = "sha256(lignes triées « chemin_relatif\\tsha256 ») — v1"
PREFIXE_LOT = "lot_"
LONGUEUR_IDENTIFIANT = 16


def calculer_empreinte_contenu(empreintes: Iterable[tuple[str, str]]) -> str:
    """Empreinte SHA-256 de l'ensemble (chemin relatif, empreinte du fichier)."""
    couples = sorted(empreintes)
    chemins = [chemin for chemin, _ in couples]
    if len(chemins) != len(set(chemins)):
        raise ValueError("Chemin relatif en double dans la liste des sources")
    texte = "\n".join(f"{chemin}\t{sha256}" for chemin, sha256 in couples)
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


def identifiant_depuis_empreinte(empreinte_contenu: str) -> str:
    """Identifiant lisible du lot : ``lot_`` + 16 caractères hexadécimaux."""
    return PREFIXE_LOT + empreinte_contenu[:LONGUEUR_IDENTIFIANT]
