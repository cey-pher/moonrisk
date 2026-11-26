# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Informe: vista previa, HTML descargable y PDF.

Solo el rol revisor genera y descarga el informe; el analista ve la vista
previa (sección 3.3).
"""
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from flask import Blueprint, Response, abort, current_app, g, render_template

from ..modelos import catalogo
from ..modelos import evaluacion as modelo_evaluacion
from ..modelos import riesgo as modelo_riesgo
from ..servicios import pdf as servicio_pdf
from ..servicios.calculo import celdas_matriz
from .autenticacion import rol_requerido, sesion_requerida

bp = Blueprint("informe", __name__)


def _datos(evaluacion_id):
    evaluacion = modelo_evaluacion.por_id(evaluacion_id)
    if evaluacion is None:
        abort(404)
    return {
        "evaluacion": evaluacion,
        "riesgos": modelo_riesgo.listar(evaluacion_id),
        "resumen": modelo_riesgo.resumen(evaluacion_id),
        "matriz": modelo_riesgo.matriz(evaluacion_id),
        "celdas": celdas_matriz(),
        "total_controles": catalogo.total(),
    }


@lru_cache(maxsize=1)
def _estilo(ruta):
    """Hoja de estilo incrustada en el HTML descargable, para que sea autocontenido."""
    return Path(ruta).read_text(encoding="utf-8")


def _nombre_archivo(evaluacion, extension):
    limpio = "".join(
        c if c.isalnum() or c in "-_" else "_" for c in evaluacion["empresa"]
    )[:40]
    return f"moonrisk_{limpio}_{datetime.now():%Y%m%d}.{extension}"


@bp.route("/evaluaciones/<int:evaluacion_id>/informe")
@sesion_requerida
def vista(evaluacion_id):
    datos = _datos(evaluacion_id)
    return render_template(
        "pestana_informe.html",
        pestana="informe",
        puede_descargar=g.usuario["rol"] == "revisor",
        **datos,
    )


@bp.route("/evaluaciones/<int:evaluacion_id>/informe.html")
@rol_requerido("revisor")
def descargar_html(evaluacion_id):
    datos = _datos(evaluacion_id)
    html = render_template(
        "informe_documento.html",
        generado_por=g.usuario["nombre"],
        generado_en=datetime.now(),
        estilo=_estilo(str(Path(current_app.static_folder) / "moonrisk.css")),
        **datos,
    )
    return Response(
        html,
        mimetype="text/html",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{_nombre_archivo(datos["evaluacion"], "html")}"'
            )
        },
    )


@bp.route("/evaluaciones/<int:evaluacion_id>/informe.pdf")
@rol_requerido("revisor")
def descargar_pdf(evaluacion_id):
    datos = _datos(evaluacion_id)
    contenido = servicio_pdf.generar(
        datos["evaluacion"],
        datos["riesgos"],
        datos["resumen"],
        datos["matriz"],
        g.usuario["nombre"],
        datos["total_controles"],
    )
    return Response(
        contenido,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{_nombre_archivo(datos["evaluacion"], "pdf")}"'
            )
        },
    )
