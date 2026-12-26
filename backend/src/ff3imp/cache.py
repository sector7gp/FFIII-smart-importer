"""Categorías recordadas por comercio (PLAN.md §9.1).

Por ahora solo guarda lo que confirma el usuario; Haiku y bootstrap se suman después.
"""

from datetime import datetime
from pathlib import Path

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


class CacheCategorias:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def confirmadas(self, usuario: str) -> dict[str, str]:
        """Comercio normalizado → categoría."""
        with conexion(self._ruta, _ESQUEMA) as con:
            return dict(
                con.execute(
                    "SELECT comercio_norm, categoria FROM categorias_cache"
                    " WHERE usuario = ? AND origen = 'confirmada'",
                    (usuario,),
                ).fetchall()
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
