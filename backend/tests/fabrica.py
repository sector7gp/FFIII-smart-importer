"""Constructores de datos ficticios para los tests."""

from datetime import date
from decimal import Decimal

from ff3imp.modelo import LotePorFuente, MovimientoCrudo, Periodo, Saldo


def crudo(importe="-100.00", **campos) -> MovimientoCrudo:
    base = {
        "fecha": date(2026, 11, 25),
        "descripcion": "COMERCIO EJEMPLO",
        "importe": Decimal(importe) if isinstance(importe, str) else importe,
        "moneda": "ARS",
        "comprobante": "123456",
        "tarjeta": "1234",
    }
    return MovimientoCrudo(**base | campos)


def lote(*movimientos, saldos=None, **campos) -> LotePorFuente:
    """Lote de tarjeta. `saldos`: moneda → (anterior, actual)."""
    base = {
        "fuente": "visa_galicia_v2",
        "archivo": "resumen.pdf",
        "es_tarjeta": True,
        "periodo": Periodo(cierre_anterior=date(2026, 11, 19), cierre_actual=date(2026, 12, 17)),
        "saldos": {
            moneda: Saldo(anterior=Decimal(anterior), actual=Decimal(actual))
            for moneda, (anterior, actual) in (saldos or {}).items()
        },
        "movimientos": list(movimientos),
    }
    return LotePorFuente(**base | campos)
