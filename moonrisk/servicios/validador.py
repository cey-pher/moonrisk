# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Validación de la salida del LLM (secciones 2.5 y 3.3).

Dos cosas se validan aquí: el esquema del JSON que devuelve el modelo y el
identificador del control sugerido. Ninguna salida del modelo llega a la base
de datos sin pasar por estas comprobaciones.
"""
from ..modelos import catalogo
from .calculo import validar_escala

CAMPOS = ("activo_id", "amenaza", "probabilidad", "impacto", "justificacion", "control")


class RiesgoInvalido(ValueError):
    """El modelo devolvió un riesgo que no cumple el esquema."""


def validar_riesgo(crudo, activos_validos):
    """Comprueba un riesgo del JSON del modelo y devuelve sus campos limpios.

    No corrige lo que el modelo devuelve: si un campo no cumple el esquema,
    el riesgo se descarta y se cuenta como salida inválida.
    """
    if not isinstance(crudo, dict):
        raise RiesgoInvalido("el elemento no es un objeto JSON")

    faltantes = [c for c in CAMPOS if c not in crudo]
    if faltantes:
        raise RiesgoInvalido("faltan campos: " + ", ".join(faltantes))

    try:
        activo_id = int(crudo["activo_id"])
    except (TypeError, ValueError):
        raise RiesgoInvalido("activo_id no es un entero")
    if activo_id not in activos_validos:
        raise RiesgoInvalido(f"activo_id {activo_id} no pertenece a la evaluación")

    amenaza = str(crudo["amenaza"] or "").strip()
    if not amenaza:
        raise RiesgoInvalido("la amenaza está vacía")

    try:
        probabilidad = validar_escala(crudo["probabilidad"], "La probabilidad")
        impacto = validar_escala(crudo["impacto"], "El impacto")
    except ValueError as exc:
        raise RiesgoInvalido(str(exc)) from exc

    return {
        "activo_id": activo_id,
        "amenaza": amenaza[:300],
        "probabilidad": probabilidad,
        "impacto": impacto,
        "justificacion": str(crudo.get("justificacion") or "").strip()[:1000],
        "control": str(crudo.get("control") or "").strip().upper(),
        "hallazgos": [
            int(h) for h in (crudo.get("hallazgos") or []) if str(h).strip().isdigit()
        ],
    }


def validar_control(identificador):
    """Segunda barrera: verifica el identificador contra el catálogo oficial.

    Devuelve (fila_del_catalogo, identificador_rechazado). Si el identificador
    no existe, el control queda sin asignar y el riesgo se marca para revisión
    conservando lo que el modelo propuso.
    """
    if not identificador:
        return None, None
    fila = catalogo.por_identificador(identificador)
    if fila is None:
        return None, identificador
    return fila, None
