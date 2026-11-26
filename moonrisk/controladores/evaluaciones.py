# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Lista de evaluaciones y pestañas de una evaluación."""
from flask import (
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)

from ..config import FUENTES_HALLAZGO, TIPOS_ACTIVO
from ..modelos import activo as modelo_activo
from ..modelos import anonimizacion, catalogo
from ..modelos import evaluacion as modelo_evaluacion
from ..modelos import riesgo as modelo_riesgo
from ..servicios.calculo import celdas_matriz
from .autenticacion import sesion_requerida, verificar_csrf

bp = Blueprint("evaluaciones", __name__)


def obtener(evaluacion_id):
    fila = modelo_evaluacion.por_id(evaluacion_id)
    if fila is None:
        abort(404)
    return fila


@bp.route("/")
@sesion_requerida
def listar():
    return render_template("evaluaciones.html", evaluaciones=modelo_evaluacion.listar())


@bp.route("/evaluaciones/nueva", methods=("POST",))
@sesion_requerida
def nueva():
    verificar_csrf()
    empresa = request.form.get("empresa", "").strip()
    if not empresa:
        flash("El nombre de la empresa es obligatorio.", "error")
        return redirect(url_for("evaluaciones.listar"))
    evaluacion_id = modelo_evaluacion.crear(
        empresa[:200], request.form.get("sector", "").strip()[:120] or None, g.usuario["id"]
    )
    return redirect(url_for("evaluaciones.activos", evaluacion_id=evaluacion_id))


@bp.route("/evaluaciones/<int:evaluacion_id>/activos")
@sesion_requerida
def activos(evaluacion_id):
    evaluacion = obtener(evaluacion_id)
    return render_template(
        "pestana_activos.html",
        evaluacion=evaluacion,
        pestana="activos",
        activos=modelo_activo.listar(evaluacion_id),
        hallazgos=modelo_activo.hallazgos(evaluacion_id),
        tipos=TIPOS_ACTIVO,
        fuentes=FUENTES_HALLAZGO,
    )


@bp.route("/evaluaciones/<int:evaluacion_id>/anonimizacion")
@sesion_requerida
def anonimizacion_vista(evaluacion_id):
    evaluacion = obtener(evaluacion_id)
    return render_template(
        "pestana_anonimizacion.html",
        evaluacion=evaluacion,
        pestana="anonimizacion",
        equivalencias=anonimizacion.listar(evaluacion_id),
    )


@bp.route("/evaluaciones/<int:evaluacion_id>/riesgos")
@sesion_requerida
def riesgos(evaluacion_id):
    evaluacion = obtener(evaluacion_id)
    return render_template(
        "pestana_riesgos.html",
        evaluacion=evaluacion,
        pestana="riesgos",
        riesgos=modelo_riesgo.listar(evaluacion_id),
        descartados=modelo_riesgo.descartados(evaluacion_id),
        activos=modelo_activo.listar(evaluacion_id),
        resumen=modelo_riesgo.resumen(evaluacion_id),
        matriz=modelo_riesgo.matriz(evaluacion_id),
        celdas=celdas_matriz(),
        total_controles=catalogo.total(),
        corridas=modelo_evaluacion.corridas(evaluacion_id),
    )
