"""Operaciones sobre usuarios. La CLI y la API solo llaman a estas funciones.

Hay dos clases de usuario: los del servidor (cuentas.yaml y .env) y los creados por la web.
Si un nombre está en los dos lados, vale el del servidor.
"""

import hashlib
import re
import secrets
from datetime import datetime
from threading import Lock
from typing import Literal

import httpx
from pydantic import BaseModel, SecretStr

from ff3imp.auth import BYTES_BCRYPT, Autenticador, Credencial, generar_hash
from ff3imp.config import Config, Usuario
from ff3imp.ff3 import ClienteFF3, NoAutorizadoFF3
from ff3imp.revision import DatosInvalidos
from ff3imp.servicio import ahora, ruta_base
from ff3imp.servicio_cuentas import con_cuentas
from ff3imp.usuarios import Cifrador, UsuariosWeb, UsuarioWeb

PASSWORD_MINIMA = 12
_NOMBRE = re.compile(r"[a-z0-9_]{3,30}")
_TOKEN = re.compile(r"[!-~]{1,4096}")  # sin espacios ni caracteres que no van en un encabezado
_LETRAS = "abcdefghjkmnpqrstuvwxyz23456789"  # sin las que se confunden: i, l, o, 0, 1
_TOKENS = Lock()  # dos personas no pueden guardar a la vez el mismo token


class Perfil(BaseModel):
    usuario: str
    admin: bool
    gestion: Literal["servidor", "web"]
    debe_cambiar_password: bool
    tiene_token: bool


class DatosUsuario(Perfil):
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


def perfil(config: Config, usuario: str) -> Perfil:
    u = _repo(config).uno(usuario) if usuario in config.web else None
    return Perfil(
        usuario=usuario,
        admin=usuario == config.admin,
        gestion="web" if u else "servidor",
        debe_cambiar_password=bool(u and u.provisoria),
        tiene_token=usuario in config.tokens,
    )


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
    return yo.email


def _repo(config: Config) -> UsuariosWeb:
    return UsuariosWeb(ruta_base(config))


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
    u = _repo(config).uno(usuario) if usuario in config.web else None
    return DatosUsuario(
        **perfil(config, usuario).model_dump(),
        activo=u.activo if u else usuario in config.passwords,
        creado=u.creado if u else None,
    )


def _provisoria() -> str:
    """Fácil de dictar: cuatro grupos de cuatro."""
    return "-".join("".join(secrets.choice(_LETRAS) for _ in range(4)) for _ in range(4))
