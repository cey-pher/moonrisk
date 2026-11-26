# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Importación de activos y hallazgos desde archivos CSV.

El CSV es una de las dos vías por las que entran datos que el sistema no
controla, así que se valida antes de guardar: tamaño, codificación, columnas,
tipos y longitud de cada campo (sección 4.5).
"""
import csv
import io

from ..config import FUENTES_HALLAZGO, TIPOS_ACTIVO

TIPOS_VALIDOS = {clave for clave, _ in TIPOS_ACTIVO}
FUENTES_VALIDAS = {clave for clave, _ in FUENTES_HALLAZGO}

COLUMNAS_ACTIVOS = {"nombre", "tipo"}
COLUMNAS_HALLAZGOS = {"activo", "descripcion", "fuente"}

LARGO_MAXIMO = 500


class ErrorCSV(ValueError):
    """El archivo no cumple el formato esperado."""


def _leer(datos, max_filas):
    """Decodifica y parsea el archivo, sin confiar en su contenido."""
    try:
        texto = datos.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            texto = datos.decode("latin-1")
        except UnicodeDecodeError:
            raise ErrorCSV("No se pudo leer el archivo: codificación no reconocida.")

    if "\x00" in texto:
        raise ErrorCSV("El archivo contiene datos binarios y no es un CSV.")

    try:
        lector = csv.DictReader(io.StringIO(texto))
        filas = list(lector)
    except csv.Error as exc:
        raise ErrorCSV(f"El archivo no es un CSV válido: {exc}")

    if lector.fieldnames is None:
        raise ErrorCSV("El archivo está vacío o no tiene encabezados.")
    if len(filas) > max_filas:
        raise ErrorCSV(f"El archivo tiene {len(filas)} filas y el máximo es {max_filas}.")

    encabezados = {(c or "").strip().lower() for c in lector.fieldnames}
    normalizadas = [
        {(k or "").strip().lower(): (v or "").strip() for k, v in fila.items()}
        for fila in filas
    ]
    return encabezados, normalizadas


def _texto(valor, campo, obligatorio=True):
    valor = (valor or "").strip()
    if obligatorio and not valor:
        raise ErrorCSV(f"La columna «{campo}» no puede estar vacía.")
    if len(valor) > LARGO_MAXIMO:
        raise ErrorCSV(f"La columna «{campo}» supera los {LARGO_MAXIMO} caracteres.")
    return valor or None


def leer_activos(datos, max_filas):
    """Columnas: nombre, tipo y, opcionalmente, descripcion."""
    encabezados, filas = _leer(datos, max_filas)
    faltantes = COLUMNAS_ACTIVOS - encabezados
    if faltantes:
        raise ErrorCSV("Faltan columnas obligatorias: " + ", ".join(sorted(faltantes)))

    activos = []
    for numero, fila in enumerate(filas, start=2):
        if not any(fila.values()):
            continue
        tipo = (fila.get("tipo") or "").strip().lower().replace(" ", "_")
        if tipo not in TIPOS_VALIDOS:
            raise ErrorCSV(
                f"Fila {numero}: el tipo «{fila.get('tipo')}» no es válido. "
                "Valores admitidos: " + ", ".join(sorted(TIPOS_VALIDOS))
            )
        try:
            activos.append(
                {
                    "nombre": _texto(fila.get("nombre"), "nombre"),
                    "tipo": tipo,
                    "descripcion": _texto(fila.get("descripcion"), "descripcion", False),
                }
            )
        except ErrorCSV as exc:
            raise ErrorCSV(f"Fila {numero}: {exc}")
    if not activos:
        raise ErrorCSV("El archivo no contiene filas de activos.")
    return activos


def leer_hallazgos(datos, max_filas):
    """Columnas: activo, descripcion, fuente y, opcionalmente, referencia y herramienta."""
    encabezados, filas = _leer(datos, max_filas)
    faltantes = COLUMNAS_HALLAZGOS - encabezados
    if faltantes:
        raise ErrorCSV("Faltan columnas obligatorias: " + ", ".join(sorted(faltantes)))

    hallazgos = []
    for numero, fila in enumerate(filas, start=2):
        if not any(fila.values()):
            continue
        fuente = (fila.get("fuente") or "").strip().lower().replace(" ", "_")
        if fuente not in FUENTES_VALIDAS:
            raise ErrorCSV(
                f"Fila {numero}: la fuente «{fila.get('fuente')}» no es válida. "
                "Valores admitidos: " + ", ".join(sorted(FUENTES_VALIDAS))
            )
        try:
            hallazgos.append(
                {
                    "activo": _texto(fila.get("activo"), "activo"),
                    "descripcion": _texto(fila.get("descripcion"), "descripcion"),
                    "fuente": fuente,
                    "referencia": _texto(fila.get("referencia"), "referencia", False),
                    "herramienta": _texto(fila.get("herramienta"), "herramienta", False),
                }
            )
        except ErrorCSV as exc:
            raise ErrorCSV(f"Fila {numero}: {exc}")
    if not hallazgos:
        raise ErrorCSV("El archivo no contiene filas de hallazgos.")
    return hallazgos
