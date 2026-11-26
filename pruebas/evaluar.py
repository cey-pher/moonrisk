# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Evaluación de Moonrisk para el Capítulo 5.

Ejecuta N corridas del modelo sobre el mismo escenario y calcula las cuatro
métricas del objetivo específico 6, más el tiempo y el costo por matriz.

    # 1. Las corridas (necesita ANTHROPIC_API_KEY)
    python pruebas/evaluar.py corridas --n 15

    # 2. Las métricas (usa lo que guardó el paso anterior)
    python pruebas/evaluar.py metricas
    python pruebas/evaluar.py metricas --manual ejemplos/matriz_manual.csv

Las corridas se guardan en `resultados/corrida_NN.json`, de modo que el paso 2
se puede repetir sin volver a gastar presupuesto de API.

Las métricas 2 y 4 (consistencia entre corridas e identificadores inventados) no
necesitan la matriz manual. Las métricas 1 y 3 (coincidencia de puntajes y
riesgos omitidos) sí: se calculan solo si se pasa `--manual`.
"""
import argparse
import csv
import json
import os
import statistics
import sys
from difflib import SequenceMatcher
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from moonrisk import crear_app  # noqa: E402
from moonrisk.bd import inicializar_bd  # noqa: E402
from moonrisk.modelos import activo as modelo_activo  # noqa: E402
from moonrisk.modelos import catalogo, usuario as modelo_usuario  # noqa: E402
from moonrisk.modelos import evaluacion as modelo_evaluacion  # noqa: E402
from moonrisk.servicios import llm, validador  # noqa: E402
from moonrisk.servicios.anonimizador import Anonimizador, anonimizar_activos  # noqa: E402
from moonrisk.servicios.calculo import nivel_de  # noqa: E402

RESULTADOS = RAIZ / "resultados"
EJEMPLOS = RAIZ / "ejemplos"
BD_EVAL = RAIZ / "evaluacion.db"

# Dos amenazas se consideran la misma si se refieren al mismo activo y sus
# textos se parecen al menos en esta proporción. El umbral es una decisión del
# equipo y se declara en el informe; los pares cercanos al umbral deben
# revisarse a mano.
UMBRAL_SIMILITUD = 0.60


# --------------------------------------------------------------------------
# Paso 1: las corridas
# --------------------------------------------------------------------------

def preparar_escenario(app):
    """Crea la evaluación y carga el escenario de prueba desde los CSV."""
    with app.app_context():
        inicializar_bd()
        usuario_id = modelo_usuario.crear(
            "evaluador", "Evaluador", "revisor", "clave-de-evaluacion-larga"
        )
        evaluacion_id = modelo_evaluacion.crear("Tecnopan S.A.", "Comercio", usuario_id)

        with open(EJEMPLOS / "activos.csv", encoding="utf-8-sig") as fh:
            for fila in csv.DictReader(fh):
                modelo_activo.crear(
                    evaluacion_id,
                    fila["nombre"].strip(),
                    fila["tipo"].strip(),
                    (fila.get("descripcion") or "").strip() or None,
                )

        indice = {a["nombre"].lower(): a["id"] for a in modelo_activo.listar(evaluacion_id)}
        with open(EJEMPLOS / "hallazgos.csv", encoding="utf-8-sig") as fh:
            for fila in csv.DictReader(fh):
                modelo_activo.crear_hallazgo(
                    indice[fila["activo"].strip().lower()],
                    fila["descripcion"].strip(),
                    fila["fuente"].strip(),
                    (fila.get("herramienta") or "").strip() or None,
                    (fila.get("referencia") or "").strip() or None,
                )
        return evaluacion_id


def procesar_crudos(crudos, anonimizador, ids_activos, identificadores):
    """Pasa los riesgos devueltos por el modelo por el validador de la aplicación.

    Es el mismo camino para las corridas por API y para las importadas del chat.
    """
    validos, invalidos, inventados = [], [], []
    for crudo in crudos:
        try:
            datos = validador.validar_riesgo(crudo, set(ids_activos))
        except validador.RiesgoInvalido as exc:
            invalidos.append({"crudo": crudo, "motivo": str(exc)})
            continue
        if datos["control"] and datos["control"] not in identificadores:
            inventados.append(datos["control"])
        r = datos["probabilidad"] * datos["impacto"]
        validos.append(
            {
                "activo_id": datos["activo_id"],
                "activo": ids_activos[datos["activo_id"]],
                "amenaza": anonimizador.restituir(datos["amenaza"]),
                "probabilidad": datos["probabilidad"],
                "impacto": datos["impacto"],
                "r": r,
                "nivel": nivel_de(r),
                "control": datos["control"],
                "control_valido": datos["control"] in identificadores,
                "hallazgos": sorted(datos["hallazgos"]),
            }
        )
    return validos, invalidos, inventados


def ejecutar_corridas(n):
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("Falta ANTHROPIC_API_KEY. Defínala antes de ejecutar las corridas.")

    if BD_EVAL.exists():
        BD_EVAL.unlink()
    RESULTADOS.mkdir(exist_ok=True)

    app = crear_app({"RUTA_BD": str(BD_EVAL)})
    evaluacion_id = preparar_escenario(app)

    with app.app_context():
        evaluacion = modelo_evaluacion.por_id(evaluacion_id)
        activos = modelo_activo.listar(evaluacion_id)
        hallazgos = modelo_activo.hallazgos(evaluacion_id)
        controles = catalogo.listar()
        identificadores = {c["identificador"] for c in controles}
        ids_activos = {a["id"]: a["nombre"] for a in activos}

        # La anonimización se hace una sola vez: las 15 corridas reciben
        # exactamente la misma entrada, que es lo que permite atribuir las
        # diferencias al modelo y no a los datos.
        anonimizador = Anonimizador(evaluacion_id, evaluacion["empresa"])
        empresa_anonima = anonimizador.anonimizar(evaluacion["empresa"])
        activos_anonimos = anonimizar_activos(anonimizador, activos, hallazgos)

        modelo = app.config["MODELO_LLM"]
        print(f"Escenario: {len(activos)} activos, {len(hallazgos)} hallazgos.")
        print(f"Modelo: {modelo}. Corridas: {n}.\n")

        for numero in range(1, n + 1):
            try:
                crudos, segundos, uso = llm.generar(
                    app.config["CLAVE_API"], modelo, empresa_anonima,
                    activos_anonimos, controles,
                )
            except llm.ErrorLLM as exc:
                print(f"  corrida {numero:02d}: ERROR — {exc}")
                continue

            validos, invalidos, inventados = procesar_crudos(
                crudos, anonimizador, ids_activos, identificadores
            )

            salida = {
                "corrida": numero,
                "modelo": modelo,
                "segundos": round(segundos, 2),
                "tokens_entrada": uso.get("entrada"),
                "tokens_salida": uso.get("salida"),
                "devueltos": len(crudos),
                "validos": validos,
                "invalidos": invalidos,
                "controles_inventados": inventados,
            }
            (RESULTADOS / f"corrida_{numero:02d}.json").write_text(
                json.dumps(salida, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(
                f"  corrida {numero:02d}: {len(validos)} riesgos válidos, "
                f"{len(invalidos)} inválidos, {len(inventados)} controles inventados, "
                f"{segundos:.1f} s"
            )

    print(f"\nCorridas guardadas en {RESULTADOS}")


# --------------------------------------------------------------------------
# Variante: corridas hechas a mano en la interfaz de chat
# --------------------------------------------------------------------------

CARPETA_CHAT = RAIZ / "resultados_chat"

PIE_CHAT = """

---
FORMATO DE LA RESPUESTA (obligatorio)

Entrega el resultado como un ARCHIVO llamado corrida.json que contenga únicamente \
JSON válido con esta forma, sin texto antes ni después:

{"riesgos": [
  {"activo_id": 1, "amenaza": "...", "probabilidad": 3, "impacto": 4,
   "justificacion": "...", "control": "PR.AA-03", "hallazgos": [1, 2]}
]}

Reglas: probabilidad e impacto son enteros de 1 a 5; "control" es un identificador \
del catálogo de arriba o una cadena vacía; "activo_id" y "hallazgos" usan los \
identificadores que aparecen en los datos. No uses búsqueda web ni otras \
herramientas. Si no puedes generar archivos, responde solo con el bloque JSON.
"""


def generar_prompt():
    """Escribe el texto exacto que se pega en cada chat nuevo."""
    if BD_EVAL.exists():
        BD_EVAL.unlink()
    app = crear_app({"RUTA_BD": str(BD_EVAL)})
    evaluacion_id = preparar_escenario(app)
    with app.app_context():
        evaluacion = modelo_evaluacion.por_id(evaluacion_id)
        activos = modelo_activo.listar(evaluacion_id)
        hallazgos = modelo_activo.hallazgos(evaluacion_id)
        controles = catalogo.listar()
        anonimizador = Anonimizador(evaluacion_id, evaluacion["empresa"])
        empresa_anonima = anonimizador.anonimizar(evaluacion["empresa"])
        activos_anonimos = anonimizar_activos(anonimizador, activos, hallazgos)
        texto = (
            llm.INSTRUCCIONES
            + "\n\n---\n\n"
            + llm.construir_mensaje(empresa_anonima, activos_anonimos, controles)
            + PIE_CHAT
        )
    CARPETA_CHAT.mkdir(exist_ok=True)
    destino = CARPETA_CHAT / "prompt.txt"
    destino.write_text(texto, encoding="utf-8")
    print(f"Prompt guardado en {destino} ({len(texto)} caracteres).")
    print("Pegue su contenido en un chat nuevo y temporal. Guarde cada respuesta como")
    print(f"{CARPETA_CHAT}/corrida_01.json, corrida_02.json, ... y luego ejecute: importar")


def importar_chat(carpeta, modelo):
    """Convierte las respuestas del chat en corridas y las valida como la API."""
    carpeta = Path(carpeta)
    archivos = sorted(carpeta.glob("corrida_*.json"))
    if not archivos:
        sys.exit(f"No hay archivos corrida_*.json en {carpeta}.")
    if not BD_EVAL.exists():
        sys.exit("Falta evaluacion.db. Ejecute primero: evaluar.py prompt")

    RESULTADOS.mkdir(exist_ok=True)
    for viejo in RESULTADOS.glob("corrida_*.json"):
        viejo.unlink()

    app = crear_app({"RUTA_BD": str(BD_EVAL)})
    with app.app_context():
        evaluacion = modelo_evaluacion.por_id(1)
        ids_activos = {a["id"]: a["nombre"] for a in modelo_activo.listar(1)}
        identificadores = {c["identificador"] for c in catalogo.listar()}
        anonimizador = Anonimizador(1, evaluacion["empresa"])

        for numero, archivo in enumerate(archivos, start=1):
            try:
                texto = archivo.read_text(encoding="utf-8-sig").strip()
                if texto.startswith("```"):
                    texto = texto.strip("`").removeprefix("json").strip()
                datos = json.loads(texto)
                crudos = datos["riesgos"] if isinstance(datos, dict) else datos
                if not isinstance(crudos, list):
                    raise ValueError("no hay una lista de riesgos")
            except (ValueError, KeyError) as exc:
                print(f"  {archivo.name}: NO SE PUDO LEER — {exc}")
                continue

            validos, invalidos, inventados = procesar_crudos(
                crudos, anonimizador, ids_activos, identificadores
            )
            salida = {
                "corrida": numero,
                "modelo": modelo,
                "origen": "interfaz de chat (no API)",
                "archivo": archivo.name,
                "segundos": None,
                "tokens_entrada": None,
                "tokens_salida": None,
                "devueltos": len(crudos),
                "validos": validos,
                "invalidos": invalidos,
                "controles_inventados": inventados,
            }
            (RESULTADOS / f"corrida_{numero:02d}.json").write_text(
                json.dumps(salida, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(
                f"  {archivo.name}: {len(validos)} válidos, {len(invalidos)} inválidos, "
                f"{len(inventados)} controles inventados"
            )
    print(f"\nCorridas importadas a {RESULTADOS}. Ahora: evaluar.py metricas")


# --------------------------------------------------------------------------
# Paso 2: las métricas
# --------------------------------------------------------------------------

def cargar_corridas():
    archivos = sorted(RESULTADOS.glob("corrida_*.json"))
    if not archivos:
        sys.exit(f"No hay corridas en {RESULTADOS}. Ejecute primero: evaluar.py corridas")
    return [json.loads(a.read_text(encoding="utf-8")) for a in archivos]


def parecidas(a, b):
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def agrupar(corridas):
    """Agrupa los riesgos de todas las corridas por activo y similitud de texto.

    Cada grupo representa «el mismo riesgo» visto en varias corridas, y es la
    base de la métrica de consistencia.
    """
    grupos = []
    for corrida in corridas:
        for riesgo in corrida["validos"]:
            destino = None
            for grupo in grupos:
                if grupo["activo"] != riesgo["activo"]:
                    continue
                if parecidas(grupo["amenaza"], riesgo["amenaza"]) >= UMBRAL_SIMILITUD:
                    destino = grupo
                    break
            if destino is None:
                destino = {
                    "activo": riesgo["activo"],
                    "amenaza": riesgo["amenaza"],
                    "apariciones": [],
                }
                grupos.append(destino)
            destino["apariciones"].append(
                {
                    "corrida": corrida["corrida"],
                    "probabilidad": riesgo["probabilidad"],
                    "impacto": riesgo["impacto"],
                    "r": riesgo["r"],
                    "control": riesgo["control"],
                }
            )
    return grupos


def metrica_consistencia(corridas, grupos):
    """Métrica 2: consistencia entre corridas."""
    total = len(corridas)
    en_todas = [g for g in grupos if len({a["corrida"] for a in g["apariciones"]}) == total]
    repetidos = [g for g in grupos if len({a["corrida"] for a in g["apariciones"]}) >= 2]

    def dispersion(clave):
        valores = [
            statistics.pstdev([a[clave] for a in g["apariciones"]])
            for g in repetidos
            if len(g["apariciones"]) >= 2
        ]
        return round(statistics.mean(valores), 3) if valores else None

    por_corrida = [len(c["validos"]) for c in corridas]
    return {
        "corridas": total,
        "riesgos_por_corrida_promedio": round(statistics.mean(por_corrida), 2),
        "riesgos_por_corrida_min": min(por_corrida),
        "riesgos_por_corrida_max": max(por_corrida),
        "riesgos_distintos_en_total": len(grupos),
        "presentes_en_todas_las_corridas": len(en_todas),
        "porcentaje_presentes_en_todas": round(100 * len(en_todas) / len(grupos), 1) if grupos else 0,
        "desviacion_media_probabilidad": dispersion("probabilidad"),
        "desviacion_media_impacto": dispersion("impacto"),
        "desviacion_media_r": dispersion("r"),
    }


def metrica_consistencia_por_hallazgos(corridas):
    """Métrica 2, criterio alterno: mismo activo y mismos hallazgos de respaldo.

    El criterio por similitud de texto parte un mismo riesgo en varios grupos
    cuando el modelo lo redacta distinto en cada corrida. Este criterio agrupa
    por activo y por el conjunto de hallazgos que cita el riesgo, que no depende
    de la redacción. Su límite: dos riesgos distintos que citen el mismo
    activo y los mismos hallazgos quedan en un solo grupo.
    """
    grupos = {}
    for corrida in corridas:
        for r in corrida["validos"]:
            clave = (r["activo"], tuple(r.get("hallazgos") or []))
            grupos.setdefault(clave, []).append((corrida["corrida"], r))
    total = len(corridas)
    en_todas = [k for k, v in grupos.items() if len({c for c, _ in v}) == total]

    def dispersion(f):
        valores = [
            statistics.pstdev([f(r) for _, r in v])
            for v in grupos.values()
            if len(v) >= 2
        ]
        return round(statistics.mean(valores), 3) if valores else None

    def moda_control(v):
        controles = [r["control"] for _, r in v]
        return max(controles.count(c) for c in set(controles)) / len(controles)

    return {
        "criterio": "mismo activo y mismos hallazgos de respaldo",
        "grupos": len(grupos),
        "presentes_en_todas_las_corridas": len(en_todas),
        "porcentaje_presentes_en_todas": round(100 * len(en_todas) / len(grupos), 1) if grupos else 0,
        "desviacion_media_probabilidad": dispersion(lambda r: r["probabilidad"]),
        "desviacion_media_impacto": dispersion(lambda r: r["impacto"]),
        "desviacion_media_r": dispersion(lambda r: r["r"]),
        "control_mas_frecuente_promedio_pct": round(
            100 * statistics.mean(moda_control(v) for v in grupos.values()), 1
        ),
        "grupos_con_mas_de_un_control": sum(
            1 for v in grupos.values() if len({r["control"] for _, r in v}) > 1
        ),
    }


def metrica_inventados(corridas):
    """Métrica 4, primera mitad: identificadores de control inventados."""
    por_corrida = [len(c["controles_inventados"]) for c in corridas]
    todos = [i for c in corridas for i in c["controles_inventados"]]
    con_control = sum(1 for c in corridas for v in c["validos"] if v["control"])
    return {
        "corridas_con_al_menos_uno": sum(1 for n in por_corrida if n),
        "total_identificadores_inventados": len(todos),
        "identificadores_distintos": sorted(set(todos)),
        "porcentaje_sobre_controles_sugeridos": (
            round(100 * len(todos) / con_control, 1) if con_control else 0
        ),
    }


def metrica_esquema(corridas):
    """Riesgos descartados por no cumplir el esquema."""
    devueltos = sum(c["devueltos"] for c in corridas)
    invalidos = sum(len(c["invalidos"]) for c in corridas)
    motivos = {}
    for c in corridas:
        for i in c["invalidos"]:
            clave = i["motivo"].split(",")[0][:60]
            motivos[clave] = motivos.get(clave, 0) + 1
    return {
        "riesgos_devueltos": devueltos,
        "descartados_por_esquema": invalidos,
        "porcentaje": round(100 * invalidos / devueltos, 1) if devueltos else 0,
        "motivos": motivos,
    }


def rendimiento(corridas):
    if any(c["segundos"] is None for c in corridas):
        return "No medido: las corridas se hicieron en la interfaz de chat, no por API."
    segundos = [c["segundos"] for c in corridas]
    entrada = [c["tokens_entrada"] or 0 for c in corridas]
    salida = [c["tokens_salida"] or 0 for c in corridas]
    return {
        "segundos_promedio": round(statistics.mean(segundos), 1),
        "segundos_min": round(min(segundos), 1),
        "segundos_max": round(max(segundos), 1),
        "tokens_entrada_promedio": round(statistics.mean(entrada)),
        "tokens_salida_promedio": round(statistics.mean(salida)),
        "tokens_entrada_total": sum(entrada),
        "tokens_salida_total": sum(salida),
    }


def leer_matriz_manual(ruta):
    """Matriz manual de referencia. Columnas: activo, amenaza, probabilidad, impacto."""
    filas = []
    with open(ruta, encoding="utf-8-sig") as fh:
        for n, fila in enumerate(csv.DictReader(fh), start=2):
            faltantes = {"activo", "amenaza", "probabilidad", "impacto"} - set(
                k.strip().lower() for k in fila
            )
            if faltantes:
                sys.exit(f"La matriz manual necesita las columnas: {', '.join(sorted(faltantes))}")
            limpia = {k.strip().lower(): (v or "").strip() for k, v in fila.items()}
            if not limpia["activo"]:
                continue
            try:
                p, i = int(limpia["probabilidad"]), int(limpia["impacto"])
            except ValueError:
                sys.exit(f"Fila {n}: probabilidad e impacto deben ser enteros de 1 a 5.")
            filas.append(
                {"activo": limpia["activo"], "amenaza": limpia["amenaza"],
                 "probabilidad": p, "impacto": i, "r": p * i,
                 "hallazgo": int(limpia["hallazgo"]) if limpia.get("hallazgo", "").isdigit() else None}
            )
    return filas


def metricas_contra_manual(grupos, manual):
    """Métricas 1 y 3: coincidencia de puntajes y riesgos omitidos o inventados.

    Cada riesgo de la matriz manual se empareja con el grupo más parecido del
    mismo activo. Los pares se listan para que el equipo revise a mano los
    emparejamientos dudosos.
    """
    emparejados, omitidos = [], []
    usados = set()

    for referencia in manual:
        mejor, puntaje = None, 0
        for n, grupo in enumerate(grupos):
            if grupo["activo"].lower() != referencia["activo"].lower() or n in usados:
                continue
            p = parecidas(grupo["amenaza"], referencia["amenaza"])
            if p > puntaje:
                mejor, puntaje = n, p
        if mejor is not None and puntaje >= UMBRAL_SIMILITUD:
            usados.add(mejor)
            grupo = grupos[mejor]
            # Se compara contra la moda de las corridas, no contra una sola.
            p_modelo = statistics.mode([a["probabilidad"] for a in grupo["apariciones"]])
            i_modelo = statistics.mode([a["impacto"] for a in grupo["apariciones"]])
            emparejados.append(
                {
                    "activo": referencia["activo"],
                    "amenaza_manual": referencia["amenaza"],
                    "amenaza_modelo": grupo["amenaza"],
                    "similitud": round(puntaje, 2),
                    "p_manual": referencia["probabilidad"],
                    "p_modelo": p_modelo,
                    "i_manual": referencia["impacto"],
                    "i_modelo": i_modelo,
                    "r_manual": referencia["r"],
                    "r_modelo": p_modelo * i_modelo,
                    "nivel_manual": nivel_de(referencia["r"]),
                    "nivel_modelo": nivel_de(p_modelo * i_modelo),
                }
            )
        else:
            omitidos.append(referencia)

    inventados = [g for n, g in enumerate(grupos) if n not in usados]

    def porcentaje(condicion):
        return round(100 * sum(1 for e in emparejados if condicion(e)) / len(emparejados), 1) if emparejados else 0

    return {
        "riesgos_en_matriz_manual": len(manual),
        "emparejados": len(emparejados),
        "omitidos": [{"activo": o["activo"], "amenaza": o["amenaza"]} for o in omitidos],
        "inventados_respecto_al_manual": [
            {"activo": g["activo"], "amenaza": g["amenaza"],
             "apariciones": len({a["corrida"] for a in g["apariciones"]})}
            for g in inventados
        ],
        "coincidencia_probabilidad_exacta": porcentaje(lambda e: e["p_manual"] == e["p_modelo"]),
        "coincidencia_probabilidad_mas_menos_1": porcentaje(
            lambda e: abs(e["p_manual"] - e["p_modelo"]) <= 1
        ),
        "coincidencia_impacto_exacta": porcentaje(lambda e: e["i_manual"] == e["i_modelo"]),
        "coincidencia_impacto_mas_menos_1": porcentaje(
            lambda e: abs(e["i_manual"] - e["i_modelo"]) <= 1
        ),
        "coincidencia_de_nivel": porcentaje(lambda e: e["nivel_manual"] == e["nivel_modelo"]),
        "modelo_subestima": porcentaje(lambda e: e["r_modelo"] < e["r_manual"]),
        "modelo_sobreestima": porcentaje(lambda e: e["r_modelo"] > e["r_manual"]),
        "detalle": emparejados,
    }


def metricas_por_hallazgo(corridas, manual):
    """Métricas 1 y 3, criterio alterno: emparejar por hallazgo de respaldo.

    Cada riesgo de la matriz manual que nace de un hallazgo (columna
    "hallazgo") se compara con los riesgos de las corridas que citan ese
    hallazgo en el mismo activo. El puntaje del modelo es la mediana de las
    corridas. No depende de la redacción de la amenaza. Los riesgos manuales
    sin hallazgo (adicionales del grupo) se informan aparte.
    """
    def nivel_de(r):
        return "Bajo" if r <= 4 else "Medio" if r <= 9 else "Alto" if r <= 16 else "Crítico"

    con_h = [m for m in manual if m.get("hallazgo")]
    sin_h = [m for m in manual if not m.get("hallazgo")]
    ids = {m["hallazgo"] for m in con_h}
    detalle, omitidos = [], []
    for m in con_h:
        pr = [(r["probabilidad"], r["impacto"]) for c in corridas for r in c["validos"]
              if m["hallazgo"] in (r.get("hallazgos") or []) and r["activo"] == m["activo"]]
        corridas_con = sum(
            1 for c in corridas
            if any(m["hallazgo"] in (r.get("hallazgos") or []) and r["activo"] == m["activo"]
                   for r in c["validos"])
        )
        if not pr:
            omitidos.append({"hallazgo": m["hallazgo"], "activo": m["activo"], "amenaza": m["amenaza"]})
            continue
        pm = statistics.median(p for p, _ in pr)
        im = statistics.median(i for _, i in pr)
        pm, im = round(pm), round(im)
        detalle.append({
            "hallazgo": m["hallazgo"], "activo": m["activo"],
            "p_manual": m["probabilidad"], "i_manual": m["impacto"], "r_manual": m["r"],
            "p_modelo": pm, "i_modelo": im, "r_modelo": pm * im,
            "nivel_manual": nivel_de(m["r"]), "nivel_modelo": nivel_de(pm * im),
            "corridas_que_lo_cubren": corridas_con,
        })
    n = len(detalle) or 1
    pct = lambda f: round(100 * sum(1 for e in detalle if f(e)) / n, 1)
    # riesgos del modelo que no citan ningún hallazgo existente del activo
    inventados = {}
    for c in corridas:
        for r in c["validos"]:
            hs = r.get("hallazgos") or []
            if not any(h in ids for h in hs):
                clave = (r["activo"], tuple(hs))
                inventados[clave] = inventados.get(clave, 0) + 1
    return {
        "criterio": "emparejamiento por hallazgo de respaldo y activo",
        "riesgos_manuales_con_hallazgo": len(con_h),
        "cubiertos_por_el_modelo": len(detalle),
        "omitidos": omitidos,
        "cobertura_pct": round(100 * len(detalle) / (len(con_h) or 1), 1),
        "corridas_que_cubren_cada_hallazgo_min_max": [
            min((e["corridas_que_lo_cubren"] for e in detalle), default=0),
            max((e["corridas_que_lo_cubren"] for e in detalle), default=0)],
        "riesgos_adicionales_del_grupo_sin_hallazgo": [
            {"activo": m["activo"], "amenaza": m["amenaza"], "p": m["probabilidad"], "i": m["impacto"]}
            for m in sin_h],
        "riesgos_del_modelo_sin_hallazgo_valido": [
            {"activo": a, "hallazgos": list(h), "apariciones": v} for (a, h), v in inventados.items()],
        "coincidencia_probabilidad_exacta": pct(lambda e: e["p_manual"] == e["p_modelo"]),
        "coincidencia_probabilidad_mas_menos_1": pct(lambda e: abs(e["p_manual"] - e["p_modelo"]) <= 1),
        "coincidencia_impacto_exacta": pct(lambda e: e["i_manual"] == e["i_modelo"]),
        "coincidencia_impacto_mas_menos_1": pct(lambda e: abs(e["i_manual"] - e["i_modelo"]) <= 1),
        "coincidencia_de_nivel": pct(lambda e: e["nivel_manual"] == e["nivel_modelo"]),
        "modelo_subestima": pct(lambda e: e["r_modelo"] < e["r_manual"]),
        "modelo_sobreestima": pct(lambda e: e["r_modelo"] > e["r_manual"]),
        "detalle": detalle,
    }


def calcular_metricas(ruta_manual):
    corridas = cargar_corridas()
    grupos = agrupar(corridas)

    informe = {
        "escenario": "Tecnopan S.A.",
        "umbral_de_similitud": UMBRAL_SIMILITUD,
        "rendimiento": rendimiento(corridas),
        "validacion_de_esquema": metrica_esquema(corridas),
        "metrica_2_consistencia_entre_corridas": metrica_consistencia(corridas, grupos),
        "metrica_2_alterna_por_activo_y_hallazgos": metrica_consistencia_por_hallazgos(corridas),
        "metrica_4_controles_inventados": metrica_inventados(corridas),
    }

    if ruta_manual:
        manual = leer_matriz_manual(ruta_manual)
        informe["metricas_1_y_3_contra_matriz_manual"] = metricas_contra_manual(grupos, manual)
        informe["metricas_1_y_3_alterna_por_hallazgo"] = metricas_por_hallazgo(corridas, manual)
    else:
        informe["metricas_1_y_3_contra_matriz_manual"] = (
            "No calculadas: falta la matriz manual de referencia (--manual)."
        )

    RESULTADOS.mkdir(exist_ok=True)
    destino = RESULTADOS / "metricas.json"
    destino.write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(informe, ensure_ascii=False, indent=2))
    print(f"\nGuardado en {destino}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="comando", required=True)

    p1 = sub.add_parser("corridas", help="Ejecuta las corridas contra la API")
    p1.add_argument("--n", type=int, default=15, help="Número de corridas (por defecto 15)")

    p2 = sub.add_parser("metricas", help="Calcula las métricas sobre las corridas guardadas")
    p2.add_argument("--manual", help="CSV de la matriz manual de referencia")

    sub.add_parser("prompt", help="Escribe el prompt para pegar en cada chat nuevo")
    p3 = sub.add_parser("importar", help="Importa las respuestas guardadas del chat")
    p3.add_argument("--carpeta", default=str(CARPETA_CHAT))
    p3.add_argument("--modelo", default="claude-sonnet-5-5 (chat)")

    args = parser.parse_args()
    if args.comando == "prompt":
        generar_prompt()
    elif args.comando == "importar":
        importar_chat(args.carpeta, args.modelo)
    elif args.comando == "corridas":
        ejecutar_corridas(args.n)
    else:
        calcular_metricas(args.manual)


if __name__ == "__main__":
    main()
