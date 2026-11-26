-- Moonrisk — esquema de la base de datos (SQLite)
-- Corresponde a la Tabla 3.3 y al diagrama entidad-relación del Capítulo 3.

PRAGMA foreign_keys = ON;

-- Usuario del sistema. No hay registro público: las cuentas las crea el equipo
-- con crear_usuarios.py. La contraseña se guarda como hash Argon2id (sección 2.7).
CREATE TABLE IF NOT EXISTS usuario (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario          TEXT    NOT NULL UNIQUE,
    nombre           TEXT    NOT NULL,
    rol              TEXT    NOT NULL CHECK (rol IN ('analista', 'revisor')),
    hash_contrasena  TEXT    NOT NULL,
    creado_en        TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Una evaluación corresponde a una empresa evaluada.
CREATE TABLE IF NOT EXISTS evaluacion (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    empresa     TEXT    NOT NULL,
    sector      TEXT,
    estado      TEXT    NOT NULL DEFAULT 'borrador'
                CHECK (estado IN ('borrador', 'generada', 'revisada', 'cerrada')),
    fecha       TEXT    NOT NULL DEFAULT (datetime('now')),
    usuario_id  INTEGER NOT NULL REFERENCES usuario(id)
);

-- Activo de información de la empresa evaluada. El tipo es una lista cerrada:
-- el personal humano no es un tipo de activo en esta versión (alcance, sección 1.5).
CREATE TABLE IF NOT EXISTS activo (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    evaluacion_id  INTEGER NOT NULL REFERENCES evaluacion(id) ON DELETE CASCADE,
    nombre         TEXT    NOT NULL,
    tipo           TEXT    NOT NULL CHECK (tipo IN
                   ('servidor', 'aplicacion', 'estacion_trabajo',
                    'base_datos', 'red', 'servicio_nube')),
    descripcion    TEXT
);

-- Hallazgo técnico sobre un activo. La fuente se muestra al revisor como
-- evidencia: no modifica la probabilidad ni se envía al LLM (sección 3.3).
CREATE TABLE IF NOT EXISTS hallazgo (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    activo_id    INTEGER NOT NULL REFERENCES activo(id) ON DELETE CASCADE,
    descripcion  TEXT    NOT NULL,
    referencia   TEXT,
    fuente       TEXT    NOT NULL CHECK (fuente IN
                 ('escaner_automatico', 'revision_manual', 'reporte_cliente')),
    herramienta  TEXT
);

-- Catálogo oficial de NIST CSF 2.0. Se carga desde csf_catalogo.json y es de
-- solo lectura: es la primera de las tres barreras de validación (sección 3.3).
CREATE TABLE IF NOT EXISTS control (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    identificador     TEXT    NOT NULL UNIQUE,
    titulo            TEXT    NOT NULL,
    funcion           TEXT    NOT NULL,
    funcion_titulo    TEXT    NOT NULL,
    categoria         TEXT    NOT NULL,
    categoria_titulo  TEXT    NOT NULL
);

-- Riesgo propuesto por el LLM o agregado manualmente por un usuario.
-- El nivel R lo calcula el sistema, nunca el modelo.
CREATE TABLE IF NOT EXISTS riesgo (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    evaluacion_id        INTEGER NOT NULL REFERENCES evaluacion(id) ON DELETE CASCADE,
    activo_id            INTEGER NOT NULL REFERENCES activo(id) ON DELETE CASCADE,
    amenaza              TEXT    NOT NULL,
    justificacion        TEXT,
    probabilidad_propuesta INTEGER CHECK (probabilidad_propuesta BETWEEN 1 AND 5),
    impacto_propuesto      INTEGER CHECK (impacto_propuesto BETWEEN 1 AND 5),
    probabilidad         INTEGER NOT NULL CHECK (probabilidad BETWEEN 1 AND 5),
    impacto              INTEGER NOT NULL CHECK (impacto BETWEEN 1 AND 5),
    nivel_r              INTEGER NOT NULL,
    nivel                TEXT    NOT NULL CHECK (nivel IN ('Bajo', 'Medio', 'Alto', 'Crítico')),
    control_id           INTEGER REFERENCES control(id),
    control_rechazado    TEXT,
    estado               TEXT    NOT NULL DEFAULT 'pendiente'
                         CHECK (estado IN ('pendiente', 'aprobado', 'rechazado', 'descartado')),
    origen               TEXT    NOT NULL DEFAULT 'modelo'
                         CHECK (origen IN ('modelo', 'manual')),
    motivo_cambio        TEXT,
    usuario_decision_id  INTEGER REFERENCES usuario(id),
    fecha_decision       TEXT,
    creado_en            TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Un riesgo se respalda con uno o más hallazgos y un hallazgo puede respaldar
-- varios riesgos.
CREATE TABLE IF NOT EXISTS riesgo_hallazgo (
    riesgo_id    INTEGER NOT NULL REFERENCES riesgo(id) ON DELETE CASCADE,
    hallazgo_id  INTEGER NOT NULL REFERENCES hallazgo(id) ON DELETE CASCADE,
    PRIMARY KEY (riesgo_id, hallazgo_id)
);

-- Equivalencia de anonimización: permite restituir los valores originales que
-- se sustituyeron antes de enviar los datos al LLM (sección 2.6).
CREATE TABLE IF NOT EXISTS equivalencia (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    evaluacion_id   INTEGER NOT NULL REFERENCES evaluacion(id) ON DELETE CASCADE,
    valor_original  TEXT    NOT NULL,
    sustituto       TEXT    NOT NULL,
    tipo            TEXT    NOT NULL CHECK (tipo IN ('ip', 'host', 'empresa', 'correo', 'url')),
    UNIQUE (evaluacion_id, valor_original),
    UNIQUE (evaluacion_id, sustituto)
);

-- Registro de las corridas del LLM: sirve para medir tiempo y costo por matriz
-- (objetivo específico 6).
CREATE TABLE IF NOT EXISTS corrida (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    evaluacion_id    INTEGER NOT NULL REFERENCES evaluacion(id) ON DELETE CASCADE,
    modelo           TEXT    NOT NULL,
    segundos         REAL    NOT NULL,
    tokens_entrada   INTEGER,
    tokens_salida    INTEGER,
    riesgos_generados INTEGER NOT NULL DEFAULT 0,
    controles_rechazados INTEGER NOT NULL DEFAULT 0,
    fecha            TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_activo_evaluacion ON activo(evaluacion_id);
CREATE INDEX IF NOT EXISTS idx_hallazgo_activo   ON hallazgo(activo_id);
CREATE INDEX IF NOT EXISTS idx_riesgo_evaluacion ON riesgo(evaluacion_id);
CREATE INDEX IF NOT EXISTS idx_equivalencia_eval ON equivalencia(evaluacion_id);
