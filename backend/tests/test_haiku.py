"""Caché de categorías y clasificador con Haiku, contra una API de Claude simulada."""

import json
from datetime import datetime
from decimal import Decimal

import anthropic
import httpx2
import pytest
from pydantic import SecretStr

from ff3imp import servicio
from ff3imp.bootstrap import por_comercio
from ff3imp.cache import CacheCategorias, Recordada
from ff3imp.clasificador_llm import Clasificador, ErrorClasificador
from ff3imp.config import cargar_config
from ff3imp.ff3 import Categorizada

AHORA = datetime(2026, 12, 26, 12)
CLAVE = "sk-ant-de-mentira"


class ClaudeFalso:
    """Responde a todos los comercios con la misma categoría, salvo que se indique otra cosa."""

    def __init__(self) -> None:
        self.pedidos: list[dict] = []
        self.categoria, self.confianza = "Hogar", "alta"
        self.estado, self.motivo = 200, "end_turn"
        self.texto: str | None = None
        self.sin_conexion = False

    def cliente(self) -> anthropic.DefaultHttpxClient:
        return anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(self._responder))

    @property
    def comercios(self) -> list[str]:
        return [c["comercio"] for c in self._datos()["comercios"]]

    @property
    def ejemplos(self) -> list[dict]:
        return self._datos()["ejemplos"]

    def _datos(self) -> dict:
        return json.loads(self.pedidos[-1]["messages"][0]["content"])

    def _responder(self, req: httpx2.Request) -> httpx2.Response:
        assert req.url.host == "api.anthropic.com" and req.url.path == "/v1/messages"
        self.pedidos.append(json.loads(req.content))
        if self.sin_conexion:
            raise httpx2.ConnectError("sin red")
        if self.estado != 200:
            error = {"type": "error", "error": {"type": "error", "message": "detalle interno"}}
            return httpx2.Response(self.estado, json=error, headers={"x-should-retry": "false"})
        resultados = [
            {"id": c["id"], "categoria": self.categoria, "confianza": self.confianza}
            for c in self._datos()["comercios"]
        ]
        texto = self.texto if self.texto is not None else json.dumps({"resultados": resultados})
        return httpx2.Response(
            200,
            json={
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": "claude-haiku-5-5",
                "content": [
                    {"type": "thinking", "thinking": "", "signature": "x"},
                    {"type": "text", "text": texto},
                ],
                "stop_reason": self.motivo,
                "stop_sequence": None,
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
        )


@pytest.fixture
def claude(monkeypatch):
    falso = ClaudeFalso()
    monkeypatch.setattr(
        servicio,
        "_clasificador",
        lambda c: Clasificador(c.clave_anthropic, c.modelo_categorias, http_client=falso.cliente()),
    )
    return falso


@pytest.fixture
def config(raiz, config):
    """Sin reglas y con clave: todo lo nuevo se le pregunta a Haiku."""
    (raiz / "config/reglas.yaml").unlink()
    with (raiz / ".env").open("a") as env:
        env.write(f"ANTHROPIC_API_KEY={CLAVE}\n")
    return cargar_config(raiz)


def clasificar(claude, comercios=None, ejemplos=None):
    c = Clasificador(SecretStr(CLAVE), "claude-haiku-5-5", http_client=claude.cliente())
    return c.clasificar(comercios or {"KIOSCO": Decimal("-10.50")}, ["Hogar"], ejemplos or {})


def origenes(plan):
    return {f.categoria_origen for f in plan.filas}


def cache(config):
    return CacheCategorias(servicio.ruta_base(config))


# Clasificador


def test_el_pedido_lleva_solo_lo_necesario_y_una_lista_cerrada(claude):
    ejemplos = {f"COMERCIO {i}": "Hogar" for i in range(40)}
    clasificar(claude, ejemplos=ejemplos)

    pedido = claude.pedidos[0]
    assert pedido["model"] == "claude-haiku-5-5"
    datos = json.loads(pedido["messages"][0]["content"])
    assert datos["comercios"] == [{"id": 0, "comercio": "KIOSCO", "importe": "-10.50"}]
    assert len(datos["ejemplos"]) == 30
    esquema = pedido["output_config"]["format"]["schema"]
    item = esquema["properties"]["resultados"]["items"]
    assert item["properties"]["categoria"]["enum"] == ["Hogar", "sin_categoria"]


def test_ignora_ids_y_categorias_que_no_existen(claude):
    claude.texto = json.dumps(
        {
            "resultados": [
                {"id": 0, "categoria": "Inventada", "confianza": "alta"},
                {"id": 7, "categoria": "Hogar", "confianza": "alta"},
                {"id": -1, "categoria": "Hogar", "confianza": "alta"},
            ]
        }
    )
    assert clasificar(claude) == {}


@pytest.mark.parametrize(
    "cambio",
    [
        {"estado": 401},
        {"estado": 404},
        {"estado": 429},
        {"estado": 500},
        {"sin_conexion": True},
        {"motivo": "max_tokens"},
        {"motivo": "refusal"},
        {"texto": "no es json"},
        {"texto": ""},
    ],
    ids=str,
)
def test_toda_falla_es_un_error_sin_datos_ni_clave(claude, cambio, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda _: None)
    for campo, valor in cambio.items():
        setattr(claude, campo, valor)
    with pytest.raises(ErrorClasificador) as e:
        clasificar(claude)
    assert not any(x in str(e.value) for x in (CLAVE, "KIOSCO", "detalle interno"))


# En el plan


def test_una_sola_llamada_y_la_segunda_vez_sale_de_la_cache(claude, planear):
    plan = planear()
    assert "haiku" in origenes(plan)
    assert len(claude.pedidos) == 1
    assert len(claude.comercios) == len(set(claude.comercios))
    assert not any(ch.isdigit() for c in claude.comercios for ch in c)

    otra = planear()
    assert len(claude.pedidos) == 1
    assert "cache" in origenes(otra) and "haiku" not in origenes(otra)
    assert [m.categoria for m in otra.nuevos] == [m.categoria for m in plan.nuevos]


def test_no_se_pregunta_por_transferencias_ni_por_lo_ya_cargado(claude, planear, cargar):
    plan = planear()
    enviados = set(claude.comercios)
    assert not enviados & {
        servicio.comercio(m.descripcion) for m in plan.nuevos if m.tipo == "transferencia"
    }
    cargar(plan)
    claude.pedidos.clear()
    assert not planear(recategorizar=True).nuevos
    assert claude.pedidos == []


@pytest.mark.parametrize(
    "respuesta", [("Hogar", "baja"), ("sin_categoria", "alta")], ids=["baja", "ninguna"]
)
def test_lo_dudoso_queda_sin_categoria_y_no_se_repregunta(claude, planear, respuesta):
    claude.categoria, claude.confianza = respuesta
    plan = planear()
    assert origenes(plan) == {None}
    assert any("sin_categoria" in m.flags for m in plan.nuevos)

    planear()
    assert len(claude.pedidos) == 1

    claude.categoria, claude.confianza = "Salud", "alta"
    assert "haiku" in origenes(planear(recategorizar=True))
    assert len(claude.pedidos) == 2


def test_si_la_api_falla_el_plan_sale_igual_y_se_reintenta_despues(claude, planear):
    claude.estado = 401
    plan = planear()
    assert plan.nuevos and origenes(plan) == {None}
    assert "ANTHROPIC_API_KEY no es válida" in plan.avisos[0]

    claude.estado = 200
    assert "haiku" in origenes(planear())


def test_sin_clave_no_se_llama(claude, planear, config, monkeypatch):
    sin_clave = config.model_copy(update={"clave_anthropic": None})
    preparar = servicio.preparar_plan
    monkeypatch.setattr(servicio, "preparar_plan", lambda _, *a, **k: preparar(sin_clave, *a, **k))
    plan = planear()
    assert plan.nuevos and plan.avisos == [] and claude.pedidos == []


def test_lo_confirmado_gana_y_sirve_de_ejemplo(claude, planear, config):
    claude.confianza = "baja"  # para que haya algo que volver a preguntar
    descripcion = next(m.descripcion for m in planear().nuevos if "sin_categoria" in m.flags)
    cache(config).confirmar("usuario1", descripcion, "Salud", AHORA)

    plan = planear(recategorizar=True)
    assert {m.categoria for m in plan.nuevos if m.descripcion == descripcion} == {"Salud"}
    assert servicio.comercio(descripcion) not in claude.comercios
    assert claude.ejemplos == [{"comercio": servicio.comercio(descripcion), "categoria": "Salud"}]


def test_una_categoria_borrada_en_firefly_se_vuelve_a_preguntar(claude, planear, ff3):
    planear()
    ff3.categorias = ["Salud"]
    claude.categoria = "Salud"
    plan = planear()
    assert len(claude.pedidos) == 2
    assert {m.categoria for m in plan.nuevos} <= {"Salud", None}


# Caché


def test_quien_pisa_a_quien(config):
    c = cache(config)

    def guardar(origen, categoria):
        c.guardar("usuario1", {"KIOSCO": Recordada(categoria=categoria, origen=origen)}, AHORA)
        return c.todas("usuario1")["KIOSCO"].categoria

    assert guardar("haiku", "A") == "A"
    assert guardar("bootstrap", "B") == "B"
    assert guardar("haiku", "C") == "B"
    assert guardar("bootstrap", "D") == "D"
    c.confirmar("usuario1", "KIOSCO", "E", AHORA)
    assert guardar("haiku", "F") == "E"
    assert guardar("bootstrap", "G") == "E"
    assert c.todas("usuario2") == {}


def test_del_historial_solo_se_recuerda_lo_claro():
    historial = [
        Categorizada(descripcion=d, categoria=c)
        for d, c in [
            ("KIOSCO SUR 12", "Alimentos"),
            ("KIOSCO SUR 34", "Alimentos"),
            ("BAZAR", "Hogar"),
            ("BAZAR", "Salud"),
            ("123", "Hogar"),
        ]
    ]
    assert por_comercio(historial) == {"KIOSCO SUR": "Alimentos"}


def test_bootstrap_llena_la_cache(config, ff3, monkeypatch):
    historial = [Categorizada(descripcion="KIOSCO SUR 12", categoria="Hogar")]
    monkeypatch.setattr("ff3imp.ff3.ClienteFF3.categorizadas", lambda *_: historial)
    servicio.proponer_reglas(
        config, "usuario1", AHORA.date(), AHORA.date(), transporte=ff3.transporte
    )
    assert cache(config).todas("usuario1") == {
        "KIOSCO SUR": Recordada(categoria="Hogar", origen="bootstrap")
    }
