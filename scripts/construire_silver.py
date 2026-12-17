"""Point d'entrée Silver : ``uv run python scripts/construire_silver.py --lot-bronze <lot_…> [--strict]``.

Comme pour Bronze, ``src/`` est ajouté au chemin d'import (``package = false``),
puis l'exécution est déléguée à ``ctb.silver.__main__``. Aucune logique ici.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ctb.silver.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
