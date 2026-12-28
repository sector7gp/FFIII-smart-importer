"""Propone reglas de categoría a partir de lo ya categorizado en Firefly (PLAN.md §9, punto 5)."""

import re
from collections import Counter, defaultdict
from collections.abc import Sequence

from pydantic import BaseModel

from ff3imp.config import Regla
from ff3imp.ff3 import Categorizada

_CUOTA = re.compile(r"\s+(?:Cuota\s+)?\d\d/\d\d$", re.IGNORECASE)
_IMPORTE_USD = re.compile(r"\s*USD\s+[\d.]+,\d\d$")
_LETRAS_MINIMAS = 4


class ReglaPropuesta(BaseModel):
    regla: Regla
    aciertos: int
    total: int  # movimientos del historial a los que se aplicaría


class Propuesta(BaseModel):
    reglas: list[ReglaPropuesta]
    dudosas: list[ReglaPropuesta]  # el comercio aparece con más de una categoría
    movimientos: int
    ya_cubiertos: int  # por las reglas actuales

    @property
    def cubiertos(self) -> int:
        return self.ya_cubiertos + sum(r.total for r in self.reglas)


def comercio(descripcion: str) -> str:
    """Nombre del comercio, sin sucursales, códigos ni importes: DISCO SM 977 → DISCO SM."""
    return " ".join(p for p in map(_sin_codigo, _limpia(descripcion).upper().split()) if p)


def proponer(
    historial: Sequence[Categorizada],
    actuales: Sequence[Regla],
    minimo: int = 2,
    coincidencia: float = 0.8,
) -> Propuesta:
    """Una regla por comercio con al menos `minimo` movimientos y una categoría predominante."""
    pendientes = [
        (_limpia(h.descripcion), h.categoria)
        for h in historial
        if not any(r.coincide(_limpia(h.descripcion)) for r in actuales)
    ]
    ya_cubiertos = len(historial) - len(pendientes)
    grupos: defaultdict[str, list[tuple[str, str]]] = defaultdict(list)
    for descripcion, categoria in pendientes:
        grupos[comercio(descripcion)].append((descripcion, categoria))

    candidatas = [
        Regla(match=match, categoria=Counter(c for _, c in grupo).most_common(1)[0][0])
        for nombre, grupo in grupos.items()
        if len(grupo) >= minimo and (match := _regex(nombre, [d for d, _ in grupo]))
    ]
    # Como gana la primera que coincide, las más específicas van antes.
    candidatas.sort(key=lambda r: (-len(r.match), r.match))

    reglas, dudosas = [], []
    for regla in candidatas:
        # Se mide sobre todo lo que alcanzaría la regla, no solo sobre su comercio.
        alcanzados = [c for d, c in pendientes if regla.coincide(d)]
        if not alcanzados:
            continue
        aciertos = alcanzados.count(regla.categoria)
        propuesta = ReglaPropuesta(regla=regla, aciertos=aciertos, total=len(alcanzados))
        if aciertos / len(alcanzados) < coincidencia:
            dudosas.append(propuesta)
            continue
        reglas.append(propuesta)
        pendientes = [(d, c) for d, c in pendientes if not regla.coincide(d)]
    return Propuesta(
        reglas=reglas, dudosas=dudosas, movimientos=len(historial), ya_cubiertos=ya_cubiertos
    )


def por_comercio(historial: Sequence[Categorizada], coincidencia: float = 0.8) -> dict[str, str]:
    """La categoría de cada comercio del historial, si tiene una predominante."""
    grupos: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for h in historial:
        grupos[comercio(h.descripcion)][h.categoria] += 1
    categorias = {}
    for nombre, conteo in grupos.items():
        categoria, veces = conteo.most_common(1)[0]
        if _reconocible(nombre) and veces / conteo.total() >= coincidencia:
            categorias[nombre] = categoria
    return categorias


def a_yaml(propuesta: Propuesta, usuario: str) -> str:
    """Texto listo para revisar y copiar a reglas.yaml."""
    lineas = [
        "# Reglas propuestas a partir del historial de Firefly. Revisarlas antes de copiarlas a",
        "# config/reglas.yaml, debajo de las que ya hay y en este orden: gana la primera.",
        "# Al lado de cada una: cuántos movimientos del historial coinciden con esa categoría.",
        f"{usuario}:",
    ]
    for p in propuesta.reglas:
        lineas += _lineas(p, "  ")
    if propuesta.dudosas:
        lineas += ["", "# Dudosas: el comercio aparece con más de una categoría."]
        for p in propuesta.dudosas:
            lineas += _lineas(p, "#  ")
    return "\n".join(lineas) + "\n"


def _lineas(p: ReglaPropuesta, margen: str) -> list[str]:
    return [
        f"{margen}- match: {_comillas(p.regla.match)}",
        f"{margen}  categoria: {_comillas(p.regla.categoria)} # {p.aciertos} de {p.total}",
    ]


def _comillas(texto: str) -> str:
    return "'" + texto.replace("'", "''") + "'"


def _limpia(descripcion: str) -> str:
    """La descripción como queda en un Movimiento: sin cuota, importe en USD ni espacios de más."""
    return _IMPORTE_USD.sub("", _CUOTA.sub("", " ".join(descripcion.split())))


def _sin_codigo(palabra: str) -> str:
    """Quita los números. Si la palabra los mezcla con letras, deja solo un nombre reconocible."""
    if not any(c.isalnum() for c in palabra):
        return ""
    if not any(c.isdigit() for c in palabra):
        return palabra
    nombres = re.findall(rf"[^\W\d_]{{{_LETRAS_MINIMAS},}}(?:[*.][^\W\d_]+)*", palabra)
    return max(nombres, key=len, default="")


def _reconocible(nombre: str) -> bool:
    return sum(c.isalpha() for c in nombre) >= _LETRAS_MINIMAS


def _regex(nombre: str, descripciones: Sequence[str]) -> str | None:
    """La expresión más estricta que alcanza a todas las descripciones del comercio."""
    if not _reconocible(nombre):
        return None
    # re.escape también escapa los espacios, que acá no hace falta.
    palabras = [re.escape(p) for p in nombre.split()]

    def alcanza(patron: str) -> bool:
        return all(re.search(patron, d, re.IGNORECASE) for d in descripciones)

    # Entre dos palabras va ".*" solo si en alguna descripción hay un código en el medio.
    separadores = [".*"] * (len(palabras) - 1)

    def armar() -> str:
        return palabras[0] + "".join(s + p for s, p in zip(separadores, palabras[1:], strict=True))

    if not alcanza(armar()):
        return None
    for i in range(len(separadores)):
        separadores[i] = " "
        if not alcanza(armar()):
            separadores[i] = ".*"
    patron = armar()
    return f"^{patron}" if alcanza(f"^{patron}") else patron
