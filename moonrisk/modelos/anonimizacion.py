# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Equivalencias de anonimización.

Guardan la correspondencia entre cada valor original y su identificador
sustituto, de modo que la sustitución sea reversible (sección 2.6).
"""
from ..bd import obtener_bd


def registrar(evaluacion_id, valor_original, sustituto, tipo):
    bd = obtener_bd()
    bd.execute(
        """INSERT OR IGNORE INTO equivalencia
             (evaluacion_id, valor_original, sustituto, tipo)
           VALUES (?, ?, ?, ?)""",
        (evaluacion_id, valor_original, sustituto, tipo),
    )
    bd.commit()


def listar(evaluacion_id):
    return (
        obtener_bd()
        .execute(
            "SELECT * FROM equivalencia WHERE evaluacion_id = ? ORDER BY tipo, id",
            (evaluacion_id,),
        )
        .fetchall()
    )


def mapa_directo(evaluacion_id):
    """original -> sustituto"""
    return {f["valor_original"]: f["sustituto"] for f in listar(evaluacion_id)}


def mapa_inverso(evaluacion_id):
    """sustituto -> original"""
    return {f["sustituto"]: f["valor_original"] for f in listar(evaluacion_id)}


def limpiar(evaluacion_id):
    bd = obtener_bd()
    bd.execute("DELETE FROM equivalencia WHERE evaluacion_id = ?", (evaluacion_id,))
    bd.commit()
