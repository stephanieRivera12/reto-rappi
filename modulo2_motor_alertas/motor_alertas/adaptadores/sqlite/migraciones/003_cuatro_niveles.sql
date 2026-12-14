-- SQLite no cambia un CHECK en sitio: se reconstruye la tabla conservando los ids.
DROP TABLE IF EXISTS alertas_nueva;

CREATE TABLE alertas_nueva (
    id INTEGER PRIMARY KEY,
    zona_id INTEGER NOT NULL REFERENCES zonas(id),
    nivel TEXT NOT NULL CHECK (nivel IN ('BAJO', 'MEDIO', 'ALTO', 'CRITICO')),
    estado TEXT NOT NULL CHECK (estado IN ('abierta', 'cerrada')),
    mm_h REAL NOT NULL,
    ratio_proyectado REAL NOT NULL,
    earnings_mxn REAL,
    abierta_en TEXT NOT NULL,
    actualizada_en TEXT NOT NULL,
    cerrada_en TEXT
);

INSERT INTO alertas_nueva
    SELECT id, zona_id, nivel, estado, mm_h, ratio_proyectado, earnings_mxn, abierta_en, actualizada_en, cerrada_en
    FROM alertas;

DROP TABLE alertas;
ALTER TABLE alertas_nueva RENAME TO alertas;

CREATE UNIQUE INDEX una_abierta_por_zona ON alertas(zona_id) WHERE estado = 'abierta';
