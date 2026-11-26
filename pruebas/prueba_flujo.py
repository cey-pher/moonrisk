# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Prueba del flujo completo de Moonrisk, sin llamar a la API externa.

Recorre los siete pasos de la sección 3.3 con el cliente de pruebas de Flask:
carga, anonimización, generación, validación, restitución, cálculo, revisión
humana e informe. La respuesta del modelo se sustituye por una respuesta fija
para que la prueba sea determinista y no consuma presupuesto de API; todo lo
demás es el código real de la aplicación.

    python pruebas/prueba_flujo.py
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from moonrisk import crear_app  # noqa: E402
from moonrisk.bd import inicializar_bd  # noqa: E402
from moonrisk.modelos import usuario as modelo_usuario  # noqa: E402
from moonrisk.servicios import llm  # noqa: E402

EJEMPLOS = Path(__file__).resolve().parent.parent / "ejemplos"

# Respuesta fija que imita lo que devuelve el modelo: cuatro riesgos bien
# formados, uno con un identificador de control inventado y uno que incumple el
# esquema, para comprobar las dos validaciones.
RESPUESTA = [
    {
        "activo_id": 1,
        "amenaza": "Ejecución remota de código en HOST_001 aprovechando el recorrido de rutas de Apache",
        "probabilidad": 5,
        "impacto": 5,
        "justificacion": "La vulnerabilidad tiene exploit público y HOST_001 está expuesto a internet.",
        "control": "PR.PS-02",
        "hallazgos": [1],
    },
    {
        "activo_id": 2,
        "amenaza": "Acceso no autorizado a la base de datos por credenciales débiles",
        "probabilidad": 4,
        "impacto": 5,
        "justificacion": "La cuenta administrativa usa una contraseña corta y el tráfico no va cifrado.",
        "control": "PR.AA-01",
        "hallazgos": [3, 4],
    },
    {
        "activo_id": 6,
        "amenaza": "Compromiso de cuentas de correo mediante phishing sin segundo factor",
        "probabilidad": 4,
        "impacto": 4,
        "justificacion": "El personal administrativo no tiene segundo factor habilitado.",
        "control": "PR.AA-03",
        "hallazgos": [10],
    },
    {
        "activo_id": 7,
        "amenaza": "Pérdida de los respaldos por acceso anónimo y falta de cifrado",
        "probabilidad": 3,
        "impacto": 5,
        # Identificador inventado: debe rechazarse contra el catálogo.
        "control": "PR.DS-99",
        "justificacion": "El recurso compartido permite acceso anónimo y nunca se probó una restauración.",
        "hallazgos": [11, 12],
    },
    {
        # Incumple el esquema: la probabilidad está fuera de la escala de 1 a 5.
        "activo_id": 3,
        "amenaza": "Fuerza bruta contra el formulario de inicio de sesión",
        "probabilidad": 9,
        "impacto": 3,
        "justificacion": "No hay límite de intentos.",
        "control": "PR.AA-05",
    },
]


def respuesta_simulada(*_args, **_kwargs):
    return RESPUESTA, 4.2, {"entrada": 7400, "salida": 980}


def afirmar(condicion, mensaje):
    if not condicion:
        raise AssertionError(mensaje)
    print(f"  ok · {mensaje}")


def main():
    directorio = tempfile.mkdtemp(prefix="moonrisk_prueba_")
    app = crear_app({"RUTA_BD": str(Path(directorio) / "prueba.db"), "TESTING": True})

    with app.app_context():
        inicializar_bd()
        modelo_usuario.crear("ana", "Ana Analista", "analista", "contrasena-de-prueba-larga")
        modelo_usuario.crear("rita", "Rita Revisora", "revisor", "contrasena-de-prueba-larga")

    # La API externa no se llama: se sustituye por la respuesta fija.
    llm.generar = respuesta_simulada

    cliente = app.test_client()

    def csrf():
        with cliente.session_transaction() as sesion:
            return sesion.get("csrf", "")

    print("\n1. Autenticación")
    r = cliente.get("/evaluaciones/1/riesgos")
    afirmar(r.status_code == 302, "sin sesión, las rutas redirigen al inicio de sesión")
    cliente.get("/entrar")
    r = cliente.post("/entrar", data={"usuario": "ana", "contrasena": "incorrecta", "csrf": csrf()})
    afirmar(b"incorrectos" in r.data, "una contraseña incorrecta no abre sesión")
    cliente.post("/entrar", data={"usuario": "ana", "contrasena": "contrasena-de-prueba-larga", "csrf": csrf()})
    afirmar(cliente.get("/").status_code == 200, "el analista entra y ve las evaluaciones")

    print("\n2. Carga de activos y hallazgos")
    cliente.post("/evaluaciones/nueva", data={"empresa": "Tecnopan S.A.", "sector": "Comercio", "csrf": csrf()})
    for clase, archivo in (("activos", "activos.csv"), ("hallazgos", "hallazgos.csv")):
        with open(EJEMPLOS / archivo, "rb") as fh:
            r = cliente.post(
                "/evaluaciones/1/importar",
                data={"clase": clase, "csrf": csrf(), "archivo": (fh, archivo)},
                content_type="multipart/form-data",
                follow_redirects=True,
            )
        afirmar(b"importados" in r.data, f"{archivo} se importa sin errores")

    r = cliente.post(
        "/evaluaciones/1/importar",
        data={"clase": "activos", "csrf": csrf(), "archivo": (
            __import__("io").BytesIO(b"nombre,tipo\nsrv,invento\n"), "malo.csv")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    afirmar(b"no es v" in r.data, "un CSV con un tipo inválido se rechaza entero")

    print("\n3. Generación, anonimización y validación")
    r = cliente.post("/evaluaciones/1/generar", data={"csrf": csrf()}, follow_redirects=True)
    afirmar(b"4 riesgos generados" in r.data, "se guardan los 4 riesgos válidos")
    afirmar(b"1 identificadores de control se rechazaron" in r.data,
            "el identificador PR.DS-99 se rechaza contra el catálogo")
    afirmar(b"1 riesgos se descartaron por no cumplir el esquema" in r.data,
            "el riesgo con probabilidad 9 se descarta")

    with app.app_context():
        from moonrisk.modelos import anonimizacion, riesgo as modelo_riesgo
        equivalencias = anonimizacion.listar(1)
        afirmar(any(e["tipo"] == "ip" for e in equivalencias), "las IPs quedaron sustituidas")
        afirmar(any(e["tipo"] == "host" for e in equivalencias), "los nombres de host quedaron sustituidos")
        afirmar(any(e["tipo"] == "empresa" for e in equivalencias), "el nombre de la empresa quedó sustituido")

        riesgos = modelo_riesgo.listar(1)
        afirmar(len(riesgos) == 4, "la evaluación tiene 4 riesgos")
        primero = next(r for r in riesgos if r["activo_id"] == 1)
        afirmar("HOST_001" not in primero["amenaza"],
                "el identificador sustituto no aparece en el texto final")
        afirmar(primero["nivel_r"] == 25 and primero["nivel"] == "Crítico",
                "R = 5 × 5 = 25 se clasifica como Crítico")
        sin_control = next(r for r in riesgos if r["control_rechazado"])
        afirmar(sin_control["control"] is None,
                "el riesgo con identificador inventado queda sin control asignado")
        con_control = next(r for r in riesgos if r["control"] == "PR.AA-01")
        afirmar(bool(con_control["control_titulo"]),
                "el control válido trae su título oficial del catálogo")

    print("\n4. Control de acceso por rol")
    r = cliente.post(f"/riesgos/1/decidir", data={"estado": "aprobado", "csrf": csrf()})
    afirmar(r.status_code == 403, "el analista no puede decidir sobre un riesgo")
    afirmar(cliente.get("/evaluaciones/1/informe.pdf").status_code == 403,
            "el analista no puede descargar el informe")

    print("\n5. Revisión humana")
    cliente.post("/salir", data={"csrf": csrf()})
    cliente.get("/entrar")
    cliente.post("/entrar", data={"usuario": "rita", "contrasena": "contrasena-de-prueba-larga", "csrf": csrf()})

    cliente.post("/riesgos/1/decidir", data={"estado": "aprobado", "csrf": csrf()})
    with app.app_context():
        from moonrisk.modelos import riesgo as modelo_riesgo
        afirmar(modelo_riesgo.por_id(1)["estado"] == "aprobado", "el revisor aprueba un riesgo")
    cliente.post("/riesgos/1/decidir", data={"estado": "aprobado", "csrf": csrf()})
    with app.app_context():
        from moonrisk.modelos import riesgo as modelo_riesgo
        afirmar(modelo_riesgo.por_id(1)["estado"] == "pendiente",
                "repetir la acción deshace la decisión")

    cliente.post("/riesgos/2/ajustar",
                 data={"probabilidad": 2, "impacto": 3, "motivo": "La base no está expuesta a internet",
                       "control": "PR.AA-02", "csrf": csrf()})
    with app.app_context():
        from moonrisk.modelos import riesgo as modelo_riesgo
        r2 = modelo_riesgo.por_id(2)
        afirmar(r2["nivel_r"] == 6 and r2["nivel"] == "Medio",
                "al ajustar P e I el sistema recalcula R = 2 × 3 = 6 (Medio)")
        afirmar(r2["probabilidad_propuesta"] == 4,
                "se conserva lo que propuso el modelo para medirlo en el Capítulo 5")
        afirmar(r2["control"] == "PR.AA-02", "el control cambiado se validó contra el catálogo")

    r = cliente.post("/riesgos/3/ajustar",
                     data={"probabilidad": 3, "impacto": 3, "control": "XX.YY-99", "csrf": csrf()},
                     follow_redirects=True)
    afirmar("no existe en el cat".encode() in r.data,
            "un identificador inventado escrito a mano también se rechaza")

    cliente.post("/riesgos/4/decidir", data={"estado": "descartado", "csrf": csrf()})
    with app.app_context():
        from moonrisk.modelos import riesgo as modelo_riesgo
        afirmar(len(modelo_riesgo.listar(1)) == 3, "el riesgo descartado sale de la lista")
        afirmar(len(modelo_riesgo.descartados(1)) == 1, "y queda recuperable")

    r = cliente.post("/evaluaciones/1/riesgos/manual",
                     data={"activo_id": 5, "amenaza": "Acceso remoto expuesto en el firewall",
                           "probabilidad": 4, "impacto": 4, "control": "PR.IR-01", "csrf": csrf()},
                     follow_redirects=True)
    afirmar("agregado manualmente".encode() in r.data, "el revisor agrega un riesgo manualmente")

    print("\n6. Informe")
    r = cliente.get("/evaluaciones/1/informe")
    afirmar(r.status_code == 200 and "Resumen ejecutivo".encode() in r.data,
            "la vista previa del informe se muestra")
    r = cliente.get("/evaluaciones/1/informe.html")
    afirmar(r.status_code == 200 and b"<style>" in r.data,
            "el HTML descargable es autocontenido")
    r = cliente.get("/evaluaciones/1/informe.pdf")
    afirmar(r.status_code == 200 and r.data[:4] == b"%PDF", "el PDF se genera con ReportLab")
    salida = Path(directorio) / "informe.pdf"
    salida.write_bytes(r.data)
    print(f"  PDF guardado en {salida} ({len(r.data)} bytes)")

    print("\n7. Protección contra CSRF")
    r = cliente.post("/riesgos/1/decidir", data={"estado": "aprobado"})
    afirmar(r.status_code == 400, "una petición sin token CSRF se rechaza")

    print("\nTodas las comprobaciones pasaron.")
    print(f"Directorio de la prueba: {directorio}")
    return directorio


if __name__ == "__main__":
    main()
