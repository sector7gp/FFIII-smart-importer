"""Modelo común a todas las fuentes (PLAN.md §5)."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

Moneda = Literal["ARS", "USD"]


def _sin_float(valor: object) -> object:
    if isinstance(valor, float):
        raise ValueError("los importes van como Decimal, no como float")
    return valor


Importe = Annotated[Decimal, BeforeValidator(_sin_float), Field(decimal_places=2)]


class _Modelo(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Periodo(_Modelo):
    cierre_anterior: date
    cierre_actual: date


class Saldo(_Modelo):
    """Saldos con el signo del extracto: en una tarjeta, positivo = deuda."""

    anterior: Importe
    actual: Importe


class MovimientoCrudo(_Modelo):
    """Una línea del extracto, como la entrega el lector, antes de las reglas de §6."""

    fecha: date
    descripcion: str
    importe: Importe  # negativo = sale de la cuenta (un consumo de tarjeta es negativo)
    moneda: Moneda
    comprobante: str | None = None
    cuota: str | None = Field(None, pattern=r"^\d\d/\d\d$")
    tarjeta: str | None = Field(None, pattern=r"^\d{4}$")


class LotePorFuente(_Modelo):
    """Todo lo que un lector saca de un archivo."""

    fuente: str
    archivo: str
    es_tarjeta: bool
    periodo: Periodo | None = None
    saldos: dict[Moneda, Saldo] = {}  # vacío si la fuente no trae saldos
    movimientos: list[MovimientoCrudo]


class ControlSaldo(_Modelo):
    """Control de una moneda, con el signo del extracto."""

    moneda: Moneda
    saldo_anterior: Decimal
    movimientos: Decimal
    saldo_actual: Decimal

    @property
    def diferencia(self) -> Decimal:
        return self.saldo_anterior + self.movimientos - self.saldo_actual

    @property
    def cierra(self) -> bool:
        return self.diferencia == 0


class Movimiento(_Modelo):
    usuario: str
    cuenta: str  # clave de cuentas.yaml
    fuente: str
    archivo: str
    fecha: date  # ajustada por la regla de cuotas
    fecha_original: date
    descripcion: str
    importe: Importe
    moneda: Moneda
    importe_ext: Importe | None = None
    moneda_ext: str | None = None
    comprobante: str | None = None
    cuota: str | None = None
    tarjeta: str | None = None  # "0000" para pagos y cargos de cierre
    tipo: Literal["gasto", "ingreso", "transferencia"] = "gasto"
    contraparte: str | None = None
    categoria: str | None = None
    external_id: str
    flags: list[str] = []
