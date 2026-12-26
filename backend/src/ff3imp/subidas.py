"""Subidas: su forma en la API (docs/api.md) y cómo se guardan en la base local."""

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel

from ff3imp.bd import conexion
from ff3imp.modelo import LotePorFuente, Moneda

Estado = Literal[
    "detectando", "requiere_cuenta", "listo_para_revisar", "cargando", "cargado", "rechazado"
]
CodigoRechazo = Literal[
    "formato_desconocido",
    "archivo_ilegible",
    "cuenta_de_otro_usuario",
    "sin_cuenta_para_formato",
    "saldo_no_cierra",
]
# Siempre con dos decimales: 0 → "0.00".
Importe = Annotated[Decimal, AfterValidator(lambda v: v.quantize(Decimal("0.01")))]

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS subidas (
    orden   INTEGER PRIMARY KEY AUTOINCREMENT,
    id      TEXT NOT NULL UNIQUE,
    usuario TEXT NOT NULL,
    sha256  TEXT NOT NULL,
    estado  TEXT NOT NULL,
    datos   TEXT NOT NULL,
    lote    TEXT
);
CREATE INDEX IF NOT EXISTS subidas_por_archivo ON subidas (usuario, sha256);
"""


class MotivoRechazo(BaseModel):
    codigo: CodigoRechazo
    mensaje: str


class PeriodoSubida(BaseModel):
    desde: date
    hasta: date


class ControlSubida(BaseModel):
    moneda: Moneda
    saldo_anterior: Importe
    movimientos: Importe
    saldo_actual: Importe
    diferencia: Importe
    cierra: bool


class Totales(BaseModel):
    moneda: Moneda
    entradas: Importe
    salidas: Importe


class Resumen(BaseModel):
    total: int
    nuevos: int
    duplicados: int
    excluidos: int
    transferencias: int
    sin_categoria: int
    totales: list[Totales]


class SubidaAnterior(BaseModel):
    id: str
    creada: datetime
    estado: Estado


class ErrorMovimiento(BaseModel):
    movimiento_id: str
    mensaje: str


class Resultado(BaseModel):
    finalizado: datetime
    cargados: int
    salteados: int
    errores: list[ErrorMovimiento]


class Subida(BaseModel):
    id: str
    archivo: str
    creada: datetime
    estado: Estado
    motivo_rechazo: MotivoRechazo | None = None
    formato: str | None = None
    cuenta: str | None = None
    cuentas_posibles: list[str] = []
    periodo: PeriodoSubida | None = None
    control_saldo: list[ControlSubida] | None = None
    resumen: Resumen | None = None
    subida_anterior: SubidaAnterior | None = None
    resultado: Resultado | None = None


class Subidas:
    """Historial de subidas. Todo se pide con el usuario: nadie ve ni toca las de otro."""

    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def agregar(
        self, usuario: str, sha256: str, subida: Subida, lote: LotePorFuente | None
    ) -> None:
        """`lote` es lo que se leyó: se guarda para que releerlo más tarde no dé otra cosa."""
        with conexion(self._ruta, _ESQUEMA) as con:
            con.execute(
                "INSERT INTO subidas (id, usuario, sha256, estado, datos, lote)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    subida.id,
                    usuario,
                    sha256,
                    subida.estado,
                    _datos(subida),
                    lote.model_dump_json() if lote else None,
                ),
            )

    def lista(self, usuario: str) -> list[Subida]:
        """De la más nueva a la más vieja."""
        with conexion(self._ruta, _ESQUEMA) as con:
            filas = con.execute(
                "SELECT sha256, datos FROM subidas WHERE usuario = ? ORDER BY orden", (usuario,)
            ).fetchall()
        subidas = []
        anteriores: dict[str, SubidaAnterior] = {}
        for fila in filas:
            subida = _subida(fila["datos"], anteriores.get(fila["sha256"]))
            anteriores[fila["sha256"]] = _como_anterior(subida)
            subidas.append(subida)
        return subidas[::-1]

    def una(self, usuario: str, id_: str) -> Subida | None:
        with conexion(self._ruta, _ESQUEMA) as con:
            fila = con.execute(
                "SELECT orden, sha256, datos FROM subidas WHERE usuario = ? AND id = ?",
                (usuario, id_),
            ).fetchone()
            if fila is None:
                return None
            anterior = con.execute(
                "SELECT datos FROM subidas WHERE usuario = ? AND sha256 = ? AND orden < ?"
                " ORDER BY orden DESC LIMIT 1",
                (usuario, fila["sha256"], fila["orden"]),
            ).fetchone()
        return _subida(
            fila["datos"], _como_anterior(_subida(anterior["datos"])) if anterior else None
        )

    def lote(self, usuario: str, id_: str) -> LotePorFuente | None:
        with conexion(self._ruta, _ESQUEMA) as con:
            fila = con.execute(
                "SELECT lote FROM subidas WHERE usuario = ? AND id = ?", (usuario, id_)
            ).fetchone()
        if fila is None or fila["lote"] is None:
            return None
        return LotePorFuente.model_validate_json(fila["lote"])

    def actualizar(self, usuario: str, subida: Subida, desde: Estado) -> bool:
        """Guarda los cambios solo si todavía está en el estado `desde`."""
        with conexion(self._ruta, _ESQUEMA) as con:
            r = con.execute(
                "UPDATE subidas SET estado = ?, datos = ?"
                " WHERE usuario = ? AND id = ? AND estado = ?",
                (subida.estado, _datos(subida), usuario, subida.id, desde),
            )
            return r.rowcount == 1

    def borrar(self, usuario: str, id_: str, desde: Estado) -> bool:
        with conexion(self._ruta, _ESQUEMA) as con:
            r = con.execute(
                "DELETE FROM subidas WHERE usuario = ? AND id = ? AND estado = ?",
                (usuario, id_, desde),
            )
            return r.rowcount == 1


def _datos(subida: Subida) -> str:
    # La anterior no se guarda: puede cambiar de estado o descartarse después.
    return subida.model_dump_json(exclude={"subida_anterior"})


def _subida(datos: str, anterior: SubidaAnterior | None = None) -> Subida:
    return Subida.model_validate_json(datos).model_copy(update={"subida_anterior": anterior})


def _como_anterior(s: Subida) -> SubidaAnterior:
    return SubidaAnterior(id=s.id, creada=s.creada, estado=s.estado)
