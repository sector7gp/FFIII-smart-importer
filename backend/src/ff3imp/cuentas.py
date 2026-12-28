"""Cuentas de cada usuario, como las dejó en la web."""

import sqlite3
from collections.abc import Callable, Mapping
from pathlib import Path

from pydantic import TypeAdapter

from ff3imp.bd import conexion
from ff3imp.config import Cuenta
from ff3imp.subidas import ESQUEMA as _ESQUEMA_SUBIDAS

Cuentas = dict[str, Cuenta]
_CUENTAS = TypeAdapter(Cuentas)

_ESQUEMA = (
    _ESQUEMA_SUBIDAS
    + """
CREATE TABLE IF NOT EXISTS cuentas_usuario (
    usuario TEXT PRIMARY KEY,
    cuentas TEXT NOT NULL,
    yaml    TEXT
);
"""
)


class RepoCuentas:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def todas(self) -> dict[str, Cuentas]:
        """Por usuario. Quien no figura todavía usa las de cuentas.yaml."""
        if not self._ruta.exists():  # leer no crea la base
            return {}
        with conexion(self._ruta, _ESQUEMA) as con:
            filas = con.execute("SELECT usuario, cuentas FROM cuentas_usuario").fetchall()
        return {f["usuario"]: _CUENTAS.validate_json(f["cuentas"]) for f in filas}

    def importar(self, usuario: str, cuentas: Mapping[str, Cuenta]) -> bool:
        """Copia las de cuentas.yaml, solo la primera vez.

        False si ya estaban copiadas y el archivo cambió después: esos cambios no se usan.
        """
        yaml = _json(cuentas)
        with conexion(self._ruta, _ESQUEMA) as con:
            con.execute(
                "INSERT OR IGNORE INTO cuentas_usuario VALUES (?, ?, ?)", (usuario, yaml, yaml)
            )
            fila = con.execute(
                "SELECT yaml FROM cuentas_usuario WHERE usuario = ?", (usuario,)
            ).fetchone()
        return fila["yaml"] == yaml

    def modificar(
        self,
        usuario: str,
        iniciales: Mapping[str, Cuenta],
        cambio: Callable[[Cuentas, Callable[[str], bool]], Cuentas],
        *,
        yaml: Mapping[str, Cuenta] | None = None,
    ) -> None:
        """Lee, cambia y guarda en una sola operación. Si `cambio` falla, no se guarda nada.

        `cambio` recibe las cuentas y una función que dice si alguna subida usa una cuenta.
        """
        with conexion(self._ruta, _ESQUEMA) as con:
            fila = con.execute(
                "SELECT cuentas FROM cuentas_usuario WHERE usuario = ?", (usuario,)
            ).fetchone()
            actuales = _CUENTAS.validate_json(fila["cuentas"]) if fila else dict(iniciales)
            nuevas = cambio(actuales, lambda clave: _con_subidas(con, usuario, clave))
            con.execute(
                "INSERT INTO cuentas_usuario VALUES (?, ?, ?) ON CONFLICT (usuario) DO UPDATE"
                " SET cuentas = excluded.cuentas, yaml = coalesce(excluded.yaml, yaml)",
                (usuario, _json(nuevas), None if yaml is None else _json(yaml)),
            )


def _json(cuentas: Mapping[str, Cuenta]) -> str:
    return _CUENTAS.dump_json(dict(cuentas)).decode()


def _con_subidas(con: sqlite3.Connection, usuario: str, clave: str) -> bool:
    """Es la cuenta de una subida, o la otra cuenta de uno de sus movimientos."""
    return (
        con.execute(
            "SELECT 1 FROM subidas WHERE usuario = :u AND json_extract(datos, '$.cuenta') = :c"
            " UNION ALL"
            " SELECT 1 FROM subidas AS s JOIN planes ON subida_id = s.id, json_each(filas) AS f"
            " WHERE s.usuario = :u AND json_extract(f.value, '$.movimiento.contraparte') = :c"
            " LIMIT 1",
            {"u": usuario, "c": clave},
        ).fetchone()
        is not None
    )
