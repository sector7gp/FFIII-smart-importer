"""Nombre para mostrar de cada usuario, sea del servidor o de la web."""

from pathlib import Path

from pydantic import BaseModel

from ff3imp.bd import conexion

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS nombres (
    usuario TEXT PRIMARY KEY,
    elegido TEXT,
    email   TEXT,
    huella  TEXT
);
"""


class Nombre(BaseModel):
    elegido: str | None = None
    email: str | None = None  # el de Firefly
    huella: str | None = None  # del token con el que se leyó el email


class Nombres:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def uno(self, usuario: str) -> Nombre:
        if not self._ruta.exists():  # leer no crea la base
            return Nombre()
        with conexion(self._ruta, _ESQUEMA) as con:
            fila = con.execute(
                "SELECT elegido, email, huella FROM nombres WHERE usuario = ?", (usuario,)
            ).fetchone()
        return Nombre(**dict(fila)) if fila else Nombre()

    def elegir(self, usuario: str, nombre: str | None) -> None:
        with conexion(self._ruta, _ESQUEMA) as con:
            con.execute(
                "INSERT INTO nombres (usuario, elegido) VALUES (?, ?)"
                " ON CONFLICT (usuario) DO UPDATE SET elegido = excluded.elegido",
                (usuario, nombre),
            )

    def guardar_email(self, usuario: str, email: str, huella: str) -> None:
        with conexion(self._ruta, _ESQUEMA) as con:
            con.execute(
                "INSERT INTO nombres (usuario, email, huella) VALUES (?, ?, ?)"
                " ON CONFLICT (usuario) DO UPDATE"
                " SET email = excluded.email, huella = excluded.huella",
                (usuario, email, huella),
            )
