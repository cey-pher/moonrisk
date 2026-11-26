# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Configuración de Moonrisk."""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent


class Config:
    # La clave de sesión se toma del entorno; el valor de desarrollo solo sirve
    # para correr la aplicación en la máquina del equipo.
    SECRET_KEY = os.environ.get("MOONRISK_SECRET_KEY", "desarrollo-no-usar-en-produccion")

    RUTA_BD = os.environ.get("MOONRISK_BD", str(RAIZ.parent / "moonrisk.db"))
    RUTA_CATALOGO = str(RAIZ / "data" / "csf_catalogo.json")

    # Modelo de lenguaje (sección 3.2)
    MODELO_LLM = os.environ.get("MOONRISK_MODELO", "claude-sonnet-5-5")
    CLAVE_API = os.environ.get("ANTHROPIC_API_KEY")

    # Número de corridas por escenario en las pruebas (objetivo específico 6)
    CORRIDAS_POR_ESCENARIO = 15

    # Límites de la carga de archivos CSV (sección 4.5)
    MAX_CONTENT_LENGTH = 1 * 1024 * 1024  # 1 MiB
    MAX_FILAS_CSV = 500

    # Cookie de sesión
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 8


# Rangos de nivel de riesgo adoptados por el equipo (Tabla 3.4)
NIVELES = (
    ("Bajo", 1, 4),
    ("Medio", 5, 9),
    ("Alto", 10, 16),
    ("Crítico", 20, 25),
)

TIPOS_ACTIVO = (
    ("servidor", "Servidor"),
    ("aplicacion", "Aplicación"),
    ("estacion_trabajo", "Estación de trabajo"),
    ("base_datos", "Base de datos"),
    ("red", "Red"),
    ("servicio_nube", "Servicio en la nube"),
)

FUENTES_HALLAZGO = (
    ("escaner_automatico", "Escáner automático"),
    ("revision_manual", "Revisión manual"),
    ("reporte_cliente", "Reporte del cliente"),
)
