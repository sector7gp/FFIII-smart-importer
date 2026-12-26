"""Firefly III en memoria, detrás de un transporte mock."""

import json
import re
from pathlib import Path

import httpx

FIXTURES = Path(__file__).parent / "fixtures"


NO_AUTORIZADO = httpx.Response(401, json={"message": "Unauthenticated."})


class FireflyFalso:
    def __init__(self) -> None:
        self.transacciones: list[dict] = []
        self.altas = 0
        self.token_valido = True
        self.borradas: list[str] = []
        self.fallar_borrado = {}  # id → respuesta o excepción
        self._ultimo_id = 100
        self.categorias = ["Hogar", "Salud"]
        self.fallar = {}  # número de alta → respuesta o excepción
        self.transporte = httpx.MockTransport(self._responder)

    def agregar(self, **campos) -> None:
        base = {
            "source_id": "0",
            "destination_id": "0",
            "currency_code": "ARS",
            "foreign_amount": None,
            "foreign_currency_code": None,
            "external_id": None,
            "tags": [],
        }
        self._ultimo_id += 1
        self.transacciones.append(base | {"id": str(self._ultimo_id)} | campos)

    def saldo(self, cuenta_id: str) -> str:
        """Suma en pesos de los movimientos de una cuenta en pesos."""
        total = 0
        for t in self.transacciones:
            en_pesos = t["amount"] if t["currency_code"] == "ARS" else t["foreign_amount"]
            centavos = round(float(en_pesos) * 100)
            total += centavos * ((t["destination_id"] == cuenta_id) - (t["source_id"] == cuenta_id))
        return f"{total / 100:.2f}"

    def _responder(self, req: httpx.Request) -> httpx.Response:
        if req.method == "POST":
            return self._crear(json.loads(req.content))
        partes = req.url.path.removeprefix("/api/v1/").split("/")
        if not self.token_valido:
            return NO_AUTORIZADO
        if partes[0] == "about":
            return httpx.Response(200, json={"data": {}})
        if partes[0] == "transactions":
            return self._una(req.method, partes[1])
        if partes[0] == "categories":
            nombres = [{"id": n, "attributes": {"name": n}} for n in self.categorias]
            return self._pagina(nombres)
        if partes[0] == "accounts":
            desde, hasta = req.url.params["start"], req.url.params["end"]
            filas = [
                t
                for t in self.transacciones
                if partes[1] in (t["source_id"], t["destination_id"])
                and desde <= t["date"][:10] <= hasta
            ]
        else:
            m = re.fullmatch(r'tag_is:"(.+)" created_at_after:"[\d-]{10}"', req.url.params["query"])
            assert m, "sin la fecha, Firefly tarda minutos"
            etiqueta = m[1]
            filas = [t for t in self.transacciones if etiqueta in t["tags"]]
        datos = [{"id": t["id"], "attributes": {"transactions": [t]}} for t in filas]
        return self._pagina(datos)

    @staticmethod
    def _pagina(datos: list[dict]) -> httpx.Response:
        return httpx.Response(200, json={"data": datos, "meta": {"pagination": {"total_pages": 1}}})

    def _crear(self, cuerpo: dict) -> httpx.Response:
        self.altas += 1
        falla = self.fallar.get(self.altas)
        if isinstance(falla, Exception):
            raise falla
        if falla is not None:
            return falla
        assert cuerpo["error_if_duplicate_hash"] and cuerpo["apply_rules"]
        for t in cuerpo["transactions"]:
            self.agregar(**t)
        return httpx.Response(200, json={"data": {"id": self.transacciones[-1]["id"]}})

    def _una(self, metodo: str, id_: str) -> httpx.Response:
        partes = [t for t in self.transacciones if t["id"] == id_]
        if not partes:
            return NO_AUTORIZADO  # así responde Firefly cuando no existe
        if metodo == "GET":
            datos = {"id": id_, "attributes": {"transactions": partes}}
            return httpx.Response(200, json={"data": datos})
        assert metodo == "DELETE"
        falla = self.fallar_borrado.get(id_)
        if isinstance(falla, Exception):
            raise falla
        if falla is not None:
            return falla
        self.transacciones = [t for t in self.transacciones if t["id"] != id_]
        self.borradas.append(id_)
        return httpx.Response(204)
