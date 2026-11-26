# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Generación de riesgos con el LLM y revisión humana."""
from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    jsonify,
    redirect,
    request,
    url_for,
)

from ..modelos import activo as modelo_activo
from ..modelos import catalogo
from ..modelos import evaluacion as modelo_evaluacion
from ..modelos import riesgo as modelo_riesgo
from ..servicios import llm, validador
from ..servicios.anonimizador import Anonimizador, anonimizar_activos
from ..servicios.calculo import validar_escala
from .autenticacion import rol_requerido, sesion_requerida, verificar_csrf

bp = Blueprint("riesgos", __name__)


def _volver(evaluacion_id):
    return redirect(url_for("evaluaciones.riesgos", evaluacion_id=evaluacion_id))


@bp.route("/evaluaciones/<int:evaluacion_id>/generar", methods=("POST",))
@sesion_requerida
def generar(evaluacion_id):
    """Ejecuta el paso 3 del flujo: anonimizar, llamar al LLM y validar.

    Los pasos 4 y 5 (restitución y cálculo) son deterministas y ocurren aquí
    mismo; ningún riesgo queda aprobado sin la decisión de un revisor.
    """
    verificar_csrf()
    evaluacion = modelo_evaluacion.por_id(evaluacion_id)
    if evaluacion is None:
        abort(404)

    activos = modelo_activo.listar(evaluacion_id)
    hallazgos = modelo_activo.hallazgos(evaluacion_id)
    if not activos:
        flash("Cargue al menos un activo antes de generar la matriz.", "error")
        return _volver(evaluacion_id)

    # Paso 2: anonimización. Lo que sale a la API externa es solo esta estructura.
    anonimizador = Anonimizador(evaluacion_id, evaluacion["empresa"])
    empresa_anonima = anonimizador.anonimizar(evaluacion["empresa"])
    activos_anonimos = anonimizar_activos(anonimizador, activos, hallazgos)
    controles = catalogo.listar()

    # Paso 3: generación.
    try:
        crudos, segundos, uso = llm.generar(
            current_app.config["CLAVE_API"],
            current_app.config["MODELO_LLM"],
            empresa_anonima,
            activos_anonimos,
            controles,
        )
    except llm.ErrorLLM as exc:
        flash(str(exc), "error")
        return _volver(evaluacion_id)

    modelo_riesgo.limpiar_generados(evaluacion_id)

    ids_validos = {a["id"] for a in activos}
    ids_hallazgos = {h["id"] for h in hallazgos}
    guardados = invalidos = rechazados = 0

    for crudo in crudos:
        try:
            datos = validador.validar_riesgo(crudo, ids_validos)
        except validador.RiesgoInvalido:
            invalidos += 1
            continue

        # Segunda barrera: el identificador del control contra el catálogo.
        control, identificador_rechazado = validador.validar_control(datos["control"])
        if identificador_rechazado:
            rechazados += 1

        # Paso 4: restitución de los valores originales.
        amenaza = anonimizador.restituir(datos["amenaza"])
        justificacion = anonimizador.restituir(datos["justificacion"])

        # Paso 5: el nivel de riesgo lo calcula el sistema (dentro de modelos.riesgo).
        modelo_riesgo.crear(
            evaluacion_id=evaluacion_id,
            activo_id=datos["activo_id"],
            amenaza=amenaza,
            probabilidad=datos["probabilidad"],
            impacto=datos["impacto"],
            justificacion=justificacion,
            control_id=control["id"] if control else None,
            control_rechazado=identificador_rechazado,
            origen="modelo",
            hallazgos=[h for h in datos["hallazgos"] if h in ids_hallazgos],
        )
        guardados += 1

    modelo_evaluacion.registrar_corrida(
        evaluacion_id,
        current_app.config["MODELO_LLM"],
        segundos,
        uso,
        guardados,
        rechazados,
    )
    modelo_evaluacion.cambiar_estado(evaluacion_id, "generada")

    mensaje = f"{guardados} riesgos generados en {segundos:.1f} s."
    if rechazados:
        mensaje += f" {rechazados} identificadores de control se rechazaron."
    if invalidos:
        mensaje += f" {invalidos} riesgos se descartaron por no cumplir el esquema."
    flash(mensaje, "ok")
    return _volver(evaluacion_id)


@bp.route("/riesgos/<int:riesgo_id>/decidir", methods=("POST",))
@rol_requerido("revisor")
def decidir(riesgo_id):
    """Aprueba, rechaza o descarta. Repetir la acción deshace la decisión."""
    verificar_csrf()
    riesgo = modelo_riesgo.por_id(riesgo_id)
    if riesgo is None:
        abort(404)
    estado = request.form.get("estado", "")
    if estado not in ("aprobado", "rechazado", "descartado"):
        abort(400)
    modelo_riesgo.decidir(riesgo_id, estado, g.usuario["id"])
    return _volver(riesgo["evaluacion_id"])


@bp.route("/riesgos/<int:riesgo_id>/ajustar", methods=("POST",))
@rol_requerido("revisor")
def ajustar(riesgo_id):
    """El revisor cambia la probabilidad o el impacto, con un motivo opcional."""
    verificar_csrf()
    riesgo = modelo_riesgo.por_id(riesgo_id)
    if riesgo is None:
        abort(404)
    try:
        probabilidad = validar_escala(request.form.get("probabilidad"), "La probabilidad")
        impacto = validar_escala(request.form.get("impacto"), "El impacto")
    except ValueError as exc:
        flash(str(exc), "error")
        return _volver(riesgo["evaluacion_id"])

    modelo_riesgo.ajustar(
        riesgo_id,
        probabilidad,
        impacto,
        g.usuario["id"],
        request.form.get("motivo", "").strip()[:500] or None,
    )

    identificador = request.form.get("control", "").strip().upper()
    if identificador and identificador != (riesgo["control"] or ""):
        control, rechazado = validador.validar_control(identificador)
        if control is None:
            flash(f"El identificador «{rechazado}» no existe en el catálogo.", "error")
        else:
            modelo_riesgo.asignar_control(riesgo_id, control["id"])

    flash("Riesgo actualizado.", "ok")
    return _volver(riesgo["evaluacion_id"])


@bp.route("/evaluaciones/<int:evaluacion_id>/riesgos/manual", methods=("POST",))
@sesion_requerida
def manual(evaluacion_id):
    """Riesgo agregado a mano. Nace pendiente y marcado como manual."""
    verificar_csrf()
    if modelo_evaluacion.por_id(evaluacion_id) is None:
        abort(404)

    amenaza = request.form.get("amenaza", "").strip()
    activo = modelo_activo.por_id(request.form.get("activo_id", type=int) or 0)
    if not amenaza:
        flash("La amenaza es obligatoria.", "error")
        return _volver(evaluacion_id)
    if activo is None or activo["evaluacion_id"] != evaluacion_id:
        flash("El activo indicado no pertenece a esta evaluación.", "error")
        return _volver(evaluacion_id)

    try:
        probabilidad = validar_escala(request.form.get("probabilidad"), "La probabilidad")
        impacto = validar_escala(request.form.get("impacto"), "El impacto")
    except ValueError as exc:
        flash(str(exc), "error")
        return _volver(evaluacion_id)

    # El control se elige del catálogo, nunca como texto libre.
    control, rechazado = validador.validar_control(request.form.get("control", ""))
    if rechazado:
        flash(f"El identificador «{rechazado}» no existe en el catálogo.", "error")
        return _volver(evaluacion_id)

    modelo_riesgo.crear(
        evaluacion_id=evaluacion_id,
        activo_id=activo["id"],
        amenaza=amenaza[:300],
        probabilidad=probabilidad,
        impacto=impacto,
        justificacion=request.form.get("justificacion", "").strip()[:1000] or None,
        control_id=control["id"] if control else None,
        origen="manual",
    )
    flash("Riesgo agregado manualmente.", "ok")
    return _volver(evaluacion_id)


@bp.route("/controles/buscar")
@sesion_requerida
def buscar_controles():
    """Alimenta el selector de controles de la interfaz.

    Devuelve identificador y título oficial juntos: es la barrera que permite
    al revisor comprobar que el control corresponde a lo sugerido.
    """
    filas = catalogo.buscar(request.args.get("q", ""))
    return jsonify(
        [
            {
                "identificador": f["identificador"],
                "titulo": f["titulo"],
                "funcion": f["funcion_titulo"],
                "categoria": f["categoria_titulo"],
            }
            for f in filas
        ]
    )
