"""Insumos compartidos de las pruebas de composición y CLI: raíz simulada y entorno base."""

import shutil
from pathlib import Path

from dotenv import dotenv_values

RAIZ_REPOSITORIO = Path(__file__).resolve().parents[2]
RUTA_ENV_EXAMPLE = RAIZ_REPOSITORIO / "modulo2_motor_alertas" / ".env.example"
RUTA_EXCEL_REAL = RAIZ_REPOSITORIO / "rappi_delivery_case_data.xlsx"
RUTA_PARAMETROS_REAL = (
    RAIZ_REPOSITORIO / "modulo1_diagnostico" / "salidas" / "parametros_modulo2.json"
)
RUTA_ENV_RELATIVA = "modulo2_motor_alertas/.env"
ENTORNO_BASE = {clave: valor or "" for clave, valor in dotenv_values(RUTA_ENV_EXAMPLE).items()}
# Apertura repetida de corchetes: desborda la pila del decodificador (que recursiona al abrir, sin
# necesitar los cierres) y pesa 100 KB, por debajo de los 128 KB por variable de Linux (MAX_ARG_STRLEN).
PROFUNDIDAD_QUE_DESBORDA_LA_PILA = 100_000
JSON_ANIDADO = "[" * PROFUNDIDAD_QUE_DESBORDA_LA_PILA
# Un entero de más de 4300 dígitos supera el límite de conversión de Python.
JSON_ENTERO_GIGANTE = "1" * 5_000


def preparar_raiz(raiz: Path) -> Path:
    """Copia el Excel y el JSON reales a `raiz` para que las rutas queden dentro del repo simulado."""
    shutil.copy(RUTA_EXCEL_REAL, raiz / RUTA_EXCEL_REAL.name)
    destino = raiz / RUTA_PARAMETROS_REAL.parent.relative_to(RAIZ_REPOSITORIO)
    destino.mkdir(parents=True)
    shutil.copy(RUTA_PARAMETROS_REAL, destino / RUTA_PARAMETROS_REAL.name)
    return raiz


def escribir_env(raiz: Path, **cambios: str) -> None:
    """Escribe el `.env` de la raíz simulada con el entorno base más `cambios`."""
    ruta = raiz / RUTA_ENV_RELATIVA
    ruta.parent.mkdir(parents=True, exist_ok=True)
    entorno = {**ENTORNO_BASE, **cambios}
    ruta.write_text("".join(f"{clave}={valor}\n" for clave, valor in entorno.items()))
