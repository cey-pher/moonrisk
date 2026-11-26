# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Activos y hallazgos."""
from ..bd import obtener_bd


def crear(evaluacion_id, nombre, tipo, descripcion=None):
    bd = obtener_bd()
    cur = bd.execute(
        "INSERT INTO activo (evaluacion_id, nombre, tipo, descripcion) VALUES (?, ?, ?, ?)",
        (evaluacion_id, nombre, tipo, descripcion),
    )
    bd.commit()
    return cur.lastrowid


def listar(evaluacion_id):
    return (
        obtener_bd()
        .execute(
            """SELECT a.*,
                      (SELECT COUNT(*) FROM hallazgo h WHERE h.activo_id = a.id) AS n_hallazgos
                 FROM activo a WHERE a.evaluacion_id = ? ORDER BY a.id""",
            (evaluacion_id,),
        )
        .fetchall()
    )


def por_id(activo_id):
    return obtener_bd().execute("SELECT * FROM activo WHERE id = ?", (activo_id,)).fetchone()


def por_nombre(evaluacion_id, nombre):
    return (
        obtener_bd()
        .execute(
            "SELECT * FROM activo WHERE evaluacion_id = ? AND nombre = ?",
            (evaluacion_id, nombre),
        )
        .fetchone()
    )


def eliminar(activo_id):
    bd = obtener_bd()
    bd.execute("DELETE FROM activo WHERE id = ?", (activo_id,))
    bd.commit()


def crear_hallazgo(activo_id, descripcion, fuente, herramienta=None, referencia=None):
    bd = obtener_bd()
    cur = bd.execute(
        """INSERT INTO hallazgo (activo_id, descripcion, fuente, herramienta, referencia)
           VALUES (?, ?, ?, ?, ?)""",
        (activo_id, descripcion, fuente, herramienta, referencia),
    )
    bd.commit()
    return cur.lastrowid


def hallazgos(evaluacion_id):
    return (
        obtener_bd()
        .execute(
            """SELECT h.*, a.nombre AS activo, a.tipo AS activo_tipo
                 FROM hallazgo h JOIN activo a ON a.id = h.activo_id
                WHERE a.evaluacion_id = ? ORDER BY h.id""",
            (evaluacion_id,),
        )
        .fetchall()
    )


def hallazgos_de_activo(activo_id):
    return (
        obtener_bd()
        .execute("SELECT * FROM hallazgo WHERE activo_id = ? ORDER BY id", (activo_id,))
        .fetchall()
    )


def eliminar_hallazgo(hallazgo_id):
    bd = obtener_bd()
    bd.execute("DELETE FROM hallazgo WHERE id = ?", (hallazgo_id,))
    bd.commit()
