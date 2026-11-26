# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Generación de riesgos con el modelo de lenguaje (secciones 2.5 y 3.3).

El modelo recibe los datos ya anonimizados y devuelve un JSON de esquema fijo.
La salida estructurada se obtiene con una herramienta de esquema declarado, de
modo que el modelo no pueda responder en prosa libre (Geng et al., 2025).
"""
import json
import time

from anthropic import Anthropic

ESQUEMA = {
    "type": "object",
    "properties": {
        "riesgos": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "activo_id": {
                        "type": "integer",
                        "description": "Identificador del activo al que afecta el riesgo",
                    },
                    "amenaza": {
                        "type": "string",
                        "description": "Amenaza concreta, en español, en una frase",
                    },
                    "probabilidad": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 5,
                        "description": "Probabilidad estimada en escala de 1 a 5",
                    },
                    "impacto": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 5,
                        "description": "Impacto estimado en escala de 1 a 5",
                    },
                    "justificacion": {
                        "type": "string",
                        "description": "Por qué se asignan esa probabilidad y ese impacto",
                    },
                    "control": {
                        "type": "string",
                        "description": (
                            "Identificador de una subcategoría de NIST CSF 2.0 "
                            "tomado del catálogo entregado, por ejemplo PR.AA-01"
                        ),
                    },
                    "hallazgos": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "Identificadores de los hallazgos que respaldan el riesgo",
                    },
                },
                "required": [
                    "activo_id",
                    "amenaza",
                    "probabilidad",
                    "impacto",
                    "justificacion",
                    "control",
                ],
            },
        }
    },
    "required": ["riesgos"],
}

INSTRUCCIONES = """Eres un analista de riesgos de seguridad de la información que \
prepara un borrador de matriz de riesgos para una pequeña o mediana empresa.

Recibes una lista de activos y de hallazgos técnicos ya anonimizados: los nombres \
de host, direcciones IP y nombres propios fueron sustituidos por identificadores \
genéricos. No intentes adivinar los valores originales ni comentes la sustitución.

Para cada activo propón los riesgos que se desprenden de sus hallazgos. Para cada \
riesgo indica:

- la amenaza, en español y en una frase;
- la probabilidad y el impacto, cada uno como un entero de 1 a 5;
- la justificación de esos dos valores, apoyada en los hallazgos;
- el control sugerido, usando EXCLUSIVAMENTE un identificador del catálogo \
NIST CSF 2.0 que se te entrega más abajo. No inventes identificadores ni uses \
otros marcos. Si ninguno aplica, deja el campo vacío;
- los identificadores de los hallazgos que respaldan el riesgo.

No calcules el nivel de riesgo: el sistema lo obtiene como probabilidad × impacto.
Considera el factor humano (por ejemplo, phishing) como vector de amenaza sobre los \
activos técnicos, no como un activo aparte."""


class ErrorLLM(RuntimeError):
    """La llamada a la API falló o devolvió algo que no se puede usar."""


def catalogo_para_prompt(controles):
    """Primera barrera: el catálogo oficial viaja en el prompt.

    Se envían los 106 identificadores con su título oficial, de modo que el
    modelo elija de una lista cerrada en lugar de recordarla.
    """
    return "\n".join(f"{c['identificador']}: {c['titulo']}" for c in controles)


def construir_mensaje(empresa_anonima, activos, controles):
    return (
        f"Empresa evaluada: {empresa_anonima}\n\n"
        "Activos y hallazgos (JSON):\n"
        f"{json.dumps(activos, ensure_ascii=False, indent=2)}\n\n"
        "Catálogo oficial de NIST CSF 2.0 (identificador: título):\n"
        f"{catalogo_para_prompt(controles)}"
    )


def generar(clave_api, modelo, empresa_anonima, activos, controles, max_tokens=8000):
    """Llama a la API y devuelve (riesgos_crudos, segundos, uso de tokens)."""
    if not clave_api:
        raise ErrorLLM(
            "Falta la clave de la API. Defina ANTHROPIC_API_KEY antes de generar riesgos."
        )
    if not activos:
        raise ErrorLLM("La evaluación no tiene activos cargados.")

    cliente = Anthropic(api_key=clave_api)
    inicio = time.perf_counter()
    try:
        respuesta = cliente.messages.create(
            model=modelo,
            max_tokens=max_tokens,
            system=INSTRUCCIONES,
            tools=[
                {
                    "name": "entregar_riesgos",
                    "description": "Entrega la lista de riesgos propuestos.",
                    "input_schema": ESQUEMA,
                }
            ],
            tool_choice={"type": "tool", "name": "entregar_riesgos"},
            messages=[
                {
                    "role": "user",
                    "content": construir_mensaje(empresa_anonima, activos, controles),
                }
            ],
        )
    except Exception as exc:  # errores de red, autenticación o cuota
        raise ErrorLLM(f"La API no respondió correctamente: {exc}") from exc

    segundos = time.perf_counter() - inicio

    for bloque in respuesta.content:
        if getattr(bloque, "type", None) == "tool_use":
            riesgos = (bloque.input or {}).get("riesgos", [])
            uso = {
                "entrada": getattr(respuesta.usage, "input_tokens", None),
                "salida": getattr(respuesta.usage, "output_tokens", None),
            }
            return riesgos, segundos, uso

    raise ErrorLLM("El modelo no devolvió la estructura esperada.")
