"""Point d'entrée de l'ingestion Bronze : ``uv run python scripts/ingerer_bronze.py [--strict]``.

Le projet est déclaré ``package = false`` dans pyproject.toml : le paquet ``ctb``
n'est pas installé dans l'environnement. Ce script ajoute ``src/`` au chemin
d'import, puis délègue à ``ctb.bronze.__main__``. Aucune logique ici.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ctb.bronze.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
