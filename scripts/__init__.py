"""Scripts de mantenimiento (python -m scripts.<nombre>).

Añade src/ a la ruta de Python para poder importar `carpinteria` también fuera de
Docker (en la imagen ya lo hace PYTHONPATH=/app/src).
"""

import sys
from pathlib import Path

_SRC = str(Path(__file__).resolve().parents[1] / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)
