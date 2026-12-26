"""Firefly III en memoria, detrás de un transporte mock."""

import json

import httpx


class FireflyFalso:
    def __init__(self) -> None:
        self.transacciones: list[dict] = []
        self.altas = 0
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
        self.transacciones.append(base | campos)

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
            etiqueta = req.url.params["query"].removeprefix('tag_is:"').removesuffix('"')
            filas = [t for t in self.transacciones if etiqueta in t["tags"]]
        datos = [{"id": "1", "attributes": {"transactions": [t]}} for t in filas]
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
        return httpx.Response(200, json={"data": {}})
