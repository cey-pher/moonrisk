# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Riesgos: creación, revisión humana y consultas para la matriz."""
from ..bd import obtener_bd
from ..servicios.calculo import nivel_de, producto

CONSULTA = """
SELECT r.*,
       a.nombre  AS activo,
       a.tipo    AS activo_tipo,
       c.identificador AS control,
       c.titulo  AS control_titulo,
       c.funcion AS control_funcion,
       u.nombre  AS decidido_por
  FROM riesgo r
  JOIN activo a ON a.id = r.activo_id
  LEFT JOIN control c ON c.id = r.control_id
  LEFT JOIN usuario u ON u.id = r.usuario_decision_id
"""


def crear(
    evaluacion_id,
    activo_id,
    amenaza,
    probabilidad,
    impacto,
    justificacion=None,
    control_id=None,
    control_rechazado=None,
    origen="modelo",
    probabilidad_propuesta=None,
    impacto_propuesto=None,
    hallazgos=(),
):
    """Crea un riesgo. El nivel R lo calcula el sistema, no el modelo."""
    r = producto(probabilidad, impacto)
    bd = obtener_bd()
    cur = bd.execute(
        """INSERT INTO riesgo
             (evaluacion_id, activo_id, amenaza, justificacion,
              probabilidad_propuesta, impacto_propuesto,
              probabilidad, impacto, nivel_r, nivel,
              control_id, control_rechazado, origen)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            evaluacion_id,
            activo_id,
            amenaza,
            justificacion,
            probabilidad_propuesta if probabilidad_propuesta is not None else probabilidad,
            impacto_propuesto if impacto_propuesto is not None else impacto,
            probabilidad,
            impacto,
            r,
            nivel_de(r),
            control_id,
            control_rechazado,
            origen,
        ),
    )
    riesgo_id = cur.lastrowid
    for hallazgo_id in hallazgos:
        bd.execute(
            "INSERT OR IGNORE INTO riesgo_hallazgo (riesgo_id, hallazgo_id) VALUES (?, ?)",
            (riesgo_id, hallazgo_id),
        )
    bd.commit()
    return riesgo_id


def por_id(riesgo_id):
    return obtener_bd().execute(CONSULTA + " WHERE r.id = ?", (riesgo_id,)).fetchone()


def listar(evaluacion_id, incluir_descartados=False):
    sql = CONSULTA + " WHERE r.evaluacion_id = ?"
    if not incluir_descartados:
        sql += " AND r.estado <> 'descartado'"
    sql += " ORDER BY r.nivel_r DESC, r.id"
    return obtener_bd().execute(sql, (evaluacion_id,)).fetchall()


def descartados(evaluacion_id):
    return (
        obtener_bd()
        .execute(
            CONSULTA + " WHERE r.evaluacion_id = ? AND r.estado = 'descartado' ORDER BY r.id",
            (evaluacion_id,),
        )
        .fetchall()
    )


def hallazgos_de(riesgo_id):
    return (
        obtener_bd()
        .execute(
            """SELECT h.*, a.nombre AS activo
                 FROM riesgo_hallazgo rh
                 JOIN hallazgo h ON h.id = rh.hallazgo_id
                 JOIN activo a ON a.id = h.activo_id
                WHERE rh.riesgo_id = ? ORDER BY h.id""",
            (riesgo_id,),
        )
        .fetchall()
    )


def decidir(riesgo_id, estado, usuario_id):
    """Aprueba, rechaza o descarta un riesgo.

    Volver a pulsar el mismo botón deshace la decisión y lo deja pendiente
    (sección 3.3).
    """
    actual = por_id(riesgo_id)
    if actual is None:
        return None
    nuevo = "pendiente" if actual["estado"] == estado else estado
    bd = obtener_bd()
    bd.execute(
        """UPDATE riesgo
              SET estado = ?,
                  usuario_decision_id = ?,
                  fecha_decision = datetime('now')
            WHERE id = ?""",
        (nuevo, None if nuevo == "pendiente" else usuario_id, riesgo_id),
    )
    bd.commit()
    return nuevo


def ajustar(riesgo_id, probabilidad, impacto, usuario_id, motivo=None):
    """El revisor cambia la probabilidad o el impacto propuestos.

    Los valores propuestos por el modelo se conservan para poder medir la
    coincidencia en el Capítulo 5.
    """
    r = producto(probabilidad, impacto)
    bd = obtener_bd()
    bd.execute(
        """UPDATE riesgo
              SET probabilidad = ?, impacto = ?, nivel_r = ?, nivel = ?,
                  motivo_cambio = ?, usuario_decision_id = ?,
                  fecha_decision = datetime('now')
            WHERE id = ?""",
        (probabilidad, impacto, r, nivel_de(r), motivo, usuario_id, riesgo_id),
    )
    bd.commit()
    return r


def asignar_control(riesgo_id, control_id):
    bd = obtener_bd()
    bd.execute(
        "UPDATE riesgo SET control_id = ?, control_rechazado = NULL WHERE id = ?",
        (control_id, riesgo_id),
    )
    bd.commit()


def limpiar_generados(evaluacion_id):
    """Borra los riesgos propuestos por el modelo antes de una nueva corrida.

    Los riesgos agregados manualmente se conservan.
    """
    bd = obtener_bd()
    bd.execute(
        "DELETE FROM riesgo WHERE evaluacion_id = ? AND origen = 'modelo'",
        (evaluacion_id,),
    )
    bd.commit()


def matriz(evaluacion_id):
    """Cuenta de riesgos por celda (probabilidad, impacto) para el mapa de calor."""
    filas = obtener_bd().execute(
        """SELECT probabilidad, impacto, COUNT(*) AS n
             FROM riesgo
            WHERE evaluacion_id = ? AND estado <> 'descartado'
         GROUP BY probabilidad, impacto""",
        (evaluacion_id,),
    )
    return {(f["probabilidad"], f["impacto"]): f["n"] for f in filas}


def resumen(evaluacion_id):
    riesgos = listar(evaluacion_id)
    conteo = {"Bajo": 0, "Medio": 0, "Alto": 0, "Crítico": 0}
    estados = {"pendiente": 0, "aprobado": 0, "rechazado": 0}
    for r in riesgos:
        conteo[r["nivel"]] += 1
        estados[r["estado"]] = estados.get(r["estado"], 0) + 1
    return {
        "total": len(riesgos),
        "por_nivel": conteo,
        "por_estado": estados,
        "controles_rechazados": sum(1 for r in riesgos if r["control_rechazado"]),
    }
