"""Configuración local: `.env` y `config/cuentas.yaml` (PLAN.md §4)."""

import os
from pathlib import Path
from typing import Annotated, Self

import yaml
from dotenv import dotenv_values
from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    SecretStr,
    ValidationError,
    model_validator,
)

from ff3imp.modelo import Moneda


class ErrorConfig(Exception):
    """La configuración falta o es inválida. El mensaje se le puede mostrar al usuario."""


def _id_a_texto(valor: object) -> object:
    # bool es subclase de int: `ff3_id: yes` tiene que fallar, no convertirse en "True".
    return str(valor) if isinstance(valor, int) and not isinstance(valor, bool) else valor


def _a_lista(valor: object) -> object:
    if valor is None:
        return []
    return [valor] if isinstance(valor, str) else valor


class _Modelo(BaseModel):
    # extra="forbid" para que un error de tipeo en una clave no pase inadvertido.
    model_config = ConfigDict(extra="forbid", frozen=True)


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


class Usuario(_Modelo):
    token_env: str
    cuentas: dict[str, Cuenta] = {}

    @model_validator(mode="after")
    def _pagos_desde_validos(self) -> Self:
        for clave, cuenta in self.cuentas.items():
            for moneda, origen in cuenta.pagos_desde.items():
                if origen == clave or origen not in self.cuentas:
                    raise ValueError(f"pagos_desde de {clave} no nombra otra cuenta del usuario")
                if self.cuentas[origen].moneda != moneda:
                    raise ValueError(
                        f"pagos_desde de {clave}: la cuenta para {moneda} no es {moneda}"
                    )
        return self


class _ArchivoCuentas(_Modelo):
    usuarios: dict[str, Usuario]


class Config(_Modelo):
    ff3_url: str
    usuarios: dict[str, Usuario]
    tokens: dict[str, SecretStr]

    def token(self, usuario: str) -> SecretStr:
        """Token de Firefly del usuario. Solo se exige el del usuario que se va a usar."""
        if usuario not in self.usuarios:
            conocidos = ", ".join(self.usuarios) or "ninguno"
            raise ErrorConfig(f"El usuario '{usuario}' no está en cuentas.yaml (hay: {conocidos}).")
        if usuario not in self.tokens:
            raise ErrorConfig(f"Falta {self.usuarios[usuario].token_env} en el .env.")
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

    usuarios = _leer_cuentas(raiz / "config" / "cuentas.yaml")
    tokens = {
        nombre: SecretStr(token)
        for nombre, usuario in usuarios.items()
        if (token := (entorno.get(usuario.token_env) or "").strip())
    }
    return Config(ff3_url=url, usuarios=usuarios, tokens=tokens)


def _leer_cuentas(ruta: Path) -> dict[str, Usuario]:
    try:
        datos = yaml.safe_load(ruta.read_text("utf-8"))
        return _ArchivoCuentas.model_validate(datos).usuarios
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
