# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Cálculo determinista del nivel de riesgo.

El LLM propone la probabilidad y el impacto; el nivel de riesgo lo calcula
siempre esta función, nunca el modelo (secciones 2.2 y 3.3).
"""
from ..config import NIVELES

# Los 14 valores distintos que puede tomar R en una matriz 5×5 (sección 2.2).
VALORES_POSIBLES = sorted({p * i for p in range(1, 6) for i in range(1, 6)})


def validar_escala(valor, nombre):
    """La escala ordinal va de 1 a 5 (sección 2.1)."""
    try:
        entero = int(valor)
    except (TypeError, ValueError):
        raise ValueError(f"{nombre} debe ser un entero entre 1 y 5")
    if not 1 <= entero <= 5:
        raise ValueError(f"{nombre} debe estar entre 1 y 5, se recibió {entero}")
    return entero


def producto(probabilidad, impacto):
    """R = P × I"""
    p = validar_escala(probabilidad, "La probabilidad")
    i = validar_escala(impacto, "El impacto")
    return p * i


def nivel_de(r):
    """Agrupa R en los cuatro niveles de la Tabla 3.4."""
    for nombre, minimo, maximo in NIVELES:
        if minimo <= r <= maximo:
            return nombre
    raise ValueError(f"R = {r} queda fuera de los rangos definidos")


def evaluar(probabilidad, impacto):
    r = producto(probabilidad, impacto)
    return r, nivel_de(r)


def celdas_matriz():
    """Las 25 celdas de la matriz 5×5, con su R y su nivel.

    El impacto crece hacia la derecha y la probabilidad hacia arriba, que es
    como se dibuja el mapa de calor.
    """
    filas = []
    for p in range(5, 0, -1):
        fila = []
        for i in range(1, 6):
            r = p * i
            fila.append({"p": p, "i": i, "r": r, "nivel": nivel_de(r)})
        filas.append(fila)
    return filas
