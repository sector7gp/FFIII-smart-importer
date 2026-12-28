"""Payoneer: movimientos de una moneda en CSV, en cualquiera de los dos reportes que ofrece."""

import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal

from ff3imp.lectores import banco
from ff3imp.lectores.base import ErrorLectura
from ff3imp.modelo import LotePorFuente, MovimientoCrudo, Saldo

# En minúsculas: los dos reportes escriben distinto las mismas columnas.
_TRANSACTION = (
    "currency,payout method,transaction date,transaction time,time zone,"
    "credit amount,debit amount,status,running balance,description"
)
_MONTHLY = (
    "transaction date,transaction time,time zone,transaction id,description,"
    "credit amount,debit amount,currency,transfer amount,transfer amount currency,status,"
    "running balance,additional description,store name,source,target,reference id"
)
# Mes primero en los dos: 12-02-2026 y 12/02/2026 son el 2 de diciembre.
_FECHAS = {_TRANSACTION: "%m-%d-%Y", _MONTHLY: "%m/%d/%Y"}
_UTC = {"UTC", "GMT"}
_IMPORTE = re.compile(r"-?(\d+|\d{1,3}(,\d{3})+)(\.\d{1,2})?")


class PayoneerCsv:
    formato = "payoneer_csv"

    def reconoce(self, contenido: str) -> bool:
        return _encabezado(contenido) in (_TRANSACTION, _MONTHLY)

    def identidad(self, contenido: str) -> str:
        return ""  # no dice de qué cuenta es

    def leer(self, contenido: str, archivo: str, anio: int | None = None) -> LotePorFuente:
        encabezado = _encabezado(contenido)
        columnas = encabezado.split(",")
        movimientos, saldos = [], []
        for celdas in list(csv.reader(io.StringIO(contenido.strip(), newline="")))[1:]:
            if not celdas:
                continue
            if len(celdas) != len(columnas):
                raise ErrorLectura("El archivo tiene una fila incompleta.")
            fila = dict(zip(columnas, celdas, strict=True))
            if fila["status"].strip().lower() != "completed":
                continue  # si igual movió el saldo, el control no cierra y se rechaza
            if fila["currency"].strip() != "USD":
                raise ErrorLectura("El archivo tiene movimientos en una moneda que no es USD.")
            if encabezado == _MONTHLY and fila["time zone"].strip().upper() not in _UTC:
                # Con otra zona, el mismo movimiento tendría otra fecha en cada reporte.
                raise ErrorLectura("El archivo tiene fechas en una zona horaria que no es UTC.")
            movimientos.append(
                MovimientoCrudo(
                    fecha=_fecha(fila["transaction date"], _FECHAS[encabezado]),
                    descripcion=banco.descripcion(fila["description"]),
                    importe=_neto(fila["credit amount"], fila["debit amount"]),
                    moneda="USD",
                )
            )
            saldos.append(_importe(fila["running balance"]))
        if not movimientos:
            raise ErrorLectura("El archivo no tiene movimientos completados.")
        if encabezado == _MONTHLY and len({(m.fecha.year, m.fecha.month) for m in movimientos}) > 1:
            # Es de un solo mes: si no, las fechas no vienen con el mes primero.
            raise ErrorLectura("El reporte mensual tiene fechas de más de un mes.")
        if encabezado == _TRANSACTION or not _encadena(movimientos, saldos):
            movimientos.reverse()  # del más nuevo al más viejo
            saldos.reverse()
        # El saldo de cada fila es el posterior al movimiento.
        control = Saldo(anterior=saldos[0] - movimientos[0].importe, actual=saldos[-1])
        return banco.lote(self.formato, archivo, "USD", control, movimientos)


def _encabezado(contenido: str) -> str:
    primera = contenido.lstrip().partition("\n")[0]
    return primera.strip().replace('"', "").lower()


def _encadena(movimientos: list[MovimientoCrudo], saldos: list[Decimal]) -> bool:
    """Si están del más viejo al más nuevo: cada saldo sale del anterior."""
    return all(
        previo + m.importe == saldo
        for previo, m, saldo in zip(saldos, movimientos[1:], saldos[1:], strict=False)
    )


def _neto(credito: str, debito: str) -> Decimal:
    if not credito.strip() and not debito.strip():
        raise ErrorLectura("El archivo tiene un movimiento sin importe.")
    return abs(_importe(credito or "0")) - abs(_importe(debito or "0"))


def _fecha(celda: str, formato: str) -> date:
    try:
        return datetime.strptime(celda.strip(), formato).date()
    except ValueError:
        raise ErrorLectura("El archivo tiene una fecha inválida.") from None


def _importe(celda: str) -> Decimal:
    """1,234.56  -1234.5  0"""
    texto = celda.strip()
    if not _IMPORTE.fullmatch(texto):
        raise ErrorLectura("El archivo tiene un importe que no se reconoce.")
    return Decimal(texto.replace(",", ""))
