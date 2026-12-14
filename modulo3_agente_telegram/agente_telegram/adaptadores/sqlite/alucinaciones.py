"""Alucinaciones del LLM: texto rechazado y cifras que faltaron o sobraron (sin secretos)."""

import json
from pathlib import Path

from agente_telegram.dominio.tipos import Alucinacion, Cifra
from motor_alertas.adaptadores.sqlite.conexion import transaccion

SQL_GUARDAR = """
INSERT INTO alucinaciones (revision_en, zonas_json, modelo, intento, texto_llm,
                           faltantes_json, inventadas_json, creada_en)
VALUES (?, ?, ?, ?, ?, ?, ?, ?)
"""


def _json(valor: object) -> str:
    return json.dumps(valor, ensure_ascii=False)


def _faltante(cifra: Cifra) -> dict[str, str]:
    return {"etiqueta": cifra.etiqueta, "texto": cifra.texto}


class SqliteAlucinaciones:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def guardar(self, alucinacion: Alucinacion) -> None:
        verificacion = alucinacion.verificacion
        with transaccion(self._ruta) as conexion:
            conexion.execute(
                SQL_GUARDAR,
                (
                    alucinacion.revision_en.isoformat(),
                    _json(list(alucinacion.zonas)),
                    alucinacion.modelo,
                    alucinacion.intento,
                    alucinacion.texto_llm,
                    _json([_faltante(c) for c in verificacion.faltantes]),
                    _json(list(verificacion.inventadas)),
                    alucinacion.creada_en.isoformat(),
                ),
            )
