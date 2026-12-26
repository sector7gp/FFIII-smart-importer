"""Identificador estable de cada movimiento, para no cargarlo dos veces (PLAN.md §7)."""

import hashlib
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable

from ff3imp.modelo import MovimientoCrudo

_PREFIJO_IMPORTACION = re.compile(r"^\d{1,2}-\s*")
_CUOTA = re.compile(r"\b(?:CUOTA\s*|C\.\s*)\d\d/\d\d\b")


def descripcion_normalizada(descripcion: str) -> str:
    """Descripción comparable entre importaciones: sin prefijos, cuota, acentos ni mayúsculas."""
    sin_acentos = unicodedata.normalize("NFKD", descripcion).encode("ascii", "ignore").decode()
    texto = _PREFIJO_IMPORTACION.sub("", sin_acentos.upper().strip())
    return " ".join(_CUOTA.sub(" ", texto).split())


def external_ids(usuario: str, cuenta: str, movimientos: Iterable[MovimientoCrudo]) -> list[str]:
    """Un id por movimiento, en el mismo orden.

    Los que son idénticos dentro del extracto se distinguen por su orden de aparición. La cuota
    es parte del id: todas las cuotas de una compra traen la misma fecha, importe y comprobante.
    """
    vistos: Counter[str] = Counter()
    ids = []
    for m in movimientos:
        clave = "|".join(
            (
                usuario,
                cuenta,
                m.fecha.isoformat(),
                m.comprobante or "",
                f"{m.importe:.2f}",
                m.moneda,
                descripcion_normalizada(m.descripcion),
                m.cuota or "",
            )
        )
        vistos[clave] += 1
        ids.append(hashlib.sha1(f"{clave}|{vistos[clave]}".encode()).hexdigest())
    return ids
