"""Contraseñas, sesiones y límite de intentos de login."""

import time
from collections.abc import Callable
from threading import Lock
from typing import NamedTuple

import bcrypt
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pydantic import SecretStr

DURACION_SESION = 12 * 60 * 60
INTENTOS = 5
BLOQUEO = 5 * 60
_SECRETO_MINIMO = 32
BYTES_BCRYPT = 72  # bcrypt no admite contraseñas más largas
_COSTO = 12
# Se compara contra este hash cuando el usuario no existe, para que tarde lo mismo que una
# contraseña incorrecta. No da acceso a nada.
_HASH_FALSO = b"$2b$12$rchVYTV0jXH.finINluSuuQ3gsySUn35SFZ8KXx88uLo97a0Z7QVC"


class Credencial(NamedTuple):
    password_hash: SecretStr
    sesion: str  # si cambia, las sesiones abiertas dejan de servir


class DemasiadosIntentos(Exception):
    def __init__(self, segundos: int) -> None:
        self.segundos = segundos
        super().__init__("Demasiados intentos.")


def generar_hash(password: str) -> str:
    if len(password.encode()) > BYTES_BCRYPT:
        raise ValueError("La contraseña es demasiado larga.")
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(_COSTO)).decode()


class Autenticador:
    def __init__(
        self,
        secreto: SecretStr,
        credencial: Callable[[str], Credencial | None],
        reloj: Callable[[], float] = time.monotonic,
    ) -> None:
        if len(secreto.get_secret_value()) < _SECRETO_MINIMO:
            raise ValueError("el secreto de sesión es demasiado corto")
        self._firmador = URLSafeTimedSerializer(secreto.get_secret_value(), salt="sesion")
        self._credencial = credencial
        self._reloj = reloj
        self._intentos: dict[str, tuple[int, float]] = {}  # usuario → cantidad, vencimiento
        self._candado = Lock()

    def login(self, usuario: str, password: str) -> str | None:
        """Token de sesión, o None si los datos no son correctos."""
        c = self._verificada(usuario, password)
        return self._firmador.dumps([usuario, c.sesion]) if c else None

    def verificar(self, usuario: str, password: str) -> bool:
        return self._verificada(usuario, password) is not None

    def usuario_de(self, token: str | None) -> str | None:
        """Usuario de una sesión vigente."""
        if not token:
            return None
        try:
            datos = self._firmador.loads(token, max_age=DURACION_SESION)
        except BadSignature:  # también cubre las vencidas
            return None
        if not isinstance(datos, list) or len(datos) != 2:  # de una versión anterior
            return None
        usuario, sesion = datos
        c = self._credencial(usuario)
        return usuario if c and c.sesion == sesion else None

    def _verificada(self, usuario: str, password: str) -> Credencial | None:
        # Se cuenta antes de verificar, para que varios pedidos a la vez no pasen el límite.
        self._contar_intento(usuario)
        c = self._credencial(usuario)
        clave = password.encode()
        esperado = c.password_hash.get_secret_value().encode() if c else _HASH_FALSO
        valida = len(clave) <= BYTES_BCRYPT and bcrypt.checkpw(clave, esperado)
        if not valida or c is None:
            return None
        with self._candado:
            self._intentos.pop(usuario, None)
        return c

    def _contar_intento(self, usuario: str) -> None:
        ahora = self._reloj()
        with self._candado:
            self._intentos = {u: i for u, i in self._intentos.items() if i[1] > ahora}
            cantidad, vence = self._intentos.get(usuario, (0, 0.0))
            if cantidad >= INTENTOS:
                raise DemasiadosIntentos(int(vence - ahora) + 1)
            self._intentos[usuario] = (cantidad + 1, ahora + BLOQUEO)
