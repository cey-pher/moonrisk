# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Evaluaciones."""
from ..bd import obtener_bd


def crear(empresa, sector, usuario_id):
    bd = obtener_bd()
    cur = bd.execute(
        "INSERT INTO evaluacion (empresa, sector, usuario_id) VALUES (?, ?, ?)",
        (empresa, sector, usuario_id),
    )
    bd.commit()
    return cur.lastrowid


def por_id(evaluacion_id):
    return (
        obtener_bd()
        .execute(
            """SELECT e.*, u.nombre AS creador
                 FROM evaluacion e JOIN usuario u ON u.id = e.usuario_id
                WHERE e.id = ?""",
            (evaluacion_id,),
        )
        .fetchone()
    )


def listar():
    return (
        obtener_bd()
        .execute(
            """SELECT e.*,
                      u.nombre AS creador,
                      (SELECT COUNT(*) FROM activo a WHERE a.evaluacion_id = e.id) AS n_activos,
                      (SELECT COUNT(*) FROM riesgo r WHERE r.evaluacion_id = e.id
                        AND r.estado <> 'descartado') AS n_riesgos,
                      (SELECT COUNT(*) FROM riesgo r WHERE r.evaluacion_id = e.id
                        AND r.estado = 'pendiente') AS n_pendientes
                 FROM evaluacion e JOIN usuario u ON u.id = e.usuario_id
             ORDER BY e.fecha DESC, e.id DESC"""
        )
        .fetchall()
    )


def cambiar_estado(evaluacion_id, estado):
    bd = obtener_bd()
    bd.execute("UPDATE evaluacion SET estado = ? WHERE id = ?", (estado, evaluacion_id))
    bd.commit()


def registrar_corrida(evaluacion_id, modelo, segundos, uso, generados, rechazados):
    bd = obtener_bd()
    bd.execute(
        """INSERT INTO corrida
             (evaluacion_id, modelo, segundos, tokens_entrada, tokens_salida,
              riesgos_generados, controles_rechazados)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            evaluacion_id,
            modelo,
            segundos,
            uso.get("entrada"),
            uso.get("salida"),
            generados,
            rechazados,
        ),
    )
    bd.commit()


def corridas(evaluacion_id):
    return (
        obtener_bd()
        .execute(
            "SELECT * FROM corrida WHERE evaluacion_id = ? ORDER BY id DESC",
            (evaluacion_id,),
        )
        .fetchall()
    )
