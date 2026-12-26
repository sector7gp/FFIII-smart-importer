"""Registro local de lotes en SQLite: qué creó cada carga en Firefly (PLAN.md §10.1)."""

from datetime import datetime
from pathlib import Path

from pydantic import BaseModel

from ff3imp.bd import conexion

ESQUEMA = """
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

    def abrir_lote(self, usuario: str, cuenta: str, archivo: str, ahora: datetime) -> str:
        """Registra un lote vacío y devuelve su id, por ejemplo 2026-12-26T14-05-lote-001."""
        prefijo = f"{ahora:%Y-%m-%dT%H-%M}-lote-"
        with conexion(self._ruta, ESQUEMA) as con:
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
        with conexion(self._ruta, ESQUEMA) as con:
            con.execute(
                "INSERT INTO lote_transacciones (lote_id, ff3_id, external_id) VALUES (?, ?, ?)",
                (lote_id, ff3_id, external_id),
            )

    def vigentes(self, usuario: str) -> dict[str, str]:
        """`external_id` → id de Firefly de lo que cargó el usuario y no se revirtió."""
        with conexion(self._ruta, ESQUEMA) as con:
            return dict(
                con.execute(
                    "SELECT external_id, ff3_id FROM lote_transacciones"
                    " JOIN lotes ON id = lote_id WHERE usuario = ? AND NOT borrada",
                    (usuario,),
                ).fetchall()
            )

    def lote(self, lote_id: str, usuario: str) -> Lote | None:
        """El lote, solo si es de ese usuario."""
        with conexion(self._ruta, ESQUEMA) as con:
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
        with conexion(self._ruta, ESQUEMA) as con:
            con.execute(
                "UPDATE lote_transacciones SET borrada = 1 WHERE lote_id = ? AND ff3_id = ?",
                (lote_id, ff3_id),
            )

    def marcar_revertido(self, lote_id: str, ahora: datetime) -> None:
        with conexion(self._ruta, ESQUEMA) as con:
            con.execute("UPDATE lotes SET revertido = ? WHERE id = ?", (ahora.isoformat(), lote_id))
