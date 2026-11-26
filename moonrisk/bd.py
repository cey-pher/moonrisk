# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Acceso a la base de datos SQLite."""
import json
import sqlite3

import click
from flask import current_app, g


def obtener_bd():
    """Devuelve la conexión de la petición actual, abriéndola si hace falta."""
    if "bd" not in g:
        g.bd = sqlite3.connect(
            current_app.config["RUTA_BD"],
            detect_types=sqlite3.PARSE_DECLTYPES,
        )
        g.bd.row_factory = sqlite3.Row
        g.bd.execute("PRAGMA foreign_keys = ON")
    return g.bd


def cerrar_bd(_=None):
    bd = g.pop("bd", None)
    if bd is not None:
        bd.close()


def inicializar_bd():
    """Crea las tablas y carga el catálogo oficial de NIST CSF 2.0."""
    bd = obtener_bd()
    with current_app.open_resource("esquema.sql") as fh:
        bd.executescript(fh.read().decode("utf-8"))
    cargar_catalogo(bd)
    bd.commit()


def cargar_catalogo(bd):
    """Primera barrera de validación: el catálogo oficial vive en el sistema.

    Se carga desde el archivo JSON extraído del catálogo OSCAL publicado por
    NIST, de modo que los identificadores y títulos no se escriben a mano.
    """
    with open(current_app.config["RUTA_CATALOGO"], encoding="utf-8") as fh:
        catalogo = json.load(fh)
    filas = [
        (
            sub["id"],
            sub["titulo"],
            sub["funcion"],
            sub["funcion_titulo"],
            sub["categoria"],
            sub["categoria_titulo"],
        )
        for sub in catalogo["subcategorias"]
    ]
    bd.executemany(
        """INSERT OR REPLACE INTO control
             (identificador, titulo, funcion, funcion_titulo, categoria, categoria_titulo)
           VALUES (?, ?, ?, ?, ?, ?)""",
        filas,
    )
    return len(filas)


@click.command("iniciar-bd")
def comando_iniciar_bd():
    """Crea la base de datos y carga el catálogo: flask iniciar-bd"""
    inicializar_bd()
    total = obtener_bd().execute("SELECT COUNT(*) AS n FROM control").fetchone()["n"]
    click.echo(f"Base de datos creada. Catálogo NIST CSF 2.0: {total} subcategorías.")


def registrar(app):
    app.teardown_appcontext(cerrar_bd)
    app.cli.add_command(comando_iniciar_bd)
