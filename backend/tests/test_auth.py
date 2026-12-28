import pytest
from itsdangerous import URLSafeTimedSerializer
from pydantic import SecretStr
from typer.testing import CliRunner

from ff3imp.auth import (
    BLOQUEO,
    DURACION_SESION,
    INTENTOS,
    Autenticador,
    Credencial,
    DemasiadosIntentos,
)
from ff3imp.cli import app
from ff3imp.config import ErrorConfig, cargar_config
from ff3imp.servicio_usuarios import credencial

SECRETO = SecretStr("s" * 32)


def de(hashes, sesion="1"):
    return lambda u: Credencial(SecretStr(hashes[u]), sesion) if u in hashes else None


@pytest.fixture
def reloj():
    return [1000.0]


@pytest.fixture
def auth(hash_uno, reloj):
    return Autenticador(SECRETO, de({"usuario1": hash_uno}), reloj=lambda: reloj[0])


def test_login_y_sesion(auth):
    assert auth.usuario_de(auth.login("usuario1", "clave-uno")) == "usuario1"


@pytest.mark.parametrize(
    ("usuario", "password"),
    [("usuario1", "otra"), ("usuario1", ""), ("nadie", "clave-uno"), ("nadie", "-")],
)
def test_datos_incorrectos(auth, usuario, password):
    assert auth.login(usuario, password) is None


def test_una_password_larguisima_no_rompe(auth):
    assert auth.login("usuario1", "ñ" * 100) is None


@pytest.mark.parametrize("token", [None, "", "usuario1", "InVzdWFyaW8xIg.aaaaaa.bbbb"])
def test_token_invalido(auth, token):
    assert auth.usuario_de(token) is None


def test_token_firmado_con_otro_secreto(auth, hash_uno):
    otro = Autenticador(SecretStr("x" * 32), de({"usuario1": hash_uno}))
    assert auth.usuario_de(otro.login("usuario1", "clave-uno")) is None


def test_token_de_un_usuario_que_ya_no_existe(auth):
    token = auth.login("usuario1", "clave-uno")
    assert Autenticador(SECRETO, de({})).usuario_de(token) is None


def test_otra_sesion_cierra_las_abiertas(auth, hash_uno):
    token = auth.login("usuario1", "clave-uno")
    otra = Autenticador(SECRETO, de({"usuario1": hash_uno}, sesion="2"))
    assert otra.usuario_de(token) is None


def test_una_cookie_de_la_version_anterior_no_rompe(auth):
    viejo = URLSafeTimedSerializer(SECRETO.get_secret_value(), salt="sesion").dumps("usuario1")
    assert auth.usuario_de(viejo) is None


def test_la_sesion_vence(auth, monkeypatch):
    import time

    token = auth.login("usuario1", "clave-uno")
    ahora = time.time()
    monkeypatch.setattr(time, "time", lambda: ahora + DURACION_SESION - 5)
    assert auth.usuario_de(token) == "usuario1"
    monkeypatch.setattr(time, "time", lambda: ahora + DURACION_SESION + 5)
    assert auth.usuario_de(token) is None


def test_bloquea_despues_de_varios_fallos_y_despues_libera(auth, reloj):
    for _ in range(INTENTOS):
        assert auth.login("usuario1", "mal") is None
    with pytest.raises(DemasiadosIntentos) as e:
        auth.login("usuario1", "clave-uno")
    assert 0 < e.value.segundos <= BLOQUEO + 1
    # el bloqueo es por usuario
    assert auth.login("nadie", "mal") is None
    reloj[0] += BLOQUEO + 1
    assert auth.login("usuario1", "clave-uno")


def test_un_login_correcto_reinicia_la_cuenta(auth):
    for _ in range(3):
        for _ in range(INTENTOS - 1):
            auth.login("usuario1", "mal")
        assert auth.login("usuario1", "clave-uno")


def test_hash_password_sirve_en_el_env(raiz):
    r = CliRunner().invoke(app, ["hash-password"], input="mi clave\nmi clave\n")
    assert r.exit_code == 0
    linea = r.output.strip().splitlines()[-1]
    with (raiz / ".env").open("a") as env:
        env.write(f"WEB_PASSWORD_USUARIO1={linea}\n")
    config = cargar_config(raiz)
    assert Autenticador(SECRETO, lambda u: credencial(config, u)).login("usuario1", "mi clave")


def test_password_sin_hashear_en_el_env(raiz):
    with (raiz / ".env").open("a") as env:
        env.write("WEB_PASSWORD_USUARIO1=mi-clave-en-texto\n")
    with pytest.raises(ErrorConfig, match="WEB_PASSWORD_USUARIO1") as e:
        cargar_config(raiz)
    assert "mi-clave-en-texto" not in str(e.value)
