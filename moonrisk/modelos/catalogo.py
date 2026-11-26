# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Catálogo oficial de NIST CSF 2.0 (solo lectura).

Es la base de las tres barreras de validación de la sección 3.3: el catálogo
vive en el sistema, su título oficial se muestra junto a cada identificador y
cada identificador se verifica contra él antes de guardar un riesgo.
"""
from ..bd import obtener_bd


def por_identificador(identificador):
    """Devuelve la subcategoría, o None si el identificador no existe."""
    if not identificador:
        return None
    return (
        obtener_bd()
        .execute(
            "SELECT * FROM control WHERE identificador = ?",
            (identificador.strip().upper(),),
        )
        .fetchone()
    )


def existe(identificador):
    return por_identificador(identificador) is not None


def listar():
    return (
        obtener_bd()
        .execute("SELECT * FROM control ORDER BY identificador")
        .fetchall()
    )


def buscar(texto, limite=25):
    """Búsqueda para el selector de controles de la interfaz."""
    patron = f"%{(texto or '').strip()}%"
    return (
        obtener_bd()
        .execute(
            """SELECT * FROM control
                WHERE identificador LIKE ? OR titulo LIKE ? OR categoria_titulo LIKE ?
             ORDER BY identificador LIMIT ?""",
            (patron, patron, patron, limite),
        )
        .fetchall()
    )


def resumen():
    """Cuenta de subcategorías por función, para mostrar en la interfaz."""
    return (
        obtener_bd()
        .execute(
            """SELECT funcion, funcion_titulo, COUNT(*) AS n
                 FROM control GROUP BY funcion, funcion_titulo
             ORDER BY MIN(id)"""
        )
        .fetchall()
    )


def total():
    return obtener_bd().execute("SELECT COUNT(*) AS n FROM control").fetchone()["n"]
