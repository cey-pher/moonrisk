# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Anonimización por sustitución (sección 2.6).

Reemplaza direcciones IP, nombres de host, correos, URL y el nombre de la
empresa por identificadores genéricos antes de enviar los datos a la API
externa, y restituye los valores originales en los resultados. La sustitución
es reversible y la correspondencia se guarda en la tabla equivalencia, nunca
se envía al modelo.
"""
import re

from ..modelos import anonimizacion

# Orden importa: correos y URL antes que hosts, para no partirlos a la mitad.
PATRONES = (
    ("correo", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("url", re.compile(r"\bhttps?://[^\s,;)\"']+", re.IGNORECASE)),
    ("ip", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    (
        "host",
        re.compile(
            r"\b(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
            r"(?:com|net|org|pa|io|local|lan|gob|edu|co|info|biz)\b",
            re.IGNORECASE,
        ),
    ),
)

PREFIJOS = {
    "ip": "IP",
    "host": "HOST",
    "empresa": "EMPRESA",
    "correo": "CORREO",
    "url": "URL",
}


class Anonimizador:
    """Mantiene el diccionario de sustituciones de una evaluación."""

    def __init__(self, evaluacion_id, nombre_empresa=None):
        self.evaluacion_id = evaluacion_id
        self.nombre_empresa = (nombre_empresa or "").strip()
        self.directo = anonimizacion.mapa_directo(evaluacion_id)
        self.inverso = {v: k for k, v in self.directo.items()}
        self.contadores = {}
        for sustituto in self.inverso:
            tipo, _, numero = sustituto.partition("_")
            if numero.isdigit():
                self.contadores[tipo] = max(self.contadores.get(tipo, 0), int(numero))

    def _sustituto(self, valor, tipo):
        """Devuelve el identificador de un valor, creándolo la primera vez."""
        if valor in self.directo:
            return self.directo[valor]
        prefijo = PREFIJOS[tipo]
        self.contadores[prefijo] = self.contadores.get(prefijo, 0) + 1
        sustituto = f"{prefijo}_{self.contadores[prefijo]:03d}"
        self.directo[valor] = sustituto
        self.inverso[sustituto] = valor
        anonimizacion.registrar(self.evaluacion_id, valor, sustituto, tipo)
        return sustituto

    def anonimizar(self, texto):
        """Sustituye los datos identificables de un texto."""
        if not texto:
            return texto
        resultado = texto
        if self.nombre_empresa and len(self.nombre_empresa) >= 3:
            resultado = re.sub(
                re.escape(self.nombre_empresa),
                lambda _: self._sustituto(self.nombre_empresa, "empresa"),
                resultado,
                flags=re.IGNORECASE,
            )
        for tipo, patron in PATRONES:
            resultado = patron.sub(
                lambda m, t=tipo: self._sustituto(m.group(0), t), resultado
            )
        return resultado

    def restituir(self, texto):
        """Devuelve los valores originales en un texto que viene del modelo."""
        if not texto:
            return texto
        resultado = texto
        # De mayor a menor longitud para no dejar fragmentos sin reemplazar.
        for sustituto in sorted(self.inverso, key=len, reverse=True):
            resultado = resultado.replace(sustituto, self.inverso[sustituto])
        return resultado

    def equivalencias(self):
        return anonimizacion.listar(self.evaluacion_id)


def anonimizar_activos(anonimizador, activos, hallazgos):
    """Arma la estructura anonimizada que se envía al LLM.

    Lo que sale a la API externa es solo esto: tipo de activo, nombre
    sustituido, descripción del hallazgo sin datos identificables y su
    referencia. La fuente del hallazgo y la herramienta no se envían
    (sección 3.3).
    """
    por_activo = {}
    for h in hallazgos:
        por_activo.setdefault(h["activo_id"], []).append(h)

    salida = []
    for a in activos:
        salida.append(
            {
                "id": a["id"],
                "nombre": anonimizador.anonimizar(a["nombre"]),
                "tipo": a["tipo"],
                "descripcion": anonimizador.anonimizar(a["descripcion"] or ""),
                "hallazgos": [
                    {
                        "id": h["id"],
                        "descripcion": anonimizador.anonimizar(h["descripcion"]),
                        "referencia": h["referencia"] or "",
                    }
                    for h in por_activo.get(a["id"], [])
                ],
            }
        )
    return salida
