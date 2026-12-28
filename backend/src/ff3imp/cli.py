"""CLI de mantenimiento."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated

import typer

from ff3imp import auth, servicio, servicio_cuentas, servicio_usuarios
from ff3imp.bd import ErrorRegistro
from ff3imp.bootstrap import a_yaml
from ff3imp.categorizar import SIN_CATEGORIA
from ff3imp.config import Config, ErrorConfig, buscar_raiz, cargar_config
from ff3imp.ff3 import ErrorFF3
from ff3imp.lectores import ErrorLectura, FormatoDesconocido
from ff3imp.normalizar import ErrorSaldo
from ff3imp.plan import Plan

# Sin variables locales en los tracebacks: podrían mostrar un token.
app = typer.Typer(no_args_is_help=True, pretty_exceptions_show_locals=False)

OpcionUsuario = Annotated[
    str, typer.Option("--user", help="Usuario de cuentas.yaml o creado en la web.")
]
Archivo = Annotated[
    Path, typer.Argument(exists=True, dir_okay=False, help="Resumen o extracto (PDF, xlsx o CSV).")
]
OpcionCuenta = Annotated[
    str | None, typer.Option(help="Clave de la cuenta, si más de una acepta el formato.")
]
OpcionAnio = Annotated[
    int | None, typer.Option(help="Año del cierre, para los resúmenes que no lo traen.")
]


OpcionRecategorizar = Annotated[
    bool, typer.Option("--recategorizar", help="Vuelve a consultar lo que Haiku no resolvió.")
]


def _config(raiz: Path | None = None) -> Config:
    return servicio_usuarios.vigente(cargar_config(raiz))


@contextmanager
def _errores() -> Iterator[None]:
    try:
        yield
    except (
        ErrorConfig,
        ErrorFF3,
        ErrorLectura,
        ErrorRegistro,
        ErrorSaldo,
        FormatoDesconocido,
    ) as e:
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
        cuentas = servicio.listar_cuentas(_config(), user)
    _tabla(
        ("ID", "NOMBRE", "TIPO", "MONEDA", "ACTIVA"),
        [(c.id, c.nombre, c.tipo, c.moneda or "-", "sí" if c.activa else "no") for c in cuentas],
    )


@app.command()
def categories(user: OpcionUsuario) -> None:
    """Lista las categorías de Firefly."""
    with _errores():
        categorias = servicio.listar_categorias(_config(), user)
    _tabla(("ID", "NOMBRE"), [(c.id, c.nombre) for c in categorias])


@app.command()
def plan(
    archivo: Archivo,
    user: OpcionUsuario,
    cuenta: OpcionCuenta = None,
    anio: OpcionAnio = None,
    recategorizar: OpcionRecategorizar = False,
    todos: Annotated[bool, typer.Option(help="Muestra también los duplicados.")] = False,
) -> None:
    """Muestra qué se cargaría de un archivo. No escribe nada en Firefly."""
    with _errores():
        p = servicio.preparar_plan(
            _config(), user, archivo, cuenta=cuenta, anio=anio, recategorizar=recategorizar
        )
    _mostrar_plan(p, todos)


@app.command()
def push(
    archivo: Archivo,
    user: OpcionUsuario,
    cuenta: OpcionCuenta = None,
    anio: OpcionAnio = None,
    recategorizar: OpcionRecategorizar = False,
    yes: Annotated[bool, typer.Option("--yes", help="No pide confirmación.")] = False,
) -> None:
    """Carga en Firefly los movimientos nuevos de un archivo, después de mostrar el plan."""
    with _errores():
        config: Config = _config()
        p = servicio.preparar_plan(
            config, user, archivo, cuenta=cuenta, anio=anio, recategorizar=recategorizar
        )
        _mostrar_plan(p, todos=False)
        if not p.nuevos:
            typer.echo("No hay nada para cargar.")
            return
        if not yes:
            pregunta = f"¿Cargar {len(p.nuevos)} movimientos en {config.ff3_url}?"
            typer.confirm(pregunta, abort=True)
        r = servicio.cargar(config, p)
    typer.echo(f"Cargados: {r.cargados}. Lote: {r.lote}")
    for e in r.errores:
        m = e.movimiento
        typer.echo(f"Error en {m.fecha:%d/%m/%Y} {m.descripcion}: {e.mensaje}", err=True)
    if r.sin_intentar:
        typer.echo(f"La carga se cortó: faltaron {r.sin_intentar} movimientos.", err=True)
    if r.errores:
        raise typer.Exit(1)


@app.command()
def rollback(
    lote: Annotated[str, typer.Option("--lote", help="Id del lote, como lo muestra push.")],
    user: OpcionUsuario,
    yes: Annotated[bool, typer.Option("--yes", help="No pide confirmación.")] = False,
) -> None:
    """Borra de Firefly las transacciones que creó una carga."""
    with _errores():
        config = _config()
        p = servicio.preparar_rollback(config, user, lote)
        typer.echo(
            f"Lote {p.lote.id}: {p.lote.archivo}, cuenta {p.lote.cuenta},"
            f" {p.lote.cantidad} transacciones creadas"
        )
        if p.sin_registrar:
            typer.echo(
                "Tienen el tag del lote pero no están en el registro, así que no se borran:"
                f" {', '.join(p.sin_registrar)}",
                err=True,
            )
        if p.lote.revertido:
            typer.echo(f"Ya se revirtió el {p.lote.revertido:%d/%m/%Y %H:%M}.")
            return
        if faltan := len(p.lote.pendientes) - len(p.a_borrar):
            typer.echo(f"{faltan} ya no están en Firefly o no tienen el tag del lote.")
        if not yes:
            pregunta = f"¿Borrar {len(p.a_borrar)} transacciones de {config.ff3_url}?"
            typer.confirm(pregunta, abort=True)
        r = servicio.revertir(config, p)
    typer.echo(f"Borradas: {r.borradas}. Ya no estaban: {r.no_estaban}.")
    if r.sin_tag:
        typer.echo(
            f"No se borraron porque no tienen el tag del lote: {', '.join(r.sin_tag)}", err=True
        )
    if r.error:
        typer.echo(f"El rollback se cortó: {r.error} Volvé a correrlo para terminar.", err=True)
    if not r.revertido:
        raise typer.Exit(1)
    typer.echo("Lote revertido.")


@app.command("bootstrap-rules")
def bootstrap_rules(
    user: OpcionUsuario,
    desde: Annotated[datetime, typer.Option(formats=["%Y-%m-%d"], help="Inicio del historial.")],
    minimo: Annotated[int, typer.Option(min=1, help="Movimientos mínimos por comercio.")] = 2,
    salida: Annotated[
        Path | None, typer.Option(help="Por defecto, data/reglas-propuestas.yaml.")
    ] = None,
) -> None:
    """Recuerda las categorías del historial de Firefly y propone reglas para revisar a mano."""
    with _errores():
        raiz = buscar_raiz(Path.cwd())
        # data/ está ignorada por git: las descripciones del historial son datos personales.
        salida = salida or raiz / "data" / "reglas-propuestas.yaml"
        p = servicio.proponer_reglas(_config(raiz), user, desde.date(), date.today(), minimo=minimo)
        existe = salida.exists()  # puede estar a medio revisar
        if not existe:
            salida.parent.mkdir(parents=True, exist_ok=True)
            salida.write_text(a_yaml(p, user), "utf-8")
    typer.echo("Las categorías del historial quedaron recordadas para las próximas importaciones.")
    if existe:
        typer.echo(f"{salida} ya existe y no se cambió: borralo o elegí otro con --salida.")
    else:
        typer.echo(f"{len(p.reglas)} reglas propuestas y {len(p.dudosas)} dudosas en {salida}")
    typer.echo(
        f"De {p.movimientos} movimientos, las reglas actuales cubren {p.ya_cubiertos};"
        f" con las propuestas serían {p.cubiertos}."
    )


@app.command("importar-cuentas")
def importar_cuentas(
    user: OpcionUsuario,
    yes: Annotated[bool, typer.Option("--yes", help="No pide confirmación.")] = False,
) -> None:
    """Reemplaza las cuentas configuradas en la web por las de cuentas.yaml."""
    with _errores():
        if not yes:
            typer.confirm(f"¿Descartar lo que {user} configuró en la web?", abort=True)
        cantidad = servicio_cuentas.reimportar(cargar_config(), user)
    typer.echo(f"{cantidad} cuentas copiadas de cuentas.yaml.")


@app.command("hash-password")
def hash_password() -> None:
    """Genera el hash de una contraseña web, para WEB_PASSWORD_<USUARIO> en el .env."""
    password = typer.prompt("Contraseña", hide_input=True, confirmation_prompt="Repetila")
    try:
        typer.echo(f"'{auth.generar_hash(password)}'")
    except ValueError as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(1) from None


def _mostrar_plan(p: Plan, todos: bool) -> None:
    for aviso in p.avisos:
        typer.echo(aviso, err=True)
    for c in p.controles:
        typer.echo(f"Saldo {c.moneda}: cierra en {_importe(c.saldo_actual)}")
    duplicados = len(p.filas) - len(p.nuevos)
    typer.echo(f"Cuenta {p.cuenta}: {len(p.nuevos)} nuevos, {duplicados} ya están en Firefly")
    if sin_categoria := sum(SIN_CATEGORIA in m.flags for m in p.nuevos):
        typer.echo(f"Sin categoría: {sin_categoria} de los nuevos")
    filas = [f for f in p.filas if todos or f.estado == "nuevo"]
    if filas:
        _tabla(
            ("FECHA", "DESCRIPCIÓN", "CUOTA", "IMPORTE", "MONEDA", "TIPO", "CATEGORÍA", "ESTADO"),
            [
                (
                    f"{m.fecha:%d/%m/%Y}",
                    m.descripcion,
                    m.cuota or "",
                    _importe(m.importe),
                    m.moneda,
                    m.tipo,
                    m.categoria or "",
                    estado,
                )
                for m, estado in ((f.movimiento, f.estado) for f in filas)
            ],
        )


def _importe(valor: Decimal) -> str:
    return f"{valor:,.2f}".translate(str.maketrans(",.", ".,"))
