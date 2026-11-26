# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Inicio y cierre de sesión, y control de acceso por rol (sección 2.7).

La aplicación no ofrece registro: las cuentas las crea el equipo con
crear_usuarios.py.
"""
import functools
import secrets

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from ..modelos import usuario as modelo_usuario

bp = Blueprint("autenticacion", __name__)


def token_csrf():
    """Token por sesión contra peticiones falsificadas entre sitios."""
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def verificar_csrf():
    enviado = request.form.get("csrf") or request.headers.get("X-CSRF-Token")
    if not enviado or not secrets.compare_digest(enviado, session.get("csrf", "")):
        abort(400, "Token de sesión inválido. Vuelva a cargar la página.")


def sesion_requerida(vista):
    @functools.wraps(vista)
    def envoltura(*args, **kwargs):
        if g.usuario is None:
            return redirect(url_for("autenticacion.entrar", siguiente=request.path))
        return vista(*args, **kwargs)

    return envoltura


def rol_requerido(*roles):
    """Restringe una ruta a ciertos roles.

    El analista prepara la evaluación; el revisor decide sobre cada riesgo y es
    el único que genera y descarga el informe (sección 3.3).
    """

    def decorador(vista):
        @functools.wraps(vista)
        @sesion_requerida
        def envoltura(*args, **kwargs):
            if g.usuario["rol"] not in roles:
                abort(403)
            return vista(*args, **kwargs)

        return envoltura

    return decorador


@bp.before_app_request
def cargar_usuario():
    usuario_id = session.get("usuario_id")
    g.usuario = None if usuario_id is None else modelo_usuario.por_id(usuario_id)


@bp.route("/entrar", methods=("GET", "POST"))
def entrar():
    if g.usuario is not None:
        return redirect(url_for("evaluaciones.listar"))

    if request.method == "POST":
        verificar_csrf()
        fila = modelo_usuario.autenticar(
            request.form.get("usuario", "").strip(), request.form.get("contrasena", "")
        )
        if fila is None:
            # Un solo mensaje para usuario inexistente y contraseña incorrecta.
            flash("Usuario o contraseña incorrectos.", "error")
        else:
            session.clear()
            session["usuario_id"] = fila["id"]
            session.permanent = True
            token_csrf()
            siguiente = request.args.get("siguiente", "")
            if siguiente.startswith("/") and not siguiente.startswith("//"):
                return redirect(siguiente)
            return redirect(url_for("evaluaciones.listar"))

    return render_template("entrar.html")


@bp.route("/salir", methods=("POST",))
def salir():
    verificar_csrf()
    session.clear()
    return redirect(url_for("autenticacion.entrar"))
