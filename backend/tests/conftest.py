import os
from pathlib import Path

import bcrypt
import pytest
from firefly_falso import FIXTURES, FireflyFalso

from ff3imp import servicio
from ff3imp.config import cargar_config

CUENTAS = """
usuarios:
  usuario1:
    token_env: FF3_TOKEN_USUARIO1
    cuentas:
      caja: { ff3_id: 7, moneda: ARS, formato: galicia_xlsx }
      visa:
        ff3_id: null
        moneda: ARS
        formato: [visa_galicia_v1, visa_galicia_v2]
        tarjetas: ["0123"]
      fima: { ff3_id: "9", moneda: ARS, formato: null }
  usuario2:
    token_env: FF3_TOKEN_USUARIO2
"""


@pytest.fixture
def raiz(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Carpeta con una configuración válida, aislada del entorno real."""
    for variable in list(os.environ):
        if variable.startswith(("FF3_", "WEB_", "ANTHROPIC_", "CATEGORIZER_")):
            monkeypatch.delenv(variable)
    (tmp_path / "config").mkdir()
    (tmp_path / "config/cuentas.yaml").write_text(CUENTAS, "utf-8")
    (tmp_path / ".env").write_text(
        "FF3_URL=https://firefly.test/\nFF3_TOKEN_USUARIO1=token-uno\nFF3_TOKEN_USUARIO2=\n",
        "utf-8",
    )
    return tmp_path


@pytest.fixture(scope="session")
def hash_uno() -> str:
    """Hash de "clave-uno", con el costo mínimo para que los tests sean rápidos."""
    return bcrypt.hashpw(b"clave-uno", bcrypt.gensalt(4)).decode()


@pytest.fixture(scope="session")
def hash_dos() -> str:
    return bcrypt.hashpw(b"clave-dos", bcrypt.gensalt(4)).decode()


# Flujo de carga contra un Firefly en memoria

CUENTAS_CARGA = """
usuarios:
  usuario1:
    token_env: FF3_TOKEN_USUARIO1
    cuentas:
      caja: { ff3_id: 1, moneda: ARS, formato: null }
      caja_usd: { ff3_id: 2, moneda: USD, formato: null }
      visa:
        ff3_id: 3
        moneda: ARS
        formato: [visa_galicia_v1, visa_galicia_v2]
        tarjetas: ["1111", "2222"]
        pagos_desde: { ARS: caja, USD: caja_usd }
      nacion: { ff3_id: 4, moneda: ARS, formato: visa_nacion, tarjetas: ["9999"] }
      mp: { ff3_id: 5, moneda: ARS, formato: mp_mastercard_pdf, tarjetas: ["4444"] }
      galicia:
        { ff3_id: 6, moneda: ARS, formato: galicia_xlsx, identificadores: ["7654321"] }
      galicia_usd: { ff3_id: 7, moneda: USD, formato: galicia_xlsx }
      bna: { ff3_id: 8, moneda: ARS, formato: bna_csv, identificadores: ["20-11111111-2"] }
      mp_cuenta: { ff3_id: 9, moneda: ARS, formato: mp_csv }
"""


@pytest.fixture
def ff3():
    return FireflyFalso()


REGLAS = """
usuario1:
  - { match: "^tienda", categoria: Hogar }
  - { match: "EJEMPLO|PAGO", categoria: Salud }
"""


@pytest.fixture
def config(raiz):
    (raiz / "config/cuentas.yaml").write_text(CUENTAS_CARGA)
    (raiz / "config/reglas.yaml").write_text(REGLAS)
    return cargar_config(raiz)


@pytest.fixture
def planear(config, raiz, ff3, monkeypatch):
    monkeypatch.setattr(
        "ff3imp.lectores.texto_de_pdf", lambda ruta: (FIXTURES / f"{ruta.stem}.txt").read_text()
    )

    def _planear(formato="visa_galicia_v1", **opciones):
        archivo = raiz / f"{formato}.pdf"
        archivo.write_bytes(b"%PDF-")
        return servicio.preparar_plan(
            config, "usuario1", archivo, transporte=ff3.transporte, **opciones
        )

    return _planear


@pytest.fixture
def cargar(config, ff3):
    return lambda plan: servicio.cargar(config, plan, transporte=ff3.transporte)
