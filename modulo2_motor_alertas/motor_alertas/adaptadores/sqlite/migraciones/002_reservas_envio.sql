CREATE TABLE IF NOT EXISTS reservas_envio (
    mensaje_id INTEGER PRIMARY KEY REFERENCES mensajes(id),
    dueno TEXT NOT NULL,
    caduca_en REAL NOT NULL
);
