"""Couche Silver du CTB : données typées, normalisées et relationnellement cohérentes.

Organisation du sous-paquet :

- ``config``          : versions (transformations, schémas) et configuration des règles ;
- ``schemas``         : schémas des 11 tables, sérialisation CSV et relecture typée ;
- ``lecture``         : validation et lecture d'un lot Bronze (SE-01, SE-02, RV-01) ;
- ``regles``          : règles de normalisation (fonctions pures) ;
- ``transformations`` : construction des tables ;
- ``controles``       : contrôles qualité et réconciliation Bronze → Silver ;
- ``manifeste``       : identité du lot, manifeste et rapport qualité ;
- ``pipeline``        : orchestration (validation, idempotence, finalisation atomique) ;
- ``__main__``        : interface en ligne de commande.

Silver ne construit ni exemples d'apprentissage, ni labels, ni encodage ML.
"""

from .config import VERSION_SCHEMAS, VERSION_TRANSFORMATIONS
from .pipeline import ISSUE_CREE, ISSUE_DEJA_PRESENT, ISSUE_REJETE, ResultatSilver, construire_silver
from .schemas import ORDRE_TABLES, TABLES, lire_table_silver

__all__ = ["ISSUE_CREE", "ISSUE_DEJA_PRESENT", "ISSUE_REJETE", "ORDRE_TABLES", "TABLES", "VERSION_SCHEMAS",
           "VERSION_TRANSFORMATIONS", "ResultatSilver", "construire_silver", "lire_table_silver"]
