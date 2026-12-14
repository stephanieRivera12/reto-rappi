CREATE TABLE IF NOT EXISTS alucinaciones (
    id INTEGER PRIMARY KEY,
    revision_en TEXT NOT NULL,
    zonas_json TEXT NOT NULL,
    modelo TEXT NOT NULL,
    intento INTEGER NOT NULL CHECK (intento IN (1, 2)),
    texto_llm TEXT NOT NULL,
    faltantes_json TEXT NOT NULL,
    inventadas_json TEXT NOT NULL,
    creada_en TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS envios_canal (
    id INTEGER PRIMARY KEY,
    tipo TEXT NOT NULL CHECK (tipo IN ('abre', 'escala', 'sube', 'cierra', 'resumen')),
    zona TEXT,
    nivel TEXT,
    pago_a_mxn REAL,
    fecha_resumen TEXT,
    origen_texto TEXT NOT NULL,
    id_mensaje_canal TEXT,
    publicado_en TEXT NOT NULL,
    CHECK ((tipo = 'resumen') = (fecha_resumen IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS envios_por_zona ON envios_canal(zona, publicado_en);
CREATE UNIQUE INDEX IF NOT EXISTS un_resumen_por_dia ON envios_canal(fecha_resumen) WHERE tipo = 'resumen';

CREATE TABLE IF NOT EXISTS eventos_similares (
    zona TEXT NOT NULL,
    es_pico INTEGER NOT NULL CHECK (es_pico IN (0, 1)),
    banda TEXT NOT NULL CHECK (banda IN ('ligera', 'moderada', 'fuerte')),
    horas_parecidas INTEGER NOT NULL,
    horas_saturadas INTEGER NOT NULL,
    ratio_mediano REAL NOT NULL,
    PRIMARY KEY (zona, es_pico, banda)
);
