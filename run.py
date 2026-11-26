# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Punto de entrada: python run.py"""
from moonrisk import crear_app

app = crear_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
