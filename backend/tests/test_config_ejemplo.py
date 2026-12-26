"""Los archivos de ejemplo tienen que servir como punto de partida y no traer secretos."""

import re
from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[2]


@pytest.fixture
def cuentas() -> dict:
    return yaml.safe_load((RAIZ / "config/cuentas.example.yaml").read_text("utf-8"))["usuarios"]


@pytest.fixture
def reglas() -> dict:
    return yaml.safe_load((RAIZ / "config/reglas.example.yaml").read_text("utf-8"))


@pytest.fixture
def env() -> dict[str, str]:
    lineas = (RAIZ / ".env.example").read_text("utf-8").splitlines()
    return dict(li.split("=", 1) for li in lineas if li and not li.startswith("#"))


def test_cada_token_env_esta_en_env_example(cuentas, env):
    for usuario in cuentas.values():
        assert usuario["token_env"] in env


def test_env_example_no_trae_secretos(env):
    secretos = {k: v for k, v in env.items() if re.search("TOKEN|KEY|SECRET|PASSWORD", k)}
    assert secretos
    assert all(v in ("", "''") for v in secretos.values())


def test_cuentas_de_ejemplo_solo_con_valores_genericos(cuentas):
    for usuario in cuentas.values():
        for cuenta in usuario["cuentas"].values():
            assert cuenta["moneda"] in {"ARS", "USD"}
            assert "formato" in cuenta
            assert cuenta["ff3_id"] is None
            for valor in cuenta.get("tarjetas", []) + cuenta.get("identificadores", []):
                assert re.fullmatch(r"<.+>", valor)


def test_reglas_de_ejemplo_validas(cuentas, reglas):
    assert reglas.keys() == cuentas.keys()
    for regla in (r for lista in reglas.values() for r in lista):
        re.compile(regla["match"])
        assert regla["categoria"]


def test_regla_de_ejemplo_escapa_el_asterisco(reglas):
    assert re.search(reglas["usuario1"][0]["match"], "MERPAGO*AUSOL")
