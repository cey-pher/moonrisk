# Moonrisk

Sistema web que usa un modelo de lenguaje para proponer matrices de riesgos de
seguridad de la información para pymes panameñas, con cálculo determinista del
nivel de riesgo y revisión humana obligatoria.

Proyecto final de Tópicos Especiales · Licenciatura en Ciberseguridad · UTP,
Centro Regional de Panamá Oeste.

## Cómo correrlo

Requiere Python 3.11 o posterior.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux o macOS

pip install -r requirements.txt

set ANTHROPIC_API_KEY=...       # Windows
set MOONRISK_SECRET_KEY=...     # cualquier cadena larga y aleatoria

flask --app run.py iniciar-bd   # crea la base y carga el catálogo NIST CSF 2.0
python crear_usuarios.py        # crea las cuentas de prueba
python run.py                   # http://127.0.0.1:5000
```

`crear_usuarios.py` sin argumentos crea dos cuentas de laboratorio y muestra sus
contraseñas. Para una cuenta propia:

```bash
python crear_usuarios.py dsalinas "Diego Salinas" revisor
```

## Estructura

Arquitectura MVC sobre Flask (sección 2.8 del informe).

```
run.py                      punto de entrada
crear_usuarios.py           alta de cuentas (la aplicación no tiene registro)
ejemplos/                   CSV de activos y hallazgos del escenario de prueba
pruebas/prueba_flujo.py     prueba del flujo completo, sin llamar a la API
moonrisk/
  __init__.py               fábrica de la aplicación
  config.py                 configuración y listas cerradas
  bd.py                     conexión SQLite y carga del catálogo
  esquema.sql               esquema de la base de datos
  data/csf_catalogo.json    catálogo oficial de NIST CSF 2.0 (106 subcategorías)
  modelos/                  Modelo: usuario, evaluación, activo, riesgo,
                            anonimización y catálogo
  controladores/            Controlador: autenticación, evaluaciones, activos,
                            riesgos e informe
  servicios/                cálculo, anonimizador, llm, validador,
                            importador_csv y pdf
  plantillas/               Vista: plantillas Jinja
  estaticos/                hoja de estilo y script del selector de controles
```

## Variables de entorno

| Variable | Para qué sirve |
| --- | --- |
| `ANTHROPIC_API_KEY` | Clave de la API; sin ella no se puede generar la matriz |
| `MOONRISK_SECRET_KEY` | Clave de firma de la sesión |
| `MOONRISK_BD` | Ruta del archivo SQLite (por defecto `moonrisk.db`) |
| `MOONRISK_MODELO` | Modelo a usar (por defecto `claude-sonnet-5-5`) |

## Prueba

```bash
python pruebas/prueba_flujo.py
```

Recorre los siete pasos del flujo con el cliente de pruebas de Flask. La
respuesta del modelo se sustituye por una respuesta fija para que la prueba sea
determinista y no consuma presupuesto de API; todo lo demás es el código real.

## Catálogo de controles

`moonrisk/data/csf_catalogo.json` se extrajo del catálogo OSCAL que publica NIST
en `usnistgov/oscal-content`, descartando los elementos de CSF 1.1 marcados como
retirados. Quedan 106 subcategorías en 22 categorías y 6 funciones, que es la
cuenta oficial de CSF 2.0. Para regenerarlo hace falta el archivo
`NIST_CSF_v2.0_catalog.json` de ese repositorio.

## Límites conocidos

- La aplicación es solo para escritorio; no hay versión móvil.
- Los títulos de los controles se muestran en inglés, que es el idioma oficial
  del catálogo de NIST. Traducirlos los separaría de la fuente.
- El servidor de desarrollo de Flask no es apto para producción.
- Un despliegue real debería usar HTTPS y activar `SESSION_COOKIE_SECURE`.

## Evaluación (Capítulo 5)

```bash
# 1. Las corridas contra la API. Guarda cada una en resultados/
python pruebas/evaluar.py corridas --n 15

# 2. Las métricas. No gasta API: lee lo que guardó el paso 1
python pruebas/evaluar.py metricas
python pruebas/evaluar.py metricas --manual ejemplos/matriz_manual.csv
```

Las métricas de consistencia entre corridas y de identificadores inventados
salen sin matriz manual. Las de coincidencia de puntajes y riesgos omitidos
necesitan `--manual`: un CSV con las columnas `activo`, `amenaza`,
`probabilidad` e `impacto`. `ejemplos/matriz_manual_plantilla.csv` trae una fila
por hallazgo con el activo ya puesto, para llenar las tres columnas restantes.

### Variante: corridas hechas en la interfaz de chat

Si no hay presupuesto de API, las corridas pueden hacerse a mano en chats nuevos y temporales:

```
python pruebas/evaluar.py prompt      # genera el texto de entrada de las corridas (no se incluye en el repositorio)
# pegar el prompt en 15 chats nuevos y guardar cada archivo como resultados_chat/corrida_NN.json
python pruebas/evaluar.py importar    # valida con las mismas reglas que la aplicación
python pruebas/evaluar.py metricas [--manual ejemplos/matriz_manual.csv]
```

Limitaciones que deben declararse en el informe: sin esquema forzado por herramienta,
sin tiempos ni tokens medidos, y las corridas son del modelo, no de la aplicación.

## Derechos de autor

© 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados. Consulta el archivo `LICENSE`.
