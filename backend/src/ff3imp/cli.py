"""CLI de mantenimiento."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Annotated

import typer

from ff3imp import servicio
from ff3imp.config import ErrorConfig, cargar_config
from ff3imp.ff3 import ErrorFF3

# Sin variables locales en los tracebacks: podrían mostrar un token.
app = typer.Typer(no_args_is_help=True, pretty_exceptions_show_locals=False)

OpcionUsuario = Annotated[str, typer.Option("--user", help="Usuario de cuentas.yaml.")]


@contextmanager
def _errores() -> Iterator[None]:
    try:
        yield
    except (ErrorConfig, ErrorFF3) as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(1) from None


def _tabla(encabezado: Sequence[str], filas: Sequence[Sequence[str]]) -> None:
    anchos = [max(map(len, columna)) for columna in zip(encabezado, *filas, strict=True)]
    for fila in (encabezado, *filas):
        celdas = (celda.ljust(ancho) for celda, ancho in zip(fila, anchos, strict=True))
        typer.echo("  ".join(celdas).rstrip())


@app.command()
def accounts(user: OpcionUsuario) -> None:
    """Lista las cuentas de Firefly, para completar los ff3_id de cuentas.yaml."""
    with _errores():
        cuentas = servicio.listar_cuentas(cargar_config(), user)
    _tabla(
        ("ID", "NOMBRE", "TIPO", "MONEDA", "ACTIVA"),
        [(c.id, c.nombre, c.tipo, c.moneda or "-", "sí" if c.activa else "no") for c in cuentas],
    )


@app.command()
def categories(user: OpcionUsuario) -> None:
    """Lista las categorías de Firefly."""
    with _errores():
        categorias = servicio.listar_categorias(cargar_config(), user)
    _tabla(("ID", "NOMBRE"), [(c.id, c.nombre) for c in categorias])
