"""Adaptador de configuración: lee el .env y entrega una `Configuracion` validada."""

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import dotenv_values

from motor_alertas.dominio.tipos import Modo, Percentil

# Nombres de variables del .env
VAR_RUTA_BD = "RUTA_BD"
VAR_RUTA_BD_REPETICION = "RUTA_BD_REPETICION"
VAR_RUTA_PARAMETROS = "RUTA_PARAMETROS_MODULO1"
VAR_RUTA_EXCEL = "RAPPI_EXCEL"
VAR_RUTA_LOG = "RUTA_LOG"
VAR_URL = "OPEN_METEO_URL"
VAR_ZONA = "ZONA_HORARIA"
VAR_ESPERA = "TIEMPO_ESPERA_S"
VAR_REINTENTOS = "REINTENTOS"
VAR_MODO = "MODO"
VAR_FECHA = "FECHA_REPETICION"
VAR_FRECUENCIA = "FRECUENCIA_MIN"
VAR_NIVEL_LOG = "NIVEL_LOG"
VAR_PERCENTIL = "PERCENTIL_COBERTURA"
VAR_HORIZONTE = "HORIZONTE_H"
VAR_PASO = "PASO_SUBIDA_MXN"
VAR_MINUTOS = "MINUTOS_PARA_ACTUAR"

# Rangos (mínimo, máximo); los marcados "abierto" excluyen el mínimo
HORIZONTE_RANGO = (1, 3)
REINTENTOS_RANGO = (0, 5)
TIEMPO_ESPERA_RANGO_ABIERTO = (0, 60)
FRECUENCIA_RANGO_ABIERTO = (0, 1440)
PASO_SUBIDA_RANGO_ABIERTO = (0, 50)
MINUTOS_RANGO = (1, 120)

FORMATO_FECHA_REPETICION = "%Y-%m-%dT%H"
INICIO_REPETICION = "2024-03-01T00"
FIN_REPETICION = "2024-03-30T23"
NIVELES_LOG = ("DEBUG", "INFO", "WARNING", "ERROR")
HOSTS_HTTP_PERMITIDOS = ("127.0.0.1", "localhost")
ESQUEMA_SEGURO = "https"
ESQUEMA_LOCAL = "http"


class ConfiguracionInvalida(ValueError):
    """Variable de entorno ausente o fuera de rango; el mensaje nombra la variable."""


@dataclass(frozen=True)
class Configuracion:
    ruta_bd: Path
    ruta_bd_repeticion: Path
    ruta_parametros_modulo1: Path
    ruta_excel: Path
    ruta_log: Path
    open_meteo_url: str
    zona_horaria: ZoneInfo
    tiempo_espera_s: float
    reintentos: int
    modo: Modo
    fecha_repeticion: datetime | None
    frecuencia_min: float
    nivel_log: str
    percentil: Percentil
    horizonte_h: int
    paso_subida_mxn: float
    minutos_para_actuar: int

    @property
    def ruta_bd_activa(self) -> Path:
        return self.ruta_bd_repeticion if self.modo is Modo.REPETICION else self.ruta_bd


def _invalida(variable: str, motivo: str) -> ConfiguracionInvalida:
    return ConfiguracionInvalida(f"{variable}: {motivo}")


def _entero(variable: str, texto: str, minimo: int, maximo: int) -> int:
    try:
        valor = int(texto)
    except ValueError:
        raise _invalida(variable, f"'{texto}' no es un entero") from None
    if not minimo <= valor <= maximo:
        raise _invalida(variable, f"debe estar entre {minimo} y {maximo}")
    return valor


def _decimal_abierto(variable: str, texto: str, minimo: float, maximo: float) -> float:
    try:
        valor = float(texto)
    except ValueError:
        raise _invalida(variable, f"'{texto}' no es un número") from None
    if not minimo < valor <= maximo:
        raise _invalida(variable, f"debe ser mayor que {minimo} y hasta {maximo}")
    return valor


def _opcion(variable: str, texto: str, tipo: Callable[[str], object]):
    try:
        return tipo(texto)
    except ValueError:
        raise _invalida(variable, f"'{texto}' no es una opción válida") from None


def _zona(variable: str, texto: str) -> ZoneInfo:
    try:
        return ZoneInfo(texto)
    except (ZoneInfoNotFoundError, ValueError):
        raise _invalida(variable, f"zona horaria desconocida '{texto}'") from None


def _url(variable: str, texto: str) -> str:
    partes = urlparse(texto)
    es_seguro = partes.scheme == ESQUEMA_SEGURO and bool(partes.hostname)
    es_local = partes.scheme == ESQUEMA_LOCAL and partes.hostname in HOSTS_HTTP_PERMITIDOS
    if not (es_seguro or es_local):
        raise _invalida(variable, "debe ser https (http solo hacia localhost)")
    return texto


def _ruta(variable: str, texto: str, raiz: Path) -> Path:
    ruta = (raiz / texto).resolve()
    if not ruta.is_relative_to(raiz.resolve()):
        raise _invalida(variable, "la ruta debe quedar dentro del repositorio")
    return ruta


def _nivel_log(variable: str, texto: str) -> str:
    if texto not in NIVELES_LOG:
        raise _invalida(variable, f"debe ser uno de {', '.join(NIVELES_LOG)}")
    return texto


def _fecha_repeticion(texto: str, zona: ZoneInfo) -> datetime:
    try:
        fecha = datetime.strptime(texto, FORMATO_FECHA_REPETICION)
    except ValueError:
        raise _invalida(VAR_FECHA, "formato AAAA-MM-DDTHH (p. ej. 2024-03-12T19)") from None
    inicio = datetime.strptime(INICIO_REPETICION, FORMATO_FECHA_REPETICION)
    fin = datetime.strptime(FIN_REPETICION, FORMATO_FECHA_REPETICION)
    if not inicio <= fecha <= fin:
        raise _invalida(VAR_FECHA, f"debe estar entre {INICIO_REPETICION} y {FIN_REPETICION}")
    return fecha.replace(tzinfo=zona)


def _texto(entorno: Mapping[str, str], variable: str) -> str:
    valor = entorno.get(variable)
    if valor is None:
        raise _invalida(variable, "falta la variable")
    return valor.strip()


def _validadores_de_rutas(raiz: Path) -> dict[str, Callable[[str], Path]]:
    return {
        variable: (lambda texto, v=variable: _ruta(v, texto, raiz))
        for variable in (
            VAR_RUTA_BD, VAR_RUTA_BD_REPETICION, VAR_RUTA_PARAMETROS,
            VAR_RUTA_EXCEL, VAR_RUTA_LOG,
        )
    }


def _validadores_de_valores() -> dict[str, Callable[[str], object]]:
    return {
        VAR_URL: lambda t: _url(VAR_URL, t),
        VAR_ZONA: lambda t: _zona(VAR_ZONA, t),
        VAR_ESPERA: lambda t: _decimal_abierto(VAR_ESPERA, t, *TIEMPO_ESPERA_RANGO_ABIERTO),
        VAR_REINTENTOS: lambda t: _entero(VAR_REINTENTOS, t, *REINTENTOS_RANGO),
        VAR_MODO: lambda t: _opcion(VAR_MODO, t, Modo),
        VAR_FRECUENCIA: lambda t: _decimal_abierto(VAR_FRECUENCIA, t, *FRECUENCIA_RANGO_ABIERTO),
        VAR_NIVEL_LOG: lambda t: _nivel_log(VAR_NIVEL_LOG, t),
        VAR_PERCENTIL: lambda t: _opcion(VAR_PERCENTIL, t, Percentil),
        VAR_HORIZONTE: lambda t: _entero(VAR_HORIZONTE, t, *HORIZONTE_RANGO),
        VAR_PASO: lambda t: _decimal_abierto(VAR_PASO, t, *PASO_SUBIDA_RANGO_ABIERTO),
        VAR_MINUTOS: lambda t: _entero(VAR_MINUTOS, t, *MINUTOS_RANGO),
    }


def cargar_configuracion(entorno: Mapping[str, str], raiz: Path) -> Configuracion:
    """Valida `entorno` (puro: no lee archivos ni os.environ) y arma la configuración."""
    validadores = {**_validadores_de_rutas(raiz), **_validadores_de_valores()}
    v = {nombre: validar(_texto(entorno, nombre)) for nombre, validar in validadores.items()}
    fecha = (
        _fecha_repeticion(_texto(entorno, VAR_FECHA), v[VAR_ZONA])
        if v[VAR_MODO] is Modo.REPETICION
        else None
    )
    return Configuracion(
        ruta_bd=v[VAR_RUTA_BD],
        ruta_bd_repeticion=v[VAR_RUTA_BD_REPETICION],
        ruta_parametros_modulo1=v[VAR_RUTA_PARAMETROS],
        ruta_excel=v[VAR_RUTA_EXCEL],
        ruta_log=v[VAR_RUTA_LOG],
        open_meteo_url=v[VAR_URL],
        zona_horaria=v[VAR_ZONA],
        tiempo_espera_s=v[VAR_ESPERA],
        reintentos=v[VAR_REINTENTOS],
        modo=v[VAR_MODO],
        fecha_repeticion=fecha,
        frecuencia_min=v[VAR_FRECUENCIA],
        nivel_log=v[VAR_NIVEL_LOG],
        percentil=v[VAR_PERCENTIL],
        horizonte_h=v[VAR_HORIZONTE],
        paso_subida_mxn=v[VAR_PASO],
        minutos_para_actuar=v[VAR_MINUTOS],
    )


def leer_entorno(ruta_env: Path) -> dict[str, str]:
    """Lee el .env y deja que las variables del proceso (os.environ) ganen."""
    desde_archivo = {k: v for k, v in dotenv_values(ruta_env).items() if v is not None}
    return {**desde_archivo, **os.environ}
