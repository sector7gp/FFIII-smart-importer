"""Configuración local: `.env` y `config/cuentas.yaml` (PLAN.md §4)."""

import os
import re
from pathlib import Path
from typing import Annotated, Self

import yaml
from dotenv import dotenv_values
from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    RootModel,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)

from ff3imp.modelo import Moneda

_HASH_BCRYPT = re.compile(r"\$2[aby]\$\d\d\$[./A-Za-z0-9]{53}")


class ErrorConfig(Exception):
    """La configuración falta o es inválida. El mensaje se le puede mostrar al usuario."""


def _id_a_texto(valor: object) -> object:
    # bool es subclase de int: `ff3_id: yes` tiene que fallar, no convertirse en "True".
    return str(valor) if isinstance(valor, int) and not isinstance(valor, bool) else valor


def _a_lista(valor: object) -> object:
    if valor is None:
        return []
    return [valor] if isinstance(valor, str) else valor


class FaltaToken(ErrorConfig):
    """El usuario todavía no tiene token de Firefly."""


class _Modelo(BaseModel):
    # extra="forbid" para que un error de tipeo en una clave no pase inadvertido.
    model_config = ConfigDict(extra="forbid", frozen=True)


class _Patron(_Modelo):
    match: str  # regex sobre la descripción, sin distinguir mayúsculas

    @field_validator("match")
    @classmethod
    def _regex_valida(cls, valor: str) -> str:
        try:
            re.compile(valor)
        except re.error:
            raise ValueError("la regex no es válida") from None
        return valor

    def coincide(self, descripcion: str) -> bool:
        return re.search(self.match, descripcion, re.IGNORECASE) is not None


class Regla(_Patron):
    categoria: str


class ReglaTransferencia(_Patron):
    cuenta: str  # la otra cuenta


class Cuenta(_Modelo):
    ff3_id: Annotated[str | None, BeforeValidator(_id_a_texto)] = None
    moneda: Moneda
    # Lectores que acepta la cuenta; vacía = solo contraparte de transferencias.
    formato: Annotated[list[str], BeforeValidator(_a_lista)]
    # Solo texto: sin comillas, YAML lee 0123 como un número y pierde los ceros.
    tarjetas: list[str] = []
    identificadores: list[str] = []
    # Tarjetas: cuenta desde la que se paga el resumen, por moneda del pago.
    pagos_desde: dict[Moneda, str] = {}
    # Cuentas: cuál es la otra cuenta de una transferencia. Gana la primera que coincide.
    transferencias: list[ReglaTransferencia] = []


class Usuario(_Modelo):
    token_env: str
    cuentas: dict[str, Cuenta] = {}

    @model_validator(mode="after")
    def _otras_cuentas_validas(self) -> Self:
        for clave, cuenta in self.cuentas.items():
            for moneda, origen in cuenta.pagos_desde.items():
                if origen == clave or origen not in self.cuentas:
                    raise ValueError(f"pagos_desde de {clave} no nombra otra cuenta del usuario")
                if self.cuentas[origen].moneda != moneda:
                    raise ValueError(
                        f"pagos_desde de {clave}: la cuenta para {moneda} no es {moneda}"
                    )
            for regla in cuenta.transferencias:
                if regla.cuenta == clave or regla.cuenta not in self.cuentas:
                    raise ValueError(f"transferencias de {clave} no nombra otra cuenta del usuario")
        return self


class _ArchivoCuentas(_Modelo):
    usuarios: dict[str, Usuario]


class _ArchivoReglas(RootModel[dict[str, list[Regla]]]):
    pass


MODELO_CATEGORIAS = "claude-haiku-5-5"


class Config(_Modelo):
    ff3_url: str
    usuarios: dict[str, Usuario]
    tokens: dict[str, SecretStr]
    datos: Path  # carpeta de datos locales, ignorada por git
    reglas: dict[str, list[Regla]] = {}
    # Build del front que sirve la API. Lo define la imagen de Docker; en desarrollo lo sirve Vite.
    front: Path | None = None
    # Sin clave, no se consulta a Haiku.
    clave_anthropic: SecretStr | None = None
    modelo_categorias: str = MODELO_CATEGORIAS
    # Solo los usa la API: la CLI funciona sin ellos.
    secreto_sesion: SecretStr | None = None
    passwords: dict[str, SecretStr] = {}  # hash bcrypt por usuario; sin hash no hay login
    admin: str | None = None  # administra los usuarios de la web
    web: frozenset[str] = frozenset()  # usuarios creados por la web (servicio_usuarios.vigente)

    def token(self, usuario: str) -> SecretStr:
        """Token de Firefly del usuario. Solo se exige el del usuario que se va a usar."""
        if usuario not in self.usuarios:
            conocidos = ", ".join(self.usuarios) or "ninguno"
            raise ErrorConfig(f"El usuario '{usuario}' no está en cuentas.yaml (hay: {conocidos}).")
        if usuario not in self.tokens:
            if usuario in self.web:
                raise FaltaToken("Falta tu token de Firefly: cargalo en la web, en tu perfil.")
            raise FaltaToken(f"Falta {self.usuarios[usuario].token_env} en el .env.")
        return self.tokens[usuario]


def buscar_raiz(desde: Path) -> Path:
    """Primera carpeta, de `desde` hacia arriba, que tiene `config/cuentas.yaml`."""
    for carpeta in (desde, *desde.parents):
        if (carpeta / "config" / "cuentas.yaml").is_file():
            return carpeta
    raise ErrorConfig(
        "No encontré config/cuentas.yaml. Copiá config/cuentas.example.yaml y completalo."
    )


def cargar_config(raiz: Path | None = None) -> Config:
    """Lee la configuración. Las variables de entorno tienen prioridad sobre el `.env`."""
    raiz = raiz or buscar_raiz(Path.cwd())
    # Sin interpolar: los hashes bcrypt contienen "$".
    entorno = {**dotenv_values(raiz / ".env", interpolate=False), **os.environ}

    url = (entorno.get("FF3_URL") or "").strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        raise ErrorConfig("FF3_URL falta en el .env o no empieza con http:// o https://.")

    usuarios = _leer_yaml(raiz / "config" / "cuentas.yaml", _ArchivoCuentas).usuarios

    def secreto(variable: str) -> SecretStr | None:
        valor = (entorno.get(variable) or "").strip()
        return SecretStr(valor) if valor else None

    tokens = {n: t for n, usuario in usuarios.items() if (t := secreto(usuario.token_env))}
    passwords = {n: p for n in usuarios if (p := secreto(f"WEB_PASSWORD_{n.upper()}"))}
    for nombre, valor in passwords.items():
        if not _HASH_BCRYPT.fullmatch(valor.get_secret_value()):
            raise ErrorConfig(
                f"WEB_PASSWORD_{nombre.upper()} no es un hash bcrypt: generalo con"
                " `ff3imp hash-password` y ponelo entre comillas simples."
            )
    ruta_reglas = raiz / "config" / "reglas.yaml"  # opcional
    reglas = _leer_yaml(ruta_reglas, _ArchivoReglas).root if ruta_reglas.exists() else {}
    if sobran := sorted(reglas.keys() - usuarios.keys()):
        raise ErrorConfig(f"reglas.yaml nombra usuarios desconocidos: {', '.join(sobran)}.")
    admin = (entorno.get("WEB_ADMIN") or "").strip() or next(iter(usuarios), None)
    if admin is not None and admin not in usuarios:
        raise ErrorConfig("WEB_ADMIN no nombra un usuario de cuentas.yaml.")
    return Config(
        ff3_url=url,
        usuarios=usuarios,
        tokens=tokens,
        datos=raiz / "data",
        reglas=reglas,
        front=Path(front) if (front := entorno.get("FF3IMP_FRONT")) else None,
        clave_anthropic=secreto("ANTHROPIC_API_KEY"),
        modelo_categorias=(entorno.get("CATEGORIZER_MODEL") or "").strip() or MODELO_CATEGORIAS,
        secreto_sesion=secreto("WEB_SESSION_SECRET"),
        passwords=passwords,
        admin=admin,
    )


def _leer_yaml[M: BaseModel](ruta: Path, modelo: type[M]) -> M:
    try:
        datos = yaml.safe_load(ruta.read_text("utf-8"))
        return modelo.model_validate(datos)
    except OSError as e:
        raise ErrorConfig(f"No se pudo leer {ruta.name}: {e.strerror}.") from None
    except yaml.YAMLError as e:
        marca = getattr(e, "problem_mark", None)
        lugar = f" (línea {marca.line + 1})" if marca else ""
        raise ErrorConfig(f"{ruta.name} no es un YAML válido{lugar}.") from None
    except ValidationError as e:
        # Sin los valores: pueden ser números de cuenta o de tarjeta.
        detalle = "; ".join(
            f"{'.'.join(map(str, err['loc'])) or 'archivo'}: {err['msg']}"
            for err in e.errors(include_input=False, include_url=False)
        )
        raise ErrorConfig(f"{ruta.name} es inválido: {detalle}") from None
