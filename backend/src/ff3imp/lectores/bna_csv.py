"""Banco Nación: "Últimos movimientos" en CSV, del más nuevo al más viejo."""

import csv

from ff3imp.lectores import banco
from ff3imp.lectores.base import ErrorLectura
from ff3imp.modelo import LotePorFuente, Moneda, MovimientoCrudo, Saldo

_ENCABEZADO = "Fecha,Comprobante,Concepto,Monto,Saldo"


class BNACsv:
    formato = "bna_csv"

    def reconoce(self, contenido: str) -> bool:
        return contenido.lstrip().startswith(_ENCABEZADO)

    def identidad(self, contenido: str) -> str:
        return ""  # no dice de qué cuenta es

    def leer(self, contenido: str, archivo: str, anio: int | None = None) -> LotePorFuente:
        movimientos, saldos = [], []
        moneda: Moneda = "ARS"
        for celdas in reversed(list(csv.reader(contenido.strip().splitlines()))[1:]):
            if not celdas:
                continue
            if len(celdas) != 5:
                raise ErrorLectura("El archivo tiene una fila incompleta.")
            fecha, comprobante, concepto, monto, saldo = celdas
            moneda = "USD" if monto.strip().startswith("U") else "ARS"
            movimientos.append(
                MovimientoCrudo(
                    fecha=banco.fecha(fecha),
                    descripcion=banco.descripcion(concepto),
                    importe=banco.importe(monto),
                    moneda=moneda,
                    comprobante=comprobante.strip() if comprobante.strip(" 0") else None,
                )
            )
            saldos.append(banco.importe(saldo))
        if not movimientos:
            raise ErrorLectura("El archivo no tiene movimientos.")
        # El saldo de cada fila es el previo al movimiento.
        saldo = Saldo(anterior=saldos[0], actual=saldos[-1] + movimientos[-1].importe)
        return banco.lote(self.formato, archivo, moneda, saldo, movimientos)
