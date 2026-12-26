import pytest
from fastapi.testclient import TestClient

from ff3imp.api import crear_app
from ff3imp.config import ErrorConfig, cargar_config


@pytest.fixture
def front(raiz, monkeypatch):
    with (raiz / ".env").open("a") as env:
        env.write(f"WEB_SESSION_SECRET={'s' * 32}\n")
    carpeta = raiz / "front"
    (carpeta / "assets").mkdir(parents=True)
    (carpeta / "index.html").write_text("<title>importador</title>")
    (carpeta / "assets" / "index-abc123.js").write_text("1")
    monkeypatch.setenv("FF3IMP_FRONT", str(carpeta))
    return carpeta


def test_sirve_el_front_y_la_api(front, raiz):
    c = TestClient(crear_app(cargar_config(raiz)))
    inicio = c.get("/")
    assert "importador" in inicio.text
    assert inicio.headers["cache-control"] == "no-cache"
    assert "immutable" in c.get("/assets/index-abc123.js").headers["cache-control"]
    assert c.get("/api/me").status_code == 401
    # una ruta que no existe responde con la forma de error de la API
    for ruta in ("/api/nada", "/nada"):
        r = c.get(ruta)
        assert (r.status_code, r.json()["error"]["codigo"]) == (404, "no_encontrado")


@pytest.mark.parametrize(
    "ruta", ["/../.env", "/%2e%2e/.env", "/..%2f.env", "/assets/%2e%2e/%2e%2e/.env"]
)
def test_no_sirve_archivos_de_afuera(front, raiz, ruta):
    assert TestClient(crear_app(cargar_config(raiz))).get(ruta).status_code == 404


def test_sin_front_solo_esta_la_api(front, raiz, monkeypatch):
    monkeypatch.delenv("FF3IMP_FRONT")
    assert TestClient(crear_app(cargar_config(raiz))).get("/").status_code == 404


def test_front_sin_construir(front, raiz):
    (front / "index.html").unlink()
    with pytest.raises(ErrorConfig, match="index.html"):
        crear_app(cargar_config(raiz))
