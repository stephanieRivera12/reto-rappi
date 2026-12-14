"""Fixtures E2E: corren la CLI real como subproceso con un entorno propio por prueba.

Las rutas deben quedar dentro del repositorio (la configuración rechaza el resto), así que cada
prueba trabaja en una carpeta única bajo `modulo2_motor_alertas/datos/` (ignorada por git) que se
borra al terminar.
"""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import uuid
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from insumos import ENTORNO_BASE, RAIZ_REPOSITORIO, RUTA_EXCEL_REAL, RUTA_PARAMETROS_REAL
from openpyxl import load_workbook

from motor_alertas.adaptadores.excel_zonas import ExcelZonas
from servidor_clima import ServidorClima, celda_open_meteo, respuesta_json, servidor_clima_local

CARPETA_DATOS = RAIZ_REPOSITORIO / "modulo2_motor_alertas" / "datos"
PREFIJO_CARPETA = "e2e_"
SCRIPT_CLI = RAIZ_REPOSITORIO / "modulo2_motor_alertas" / "alertas.py"
TIEMPO_MAXIMO_CLI_S = 180
CODIFICACION = "utf-8"
ZONA_HORARIA = ZoneInfo("America/Monterrey")
HOJAS_SIN_LLUVIA = ("RAW_DATA",)
HOJA_INFO = "ZONE_INFO"
HOJA_POLIGONOS = "ZONE_POLYGONS"
MM_LLUVIA_FUERTE = 20.0
MM_SECO = 0.0
HORAS_ANTES = 1
HORAS_DESPUES = 4
VARIABLES_DEL_SISTEMA = ("PATH", "HOME", "LANG")


@dataclass
class Escenario:
    """Una carpeta de trabajo y el entorno con el que corre la CLI."""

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

    def _relativa(self, ruta: Path) -> str:
        return str(ruta.relative_to(RAIZ_REPOSITORIO))

    def entorno(self, extra: Mapping[str, str]) -> dict[str, str]:
        propio = {
            "RUTA_BD": self._relativa(self.bd),
            "RUTA_BD_REPETICION": self._relativa(self.bd_repeticion),
            "RUTA_LOG": self._relativa(self.log),
            "RUTA_LOG_REPETICION": self._relativa(self.log_repeticion),
        }
        sistema = {k: os.environ[k] for k in VARIABLES_DEL_SISTEMA if k in os.environ}
        return {**sistema, **ENTORNO_BASE, **propio, **self.cambios, **extra}

    def correr(self, *argumentos: str, **extra: str) -> subprocess.CompletedProcess[str]:
        """Ejecuta la CLI con el intérprete del entorno virtual y `cwd` en la raíz.

        Equivale a `uv run python modulo2_motor_alertas/alertas.py ...` (que aquí no puede
        bloquear su caché).
        """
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

    def ejecutar(self, ruta: Path, sql: str) -> None:
        conexion = sqlite3.connect(ruta)
        with conexion:
            conexion.execute(sql)
        conexion.close()

    def entradas_log(self, ruta: Path | None = None) -> list[dict]:
        """Líneas del registro vivo, o del que se indique (p. ej. `log_repeticion`)."""
        registro = ruta or self.log
        if not registro.exists():
            return []
        lineas = registro.read_text(encoding=CODIFICACION).splitlines()
        return [json.loads(linea) for linea in lineas]

    def apuntar_a(self, **rutas: Path) -> None:
        """Cambia variables de ruta (`RAPPI_EXCEL=...`) a archivos de la carpeta."""
        self.cambios.update({var: self._relativa(ruta) for var, ruta in rutas.items()})

    def copiar_json(self, edicion: Callable[[dict], None]) -> Path:
        """Copia el JSON del Módulo 1 a la carpeta, aplicando `edicion` al contenido."""
        datos = json.loads(RUTA_PARAMETROS_REAL.read_text(encoding=CODIFICACION))
        edicion(datos)
        destino = self.carpeta / RUTA_PARAMETROS_REAL.name
        destino.write_text(json.dumps(datos, ensure_ascii=False), encoding=CODIFICACION)
        return destino

    def copiar_excel_de_zonas(self, edicion: Callable[[object], None]) -> Path:
        """Copia el Excel (sin RAW_DATA, que solo usa la repetición) editando el libro."""
        libro = load_workbook(RUTA_EXCEL_REAL)
        for hoja in HOJAS_SIN_LLUVIA:
            del libro[hoja]
        edicion(libro)
        destino = self.carpeta / RUTA_EXCEL_REAL.name
        libro.save(destino)
        return destino


@contextmanager
def escenario_nuevo() -> Iterator[Escenario]:
    """Escenario en una carpeta única que se borra al salir."""
    carpeta = CARPETA_DATOS / f"{PREFIJO_CARPETA}{uuid.uuid4().hex}"
    carpeta.mkdir(parents=True)
    try:
        yield Escenario(carpeta)
    finally:
        shutil.rmtree(carpeta, ignore_errors=True)


@pytest.fixture
def escenario() -> Iterator[Escenario]:
    with escenario_nuevo() as escenario:
        yield escenario


@pytest.fixture(scope="session")
def zonas_excel() -> tuple:
    return tuple(ExcelZonas(RUTA_EXCEL_REAL).leer())


def _horas_alrededor_de_ahora() -> list[datetime]:
    """Horas en punto desde `HORAS_ANTES` antes hasta `HORAS_DESPUES` después de la actual."""
    actual = datetime.now(ZONA_HORARIA).replace(minute=0, second=0, microsecond=0, tzinfo=None)
    return [actual + timedelta(hours=h) for h in range(-HORAS_ANTES, HORAS_DESPUES + 1)]


def cuerpo_de_lluvia(zonas: Sequence, mm: float) -> list[dict]:
    """Respuesta de Open-Meteo con `mm` en cada zona y en las horas cercanas a la actual."""
    horarios = {hora: mm for hora in _horas_alrededor_de_ahora()}
    return [celda_open_meteo(z.lat, z.lon, horarios) for z in zonas]


@pytest.fixture
def clima(servidor_clima: ServidorClima, zonas_excel) -> ServidorClima:
    """Servidor local que responde lluvia fuerte; `clima.programar(...)` lo cambia."""
    servidor_clima.programar(respuesta_json(cuerpo_de_lluvia(zonas_excel, MM_LLUVIA_FUERTE)))
    return servidor_clima


@pytest.fixture
def url_sin_servidor() -> str:
    """URL de un puerto donde ya no escucha nadie (servidor caído)."""
    with servidor_clima_local() as servidor:
        return servidor.url
