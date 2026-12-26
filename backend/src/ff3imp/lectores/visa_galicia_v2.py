"""Visa Galicia, formato nuevo ("CONSOLIDADO" / "DETALLE DEL CONSUMO"). Base: parse_galicia.py."""

import re

from ff3imp.lectores.base import IMPORTE, Consumos, ErrorLectura, a_decimal, buscar, fecha, mes
from ff3imp.modelo import LotePorFuente, Periodo, Saldo

_FECHA = r"(\d\d)-(\d\d)-(\d\d)"
_MOVIMIENTO = re.compile(
    rf"^\s*{_FECHA}\s+(?:[*KFE]\s+)?(.+?)\s{{2,}}(?:(\d\d/\d\d)\s+)?(?:(\d{{6}})\s+)?({IMPORTE})\s*$"
)
# Trae los pesos y los dólares en la misma línea.
_TRANSFERENCIA_DEUDA = re.compile(
    rf"^\s*{_FECHA}\s+(TRANSFERENCIA DEUDA.*?)\s{{2,}}({IMPORTE})\s+({IMPORTE})\s*$"
)
_TOTAL_TARJETA = re.compile(r"TARJETA (\d{4}) Total Consumos")
_COLUMNAS = re.compile(r"(PESOS)\s+(D[ÓO]LARES)")


class VisaGaliciaV2:
    formato = "visa_galicia_v2"

    def reconoce(self, texto: str) -> bool:
        return "CONSOLIDADO" in texto and "DETALLE DEL CONSUMO" in texto

    def leer(self, texto: str, archivo: str, anio: int | None = None) -> LotePorFuente:
        ant = buscar(rf"^\s+SALDO ANTERIOR\s+({IMPORTE})\s+({IMPORTE})", texto, "el saldo anterior")
        act = buscar(rf"TOTAL A PAGAR\s+({IMPORTE})\s+({IMPORTE})", texto, "el total a pagar")
        return LotePorFuente(
            fuente=self.formato,
            archivo=archivo,
            es_tarjeta=True,
            periodo=self._periodo(texto),
            saldos={
                "ARS": Saldo(anterior=a_decimal(ant[1]), actual=a_decimal(act[1])),
                "USD": Saldo(anterior=a_decimal(ant[2]), actual=a_decimal(act[2])),
            },
            movimientos=self._consumos(texto).movimientos(),
        )

    @staticmethod
    def _periodo(texto: str) -> Periodo:
        # Fila del encabezado: cierre y vencimiento anteriores, actuales y próximos.
        for linea in texto.splitlines():
            fechas = re.findall(r"(\d\d)-([A-Za-z]{3})-(\d\d)", linea)
            if len(fechas) >= 4:
                anterior, _, actual, *_ = [fecha(d, mes(m), a) for d, m, a in fechas]
                return Periodo(cierre_anterior=anterior, cierre_actual=actual)
        raise ErrorLectura("No se encontró el período en el resumen.")

    @staticmethod
    def _consumos(texto: str) -> Consumos:
        consumos = Consumos()
        limite = None  # columna que separa pesos de dólares; cambia en cada página
        for linea in texto.splitlines():
            if columnas := _COLUMNAS.search(linea):
                limite = (columnas.end(1) + columnas.end(2)) / 2
            elif total := _TOTAL_TARJETA.search(linea):
                consumos.cerrar_tarjeta(total[1])
            elif m := _TRANSFERENCIA_DEUDA.match(linea):
                dia, mes_, anio, descripcion, pesos, dolares = m.groups()
                cuando = fecha(dia, mes_, anio)
                consumos.agregar(cuando, descripcion, a_decimal(pesos), "ARS")
                consumos.agregar(cuando, descripcion, a_decimal(dolares), "USD")
            elif limite is not None and (m := _MOVIMIENTO.match(linea)):
                dia, mes_, anio, descripcion, cuota, comprobante, importe = m.groups()
                consumos.agregar(
                    fecha(dia, mes_, anio),
                    descripcion,
                    a_decimal(importe),
                    "USD" if len(linea.rstrip()) > limite else "ARS",
                    comprobante,
                    cuota,
                )
        return consumos
