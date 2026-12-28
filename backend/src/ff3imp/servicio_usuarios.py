"""Operaciones sobre usuarios. La CLI y la API solo llaman a estas funciones.

Hay dos clases de usuario: los del servidor (cuentas.yaml y .env) y los creados por la web.
Si un nombre está en los dos lados, vale el del servidor.
"""

import hashlib
import logging
import re
import secrets
import unicodedata
from datetime import datetime
from threading import Lock
from typing import Any, Literal

import httpx
from pydantic import BaseModel, SecretStr

from ff3imp.auth import BYTES_BCRYPT, Autenticador, Credencial, generar_hash
from ff3imp.config import Config, Usuario
from ff3imp.ff3 import ClienteFF3, ErrorFF3, NoAutorizadoFF3
from ff3imp.nombres import Nombres
from ff3imp.revision import DatosInvalidos
from ff3imp.servicio import ahora, ruta_base
from ff3imp.servicio_cuentas import con_cuentas
from ff3imp.usuarios import Cifrador, UsuariosWeb, UsuarioWeb

_log = logging.getLogger(__name__)
PASSWORD_MINIMA = 12
NOMBRE_MAXIMO = 40
_ESPERA_LOGIN = 3.0  # segundos
_CONTROL = {"Cc", "Cs", "Zl", "Zp"}  # saltos de línea y otros que no van en un nombre
_NOMBRE = re.compile(r"[a-z0-9_]{3,30}")
_TOKEN = re.compile(r"[!-~]{1,4096}")  # sin espacios ni caracteres que no van en un encabezado
_LETRAS = "abcdefghjkmnpqrstuvwxyz23456789"  # sin las que se confunden: i, l, o, 0, 1
_TOKENS = Lock()  # dos personas no pueden guardar a la vez el mismo token


class _Base(BaseModel):
    usuario: str
    admin: bool
    gestion: Literal["servidor", "web"]
    debe_cambiar_password: bool
    tiene_token: bool


class Perfil(_Base):
    """Como se ve a sí mismo el usuario logueado."""

    nombre: str
    nombre_personalizado: bool


class DatosUsuario(_Base):
    """Como lo ve el administrador."""

    nombre: str | None  # solo si lo eligió: el otro sale de su email
    activo: bool
    creado: datetime | None


class UsuarioNoExiste(Exception):
    pass


class UsuarioExistente(Exception):
    pass


class DefinidoEnServidor(Exception):
    pass


class TokenDeOtroUsuario(Exception):
    pass


def vigente(config: Config) -> Config:
    """La configuración con los usuarios creados por la web y las cuentas de todos."""
    propios = _de_la_web(config)
    cifrador = Cifrador(config.secreto_sesion) if config.secreto_sesion else None
    tokens = {
        u.usuario: token
        for u in propios
        if cifrador and u.token_cifrado
        if (token := cifrador.descifrar(u.usuario, u.token_cifrado))
    }
    nuevos = {u.usuario: Usuario(token_env="") for u in propios}
    return con_cuentas(
        config.model_copy(
            update={
                "usuarios": config.usuarios | nuevos,
                "tokens": config.tokens | tokens,
                "web": frozenset(nuevos),
            }
        )
    )


def credencial(config: Config, usuario: str) -> Credencial | None:
    """Para el login. None si no existe, no tiene contraseña o está desactivado."""
    if usuario in config.usuarios:
        if (clave := config.passwords.get(usuario)) is None:
            return None
        # Si cambia el hash en el .env, se cierran las sesiones abiertas.
        huella = hashlib.sha256(clave.get_secret_value().encode()).hexdigest()[:16]
        return Credencial(clave, huella)
    u = _repo(config).uno(usuario)
    return Credencial(u.password_hash, u.sesion) if u and u.activo else None


def debe_cambiar_password(config: Config, usuario: str) -> bool:
    u = _de_web(config, usuario)
    return bool(u and u.provisoria)


def perfil(config: Config, usuario: str) -> Perfil:
    """No consulta Firefly: se pide al abrir la app."""
    guardado = _nombres(config).uno(usuario)
    nombre = guardado.elegido
    if nombre is None and guardado.email and guardado.huella == _huella(config, usuario):
        nombre = guardado.email.split("@")[0][:NOMBRE_MAXIMO]
    return Perfil(
        **_base(config, usuario, _de_web(config, usuario)),
        nombre=nombre or usuario,
        nombre_personalizado=guardado.elegido is not None,
    )


def cambiar_nombre(config: Config, usuario: str, nombre: str | None) -> Perfil:
    """None vuelve al nombre por defecto."""
    if nombre is not None:
        nombre = nombre.strip()
        visible = any(c.isprintable() for c in nombre)
        una_linea = not any(unicodedata.category(c) in _CONTROL for c in nombre)
        if not (visible and una_linea and len(nombre) <= NOMBRE_MAXIMO):
            raise DatosInvalidos(
                "nombre", f"Tiene que tener de 1 a {NOMBRE_MAXIMO} caracteres, en una sola línea."
            )
    _nombres(config).elegir(usuario, nombre)
    return perfil(config, usuario)


def conocer_email(
    config: Config, usuario: str, *, transporte: httpx.BaseTransport | None = None
) -> None:
    """Al iniciar sesión: lee de Firefly el email, si no se conoce el del token actual.

    Es solo para mostrar un nombre: si Firefly no responde pronto, se sigue sin él.
    """
    huella = _huella(config, usuario)
    if huella is None or _nombres(config).uno(usuario).huella == huella:
        return
    try:
        with ClienteFF3(
            config.ff3_url,
            config.tokens[usuario],
            transporte=transporte,
            espera=_ESPERA_LOGIN,
            intentos=1,
        ) as ff3:
            email = ff3.usuario().email
    except ErrorFF3 as e:
        _log.warning("No se pudo leer de Firefly el email de %s: %s", usuario, e)
        return
    _nombres(config).guardar_email(usuario, email, huella)


def listar(config: Config) -> list[DatosUsuario]:
    """El administrador primero, y después por nombre."""
    return sorted(
        (_datos(config, nombre) for nombre in config.usuarios),
        key=lambda u: (not u.admin, u.usuario),
    )


def crear(config: Config, usuario: str) -> tuple[DatosUsuario, str]:
    """El usuario y su contraseña provisoria, que no se vuelve a mostrar."""
    if not _NOMBRE.fullmatch(usuario):
        raise DatosInvalidos(
            "usuario", "Usá de 3 a 30 letras minúsculas sin acento, números o guion bajo."
        )
    password = _provisoria()
    nuevo = UsuarioWeb(
        usuario=usuario,
        password_hash=SecretStr(generar_hash(password)),
        provisoria=True,
        activo=True,
        sesion=secrets.token_hex(8),
        creado=ahora(),
    )
    existentes = {n.casefold() for n in config.usuarios}
    if usuario in existentes or not _repo(config).crear(nuevo):
        raise UsuarioExistente
    return _datos(vigente(config), usuario), password


def activar(config: Config, usuario: str, activo: bool) -> DatosUsuario:
    u = _editable(config, usuario)
    if u.activo != activo:
        _repo(config).activar(usuario, activo, secrets.token_hex(8))
    return _datos(config, usuario)


def resetear_password(config: Config, usuario: str) -> tuple[DatosUsuario, str]:
    _editable(config, usuario)
    password = _provisoria()
    _repo(config).cambiar_password(
        usuario,
        generar_hash(password),
        secrets.token_hex(8),
        provisoria=True,
        anterior=None,
    )
    return _datos(config, usuario), password


def cambiar_password(
    config: Config, auth: Autenticador, usuario: str, actual: str, nueva: str
) -> None:
    u = _editable(config, usuario)
    if len(nueva) < PASSWORD_MINIMA or len(nueva.encode()) > BYTES_BCRYPT:
        raise DatosInvalidos(
            "nueva", f"Tiene que tener {PASSWORD_MINIMA} caracteres o más, hasta {BYTES_BCRYPT}."
        )
    if nueva == actual:
        raise DatosInvalidos("nueva", "Tiene que ser distinta de la actual.")
    # Pasa por el límite de intentos: con una sesión ajena no se puede adivinar la contraseña.
    if not auth.verificar(usuario, actual) or not _repo(config).cambiar_password(
        usuario,
        generar_hash(nueva),
        secrets.token_hex(8),
        provisoria=False,
        anterior=u.password_hash.get_secret_value(),
    ):
        raise DatosInvalidos("actual", "La contraseña actual no es correcta.")


def guardar_token(
    config: Config, usuario: str, token: str, *, transporte: httpx.BaseTransport | None = None
) -> str:
    """Lo comprueba contra Firefly, solo con lecturas, y devuelve el email de su dueño."""
    u = _editable(config, usuario)
    assert config.secreto_sesion is not None  # la API no arranca sin él
    token = token.strip()
    if not _TOKEN.fullmatch(token):
        raise DatosInvalidos("token", "No es un token válido.")
    secreto = SecretStr(token)

    def dueno(t: SecretStr):
        with ClienteFF3(config.ff3_url, t, transporte=transporte) as ff3:
            return ff3.usuario()

    with _TOKENS:
        try:
            yo = dueno(secreto)
        except NoAutorizadoFF3:
            raise DatosInvalidos("token", "Firefly no acepta este token.") from None
        # Con otro Firefly, los ids de las cuentas ya configuradas serían de otras cuentas.
        if u.ff3_usuario not in (None, yo.id) and config.usuarios[usuario].cuentas:
            raise TokenDeOtroUsuario
        for otro in _de_la_web(config):
            if otro.usuario != usuario and otro.activo and otro.ff3_usuario == yo.id:
                raise TokenDeOtroUsuario
        for nombre in config.usuarios.keys() - config.web:
            if nombre not in config.tokens:
                continue
            try:
                if dueno(config.tokens[nombre]).id == yo.id:
                    raise TokenDeOtroUsuario
            except NoAutorizadoFF3:  # venció el de ese usuario: no hay con qué comparar
                continue
        cifrado = Cifrador(config.secreto_sesion).cifrar(usuario, secreto)
        _repo(config).guardar_token(usuario, cifrado, yo.id)
        _nombres(config).guardar_email(usuario, yo.email, _huella_de(secreto))
    return yo.email


def _repo(config: Config) -> UsuariosWeb:
    return UsuariosWeb(ruta_base(config))


def _nombres(config: Config) -> Nombres:
    return Nombres(ruta_base(config))


def _huella_de(token: SecretStr) -> str:
    return hashlib.sha256(token.get_secret_value().encode()).hexdigest()[:16]


def _huella(config: Config, usuario: str) -> str | None:
    token = config.tokens.get(usuario)
    return _huella_de(token) if token else None


def _de_web(config: Config, usuario: str) -> UsuarioWeb | None:
    return _repo(config).uno(usuario) if usuario in config.web else None


def _base(config: Config, usuario: str, u: UsuarioWeb | None) -> dict[str, Any]:
    return {
        "usuario": usuario,
        "admin": usuario == config.admin,
        "gestion": "web" if u else "servidor",
        "debe_cambiar_password": bool(u and u.provisoria),
        "tiene_token": usuario in config.tokens,
    }


def _de_la_web(config: Config) -> list[UsuarioWeb]:
    del_servidor = config.usuarios.keys() - config.web
    return [u for u in _repo(config).todos() if u.usuario not in del_servidor]


def _editable(config: Config, usuario: str) -> UsuarioWeb:
    if usuario in config.usuarios and usuario not in config.web:
        raise DefinidoEnServidor
    if (u := _repo(config).uno(usuario)) is None:
        raise UsuarioNoExiste
    return u


def _datos(config: Config, usuario: str) -> DatosUsuario:
    u = _de_web(config, usuario)
    return DatosUsuario(
        **_base(config, usuario, u),
        nombre=_nombres(config).uno(usuario).elegido,
        activo=u.activo if u else usuario in config.passwords,
        creado=u.creado if u else None,
    )


def _provisoria() -> str:
    """Fácil de dictar: cuatro grupos de cuatro."""
    return "-".join("".join(secrets.choice(_LETRAS) for _ in range(4)) for _ in range(4))
