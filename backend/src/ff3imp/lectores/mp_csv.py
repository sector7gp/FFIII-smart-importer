"""Mercado Pago: resumen de cuenta en CSV, del más viejo al más nuevo."""

import csv

from ff3imp.lectores import banco
from ff3imp.lectores.base import ErrorLectura
from ff3imp.modelo import LotePorFuente, MovimientoCrudo, Saldo

_SALDOS = "INITIAL_BALANCE;CREDITS;DEBITS;FINAL_BALANCE"
_COLUMNAS = [
    "RELEASE_DATE",
    "TRANSACTION_TYPE",
    "REFERENCE_ID",
    "TRANSACTION_NET_AMOUNT",
    "PARTIAL_BALANCE",
]


class MPCsv:
    formato = "mp_csv"

    def reconoce(self, contenido: str) -> bool:
        return contenido.lstrip().startswith(_SALDOS)

    def identidad(self, contenido: str) -> str:
        return ""  # no dice de qué cuenta es

    def leer(self, contenido: str, archivo: str, anio: int | None = None) -> LotePorFuente:
        filas = [f for f in csv.reader(contenido.splitlines(), delimiter=";") if any(f)]
        if len(filas) < 3 or len(filas[1]) != 4 or filas[2] != _COLUMNAS:
            raise ErrorLectura("Al archivo le faltan los saldos o las columnas.")
        inicial, _, _, final = map(banco.importe, filas[1])
        movimientos = []
        for celdas in filas[3:]:
            if len(celdas) != len(_COLUMNAS):
                raise ErrorLectura("El archivo tiene una fila incompleta.")
            fecha, tipo, referencia, neto, _ = celdas
            movimientos.append(
                MovimientoCrudo(
                    fecha=banco.fecha(fecha),
                    descripcion=banco.descripcion(tipo),
                    importe=banco.importe(neto),
                    moneda="ARS",
                    comprobante=referencia.strip() or None,
                )
            )
        saldo = Saldo(anterior=inicial, actual=final)
        return banco.lote(self.formato, archivo, "ARS", saldo, movimientos)
