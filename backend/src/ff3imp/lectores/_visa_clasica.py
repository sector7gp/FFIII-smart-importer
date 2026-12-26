"""Resumen Visa clásico, que comparten Galicia (hasta 2026) y Nación. Base: parse_visa.py."""

import re

from ff3imp.lectores.base import IMPORTE, Consumos, a_decimal, buscar, fecha, mes
from ff3imp.modelo import LotePorFuente, Periodo, Saldo

_MOVIMIENTO = re.compile(
    rf"^\s*(\d\d)\.(\d\d)\.(\d\d)\s+(?:(\d{{5,7}})[A-Z*]?\s+)?(.*?)\s{{2,}}({IMPORTE})\s*_?\s*$"
)
_CUOTA = re.compile(r"\s*Cuota\s+(\d\d/\d\d)\s*$")
_TOTAL_TARJETA = re.compile(r"Tarjeta (\d{4}) Total Consumos")
_FECHA = r"(\d\d) (\w{3}) (\d\d)"


class VisaClasica:
    formato: str
    cuit_banco: str

    def reconoce(self, texto: str) -> bool:
        # Los dos bancos usan el mismo formato: los distingue el CUIT de la entidad.
        cuit = re.search(r"CUIT:\s+([\d -]+)", texto)
        return (
            "CIERRE ANTERIOR" in texto
            and "DETALLE DE TRANSACCION" in texto
            and cuit is not None
            and re.sub(r"\D", "", cuit[1]) == self.cuit_banco
        )

    def leer(self, texto: str, archivo: str, anio: int | None = None) -> LotePorFuente:
        anterior = buscar(rf"CIERRE ANTERIOR\s+{_FECHA}", texto, "el cierre anterior")
        actual = buscar(rf"CIERRE ACTUAL:?\s+{_FECHA}", texto, "el cierre actual")
        saldo_ant = buscar(
            rf"^\s+SALDO ANTERIOR\s+({IMPORTE})\s+({IMPORTE})", texto, "el saldo anterior"
        )
        saldo_act = buscar(
            rf"SALDO ACTUAL\s+\$\s+({IMPORTE})(?:\s+U\$S\s+({IMPORTE}))?", texto, "el saldo actual"
        )
        return LotePorFuente(
            fuente=self.formato,
            archivo=archivo,
            es_tarjeta=True,
            periodo=Periodo(
                cierre_anterior=fecha(anterior[1], mes(anterior[2]), anterior[3]),
                cierre_actual=fecha(actual[1], mes(actual[2]), actual[3]),
            ),
            saldos={
                "ARS": Saldo(anterior=a_decimal(saldo_ant[1]), actual=a_decimal(saldo_act[1])),
                "USD": Saldo(
                    anterior=a_decimal(saldo_ant[2]), actual=a_decimal(saldo_act[2] or "0,00")
                ),
            },
            movimientos=self._consumos(texto).movimientos(),
        )

    @staticmethod
    def _consumos(texto: str) -> Consumos:
        consumos = Consumos()
        limite = None  # columna que separa pesos de dólares; cambia en cada página
        for linea in texto.splitlines():
            if "DETALLE DE TRANSACCION" in linea:
                encabezado = re.search(r"(PESOS)\s+(DOLARES)", linea)
                if encabezado:
                    limite = (encabezado.end(1) + encabezado.end(2)) / 2
                continue
            if total := _TOTAL_TARJETA.search(linea):
                consumos.cerrar_tarjeta(total[1])
                continue
            m = _MOVIMIENTO.match(linea)
            if m is None or limite is None:
                continue
            dia, mes_, anio, comprobante, descripcion, importe = m.groups()
            cuota = _CUOTA.search(descripcion)
            consumos.agregar(
                fecha(dia, mes_, anio),
                descripcion[: cuota.start()] if cuota else descripcion,
                a_decimal(importe),
                "USD" if len(linea.rstrip(" _")) > limite else "ARS",
                comprobante,
                cuota[1] if cuota else None,
            )
        return consumos
