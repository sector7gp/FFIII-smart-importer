"""Revisar y cargar por la API, contra un Firefly en memoria."""

import httpx
import pytest
from fastapi.testclient import TestClient
from firefly_falso import FIXTURES

from ff3imp import servicio
from ff3imp.api import crear_app
from ff3imp.config import cargar_config


def pdf(formato, *cambios):
    texto = (FIXTURES / f"{formato}.txt").read_text("utf-8")
    for viejo, nuevo in cambios:
        assert viejo in texto
        texto = texto.replace(viejo, nuevo)
    return b"%PDF-1.4\n" + texto.encode()


@pytest.fixture
def abrir(config, raiz, ff3, hash_uno, monkeypatch):
    """Arranca la API, como después de un reinicio, y entra como usuario1."""
    monkeypatch.setattr(
        "ff3imp.lectores.texto_de_pdf",
        lambda ruta: ruta.read_bytes().removeprefix(b"%PDF-1.4\n").decode(),
    )
    with (raiz / ".env").open("a") as env:
        env.write(f"WEB_SESSION_SECRET={'s' * 32}\nWEB_PASSWORD_USUARIO1='{hash_uno}'\n")

    def _abrir():
        app = crear_app(cargar_config(raiz), transporte=ff3.transporte)
        c = TestClient(app, raise_server_exceptions=False)
        r = c.post("/api/auth/login", json={"usuario": "usuario1", "password": "clave-uno"})
        assert r.status_code == 200
        return c

    return _abrir


@pytest.fixture
def api(abrir):
    return abrir()


class Revision:
    """Una subida vista desde el navegador."""

    def __init__(self, api, contenido=None, cuenta=None):
        self.api = api
        contenido = contenido or pdf("visa_galicia_v1")
        r = api.post("/api/subidas", files=[("archivos", ("2026-01.pdf", contenido))])
        (s,) = r.json()["subidas"]
        self.ruta = f"/api/subidas/{s['id']}"
        if cuenta:
            assert api.post(f"{self.ruta}/cuenta", json={"cuenta": cuenta}).status_code == 200

    def subida(self):
        return self.api.get(self.ruta).json()

    def plan(self):
        r = self.api.get(f"{self.ruta}/plan")
        assert r.status_code == 200, r.text
        return r.json()

    def fila(self, descripcion):
        return next(m for m in self.plan()["movimientos"] if m["descripcion"] == descripcion)

    def cambiar(self, descripcion, **cambios):
        id_ = self.fila(descripcion)["id"]
        return self.api.patch(f"{self.ruta}/movimientos/{id_}", json=cambios)

    def cargar(self):
        r = self.api.post(f"{self.ruta}/cargar")
        assert r.status_code == 202, r.text
        assert r.json()["estado"] == "cargando"
        return self.subida()  # el cliente de pruebas espera a que termine


@pytest.fixture
def revision(api):
    return Revision(api)


def error(r):
    return r.status_code, r.json()["error"]["codigo"]


def ajustes(plan):
    return [m for m in plan["movimientos"] if "ajuste_dolares" in m["flags"]]


# Plan


def test_plan(revision, ff3):
    plan = revision.plan()
    assert plan["subida"] == revision.subida()
    resumen = plan["subida"]["resumen"]
    totales = resumen.pop("totales")
    assert resumen == {
        "total": 10,
        "nuevos": 10,
        "duplicados": 0,
        "excluidos": 0,
        "transferencias": 2,
        "sin_categoria": 2,
    }
    # coinciden con el control de saldo, que en una tarjeta va con el signo al revés
    for t, c in zip(totales, plan["subida"]["control_saldo"], strict=True):
        assert t["moneda"] == c["moneda"]
        suma = float(t["entradas"]) + float(t["salidas"])
        assert suma == pytest.approx(-float(c["movimientos"]))
    assert ff3.altas == 0

    m = revision.fila("SERVICIO WEB EJEMPLO")
    assert (m["importe"], m["moneda"]) == ("-6.77", "USD")
    m = revision.fila("TIENDA EJEMPLO")
    assert (m["cuota"], m["categoria"], m["categoria_origen"]) == ("07/12", "Hogar", "regla")
    m = revision.fila("SU PAGO EN PESOS")
    assert (m["tipo"], m["contraparte"], m["categoria"]) == ("transferencia", "caja", None)


def test_el_plan_se_guarda(revision, ff3):
    plan = revision.plan()
    ff3.token_valido = False  # ya no hace falta Firefly
    assert revision.plan() == plan


def test_firefly_caido_al_armar_el_plan(revision, ff3):
    ff3.token_valido = False
    assert error(revision.api.get(f"{revision.ruta}/plan")) == (502, "firefly_error")
    ff3.token_valido = True
    assert len(revision.plan()["movimientos"]) == 10


def test_estados_sin_plan(api):
    rechazada = Revision(api, b"otra cosa")
    assert error(api.get(f"{rechazada.ruta}/plan")) == (409, "estado_invalido")
    assert error(api.post(f"{rechazada.ruta}/cargar")) == (409, "estado_invalido")
    sin_pedir = Revision(api)
    assert error(api.post(f"{sin_pedir.ruta}/cargar")) == (409, "estado_invalido")
    r = api.patch(f"{sin_pedir.ruta}/movimientos/m_1", json={"excluido": True})
    assert error(r) == (404, "no_encontrado")


# Correcciones


def test_corregir_la_categoria_y_recordarla(revision, api):
    impuesto = "IVA RG 4240 21%( 1000,00)"
    assert revision.fila(impuesto)["flags"] == ["sin_categoria"]
    r = revision.cambiar(impuesto, categoria="Hogar")
    assert r.status_code == 200
    m = r.json()["movimiento"]
    assert (m["categoria"], m["categoria_origen"], m["flags"]) == ("Hogar", "manual", [])
    assert r.json()["resumen"]["sin_categoria"] == 1
    assert revision.fila(impuesto) == m
    assert revision.subida()["resumen"] == r.json()["resumen"]

    # la próxima importación la usa, aunque cambien los números
    otra = Revision(api, pdf("visa_galicia_v1", ("1000,00)", "2000,00)")))
    m = otra.fila("IVA RG 4240 21%( 2000,00)")
    assert (m["categoria"], m["categoria_origen"]) == ("Hogar", "cache")


def test_las_reglas_mandan_sobre_lo_recordado(revision, api):
    revision.cambiar("TIENDA EJEMPLO", categoria="Salud")
    m = Revision(api).fila("TIENDA EJEMPLO")
    assert (m["categoria"], m["categoria_origen"]) == ("Hogar", "regla")


def test_no_usa_una_categoria_recordada_que_ya_no_existe(revision, api, ff3):
    ff3.categorias.append("Vieja")
    revision.cambiar("IVA RG 4240 21%( 1000,00)", categoria="Vieja")
    ff3.categorias.remove("Vieja")
    assert Revision(api).fila("IVA RG 4240 21%( 1000,00)")["categoria"] is None


def test_sacar_la_categoria(revision):
    r = revision.cambiar("TIENDA EJEMPLO", categoria=None)
    m = r.json()["movimiento"]
    assert (m["categoria"], m["categoria_origen"], m["flags"]) == (None, None, ["sin_categoria"])


def test_excluir_y_volver_a_incluir_recalcula_el_ajuste(revision):
    # el consumo y el pago en dólares se compensan
    assert ajustes(revision.plan()) == []
    r = revision.cambiar("SU PAGO EN USD", excluido=True)
    assert r.json()["movimiento"]["estado"] == "excluido"
    assert (r.json()["resumen"]["excluidos"], r.json()["resumen"]["total"]) == (1, 11)
    plan = revision.plan()
    (ajuste,) = ajustes(plan)
    assert plan["movimientos"][-1] == ajuste
    assert (ajuste["importe"], ajuste["moneda"], ajuste["tipo"]) == ("0.01", "ARS", "ingreso")
    assert ajuste["categoria"] is None
    # no suma en los totales
    assert plan["subida"]["resumen"]["totales"][1]["entradas"] == "0.00"

    r = revision.cambiar("Ajuste consumos en dólar", excluido=True)
    assert error(r) == (409, "estado_invalido")
    revision.cambiar("SU PAGO EN USD", excluido=False)
    assert ajustes(revision.plan()) == []


def test_contraparte(revision):
    r = revision.cambiar("DEV.IMP. RG 5617 30%( 33333,33)", contraparte="caja")
    m = r.json()["movimiento"]
    assert (m["tipo"], m["contraparte"], m["flags"]) == ("transferencia", "caja", [])
    assert r.json()["resumen"]["transferencias"] == 3
    r = revision.cambiar("DEV.IMP. RG 5617 30%( 33333,33)", contraparte=None, categoria="Salud")
    m = r.json()["movimiento"]
    assert (m["tipo"], m["contraparte"], m["categoria"]) == ("ingreso", None, "Salud")


@pytest.mark.parametrize(
    ("descripcion", "cambios", "campo"),
    [
        ("TIENDA EJEMPLO", {}, "cuerpo"),
        ("TIENDA EJEMPLO", {"importe": "1.00"}, "importe"),
        ("TIENDA EJEMPLO", {"excluido": None}, "excluido"),
        ("TIENDA EJEMPLO", {"categoria": "Mascotas"}, "categoria"),
        ("SU PAGO EN PESOS", {"categoria": "Hogar"}, "categoria"),
        ("TIENDA EJEMPLO", {"contraparte": "caja", "categoria": "Hogar"}, "categoria"),
        ("TIENDA EJEMPLO", {"contraparte": "nada"}, "contraparte"),
        ("TIENDA EJEMPLO", {"contraparte": "visa"}, "contraparte"),
        ("TIENDA EJEMPLO", {"contraparte": "caja_usd"}, "contraparte"),
    ],
)
def test_correcciones_invalidas(revision, descripcion, cambios, campo):
    antes = revision.plan()
    r = revision.cambiar(descripcion, **cambios)
    assert error(r) == (422, "validacion")
    assert list(r.json()["error"]["detalle"]["campos"]) == [campo]
    assert revision.plan() == antes


def test_no_se_corrige_un_duplicado_ni_lo_cargado(revision, api):
    revision.plan()
    revision.cargar()
    assert error(revision.cambiar("TIENDA EJEMPLO", excluido=True)) == (409, "estado_invalido")
    repetida = Revision(api)
    r = repetida.cambiar("TIENDA EJEMPLO", excluido=True)
    assert error(r) == (409, "estado_invalido")
    assert r.json()["error"]["detalle"] == {"estado": "duplicado"}


# Carga


def test_carga_completa(revision, ff3):
    revision.plan()
    revision.cambiar("PEAJE EJEMPLO", excluido=True)
    revision.cambiar("IVA RG 4240 21%( 1000,00)", categoria="Hogar")
    s = revision.cargar()
    assert s["estado"] == "cargado"
    r = s["resultado"]
    assert (r["cargados"], r["salteados"], r["errores"]) == (9, 1, [])
    (lote,) = r["lotes"]
    assert (lote["cargados"], lote["revertido"]) == (9, None)
    assert ff3.altas == 9
    assert all(t["tags"] == ["ff3imp", f"ff3imp:{lote['lote_id']}"] for t in ff3.transacciones)
    por_descripcion = {t["description"]: t for t in ff3.transacciones}
    assert por_descripcion["IVA RG 4240 21%( 1000,00)"]["category_name"] == "Hogar"
    assert "Fuente: 2026-01.pdf" in ff3.transacciones[0]["notes"]
    for m in revision.plan()["movimientos"]:
        assert m["cargado"] == (m["estado"] == "nuevo")
    # figura igual en el historial
    assert revision.api.get("/api/subidas").json()["subidas"] == [s]
    assert error(revision.api.post(f"{revision.ruta}/cargar")) == (409, "estado_invalido")
    assert error(revision.api.delete(revision.ruta)) == (409, "estado_invalido")


def test_el_mismo_archivo_dos_veces_no_duplica(api, ff3):
    # los dos planes se armaron antes de cargar: el segundo todavía cree que falta todo
    primera, segunda = Revision(api), Revision(api)
    primera.plan()
    assert segunda.plan()["subida"]["resumen"]["nuevos"] == 10
    primera.cargar()
    s = segunda.cargar()
    assert ff3.altas == 10
    assert (s["estado"], s["resumen"]["duplicados"]) == ("cargado", 10)
    assert (s["resultado"]["cargados"], s["resultado"]["lotes"]) == (0, [])


def test_lo_cargado_a_mano_despues_del_plan_no_se_repite(revision, ff3):
    revision.plan()
    usd = {"foreign_amount": "6.77", "foreign_currency_code": "USD"}
    ff3.agregar(date="2026-11-02", amount="0.01", source_id="3", **usd)
    s = revision.cargar()
    # el pago en dólares queda sin su consumo: lo compensa el ajuste
    assert revision.fila("SERVICIO WEB EJEMPLO")["estado"] == "duplicado"
    (ajuste,) = ajustes(revision.plan())
    assert (ajuste["importe"], ajuste["cargado"]) == ("-0.01", True)
    assert (s["estado"], s["resultado"]["cargados"]) == ("cargado", 10)


def test_un_rechazo_deja_el_ajuste_para_el_final(revision, ff3):
    revision.plan()
    revision.cambiar("SU PAGO EN USD", excluido=True)
    ff3.fallar = {2: httpx.Response(422, json={"message": "Dato inválido"})}
    s = revision.cargar()
    assert s["estado"] == "listo_para_revisar"
    assert s["resultado"]["cargados"] == 8
    (e,) = s["resultado"]["errores"]
    assert "Dato inválido" in e["mensaje"]
    pendientes = [
        m for m in revision.plan()["movimientos"] if m["estado"] == "nuevo" and not m["cargado"]
    ]
    assert [m["id"] for m in pendientes] == [e["movimiento_id"], "m_ajuste"]
    assert error(revision.api.delete(revision.ruta)) == (409, "estado_invalido")

    s = revision.cargar()
    assert (s["estado"], s["resultado"]["cargados"]) == ("cargado", 10)
    assert s["resultado"]["errores"] == []
    assert [lote["cargados"] for lote in s["resultado"]["lotes"]] == [8, 2]


@pytest.mark.parametrize("falla", [httpx.ConnectError("corte"), httpx.Response(500)])
def test_un_corte_frena_y_se_puede_retomar(revision, ff3, falla):
    revision.plan()
    ff3.fallar = {4: falla}
    s = revision.cargar()
    assert (s["estado"], s["resultado"]["cargados"]) == ("listo_para_revisar", 3)
    assert (ff3.altas, len(s["resultado"]["errores"])) == (4, 1)
    s = revision.cargar()
    assert (s["estado"], s["resultado"]["cargados"]) == ("cargado", 10)
    assert len(ff3.transacciones) == 10


def test_firefly_caido_al_cargar(revision, ff3):
    revision.plan()
    ff3.token_valido = False
    s = revision.cargar()
    assert (s["estado"], s["resultado"]["cargados"]) == ("listo_para_revisar", 0)
    (e,) = s["resultado"]["errores"]
    assert (e["movimiento_id"], "token" in e["mensaje"]) == ("m_1", True)
    assert s["resultado"]["lotes"] == []
    # no cargó nada, así que se puede descartar
    assert revision.api.delete(revision.ruta).status_code == 204


def test_un_error_inesperado_no_deja_la_carga_colgada(revision, monkeypatch, caplog):
    def romper(*_):
        raise RuntimeError("detalle interno")

    revision.plan()
    monkeypatch.setattr(servicio, "recontrolar", romper)
    s = revision.cargar()
    assert s["estado"] == "listo_para_revisar"
    assert s["resultado"]["errores"][0]["mensaje"] == "Ocurrió un error inesperado."
    assert "detalle interno" not in caplog.text


def test_un_reinicio_a_mitad_de_carga_se_puede_retomar(revision, abrir, config, ff3):
    revision.plan()
    id_ = revision.ruta.rsplit("/", 1)[-1]
    servicio.iniciar_carga(config, "usuario1", id_)
    assert error(revision.cambiar("TIENDA EJEMPLO", excluido=True)) == (409, "estado_invalido")
    revision.api = abrir()
    s = revision.subida()
    assert s["estado"] == "listo_para_revisar"
    assert "reinició" in s["resultado"]["errores"][0]["mensaje"]
    assert revision.cargar()["estado"] == "cargado"


def test_un_pago_sin_cuenta_de_origen_no_se_carga_hasta_indicarla(api, ff3):
    r = Revision(api, pdf("mp_mastercard_pdf"), cuenta="mp")
    pago = r.fila("Pago del resumen")
    assert (pago["tipo"], pago["flags"]) == ("ingreso", ["posible_transferencia"])
    s = r.cargar()
    assert s["estado"] == "listo_para_revisar"
    assert [e["movimiento_id"] for e in s["resultado"]["errores"]] == [pago["id"]]
    assert "Pago del resumen" not in {t["description"] for t in ff3.transacciones}

    assert r.cambiar("Pago del resumen", contraparte="caja").status_code == 200
    assert r.cargar()["estado"] == "cargado"
    pago = next(t for t in ff3.transacciones if t["description"] == "Pago del resumen")
    assert (pago["type"], pago["source_id"], pago["destination_id"]) == ("transfer", "1", "5")


# Rollback


def test_despues_de_un_rollback_se_corrige_y_se_vuelve_a_cargar(revision, config, ff3):
    revision.plan()
    (lote,) = revision.cargar()["resultado"]["lotes"]
    p = servicio.preparar_rollback(config, "usuario1", lote["lote_id"], transporte=ff3.transporte)
    assert servicio.revertir(config, p, transporte=ff3.transporte).revertido
    s = revision.subida()
    assert (s["estado"], s["resultado"]["cargados"]) == ("listo_para_revisar", 0)
    assert s["resultado"]["lotes"][0]["revertido"] is not None
    assert s["resultado"]["lotes"][0]["cargados"] == 10
    assert not any(m["cargado"] for m in revision.plan()["movimientos"])

    assert revision.cambiar("PEAJE EJEMPLO", excluido=True).status_code == 200
    s = revision.cargar()
    assert (s["estado"], s["resultado"]["cargados"]) == ("cargado", 9)
    assert [x["revertido"] is None for x in s["resultado"]["lotes"]] == [False, True]
    assert len(ff3.transacciones) == 9


def test_un_rollback_parcial_deja_marcado_lo_que_sigue_en_firefly(revision, config, ff3):
    revision.plan()
    (lote,) = revision.cargar()["resultado"]["lotes"]
    ff3.transacciones[0]["tags"] = []
    p = servicio.preparar_rollback(config, "usuario1", lote["lote_id"], transporte=ff3.transporte)
    servicio.revertir(config, p, transporte=ff3.transporte)
    s = revision.subida()
    assert (s["estado"], s["resultado"]["cargados"]) == ("listo_para_revisar", 1)
    assert s["resultado"]["lotes"][0]["revertido"] is None


def test_no_hay_rollback_durante_una_carga(revision, config, ff3):
    revision.plan()
    ff3.fallar = {4: httpx.Response(500)}
    (lote,) = revision.cargar()["resultado"]["lotes"]
    servicio.iniciar_carga(config, "usuario1", revision.ruta.rsplit("/", 1)[-1])
    with pytest.raises(servicio.ErrorConfig, match="carga en curso"):
        servicio.preparar_rollback(config, "usuario1", lote["lote_id"], transporte=ff3.transporte)
