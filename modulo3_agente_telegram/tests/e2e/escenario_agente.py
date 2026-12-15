"""Escenario E2E del agente: corre `agente.py` como subproceso con un entorno propio por prueba.

Las rutas deben quedar dentro del repositorio (la configuración rechaza el resto), así que cada
prueba trabaja en una carpeta única bajo `modulo2_motor_alertas/datos/` (ignorada por git) que se
borra al terminar. Todas las variables de los dos `.env` llegan por el proceso, que gana a los
archivos: un `.env` local con secretos reales nunca se usa en estas pruebas.
"""

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook

from insumos_agente import (
    ENTORNO_AGENTE,
    ENTORNO_MOTOR,
    RAIZ_REPOSITORIO,
    RUTA_EXCEL_REAL,
    RUTA_PARAMETROS_REAL,
)

CARPETA_DATOS = RAIZ_REPOSITORIO / "modulo2_motor_alertas" / "datos"
PREFIJO_CARPETA = "e2e_agente_"
SCRIPT_CLI = RAIZ_REPOSITORIO / "modulo3_agente_telegram" / "agente.py"
TIEMPO_MAXIMO_CLI_S = 300
CODIFICACION = "utf-8"
VARIABLES_DEL_SISTEMA = ("PATH", "HOME", "LANG")
# Backoff de centésimas para que los reintentos no alarguen las pruebas.
BACKOFF_RAPIDO = {"BACKOFF_BASE_S": "0.01", "BACKOFF_MAX_S": "0.02"}
SALIDA_OK = 0
SALIDA_INVALIDA = 2
# La demo: la tarde de lluvia del 28/03 (3 revisiones con avisos y el resumen del día).
DESDE_DEMO = "2024-03-28T17"
HASTA_DEMO = "2024-03-28T22"
FECHA_DEMO = "2024-03-28"
MENSAJES_DE_LA_DEMO = 4
# Una sola revisión con avisos de las 14 zonas, para `revisar` en repetición.
EN_REPETICION = {"MODO": "repeticion", "FECHA_REPETICION": "2024-03-12T19"}
# Del 1 al 2 de marzo una alerta se cierra sin publicar el cierre (nunca subió el pago) y se vuelve a abrir
# con el mismo nivel y pago en menos de un día: lo último publicado de la zona es la misma apertura.
DESDE_REAPERTURA = "2024-03-01T00"
HASTA_REAPERTURA = "2024-03-02T23"
EVENTO_ENVIADO = "enviado"
EVENTO_RESUMEN = "resumen_enviado"
EVENTO_SILENCIADO = "silenciado"
CAMPO_ORIGEN = "origen_texto"
ORIGEN_LLM = "llm"
ORIGEN_ALUCINACION = "plantilla_alucinacion"
ORIGEN_FALLO_LLM = "plantilla_fallo_llm"
PATRON_CON_SALIDA = re.compile(r"(\d+) de \d+ revisiones con salida")
SQL_TABLAS = "SELECT name FROM sqlite_master WHERE type = 'table'"
SQL_FILAS = 'SELECT * FROM "{tabla}"'


@dataclass
class EscenarioAgente:
    """Una carpeta de trabajo y el entorno con el que corre el CLI del agente."""

    carpeta: Path
    cambios: dict[str, str] = field(default_factory=dict)

    @property
    def bd(self) -> Path:
        return self.carpeta / "motor.db"

    @property
    def bd_repeticion(self) -> Path:
        return self.carpeta / "repeticion.db"

    @property
    def log(self) -> Path:
        return self.carpeta / "motor.log"

    @property
    def log_repeticion(self) -> Path:
        return self.carpeta / "repeticion.log"

    def relativa(self, ruta: Path) -> str:
        return str(ruta.relative_to(RAIZ_REPOSITORIO))

    def entorno(self, extra: Mapping[str, str]) -> dict[str, str]:
        propio = {
            "RUTA_BD": self.relativa(self.bd),
            "RUTA_BD_REPETICION": self.relativa(self.bd_repeticion),
            "RUTA_LOG": self.relativa(self.log),
            "RUTA_LOG_REPETICION": self.relativa(self.log_repeticion),
        }
        sistema = {k: os.environ[k] for k in VARIABLES_DEL_SISTEMA if k in os.environ}
        return {**sistema, **ENTORNO_MOTOR, **ENTORNO_AGENTE, **BACKOFF_RAPIDO, **propio, **self.cambios, **extra}

    def correr(self, *argumentos: str, **extra: str) -> subprocess.CompletedProcess[str]:
        """Equivale a `uv run python modulo3_agente_telegram/agente.py ...` desde la raíz."""
        return subprocess.run(
            [sys.executable, str(SCRIPT_CLI), *argumentos],
            cwd=RAIZ_REPOSITORIO,
            env=self.entorno(extra),
            capture_output=True,
            text=True,
            encoding=CODIFICACION,
            timeout=TIEMPO_MAXIMO_CLI_S,
        )

    def consultar(self, ruta: Path, sql: str) -> list[tuple]:
        with sqlite3.connect(ruta) as conexion:
            return conexion.execute(sql).fetchall()

    def volcado(self, ruta: Path) -> str:
        """Todas las filas de todas las tablas, como texto (para buscar secretos)."""
        tablas = [fila[0] for fila in self.consultar(ruta, SQL_TABLAS)]
        return "\n".join(repr(self.consultar(ruta, SQL_FILAS.format(tabla=t))) for t in tablas)

    def entradas_log(self, ruta: Path) -> list[dict]:
        if not ruta.exists():
            return []
        return [json.loads(linea) for linea in ruta.read_text(encoding=CODIFICACION).splitlines()]

    def eventos(self, ruta: Path, nombre: str) -> list[dict]:
        return [e for e in self.entradas_log(ruta) if e.get("evento") == nombre]

    def avisos_enviados(self, ruta: Path) -> list[dict]:
        """Eventos `enviado` del agente (el Módulo 2 anota otro `enviado` por aviso, sin origen del texto)."""
        return [e for e in self.eventos(ruta, EVENTO_ENVIADO) if CAMPO_ORIGEN in e]

    def origenes(self, ruta: Path) -> list[str]:
        """Origen del texto de cada mensaje publicado: avisos y resúmenes."""
        return [e[CAMPO_ORIGEN] for e in [*self.avisos_enviados(ruta), *self.eventos(ruta, EVENTO_RESUMEN)]]

    def renombrar_zona(self, original: str, nuevo: str) -> None:
        """Copia el Excel y el JSON del Módulo 1 con la zona renombrada y apunta el motor a las copias."""
        self.cambios["RAPPI_EXCEL"] = self.relativa(self._excel_con(original, nuevo))
        self.cambios["RUTA_PARAMETROS_MODULO1"] = self.relativa(self._json_con(original, nuevo))

    def _excel_con(self, original: str, nuevo: str) -> Path:
        libro = load_workbook(RUTA_EXCEL_REAL)
        celdas = (c for hoja in libro.worksheets for fila in hoja.iter_rows() for c in fila)
        for celda in (c for c in celdas if c.value == original):
            celda.value = nuevo
        destino = self.carpeta / RUTA_EXCEL_REAL.name
        libro.save(destino)
        return destino

    def _json_con(self, original: str, nuevo: str) -> Path:
        datos = json.loads(RUTA_PARAMETROS_REAL.read_text(encoding=CODIFICACION))
        destino = self.carpeta / RUTA_PARAMETROS_REAL.name
        destino.write_text(json.dumps(_con_nombre(datos, original, nuevo), ensure_ascii=False), encoding=CODIFICACION)
        return destino


def revisiones_con_salida(proceso: subprocess.CompletedProcess[str]) -> int:
    """Del resumen que `repetir` imprime al final ("... N de M revisiones con salida")."""
    return int(PATRON_CON_SALIDA.search(proceso.stdout).group(1))


def _renombrado(valor: object, original: str, nuevo: str) -> object:
    return nuevo if valor == original else valor


def _con_nombre(datos: object, original: str, nuevo: str) -> object:
    """`datos` con cada texto (clave o valor) igual a `original` cambiado por `nuevo`."""
    if isinstance(datos, dict):
        return {_renombrado(k, original, nuevo): _con_nombre(v, original, nuevo) for k, v in datos.items()}
    if isinstance(datos, list):
        return [_con_nombre(v, original, nuevo) for v in datos]
    return _renombrado(datos, original, nuevo)


@contextmanager
def escenario_agente_nuevo() -> Iterator[EscenarioAgente]:
    """Escenario en una carpeta única que se borra al salir."""
    carpeta = CARPETA_DATOS / f"{PREFIJO_CARPETA}{uuid.uuid4().hex}"
    carpeta.mkdir(parents=True)
    try:
        yield EscenarioAgente(carpeta)
    finally:
        shutil.rmtree(carpeta, ignore_errors=True)
