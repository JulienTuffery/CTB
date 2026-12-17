"""Couche Bronze du CTB : copie fidèle, contrôlée et traçable des sources.

Organisation du sous-paquet :

- ``catalogue``   : déclaration des 19 sources attendues et des références fournies ;
- ``controles``   : mesures des fichiers et contrôles (gravités, résultats, statut) ;
- ``lot``         : identifiant de lot dérivé du contenu ;
- ``provenance``  : environnement d'exécution observé (Python, uv, uv.lock, Git) ;
- ``manifeste``   : construction, écriture et validation du manifeste et du rapport ;
- ``ingestion``   : orchestration (copie temporaire, vérification, finalisation atomique) ;
- ``__main__``    : interface en ligne de commande.

Aucune transformation métier n'est réalisée en Bronze.
"""

from .catalogue import CATALOGUE_CTB, SourceAttendue
from .controles import STATUT_REJETE, STATUT_VALIDE, STATUT_VALIDE_AVEC_RESERVES
from .ingestion import (
    ISSUE_CREE,
    ISSUE_DEJA_PRESENT,
    ISSUE_REJETE,
    ResultatIngestion,
    ingerer_bronze,
    verifier_lot_existant,
)
from .lot import calculer_empreinte_contenu, identifiant_depuis_empreinte
from .manifeste import NOM_MANIFESTE, NOM_RAPPORT, lire_json

__all__ = [
    "CATALOGUE_CTB", "ISSUE_CREE", "ISSUE_DEJA_PRESENT", "ISSUE_REJETE", "NOM_MANIFESTE", "NOM_RAPPORT",
    "STATUT_REJETE", "STATUT_VALIDE", "STATUT_VALIDE_AVEC_RESERVES", "ResultatIngestion", "SourceAttendue",
    "calculer_empreinte_contenu", "identifiant_depuis_empreinte", "ingerer_bronze", "lire_json",
    "verifier_lot_existant",
]
