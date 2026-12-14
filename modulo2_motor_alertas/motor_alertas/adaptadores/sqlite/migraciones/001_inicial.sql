CREATE TABLE IF NOT EXISTS zonas (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE,
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    poligono_wkt TEXT NOT NULL,
    pendiente_pico_mm_h REAL NOT NULL,
    pendiente_fuera_pico_mm_h REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS base_ratio (
    zona_id INTEGER NOT NULL REFERENCES zonas(id),
    hora INTEGER NOT NULL CHECK (hora BETWEEN 0 AND 23),
    ratio_base REAL NOT NULL,
    es_pico INTEGER NOT NULL CHECK (es_pico IN (0, 1)),
    PRIMARY KEY (zona_id, hora)
);

CREATE TABLE IF NOT EXISTS zonas_secundarias (
    zona_id INTEGER NOT NULL REFERENCES zonas(id),
    secundaria_id INTEGER NOT NULL REFERENCES zonas(id),
    PRIMARY KEY (zona_id, secundaria_id),
    CHECK (zona_id <> secundaria_id)
);

CREATE TABLE IF NOT EXISTS parametros_modulo1 (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    version_esquema TEXT,
    cargado_en TEXT,
    corte_saturacion REAL NOT NULL,
    variacion_p80_pct REAL NOT NULL,
    variacion_p90_pct REAL NOT NULL,
    pago_normal_mxn REAL NOT NULL,
    pago_recargo_mxn REAL NOT NULL,
    repartidores_recargo_pct REAL NOT NULL,
    pago_alto_mxn REAL NOT NULL,
    repartidores_alto_pct REAL NOT NULL,
    pago_tope_mxn REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS alertas (
    id INTEGER PRIMARY KEY,
    zona_id INTEGER NOT NULL REFERENCES zonas(id),
    nivel TEXT NOT NULL CHECK (nivel IN ('MEDIO', 'ALTO')),
    estado TEXT NOT NULL CHECK (estado IN ('abierta', 'cerrada')),
    mm_h REAL NOT NULL,
    ratio_proyectado REAL NOT NULL,
    earnings_mxn REAL,
    abierta_en TEXT NOT NULL,
    actualizada_en TEXT NOT NULL,
    cerrada_en TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS una_abierta_por_zona ON alertas(zona_id) WHERE estado = 'abierta';

CREATE TABLE IF NOT EXISTS mensajes (
    id INTEGER PRIMARY KEY,
    alerta_id INTEGER NOT NULL REFERENCES alertas(id),
    revision_en TEXT NOT NULL,
    tipo TEXT NOT NULL CHECK (tipo IN ('abre', 'escala', 'sube', 'cierra')),
    earnings_de_mxn REAL,
    earnings_a_mxn REAL,
    aviso_json TEXT NOT NULL,
    creado_en TEXT NOT NULL,
    enviado_en TEXT,
    intentos INTEGER NOT NULL DEFAULT 0,
    ultimo_error TEXT
);

CREATE INDEX IF NOT EXISTS mensajes_pendientes ON mensajes(revision_en, id) WHERE enviado_en IS NULL;
