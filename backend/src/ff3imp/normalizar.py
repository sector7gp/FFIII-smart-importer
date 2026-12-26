"""Reglas de normalización (PLAN.md §6). No cambiarlas sin preguntar en el PR."""

import re
from calendar import monthrange
from datetime import date
from decimal import Decimal

from ff3imp.dedup import external_ids
from ff3imp.modelo import ControlSaldo, LotePorFuente, Movimiento, MovimientoCrudo, Periodo

SIN_TARJETA = "0000"

_IMPORTE_USD = re.compile(r"\s*USD\s+[\d.]+,\d\d\s*$")
# Pagos, devoluciones, transferencia de deuda, percepciones, IVA, intereses y cargos de cierre.
_NO_ES_CONSUMO = re.compile(
    r"^SU PAGO\b|^DEV\.\s?IMP|^TRANSFERENCIA DEUDA\b|\bPERCEP|^(DB\.?\s?)?(IVA|RG)\b|^INTERESES\b",
    re.IGNORECASE,
)


class ErrorSaldo(Exception):
    """El control de saldo no cierra: el lote se rechaza entero."""

    def __init__(self, controles: list[ControlSaldo]) -> None:
        self.controles = controles
        detalle = ", ".join(f"{c.diferencia:.2f} {c.moneda}" for c in controles if not c.cierra)
        super().__init__(f"El control de saldo no cierra: hay una diferencia de {detalle}.")


def normalizar(
    lote: LotePorFuente, usuario: str, cuenta: str, tarjeta: str | None = None
) -> list[Movimiento]:
    """Aplica las reglas a un lote. Lanza ErrorSaldo si no cierra.

    `tarjeta`: últimos 4 para los consumos de resúmenes que no los traen (Mercado Pago).
    """
    controles = controlar_saldo(lote)
    if not all(c.cierra for c in controles):
        raise ErrorSaldo(controles)

    crudos = [_limpiar(m, lote.es_tarjeta, tarjeta) for m in lote.movimientos]
    return [
        Movimiento(
            usuario=usuario,
            cuenta=cuenta,
            fuente=lote.fuente,
            archivo=lote.archivo,
            fecha=fecha_ajustada(m, lote.periodo),
            fecha_original=m.fecha,
            descripcion=m.descripcion,
            importe=m.importe,
            moneda=m.moneda,
            comprobante=m.comprobante,
            cuota=m.cuota,
            tarjeta=m.tarjeta,
            tipo="ingreso" if m.importe > 0 else "gasto",
            external_id=external_id,
        )
        for m, external_id in zip(crudos, external_ids(usuario, cuenta, crudos), strict=True)
    ]


def controlar_saldo(lote: LotePorFuente) -> list[ControlSaldo]:
    """Saldo anterior + movimientos contra saldo actual, por moneda.

    Devuelve una lista vacía si la fuente no trae saldos. Si trae, una moneda con movimientos
    pero sin saldo se controla contra cero, para que no pase sin control.
    """
    if not lote.saldos:
        return []
    signo = -1 if lote.es_tarjeta else 1  # en una tarjeta el saldo es deuda
    sumas = dict.fromkeys(lote.saldos, Decimal(0))
    for m in lote.movimientos:
        sumas[m.moneda] = sumas.get(m.moneda, Decimal(0)) + signo * m.importe
    return [
        ControlSaldo(
            moneda=moneda,
            saldo_anterior=lote.saldos[moneda].anterior if moneda in lote.saldos else Decimal(0),
            movimientos=suma,
            saldo_actual=lote.saldos[moneda].actual if moneda in lote.saldos else Decimal(0),
        )
        for moneda, suma in sumas.items()
    ]


def fecha_ajustada(m: MovimientoCrudo, periodo: Periodo | None) -> date:
    """Lleva una cuota de una compra anterior al período al primer mes que cae dentro.

    Si el día queda entre los dos cierres (ej. día 18, con cierres el 19/11 y el 17/12), ningún
    mes cae dentro: se usa la primera fecha posterior al cierre anterior.
    """
    if m.cuota is None or periodo is None or m.fecha >= periodo.cierre_anterior:
        return m.fecha
    inicio = periodo.cierre_anterior
    este_mes = _con_dia(inicio.year, inicio.month, m.fecha.day)
    if este_mes >= inicio:
        return este_mes
    anio, mes = (inicio.year + 1, 1) if inicio.month == 12 else (inicio.year, inicio.month + 1)
    return _con_dia(anio, mes, m.fecha.day)


def _con_dia(anio: int, mes: int, dia: int) -> date:
    return date(anio, mes, min(dia, monthrange(anio, mes)[1]))


def _limpiar(
    m: MovimientoCrudo, es_tarjeta: bool, tarjeta_por_defecto: str | None
) -> MovimientoCrudo:
    descripcion = " ".join(_IMPORTE_USD.sub("", m.descripcion).split())
    tarjeta = m.tarjeta or tarjeta_por_defecto
    if es_tarjeta and (m.comprobante is None or _NO_ES_CONSUMO.search(descripcion)):
        tarjeta = SIN_TARJETA
    return m.model_copy(
        update={
            "descripcion": descripcion,
            "comprobante": m.comprobante.zfill(7) if m.comprobante else None,
            "tarjeta": tarjeta or (SIN_TARJETA if es_tarjeta else None),
        }
    )
