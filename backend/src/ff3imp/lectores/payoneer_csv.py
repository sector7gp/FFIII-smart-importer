"""Payoneer: reporte de transacciones por moneda en CSV, del más nuevo al más viejo."""

import csv
import re
from datetime import date, datetime
from decimal import Decimal

from ff3imp.lectores import banco
from ff3imp.lectores.base import ErrorLectura
from ff3imp.modelo import LotePorFuente, MovimientoCrudo, Saldo

_ENCABEZADO = (
    "Currency,Payout method,Transaction date,Transaction time,Time zone,"
    "Credit amount,Debit amount,Status,Running balance,Description"
)
_IMPORTE = re.compile(r"-?(\d+|\d{1,3}(,\d{3})+)(\.\d{1,2})?")


class PayoneerCsv:
    formato = "payoneer_csv"

    def reconoce(self, contenido: str) -> bool:
        return contenido.lstrip().startswith(_ENCABEZADO)

    def identidad(self, contenido: str) -> str:
        return ""  # no dice de qué cuenta es

    def leer(self, contenido: str, archivo: str, anio: int | None = None) -> LotePorFuente:
        movimientos, saldos = [], []
        for celdas in reversed(list(csv.reader(contenido.strip().splitlines()))[1:]):
            if not celdas:
                continue
            if len(celdas) != 10:
                raise ErrorLectura("El archivo tiene una fila incompleta.")
            moneda, _, dia, _, _, credito, debito, estado, saldo, concepto = celdas
            if estado.strip().lower() != "completed":
                continue  # si igual movió el saldo, el control no cierra y se rechaza
            if moneda.strip() != "USD":
                raise ErrorLectura("El archivo tiene movimientos en una moneda que no es USD.")
            movimientos.append(
                MovimientoCrudo(
                    fecha=_fecha(dia),
                    descripcion=banco.descripcion(concepto),
                    importe=abs(_importe(credito)) - abs(_importe(debito)),
                    moneda="USD",
                )
            )
            saldos.append(_importe(saldo))
        if not movimientos:
            raise ErrorLectura("El archivo no tiene movimientos completados.")
        # El saldo de cada fila es el posterior al movimiento.
        control = Saldo(anterior=saldos[0] - movimientos[0].importe, actual=saldos[-1])
        return banco.lote(self.formato, archivo, "USD", control, movimientos)


def _fecha(celda: str) -> date:
    """Mes primero, en UTC: 12-02-2026 es el 2 de diciembre."""
    try:
        return datetime.strptime(celda.strip(), "%m-%d-%Y").date()
    except ValueError:
        raise ErrorLectura("El archivo tiene una fecha inválida.") from None


def _importe(celda: str) -> Decimal:
    """1,234.56  -1234.5  0"""
    texto = celda.strip()
    if not _IMPORTE.fullmatch(texto):
        raise ErrorLectura("El archivo tiene un importe que no se reconoce.")
    return Decimal(texto.replace(",", ""))
