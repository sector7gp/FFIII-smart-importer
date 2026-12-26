"""Registro local de lotes en SQLite: qué creó cada carga en Firefly (PLAN.md §10.1)."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS lotes (
    id        TEXT PRIMARY KEY,
    usuario   TEXT NOT NULL,
    cuenta    TEXT NOT NULL,
    archivo   TEXT NOT NULL,
    creado    TEXT NOT NULL,
    revertido TEXT
);
CREATE TABLE IF NOT EXISTS lote_transacciones (
    lote_id     TEXT NOT NULL REFERENCES lotes (id),
    ff3_id      TEXT NOT NULL,
    external_id TEXT NOT NULL,
    borrada     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (lote_id, ff3_id)
);
"""


class ErrorRegistro(Exception):
    """No se pudo leer o escribir el registro de lotes."""


class Lote(BaseModel):
    id: str
    usuario: str
    cuenta: str
    archivo: str
    creado: datetime
    revertido: datetime | None
    cantidad: int  # transacciones creadas
    pendientes: list[str]  # ids de Firefly que no se borraron


class Registro:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    @contextmanager
    def _conexion(self) -> Iterator[sqlite3.Connection]:
        """Una transacción de SQLite: guarda todo al salir, o nada si hay un error."""
        try:
            self._ruta.parent.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(self._ruta, timeout=10, isolation_level=None)
            try:
                con.row_factory = sqlite3.Row
                con.executescript(_ESQUEMA)
                con.execute("PRAGMA foreign_keys = ON")
                con.execute("BEGIN IMMEDIATE")
                yield con
                con.execute("COMMIT")
            finally:
                con.close()
        except (sqlite3.Error, OSError) as e:
            raise ErrorRegistro(f"No se pudo usar el registro {self._ruta}: {e}.") from None

    def abrir_lote(self, usuario: str, cuenta: str, archivo: str, ahora: datetime) -> str:
        """Registra un lote vacío y devuelve su id, por ejemplo 2026-12-26T14-05-lote-001."""
        prefijo = f"{ahora:%Y-%m-%dT%H-%M}-lote-"
        with self._conexion() as con:
            (previos,) = con.execute(
                "SELECT COUNT(*) FROM lotes WHERE substr(id, 1, ?) = ?", (len(prefijo), prefijo)
            ).fetchone()
            lote_id = f"{prefijo}{previos + 1:03}"
            con.execute(
                "INSERT INTO lotes (id, usuario, cuenta, archivo, creado) VALUES (?, ?, ?, ?, ?)",
                (lote_id, usuario, cuenta, archivo, ahora.isoformat()),
            )
        return lote_id

    def agregar(self, lote_id: str, ff3_id: str, external_id: str) -> None:
        with self._conexion() as con:
            con.execute(
                "INSERT INTO lote_transacciones (lote_id, ff3_id, external_id) VALUES (?, ?, ?)",
                (lote_id, ff3_id, external_id),
            )

    def lote(self, lote_id: str, usuario: str) -> Lote | None:
        """El lote, solo si es de ese usuario."""
        with self._conexion() as con:
            fila = con.execute(
                "SELECT * FROM lotes WHERE id = ? AND usuario = ?", (lote_id, usuario)
            ).fetchone()
            if fila is None:
                return None
            creadas = con.execute(
                "SELECT ff3_id, borrada FROM lote_transacciones WHERE lote_id = ? ORDER BY rowid",
                (lote_id,),
            ).fetchall()
        return Lote(
            **fila,
            cantidad=len(creadas),
            pendientes=[t["ff3_id"] for t in creadas if not t["borrada"]],
        )

    def marcar_borrada(self, lote_id: str, ff3_id: str) -> None:
        with self._conexion() as con:
            con.execute(
                "UPDATE lote_transacciones SET borrada = 1 WHERE lote_id = ? AND ff3_id = ?",
                (lote_id, ff3_id),
            )

    def marcar_revertido(self, lote_id: str, ahora: datetime) -> None:
        with self._conexion() as con:
            con.execute("UPDATE lotes SET revertido = ? WHERE id = ?", (ahora.isoformat(), lote_id))
