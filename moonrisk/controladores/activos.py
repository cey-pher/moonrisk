# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Carga de activos y hallazgos: formulario manual e importación CSV."""
from flask import Blueprint, abort, current_app, flash, redirect, request, url_for

from ..config import FUENTES_HALLAZGO, TIPOS_ACTIVO
from ..modelos import activo as modelo_activo
from ..modelos import evaluacion as modelo_evaluacion
from ..servicios import importador_csv
from .autenticacion import sesion_requerida, verificar_csrf

bp = Blueprint("activos", __name__)

TIPOS_VALIDOS = {c for c, _ in TIPOS_ACTIVO}
FUENTES_VALIDAS = {c for c, _ in FUENTES_HALLAZGO}


def _volver(evaluacion_id):
    return redirect(url_for("evaluaciones.activos", evaluacion_id=evaluacion_id))


def _existe(evaluacion_id):
    if modelo_evaluacion.por_id(evaluacion_id) is None:
        abort(404)


@bp.route("/evaluaciones/<int:evaluacion_id>/activos/nuevo", methods=("POST",))
@sesion_requerida
def nuevo_activo(evaluacion_id):
    verificar_csrf()
    _existe(evaluacion_id)
    nombre = request.form.get("nombre", "").strip()
    tipo = request.form.get("tipo", "").strip()
    if not nombre:
        flash("El nombre del activo es obligatorio.", "error")
    elif tipo not in TIPOS_VALIDOS:
        flash("El tipo de activo no es válido.", "error")
    else:
        modelo_activo.crear(
            evaluacion_id,
            nombre[:200],
            tipo,
            request.form.get("descripcion", "").strip()[:500] or None,
        )
        flash(f"Activo «{nombre}» agregado.", "ok")
    return _volver(evaluacion_id)


@bp.route("/evaluaciones/<int:evaluacion_id>/hallazgos/nuevo", methods=("POST",))
@sesion_requerida
def nuevo_hallazgo(evaluacion_id):
    verificar_csrf()
    _existe(evaluacion_id)
    descripcion = request.form.get("descripcion", "").strip()
    fuente = request.form.get("fuente", "").strip()
    try:
        activo_id = int(request.form.get("activo_id", ""))
    except ValueError:
        activo_id = 0

    activo = modelo_activo.por_id(activo_id)
    if activo is None or activo["evaluacion_id"] != evaluacion_id:
        flash("El activo indicado no pertenece a esta evaluación.", "error")
    elif not descripcion:
        flash("La descripción del hallazgo es obligatoria.", "error")
    elif fuente not in FUENTES_VALIDAS:
        flash("La fuente del hallazgo no es válida.", "error")
    else:
        modelo_activo.crear_hallazgo(
            activo_id,
            descripcion[:500],
            fuente,
            request.form.get("herramienta", "").strip()[:120] or None,
            request.form.get("referencia", "").strip()[:120] or None,
        )
        flash("Hallazgo agregado.", "ok")
    return _volver(evaluacion_id)


@bp.route("/evaluaciones/<int:evaluacion_id>/importar", methods=("POST",))
@sesion_requerida
def importar(evaluacion_id):
    """Importa activos o hallazgos desde un CSV, validando el archivo entero
    antes de escribir nada en la base de datos."""
    verificar_csrf()
    _existe(evaluacion_id)

    archivo = request.files.get("archivo")
    clase = request.form.get("clase", "activos")
    if archivo is None or not archivo.filename:
        flash("Seleccione un archivo CSV.", "error")
        return _volver(evaluacion_id)
    if not archivo.filename.lower().endswith(".csv"):
        flash("El archivo debe tener extensión .csv", "error")
        return _volver(evaluacion_id)

    datos = archivo.read()
    max_filas = current_app.config["MAX_FILAS_CSV"]

    try:
        if clase == "activos":
            filas = importador_csv.leer_activos(datos, max_filas)
            for fila in filas:
                modelo_activo.crear(
                    evaluacion_id, fila["nombre"], fila["tipo"], fila["descripcion"]
                )
            flash(f"{len(filas)} activos importados.", "ok")
        else:
            filas = importador_csv.leer_hallazgos(datos, max_filas)
            # Cada hallazgo debe apuntar a un activo ya cargado.
            indice = {
                a["nombre"].lower(): a["id"] for a in modelo_activo.listar(evaluacion_id)
            }
            desconocidos = sorted(
                {f["activo"] for f in filas if f["activo"].lower() not in indice}
            )
            if desconocidos:
                raise importador_csv.ErrorCSV(
                    "Estos activos no existen en la evaluación: "
                    + ", ".join(desconocidos[:5])
                    + ("…" if len(desconocidos) > 5 else "")
                )
            for fila in filas:
                modelo_activo.crear_hallazgo(
                    indice[fila["activo"].lower()],
                    fila["descripcion"],
                    fila["fuente"],
                    fila["herramienta"],
                    fila["referencia"],
                )
            flash(f"{len(filas)} hallazgos importados.", "ok")
    except importador_csv.ErrorCSV as exc:
        flash(str(exc), "error")

    return _volver(evaluacion_id)


@bp.route("/activos/<int:activo_id>/eliminar", methods=("POST",))
@sesion_requerida
def eliminar_activo(activo_id):
    verificar_csrf()
    activo = modelo_activo.por_id(activo_id)
    if activo is None:
        abort(404)
    modelo_activo.eliminar(activo_id)
    return _volver(activo["evaluacion_id"])


@bp.route("/hallazgos/<int:hallazgo_id>/eliminar", methods=("POST",))
@sesion_requerida
def eliminar_hallazgo(hallazgo_id):
    verificar_csrf()
    evaluacion_id = request.form.get("evaluacion_id", type=int)
    modelo_activo.eliminar_hallazgo(hallazgo_id)
    return _volver(evaluacion_id)
