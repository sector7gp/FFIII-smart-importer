import os
from pathlib import Path

import bcrypt
import pytest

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
        if variable.startswith(("FF3_", "WEB_")):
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
