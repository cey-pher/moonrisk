# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Fábrica de la aplicación Moonrisk.

Arquitectura MVC (sección 2.8): el Controlador son los blueprints de
controladores/, el Modelo son los módulos de modelos/ más los servicios de
cálculo y validación, y la Vista son las plantillas Jinja de plantillas/.
"""
import os

from flask import Flask, render_template

from . import bd
from .config import NIVELES, Config
from .controladores import activos, autenticacion, evaluaciones, informe, riesgos


def crear_app(config=None):
    app = Flask(
        __name__,
        template_folder="plantillas",
        static_folder="estaticos",
    )
    app.config.from_object(Config)
    if config:
        app.config.update(config)

    os.makedirs(os.path.dirname(app.config["RUTA_BD"]) or ".", exist_ok=True)

    bd.registrar(app)

    app.register_blueprint(autenticacion.bp)
    app.register_blueprint(evaluaciones.bp)
    app.register_blueprint(activos.bp)
    app.register_blueprint(riesgos.bp)
    app.register_blueprint(informe.bp)

    # Disponible en todas las plantillas.
    app.jinja_env.globals["csrf_token"] = autenticacion.token_csrf
    app.jinja_env.globals["NIVELES"] = NIVELES

    @app.errorhandler(403)
    def sin_permiso(_):
        return render_template("error.html", codigo=403,
                               mensaje="Su rol no tiene permiso para esta acción."), 403

    @app.errorhandler(404)
    def no_encontrado(_):
        return render_template("error.html", codigo=404,
                               mensaje="La página solicitada no existe."), 404

    @app.errorhandler(413)
    def muy_grande(_):
        return render_template("error.html", codigo=413,
                               mensaje="El archivo supera el tamaño máximo permitido."), 413

    @app.after_request
    def cabeceras_seguridad(respuesta):
        respuesta.headers.setdefault("X-Content-Type-Options", "nosniff")
        respuesta.headers.setdefault("X-Frame-Options", "DENY")
        respuesta.headers.setdefault("Referrer-Policy", "same-origin")
        respuesta.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:",
        )
        return respuesta

    return app
