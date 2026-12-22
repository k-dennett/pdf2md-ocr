"""Resultados de la comparación de dos lecturas de la misma página."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Difference:
    """Valores tal como los leyó cada fuente. Una cadena vacía indica ausencia."""

    kind: str
    primary: str
    reference: str
    context: str = ""
