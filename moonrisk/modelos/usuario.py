# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Usuarios y contraseñas."""
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from ..bd import obtener_bd

# Parámetros mínimos que recomienda OWASP para Argon2id (sección 2.7):
# 19 MiB de memoria, 2 iteraciones y paralelismo 1.
hasher = PasswordHasher(memory_cost=19 * 1024, time_cost=2, parallelism=1)


def cifrar(contrasena):
    return hasher.hash(contrasena)


def verificar(hash_guardado, contrasena):
    try:
        return hasher.verify(hash_guardado, contrasena)
    except (VerifyMismatchError, InvalidHashError):
        return False


def por_usuario(nombre_usuario):
    return (
        obtener_bd()
        .execute("SELECT * FROM usuario WHERE usuario = ?", (nombre_usuario,))
        .fetchone()
    )


def por_id(usuario_id):
    return (
        obtener_bd().execute("SELECT * FROM usuario WHERE id = ?", (usuario_id,)).fetchone()
    )


def autenticar(nombre_usuario, contrasena):
    """Devuelve el usuario si las credenciales son válidas, o None.

    Siempre se calcula un hash, exista o no el usuario, para no revelar por el
    tiempo de respuesta cuáles nombres de usuario están registrados.
    """
    fila = por_usuario(nombre_usuario)
    if fila is None:
        hasher.hash(contrasena)
        return None
    if not verificar(fila["hash_contrasena"], contrasena):
        return None
    if hasher.check_needs_rehash(fila["hash_contrasena"]):
        actualizar_hash(fila["id"], cifrar(contrasena))
    return fila


def actualizar_hash(usuario_id, nuevo_hash):
    bd = obtener_bd()
    bd.execute("UPDATE usuario SET hash_contrasena = ? WHERE id = ?", (nuevo_hash, usuario_id))
    bd.commit()


def crear(nombre_usuario, nombre, rol, contrasena):
    bd = obtener_bd()
    cur = bd.execute(
        "INSERT INTO usuario (usuario, nombre, rol, hash_contrasena) VALUES (?, ?, ?, ?)",
        (nombre_usuario, nombre, rol, cifrar(contrasena)),
    )
    bd.commit()
    return cur.lastrowid


def listar():
    return obtener_bd().execute("SELECT * FROM usuario ORDER BY nombre").fetchall()
