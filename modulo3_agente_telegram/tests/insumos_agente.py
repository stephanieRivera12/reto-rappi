"""Insumos de las pruebas de configuración, composición y CLI del agente: entornos base y raíz simulada."""

import shutil
from pathlib import Path

from dotenv import dotenv_values

RAIZ_REPOSITORIO = Path(__file__).resolve().parents[2]
RUTA_ENV_MOTOR = "modulo2_motor_alertas/.env"
RUTA_ENV_AGENTE = "modulo3_agente_telegram/.env"
RUTA_EXCEL_REAL = RAIZ_REPOSITORIO / "rappi_delivery_case_data.xlsx"
RUTA_PARAMETROS_REAL = RAIZ_REPOSITORIO / "modulo1_diagnostico" / "salidas" / "parametros_modulo2.json"
TOKEN_PRUEBA = "123456:token-super-secreto"
CLAVE_PRUEBA = "clave-gemini-super-secreta"
CHAT_PRUEBA = "-1001234567890"


def _valores(ruta: Path) -> dict[str, str]:
    return {clave: valor or "" for clave, valor in dotenv_values(ruta).items()}


ENTORNO_MOTOR = _valores(RAIZ_REPOSITORIO / "modulo2_motor_alertas" / ".env.example")
# El .env.example deja los secretos vacíos: las pruebas los llenan con valores falsos.
ENTORNO_AGENTE = {
    **_valores(RAIZ_REPOSITORIO / "modulo3_agente_telegram" / ".env.example"),
    "TELEGRAM_BOT_TOKEN": TOKEN_PRUEBA,
    "TELEGRAM_CHAT_ID": CHAT_PRUEBA,
    "GEMINI_API_KEY": CLAVE_PRUEBA,
}


def preparar_raiz(raiz: Path) -> Path:
    """Copia el Excel y el JSON reales a `raiz` para que las rutas queden dentro del repo simulado."""
    shutil.copy(RUTA_EXCEL_REAL, raiz / RUTA_EXCEL_REAL.name)
    destino = raiz / RUTA_PARAMETROS_REAL.parent.relative_to(RAIZ_REPOSITORIO)
    destino.mkdir(parents=True)
    shutil.copy(RUTA_PARAMETROS_REAL, destino / RUTA_PARAMETROS_REAL.name)
    return raiz


def _escribir(ruta: Path, entorno: dict[str, str]) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("".join(f"{clave}={valor}\n" for clave, valor in entorno.items()))


def escribir_envs(raiz: Path, motor: dict[str, str], agente: dict[str, str]) -> None:
    """Escribe los `.env` del motor y del agente en la raíz simulada (base + cambios)."""
    _escribir(raiz / RUTA_ENV_MOTOR, {**ENTORNO_MOTOR, **motor})
    _escribir(raiz / RUTA_ENV_AGENTE, {**ENTORNO_AGENTE, **agente})
