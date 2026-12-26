"""Subidas: su forma en la API (docs/api.md) y cómo se guardan en la base local."""

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, TypeAdapter

from ff3imp.bd import conexion
from ff3imp.categorizar import SIN_CATEGORIA, Origen
from ff3imp.deteccion import AsignadaPor
from ff3imp.modelo import LotePorFuente, Moneda, Movimiento
from ff3imp.plan import AJUSTE
from ff3imp.registro import ESQUEMA as _ESQUEMA_LOTES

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

_ESQUEMA = (
    _ESQUEMA_LOTES
    + """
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
CREATE TABLE IF NOT EXISTS planes (
    subida_id TEXT PRIMARY KEY REFERENCES subidas (id) ON DELETE CASCADE,
    filas     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS subida_lotes (
    lote_id   TEXT PRIMARY KEY REFERENCES lotes (id),
    subida_id TEXT NOT NULL REFERENCES subidas (id) ON DELETE CASCADE
);
"""
)


class SubidaNoExiste(Exception):
    """No existe o es de otro usuario: hacia afuera es lo mismo."""


class EstadoInvalido(Exception):
    """El estado de la subida, o de uno de sus movimientos, no permite la operación."""

    def __init__(self, estado: str) -> None:
        self.estado = estado
        super().__init__(f"El estado {estado} no permite la operación.")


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


class LoteSubida(BaseModel):
    lote_id: str
    creado: datetime
    cargados: int
    revertido: datetime | None


class Resultado(BaseModel):
    finalizado: datetime
    cargados: int
    salteados: int
    errores: list[ErrorMovimiento]
    lotes: list[LoteSubida] = []


class Subida(BaseModel):
    id: str
    archivo: str
    creada: datetime
    estado: Estado
    motivo_rechazo: MotivoRechazo | None = None
    formato: str | None = None
    cuenta: str | None = None
    cuenta_asignada_por: AsignadaPor | None = None
    cuentas_posibles: list[str] = []
    periodo: PeriodoSubida | None = None
    control_saldo: list[ControlSubida] | None = None
    resumen: Resumen | None = None
    subida_anterior: SubidaAnterior | None = None
    resultado: Resultado | None = None


class FilaSubida(BaseModel):
    """Un movimiento del plan, con lo que decidió el usuario y lo que ya se cargó."""

    id: str
    movimiento: Movimiento
    estado: Literal["nuevo", "duplicado", "excluido"]
    categoria_origen: Origen | None = None
    compensa: bool = True  # ver plan.Fila
    ff3_id: str | None = None  # si esta subida ya lo cargó

    @property
    def cargado(self) -> bool:
        return self.ff3_id is not None

    @property
    def pendiente(self) -> bool:
        return self.estado == "nuevo" and not self.cargado


_FILAS = TypeAdapter(list[FilaSubida])


@dataclass
class Edicion:
    """Una subida abierta para modificar: lo que se asigne acá se guarda al cerrar."""

    subida: Subida
    filas: list[FilaSubida] | None

    def fila(self, id_: str) -> int:
        """Posición de un movimiento."""
        for i, f in enumerate(self.filas or []):
            if f.id == id_:
                return i
        raise SubidaNoExiste


def resumir(filas: Sequence[FilaSubida]) -> Resumen:
    nuevos = [f.movimiento for f in filas if f.estado == "nuevo"]
    del_extracto = [m for m in nuevos if AJUSTE not in m.flags]
    totales = []
    for moneda in sorted({m.moneda for m in del_extracto}):
        importes = [m.importe for m in del_extracto if m.moneda == moneda]
        totales.append(
            Totales(
                moneda=moneda,
                entradas=sum((i for i in importes if i > 0), Decimal(0)),
                salidas=sum((i for i in importes if i < 0), Decimal(0)),
            )
        )
    return Resumen(
        total=len(filas),
        nuevos=len(nuevos),
        duplicados=sum(f.estado == "duplicado" for f in filas),
        excluidos=sum(f.estado == "excluido" for f in filas),
        transferencias=sum(m.tipo == "transferencia" for m in nuevos),
        sin_categoria=sum(SIN_CATEGORIA in m.flags for m in nuevos),
        totales=totales,
    )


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
            lotes = _lotes(con, usuario)
        subidas = []
        anteriores: dict[str, SubidaAnterior] = {}
        for fila in filas:
            subida = _subida(fila["datos"], anteriores.get(fila["sha256"]), lotes)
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
            lotes = _lotes(con, usuario)
        return _subida(
            fila["datos"], _como_anterior(_subida(anterior["datos"])) if anterior else None, lotes
        )

    def lote(self, usuario: str, id_: str) -> LotePorFuente | None:
        with conexion(self._ruta, _ESQUEMA) as con:
            fila = con.execute(
                "SELECT lote FROM subidas WHERE usuario = ? AND id = ?", (usuario, id_)
            ).fetchone()
        if fila is None or fila["lote"] is None:
            return None
        return LotePorFuente.model_validate_json(fila["lote"])

    def filas(self, usuario: str, id_: str) -> list[FilaSubida] | None:
        """El plan guardado, o None si todavía no se pidió."""
        with conexion(self._ruta, _ESQUEMA) as con:
            fila = con.execute(
                "SELECT filas FROM planes JOIN subidas ON id = subida_id"
                " WHERE usuario = ? AND id = ?",
                (usuario, id_),
            ).fetchone()
        return _FILAS.validate_json(fila["filas"]) if fila else None

    @contextmanager
    def edicion(self, usuario: str, id_: str) -> Iterator[Edicion]:
        """Modifica una subida y su plan en una sola operación, con el resumen al día.

        Nadie más puede escribir mientras está abierta: no llamar a Firefly adentro.
        """
        with conexion(self._ruta, _ESQUEMA) as con:
            fila = con.execute(
                "SELECT datos, filas FROM subidas LEFT JOIN planes ON subida_id = id"
                " WHERE usuario = ? AND id = ?",
                (usuario, id_),
            ).fetchone()
            if fila is None:
                raise SubidaNoExiste
            e = Edicion(
                subida=_subida(fila["datos"]),
                filas=_FILAS.validate_json(fila["filas"]) if fila["filas"] else None,
            )
            yield e
            if e.filas is not None:
                cambios: dict[str, object] = {"resumen": resumir(e.filas)}
                if e.subida.resultado:
                    cambios["resultado"] = e.subida.resultado.model_copy(
                        update={
                            "cargados": sum(f.cargado for f in e.filas),
                            "salteados": sum(f.estado != "nuevo" for f in e.filas),
                        }
                    )
                e.subida = e.subida.model_copy(update=cambios)
                con.execute(
                    "INSERT OR REPLACE INTO planes VALUES (?, ?)",
                    (id_, _FILAS.dump_json(e.filas).decode()),
                )
            else:
                con.execute("DELETE FROM planes WHERE subida_id = ?", (id_,))
            con.execute(
                "UPDATE subidas SET estado = ?, datos = ? WHERE id = ?",
                (e.subida.estado, _datos(e.subida), id_),
            )

    def vincular(self, id_: str, lote_id: str) -> None:
        with conexion(self._ruta, _ESQUEMA) as con:
            con.execute("INSERT INTO subida_lotes VALUES (?, ?)", (lote_id, id_))

    def del_lote(self, lote_id: str) -> str | None:
        """La subida que creó un lote; None si se cargó por la CLI o se descartó."""
        with conexion(self._ruta, _ESQUEMA) as con:
            fila = con.execute(
                "SELECT subida_id FROM subida_lotes WHERE lote_id = ?", (lote_id,)
            ).fetchone()
        return fila["subida_id"] if fila else None

    def cargando(self) -> list[tuple[str, str]]:
        """Usuario e id de las subidas con una carga en curso."""
        with conexion(self._ruta, _ESQUEMA) as con:
            filas = con.execute(
                "SELECT usuario, id FROM subidas WHERE estado = 'cargando'"
            ).fetchall()
        return [(f["usuario"], f["id"]) for f in filas]

    def borrar(self, usuario: str, id_: str, desde: Estado) -> bool:
        with conexion(self._ruta, _ESQUEMA) as con:
            r = con.execute(
                "DELETE FROM subidas WHERE usuario = ? AND id = ? AND estado = ?",
                (usuario, id_, desde),
            )
            return r.rowcount == 1


def _datos(subida: Subida) -> str:
    # Lo que puede cambiar por otro lado no se guarda: se completa al leer.
    return subida.model_dump_json(exclude={"subida_anterior": True, "resultado": {"lotes"}})


def _subida(
    datos: str,
    anterior: SubidaAnterior | None = None,
    lotes: dict[str, list[LoteSubida]] | None = None,
) -> Subida:
    subida = Subida.model_validate_json(datos)
    cambios: dict[str, object] = {"subida_anterior": anterior}
    ya_cargo = subida.resultado is not None and subida.resultado.cargados > 0
    se_puede_elegir = subida.estado in ("requiere_cuenta", "listo_para_revisar") and not ya_cargo
    if lotes is not None and not se_puede_elegir:
        # Solo al mostrarla. Guardadas quedan: vuelven a servir si se revierte la carga.
        cambios["cuentas_posibles"] = []
    if subida.resultado and lotes:
        cambios["resultado"] = subida.resultado.model_copy(
            update={"lotes": lotes.get(subida.id, [])}
        )
    return subida.model_copy(update=cambios)


def _lotes(con: sqlite3.Connection, usuario: str) -> dict[str, list[LoteSubida]]:
    """Lotes que crearon algo, por subida y del más viejo al más nuevo."""
    por_subida: dict[str, list[LoteSubida]] = {}
    for f in con.execute(
        "SELECT subida_id, l.id AS lote_id, creado, revertido, COUNT(*) AS cargados"
        " FROM subida_lotes s JOIN lotes l ON l.id = s.lote_id"
        " JOIN lote_transacciones t ON t.lote_id = l.id"
        " WHERE l.usuario = ? GROUP BY l.id ORDER BY l.rowid",
        (usuario,),
    ):
        por_subida.setdefault(f["subida_id"], []).append(
            LoteSubida(**{k: f[k] for k in ("lote_id", "creado", "revertido", "cargados")})
        )
    return por_subida


def _como_anterior(s: Subida) -> SubidaAnterior:
    return SubidaAnterior(id=s.id, creada=s.creada, estado=s.estado)
