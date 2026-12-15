"""E2E en un entorno limpio: clona la rama y sigue el README (rúbrica: "corre siguiendo el README").

Pasos del README raíz y del Módulo 3: `uv sync`, copiar los `.env.example`, llenar secretos y correr
`probar` y `repetir`. Sin red en las pruebas: `uv sync --offline` (usa la caché de uv) y Gemini y
Telegram falsos en 127.0.0.1. Solo se clona lo que ya está en git (la rama actual).
"""

import os
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from escenario_agente import DESDE_DEMO, HASTA_DEMO, MENSAJES_DE_LA_DEMO, SALIDA_INVALIDA, SALIDA_OK
from insumos_agente import CHAT_PRUEBA, CLAVE_PRUEBA, RAIZ_REPOSITORIO, TOKEN_PRUEBA
from servicios_falsos_agente import lo_escribio_el_llm, textos_enviados

pytestmark = pytest.mark.e2e

TIEMPO_MAXIMO_S = 300
CODIFICACION = "utf-8"
VARIABLES_DEL_SISTEMA = ("PATH", "HOME", "LANG", "UV_CACHE_DIR")
ENV_MOTOR = Path("modulo2_motor_alertas/.env")
ENV_AGENTE = Path("modulo3_agente_telegram/.env")
SUFIJO_EJEMPLO = ".example"
CLI = ("uv", "run", "--offline", "python", "modulo3_agente_telegram/agente.py")
DEMO = ("repetir", "--desde", DESDE_DEMO, "--hasta", HASTA_DEMO)
PRIMERA_VARIABLE_DEL_AGENTE = "CANAL"


def _correr(carpeta: Path, *comando: str) -> subprocess.CompletedProcess[str]:
    """Con solo las variables del sistema: la configuración sale de los `.env` del clon."""
    entorno = {k: os.environ[k] for k in VARIABLES_DEL_SISTEMA if k in os.environ}
    return subprocess.run(
        comando, cwd=carpeta, env=entorno, capture_output=True, text=True,
        encoding=CODIFICACION, timeout=TIEMPO_MAXIMO_S,
    )


def _copiar_ejemplo(clon: Path, destino: Path) -> Path:
    """`cp <modulo>/.env.example <modulo>/.env`."""
    ruta = clon / destino
    shutil.copy(ruta.with_name(ruta.name + SUFIJO_EJEMPLO), ruta)
    return ruta


def _clave(linea: str) -> str:
    return linea.split("=", 1)[0]


def _llenar(ruta: Path, valores: dict[str, str]) -> None:
    """Pone `valores` en las líneas `CLAVE=` del `.env`, como lo haría la persona a mano."""
    lineas = ruta.read_text(encoding=CODIFICACION).splitlines()
    nuevas = [f"{_clave(linea)}={valores[_clave(linea)]}" if _clave(linea) in valores else linea for linea in lineas]
    ruta.write_text("\n".join(nuevas) + "\n", encoding=CODIFICACION)


@pytest.fixture(scope="module")
def clon(tmp_path_factory) -> Iterator[Path]:
    """La rama actual clonada e instalada, con el `.env` del Módulo 2 (README raíz) y sin el del agente."""
    if shutil.which("git") is None or shutil.which("uv") is None:
        pytest.skip("hace falta git y uv en el PATH")
    rama = _correr(RAIZ_REPOSITORIO, "git", "branch", "--show-current").stdout.strip()
    carpeta = tmp_path_factory.mktemp("entorno_limpio") / "reto-rappi"
    clonado = _correr(RAIZ_REPOSITORIO, "git", "clone", "--quiet", "--branch", rama, str(RAIZ_REPOSITORIO), str(carpeta))
    assert clonado.returncode == SALIDA_OK, clonado.stderr
    instalado = _correr(carpeta, "uv", "sync", "--offline")
    assert instalado.returncode == SALIDA_OK, instalado.stderr
    _copiar_ejemplo(carpeta, ENV_MOTOR)
    yield carpeta


def test_sin_env_del_agente_sale_con_2_y_nombra_la_variable(clon):
    proceso = _correr(clon, *CLI, "probar")

    assert proceso.returncode == SALIDA_INVALIDA
    assert PRIMERA_VARIABLE_DEL_AGENTE in proceso.stderr
    assert "Traceback" not in proceso.stderr


def test_siguiendo_el_readme_prueba_y_repite_la_demo(clon, gemini, telegram):
    env_agente = _copiar_ejemplo(clon, ENV_AGENTE)
    _llenar(
        env_agente,
        {
            "TELEGRAM_BOT_TOKEN": TOKEN_PRUEBA,
            "TELEGRAM_CHAT_ID": CHAT_PRUEBA,
            "GEMINI_API_KEY": CLAVE_PRUEBA,
            "TELEGRAM_URL": telegram.url,
            "GEMINI_URL": gemini.url,
        },
    )
    try:
        probar = _correr(clon, *CLI, "probar")
        demo = _correr(clon, *CLI, *DEMO)
    finally:
        env_agente.unlink()

    assert probar.returncode == SALIDA_OK, probar.stderr
    assert demo.returncode == SALIDA_OK, demo.stderr
    demo_enviados = textos_enviados(telegram)[1:]
    assert len(demo_enviados) == MENSAJES_DE_LA_DEMO
    assert all(lo_escribio_el_llm(texto) for texto in demo_enviados)
