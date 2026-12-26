"""Acceso a la base local (SQLite)."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


class ErrorRegistro(Exception):
    """No se pudo leer o escribir la base local."""


@contextmanager
def conexion(ruta: Path, esquema: str) -> Iterator[sqlite3.Connection]:
    """Una transacción de SQLite: guarda todo al salir, o nada si hay un error."""
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(ruta, timeout=10, isolation_level=None)
        try:
            con.row_factory = sqlite3.Row
            con.executescript(esquema)
            con.execute("PRAGMA foreign_keys = ON")
            con.execute("BEGIN IMMEDIATE")
            yield con
            con.execute("COMMIT")
        finally:
            con.close()
    except (sqlite3.Error, OSError) as e:
        raise ErrorRegistro(f"No se pudo usar el registro {ruta}: {e}.") from None
