"""Lo común a los extractos de cuentas bancarias y billeteras."""

import re
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal

from ff3imp.lectores.base import ErrorLectura, a_decimal
from ff3imp.modelo import LotePorFuente, Moneda, MovimientoCrudo, Saldo

# El Galicia escribe los saldos sin separador de miles y sin el último cero: 39603,9
_IMPORTE = re.compile(r"-?([\d.]+,\d\d|\d+(,\d)?)")


def importe(celda: str) -> Decimal:
    """1.234,56  $ -1.234,56  1234,56"""
    texto = re.sub(r"^(\$|U\$S|USD)\s*", "", celda.strip())
    if not _IMPORTE.fullmatch(texto):
        raise ErrorLectura("El archivo tiene un importe que no se reconoce.")
    return a_decimal(texto)


def fecha(celda: str) -> date:
    """23/12/2026  23-12-2026"""
    try:
        return datetime.strptime(celda.strip().replace("-", "/"), "%d/%m/%Y").date()
    except ValueError:
        raise ErrorLectura("El archivo tiene una fecha inválida.") from None


def descripcion(celda: str) -> str:
    return " ".join(celda.split())


def lote(
    fuente: str,
    archivo: str,
    moneda: Moneda,
    saldo: Saldo,
    movimientos: Sequence[MovimientoCrudo],
) -> LotePorFuente:
    if not movimientos:
        raise ErrorLectura("El archivo no tiene movimientos.")
    return LotePorFuente(
        fuente=fuente,
        archivo=archivo,
        es_tarjeta=False,
        saldos={moneda: saldo},
        movimientos=[m for m in movimientos if m.importe],
    )
