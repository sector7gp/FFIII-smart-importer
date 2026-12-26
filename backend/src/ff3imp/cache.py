"""Categorías recordadas por comercio (PLAN.md §9.1).

Lo que confirmó el usuario no lo pisa nadie; lo del historial (bootstrap) pisa a Haiku.
"""

from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from ff3imp.bd import conexion
from ff3imp.bootstrap import comercio

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS categorias_cache (
    usuario       TEXT NOT NULL,
    comercio_norm TEXT NOT NULL,
    categoria     TEXT NOT NULL,
    origen        TEXT NOT NULL CHECK (origen IN ('haiku', 'confirmada', 'bootstrap')),
    confianza     TEXT NOT NULL CHECK (confianza IN ('alta', 'baja')),
    actualizado   TEXT NOT NULL,
    PRIMARY KEY (usuario, comercio_norm)
);
"""


Origen = Literal["haiku", "confirmada", "bootstrap"]
Confianza = Literal["alta", "baja"]
_SIN_CATEGORIA = "sin_categoria"


class Recordada(BaseModel):
    categoria: str | None  # None: se preguntó y ninguna servía
    origen: Origen
    confianza: Confianza = "alta"

    @property
    def aplicable(self) -> str | None:
        return self.categoria if self.confianza == "alta" else None


class CacheCategorias:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def todas(self, usuario: str) -> dict[str, Recordada]:
        """Por comercio normalizado. Primero lo confirmado, después el historial y Haiku."""
        with conexion(self._ruta, _ESQUEMA) as con:
            filas = con.execute(
                "SELECT comercio_norm, categoria, origen, confianza FROM categorias_cache"
                " WHERE usuario = ? ORDER BY origen = 'confirmada' DESC,"
                " origen = 'bootstrap' DESC, actualizado DESC, comercio_norm",
                (usuario,),
            ).fetchall()
        return {
            f["comercio_norm"]: Recordada(
                categoria=None if f["categoria"] == _SIN_CATEGORIA else f["categoria"],
                origen=f["origen"],
                confianza=f["confianza"],
            )
            for f in filas
        }

    def guardar(self, usuario: str, nuevas: Mapping[str, Recordada], ahora: datetime) -> None:
        """No toca lo confirmado, y lo de Haiku no pisa lo del historial."""
        with conexion(self._ruta, _ESQUEMA) as con:
            con.executemany(
                "INSERT INTO categorias_cache VALUES (?, ?, ?, ?, ?, ?)"
                " ON CONFLICT (usuario, comercio_norm) DO UPDATE SET"
                " categoria = excluded.categoria, origen = excluded.origen,"
                " confianza = excluded.confianza, actualizado = excluded.actualizado"
                " WHERE categorias_cache.origen = 'haiku'"
                " OR (categorias_cache.origen = 'bootstrap' AND excluded.origen = 'bootstrap')",
                [
                    (
                        usuario,
                        comercio_norm,
                        r.categoria or _SIN_CATEGORIA,
                        r.origen,
                        r.confianza,
                        ahora.isoformat(),
                    )
                    for comercio_norm, r in nuevas.items()
                ],
            )

    def confirmar(self, usuario: str, descripcion: str, categoria: str, ahora: datetime) -> None:
        clave = comercio(descripcion)
        if not clave:  # solo números: no identifica a un comercio
            return
        with conexion(self._ruta, _ESQUEMA) as con:
            con.execute(
                "INSERT OR REPLACE INTO categorias_cache VALUES (?, ?, ?, 'confirmada', 'alta', ?)",
                (usuario, clave, categoria, ahora.isoformat()),
            )
