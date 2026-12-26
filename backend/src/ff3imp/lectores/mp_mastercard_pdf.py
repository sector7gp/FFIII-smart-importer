"""Mastercard de Mercado Pago. Base: parse_mp.py.

El resumen no trae el año ni los últimos 4 de la tarjeta: el año se deduce (ver `_anio`) y la
tarjeta la completa `normalizar` con la configurada en la cuenta.
"""

import re
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from ff3imp.lectores.base import IMPORTE, Consumos, a_decimal, buscar, fecha, mes
from ff3imp.modelo import LotePorFuente, Moneda, Periodo, Saldo

_IMPORTES = re.compile(r"(-?)\s*(US)?\$\s*([\d.]+,\d\d)")
_MOVIMIENTO = re.compile(
    r"^\s*(\d{1,2})/([a-z]{3})\s+(.+?)\s{2,}"
    r"(?:(\d+)\s+de\s+(\d+)\s+)?(?:(\d{5,7})\s+)?"
    r"((?:-?\s*(?:US)?\$\s*[\d.]+,\d\d\s*){1,2})$"
)
_CIERRE = r"\s+(\d{1,2}) de ([a-z]+)"


class MPMastercardPDF:
    formato = "mp_mastercard_pdf"

    def reconoce(self, texto: str) -> bool:
        return "Este es tu resumen de" in texto and "Ciclo de facturación" in texto

    def leer(self, texto: str, archivo: str, anio: int | None = None) -> LotePorFuente:
        anterior = buscar(rf"Cierre anterior{_CIERRE}", texto, "el cierre anterior")
        actual = buscar(rf"Cierre actual{_CIERRE}", texto, "el cierre actual")
        dia, mes_ = int(actual[1]), mes(actual[2])
        anio = anio or _anio(archivo, dia, mes_, _hoy())
        mes_ant = mes(anterior[2])
        periodo = Periodo(
            cierre_anterior=fecha(anterior[1], mes_ant, anio if mes_ant <= mes_ else anio - 1),
            cierre_actual=fecha(dia, mes_, anio),
        )
        total = buscar(
            rf"^\s*Total a pagar\s+((?:-?\s*(?:US)?\$\s*{IMPORTE}\s*){{2}})$",
            texto,
            "el total a pagar",
        )
        saldo_anterior: dict[Moneda, Decimal] = {}
        consumos = Consumos()
        for linea in texto.splitlines():
            m = _MOVIMIENTO.match(linea)
            if m is None:
                continue
            d, nombre_mes, descripcion, cuota, cuotas, operacion, importes = m.groups()
            if "Total a pagar del periodo anterior" in descripcion:
                saldo_anterior = _por_moneda(importes)
                continue
            n = mes(nombre_mes)
            for moneda, importe in _por_moneda(importes).items():
                consumos.agregar(
                    fecha(d, n, anio if n <= mes_ else anio - 1),
                    descripcion,
                    importe,
                    moneda,
                    operacion,
                    f"{int(cuota):02d}/{int(cuotas):02d}" if cuota else None,
                )
        return LotePorFuente(
            fuente=self.formato,
            archivo=archivo,
            es_tarjeta=True,
            periodo=periodo,
            saldos={
                moneda: Saldo(anterior=saldo_anterior.get(moneda, Decimal(0)), actual=importe)
                for moneda, importe in _por_moneda(total[1]).items()
            },
            movimientos=consumos.movimientos(),
        )


def _por_moneda(importes: str) -> dict[Moneda, Decimal]:
    return {
        "USD" if dolares else "ARS": a_decimal(signo + valor)
        for signo, dolares, valor in _IMPORTES.findall(importes)
    }


def _hoy() -> date:
    return datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).date()


def _anio(archivo: str, dia: int, mes_: int, hoy: date) -> int:
    """Año del cierre: el del nombre del archivo o, si no trae, el del último cierre ya ocurrido."""
    del_nombre = re.search(r"(?<!\d)20\d\d(?!\d)", archivo)
    # Un cierre futuro indica que ese año no es el del resumen (ej. la fecha de descarga).
    if del_nombre and fecha(dia, mes_, del_nombre[0]) <= hoy:
        return int(del_nombre[0])
    return hoy.year if (mes_, dia) <= (hoy.month, hoy.day) else hoy.year - 1
