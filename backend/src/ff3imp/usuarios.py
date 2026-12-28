"""Usuarios creados por la web: contraseña, acceso y token de Firefly cifrado."""

import base64
import logging
import os
from datetime import datetime
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from pydantic import BaseModel, SecretStr

from ff3imp.bd import conexion

_log = logging.getLogger(__name__)
_NONCE = 12

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios_web (
    usuario       TEXT PRIMARY KEY,
    password_hash TEXT NOT NULL,
    provisoria    INTEGER NOT NULL,
    activo        INTEGER NOT NULL,
    sesion        TEXT NOT NULL,
    creado        TEXT NOT NULL,
    token_cifrado TEXT,
    ff3_usuario   TEXT
);
"""


class UsuarioWeb(BaseModel):
    usuario: str
    password_hash: SecretStr
    provisoria: bool
    activo: bool
    sesion: str  # cambia para cerrar las sesiones abiertas
    creado: datetime
    token_cifrado: str | None = None
    ff3_usuario: str | None = None  # id en Firefly del dueño del token


class UsuariosWeb:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def todos(self) -> list[UsuarioWeb]:
        if not self._ruta.exists():  # leer no crea la base
            return []
        with conexion(self._ruta, _ESQUEMA) as con:
            filas = con.execute("SELECT * FROM usuarios_web ORDER BY usuario").fetchall()
        return [UsuarioWeb(**dict(f)) for f in filas]

    def uno(self, usuario: str) -> UsuarioWeb | None:
        return next((u for u in self.todos() if u.usuario == usuario), None)

    def crear(self, u: UsuarioWeb) -> bool:
        """False si ya había uno con ese nombre."""
        with conexion(self._ruta, _ESQUEMA) as con:
            cursor = con.execute(
                "INSERT OR IGNORE INTO usuarios_web"
                " (usuario, password_hash, provisoria, activo, sesion, creado)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    u.usuario,
                    u.password_hash.get_secret_value(),
                    u.provisoria,
                    u.activo,
                    u.sesion,
                    u.creado.isoformat(),
                ),
            )
            return cursor.rowcount == 1

    def cambiar_password(
        self, usuario: str, nuevo: str, sesion: str, *, provisoria: bool, anterior: str | None
    ) -> bool:
        """Con `anterior`, solo si nadie la cambió mientras tanto."""
        with conexion(self._ruta, _ESQUEMA) as con:
            cursor = con.execute(
                "UPDATE usuarios_web SET password_hash = ?, provisoria = ?, sesion = ?"
                " WHERE usuario = ? AND password_hash = coalesce(?, password_hash)",
                (nuevo, provisoria, sesion, usuario, anterior),
            )
            return cursor.rowcount == 1

    def activar(self, usuario: str, activo: bool, sesion: str) -> None:
        with conexion(self._ruta, _ESQUEMA) as con:
            con.execute(
                "UPDATE usuarios_web SET activo = ?, sesion = ? WHERE usuario = ?",
                (activo, sesion, usuario),
            )

    def guardar_token(self, usuario: str, cifrado: str, ff3_usuario: str) -> None:
        with conexion(self._ruta, _ESQUEMA) as con:
            con.execute(
                "UPDATE usuarios_web SET token_cifrado = ?, ff3_usuario = ? WHERE usuario = ?",
                (cifrado, ff3_usuario, usuario),
            )


class Cifrador:
    """AES-GCM con una clave derivada de WEB_SESSION_SECRET.

    Cada token queda atado a su usuario: copiado a la fila de otro, no se puede leer.
    """

    def __init__(self, secreto: SecretStr) -> None:
        clave = HKDF(SHA256(), length=32, salt=None, info=b"ff3imp tokens de Firefly").derive(
            secreto.get_secret_value().encode()
        )
        self._aes = AESGCM(clave)

    def cifrar(self, usuario: str, token: SecretStr) -> str:
        nonce = os.urandom(_NONCE)
        cifrado = self._aes.encrypt(nonce, token.get_secret_value().encode(), usuario.encode())
        return base64.b64encode(nonce + cifrado).decode()

    def descifrar(self, usuario: str, cifrado: str) -> SecretStr | None:
        """None si se cifró con otro secreto: hay que volver a cargarlo."""
        datos = base64.b64decode(cifrado)
        try:
            claro = self._aes.decrypt(datos[:_NONCE], datos[_NONCE:], usuario.encode())
        except InvalidTag:
            _log.warning("No se puede leer el token de %s: ¿cambió WEB_SESSION_SECRET?", usuario)
            return None
        return SecretStr(claro.decode())
