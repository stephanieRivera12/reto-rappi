"""Adaptador de configuración: lee el .env y entrega una `Configuracion` validada."""

import json
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import dotenv_values

from motor_alertas.dominio.tipos import (
    RIESGOS_TODOS_ACTIVOS,
    Modo,
    NivelRiesgo,
    Percentil,
    Riesgo,
)

# Nombres de variables del .env
VAR_RUTA_BD = "RUTA_BD"
VAR_RUTA_BD_REPETICION = "RUTA_BD_REPETICION"
VAR_RUTA_PARAMETROS = "RUTA_PARAMETROS_MODULO1"
VAR_RUTA_EXCEL = "RAPPI_EXCEL"
VAR_RUTA_LOG = "RUTA_LOG"
VAR_RUTA_LOG_REPETICION = "RUTA_LOG_REPETICION"
VAR_URL = "OPEN_METEO_URL"
VAR_ZONA = "ZONA_HORARIA"
ZONA_HORARIA_ADMITIDA = "America/Monterrey"  # el adaptador de Open-Meteo exige su desfase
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
VAR_NIVELES_RIESGO = "NIVELES_RIESGO"  # opcional; sin ella los cuatro niveles quedan activos


@dataclass(frozen=True)
class Rango:
    """Intervalo numérico; `abierto` excluye el mínimo."""

    minimo: float
    maximo: float
    abierto: bool = False

    def contiene(self, valor: float) -> bool:
        pasa_minimo = valor > self.minimo if self.abierto else valor >= self.minimo
        return pasa_minimo and valor <= self.maximo

    def describir(self) -> str:
        izquierda = "mayor que" if self.abierto else "al menos"
        return f"{izquierda} {self.minimo} y hasta {self.maximo}"


HORIZONTE_RANGO = Rango(1, 3)
REINTENTOS_RANGO = Rango(0, 5)
TIEMPO_ESPERA_RANGO = Rango(0, 60, abierto=True)
FRECUENCIA_RANGO = Rango(0, 1440, abierto=True)
PASO_SUBIDA_RANGO = Rango(0, 50, abierto=True)
MINUTOS_RANGO = Rango(1, 120)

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
    ruta_log_repeticion: Path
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
    riesgos: tuple[Riesgo, ...]

    @property
    def ruta_bd_activa(self) -> Path:
        return self.ruta_bd_repeticion if self.modo is Modo.REPETICION else self.ruta_bd

    @property
    def ruta_log_activa(self) -> Path:
        return self.ruta_log_repeticion if self.modo is Modo.REPETICION else self.ruta_log


def _invalida(variable: str, motivo: str) -> ConfiguracionInvalida:
    return ConfiguracionInvalida(f"{variable}: {motivo}")


Validador = Callable[[str], object]


def _entero_en(variable: str, rango: Rango) -> Callable[[str], int]:
    def validar(texto: str) -> int:
        try:
            valor = int(texto)
        except ValueError:
            raise _invalida(variable, f"'{texto}' no es un entero") from None
        if not rango.contiene(valor):
            raise _invalida(variable, f"debe ser {rango.describir()}")
        return valor

    return validar


def _decimal_en(variable: str, rango: Rango) -> Callable[[str], float]:
    def validar(texto: str) -> float:
        try:
            valor = float(texto)
        except ValueError:
            raise _invalida(variable, f"'{texto}' no es un número") from None
        if not rango.contiene(valor):
            raise _invalida(variable, f"debe ser {rango.describir()}")
        return valor

    return validar


def _opcion_de(variable: str, tipo: Callable[[str], object]) -> Validador:
    def validar(texto: str) -> object:
        try:
            return tipo(texto)
        except ValueError:
            raise _invalida(variable, f"'{texto}' no es una opción válida") from None

    return validar


def _zona_valida(variable: str) -> Callable[[str], ZoneInfo]:
    def validar(texto: str) -> ZoneInfo:
        try:
            zona = ZoneInfo(texto)
        except (ZoneInfoNotFoundError, ValueError):
            raise _invalida(variable, f"zona horaria desconocida '{texto}'") from None
        if zona.key != ZONA_HORARIA_ADMITIDA:
            raise _invalida(variable, f"debe ser {ZONA_HORARIA_ADMITIDA}, no '{texto}'")
        return zona

    return validar


def _url_valida(variable: str) -> Callable[[str], str]:
    def validar(texto: str) -> str:
        partes = urlparse(texto)
        es_seguro = partes.scheme == ESQUEMA_SEGURO and bool(partes.hostname)
        es_local = partes.scheme == ESQUEMA_LOCAL and partes.hostname in HOSTS_HTTP_PERMITIDOS
        if not (es_seguro or es_local):
            raise _invalida(variable, "debe ser https (http solo hacia localhost)")
        return texto

    return validar


def _ruta_en(variable: str, raiz: Path) -> Callable[[str], Path]:
    def validar(texto: str) -> Path:
        ruta = (raiz / texto).resolve()
        if not ruta.is_relative_to(raiz.resolve()):
            raise _invalida(variable, "la ruta debe quedar dentro del repositorio")
        return ruta

    return validar


def _nivel_log_valido(variable: str) -> Callable[[str], str]:
    def validar(texto: str) -> str:
        if texto not in NIVELES_LOG:
            raise _invalida(variable, f"debe ser uno de {', '.join(NIVELES_LOG)}")
        return texto

    return validar


def _riesgos_validos(variable: str) -> Callable[[str], tuple[Riesgo, ...]]:
    nombres = tuple(nivel.name for nivel in NivelRiesgo)

    def validar(texto: str) -> tuple[Riesgo, ...]:
        try:
            activos = json.loads(texto)
        # ValueError cubre JSONDecodeError y el entero de más de 4300 dígitos; un JSON muy anidado
        # desborda la pila del decodificador (RecursionError) en lugar de dar JSONDecodeError.
        except (ValueError, RecursionError):
            raise _invalida(variable, "no es un JSON válido") from None
        if not isinstance(activos, dict):
            raise _invalida(
                variable, f"debe ser un objeto con los niveles {', '.join(nombres)}"
            )
        desconocidos = [nombre for nombre in activos if nombre not in nombres]
        if desconocidos:
            raise _invalida(variable, f"nivel desconocido '{desconocidos[0]}'")
        faltantes = [nombre for nombre in nombres if nombre not in activos]
        if faltantes:
            raise _invalida(variable, f"faltan los niveles {', '.join(faltantes)}")
        no_booleanos = [nombre for nombre in nombres if not isinstance(activos[nombre], bool)]
        if no_booleanos:
            raise _invalida(variable, f"el valor de {no_booleanos[0]} debe ser true o false")
        return tuple(Riesgo(nivel, activos[nivel.name]) for nivel in NivelRiesgo)

    return validar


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


def _riesgos(entorno: Mapping[str, str]) -> tuple[Riesgo, ...]:
    if VAR_NIVELES_RIESGO not in entorno:
        return RIESGOS_TODOS_ACTIVOS
    return _riesgos_validos(VAR_NIVELES_RIESGO)(_texto(entorno, VAR_NIVELES_RIESGO))


def _validadores_de_rutas(raiz: Path) -> dict[str, Validador]:
    variables = (
        VAR_RUTA_BD, VAR_RUTA_BD_REPETICION, VAR_RUTA_PARAMETROS, VAR_RUTA_EXCEL, VAR_RUTA_LOG,
        VAR_RUTA_LOG_REPETICION,
    )
    return {variable: _ruta_en(variable, raiz) for variable in variables}


def _validadores_de_valores() -> dict[str, Validador]:
    return {
        VAR_URL: _url_valida(VAR_URL),
        VAR_ZONA: _zona_valida(VAR_ZONA),
        VAR_ESPERA: _decimal_en(VAR_ESPERA, TIEMPO_ESPERA_RANGO),
        VAR_REINTENTOS: _entero_en(VAR_REINTENTOS, REINTENTOS_RANGO),
        VAR_MODO: _opcion_de(VAR_MODO, Modo),
        VAR_FRECUENCIA: _decimal_en(VAR_FRECUENCIA, FRECUENCIA_RANGO),
        VAR_NIVEL_LOG: _nivel_log_valido(VAR_NIVEL_LOG),
        VAR_PERCENTIL: _opcion_de(VAR_PERCENTIL, Percentil),
        VAR_HORIZONTE: _entero_en(VAR_HORIZONTE, HORIZONTE_RANGO),
        VAR_PASO: _decimal_en(VAR_PASO, PASO_SUBIDA_RANGO),
        VAR_MINUTOS: _entero_en(VAR_MINUTOS, MINUTOS_RANGO),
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
        ruta_log_repeticion=v[VAR_RUTA_LOG_REPETICION],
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
        riesgos=_riesgos(entorno),
    )


def leer_entorno(ruta_env: Path) -> dict[str, str]:
    """Lee el .env y deja que las variables del proceso (os.environ) ganen."""
    desde_archivo = {k: v for k, v in dotenv_values(ruta_env).items() if v is not None}
    return {**desde_archivo, **os.environ}
