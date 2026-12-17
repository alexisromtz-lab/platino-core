"""platino_core - nucleo determinista de memoria causal.

Namespace explicito del paquete (H2a). Sin re-exportaciones a proposito:
la doctrina del objeto prohibe la fusion de simbolos entre modulos
(ver guards.py: import del MODULO, jamas de sus simbolos).

Modulos: types, bounds, guards, engine, adapters, persistence.
Import absoluto: from platino_core.types import Marcado
"""

# HUELLA-CORE-VERSION-UNICA-FUENTE-20261024
# Fuente unica de verdad: version declarada en pyproject.toml (PEP 621),
# leida en runtime desde la metadata distribuida (PEP 566).
from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("platino-core")
except PackageNotFoundError:
    # Arbol de fuentes sin metadata instalada (editable sin build / sdist crudo).
    # HUELLA-CORE-FALLBACK-013-20261024
    __version__ = "0.1.3"

__all__ = ["__version__"]
