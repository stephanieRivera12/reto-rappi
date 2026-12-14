"""Composición: arma cada adaptador según `Configuracion` y entrega un `Servicio`."""

import logging
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from itertools import count
from pathlib import Path

from motor_alertas.adaptadores.configuracion import Configuracion, ConfiguracionInvalida
from motor_alertas.adaptadores.excel_zonas import ExcelZonas
from motor_alertas.adaptadores.json_modulo1 import JsonModulo1
from motor_alertas.adaptadores.notificador_log import NotificadorLog
from motor_alertas.adaptadores.open_meteo import AjustesOpenMeteo, OpenMeteo
from motor_alertas.adaptadores.registro_jsonl import RegistroJsonl
from motor_alertas.adaptadores.reloj import PausaSistema, RelojRepeticion, RelojSistema
from motor_alertas.adaptadores.repeticion_excel import RepeticionExcel
from motor_alertas.adaptadores.respaldo import ConRespaldo
from motor_alertas.adaptadores.sqlite.alertas import SqliteAlertas
from motor_alertas.adaptadores.sqlite.bandeja import SqliteBandejaSalida
from motor_alertas.adaptadores.sqlite.esquema import SqliteEsquema
from motor_alertas.adaptadores.sqlite.referencia import SqliteReferencia
from motor_alertas.aplicacion.despachar_avisos import DependenciasDespacho, DespacharAvisos
from motor_alertas.aplicacion.preparar_base import DependenciasPreparacion, PrepararBase
from motor_alertas.aplicacion.revisar_zonas import DependenciasRevision, RevisarZonas
from motor_alertas.dominio.motor import MotorReglasModulo1
from motor_alertas.dominio.tipos import (
    Modo,
    Politica,
    ResultadoRevision,
    ResumenPreparacion,
)
from motor_alertas.puertos import FuentePronostico, Notificador, Pausa, Reloj

bitacora = logging.getLogger(__name__)

RAIZ_REPOSITORIO = Path(__file__).resolve().parents[2]
RUTA_ESQUEMA_MODULO1 = (
    RAIZ_REPOSITORIO / "modulo1_diagnostico" / "contrato_modulo2" / "esquema_parametros_modulo2.json"
)
SUFIJOS_BD = ("", "-wal", "-shm", "-journal")
NOMBRE_NOTIFICADOR = "notificador"
FORMATO_NOTIFICADOR = "%(message)s"
FORMATO_GENERAL = "%(levelname)s %(name)s: %(message)s"
NIVEL_NOTIFICADOR = logging.INFO
SEGUNDOS_POR_MINUTO = 60
SIN_ESPERA_MIN = 0.0
MENSAJE_CICLO_FALLIDO = "el ciclo de revisión falló (%s: %s); se reintenta en el siguiente"
MENSAJE_SOLO_VIVO = "MODO: servir exige MODO=vivo (la repetición se hace con el comando repetir)"
EXTENSIONES_BD = (".db", ".sqlite")
MENSAJE_RUTA_PROTEGIDA = (
    "RUTA_BD_REPETICION: no puede ser otra ruta configurada ni un archivo auxiliar de RUTA_BD"
)
MENSAJE_EXTENSION_BD = "RUTA_BD_REPETICION: debe terminar en " + " o ".join(EXTENSIONES_BD)


@dataclass(frozen=True)
class Servicio:
    """Lo que el CLI ejecuta: paso 0, un ciclo de revisión o el bucle de `servir`."""

    preparar: PrepararBase
    revisar: RevisarZonas
    despachar: DespacharAvisos
    pausa: Pausa
    reloj: Reloj
    frecuencia_min: float
    al_terminar_ciclo: Callable[[], None] = field(default=lambda: None)

    def arrancar(self) -> ResumenPreparacion:
        """Paso 0: deja la base al día y emite lo que quedó pendiente."""
        resumen = self.preparar.ejecutar()
        self.despachar.ejecutar()
        return resumen

    def ciclo(self) -> ResultadoRevision:
        resultado = self.revisar.ejecutar()
        self.despachar.ejecutar()
        self.al_terminar_ciclo()
        return resultado

    def servir(self, ciclos: int | None) -> None:
        """`ciclos=None` repite sin fin; la pausa va entre ciclos y descuenta lo que tardó el ciclo.

        Un ciclo que falla se registra y el servicio sigue con el siguiente.
        """
        espera_min = 0.0
        for numero in count() if ciclos is None else range(ciclos):
            if numero:
                self.pausa.esperar(espera_min)
            inicio = self.reloj.ahora()
            self._ciclo_sin_detener_el_servicio()
            transcurrido_min = (self.reloj.ahora() - inicio).total_seconds() / SEGUNDOS_POR_MINUTO
            espera_min = max(SIN_ESPERA_MIN, self.frecuencia_min - transcurrido_min)

    def _ciclo_sin_detener_el_servicio(self) -> None:
        try:
            self.ciclo()
        except Exception as error:  # noqa: BLE001 - el servicio no debe caer por un ciclo
            bitacora.error(MENSAJE_CICLO_FALLIDO, type(error).__name__, error)


class RelojConmutable:
    """Implementa `Reloj` para `repetir`: apunta al `RelojRepeticion` de la hora en curso."""

    def __init__(self, objetivo: datetime) -> None:
        self._actual = RelojRepeticion(objetivo)

    def fijar(self, objetivo: datetime) -> None:
        self._actual = RelojRepeticion(objetivo)

    def ahora(self) -> datetime:
        return self._actual.ahora()


def exigir_modo_vivo(config: Configuracion) -> None:
    if config.modo is not Modo.VIVO:
        raise ConfiguracionInvalida(MENSAJE_SOLO_VIVO)


def _rutas_protegidas(config: Configuracion) -> set[Path]:
    """Lo que la repetición jamás debe borrar: la base viva con sus auxiliares y los insumos."""
    base_viva = {Path(f"{config.ruta_bd}{sufijo}") for sufijo in SUFIJOS_BD}
    otras = {config.ruta_excel, config.ruta_parametros_modulo1, config.ruta_log, config.ruta_log_repeticion}
    return base_viva | otras


def _sin_mayusculas(ruta: Path) -> str:
    """Forma de comparar rutas válida también en discos que no distinguen mayúsculas."""
    return str(ruta).casefold()


def _es_protegida(config: Configuracion) -> bool:
    protegidas = map(_sin_mayusculas, _rutas_protegidas(config))
    return _sin_mayusculas(config.ruta_bd_repeticion) in protegidas


def reiniciar_bd_repeticion(config: Configuracion) -> None:
    """Borra solo `ruta_bd_repeticion` (y sus auxiliares) si de verdad parece una base propia."""
    if _es_protegida(config):
        raise ConfiguracionInvalida(MENSAJE_RUTA_PROTEGIDA)
    if config.ruta_bd_repeticion.suffix not in EXTENSIONES_BD:
        raise ConfiguracionInvalida(MENSAJE_EXTENSION_BD)
    for sufijo in SUFIJOS_BD:
        Path(f"{config.ruta_bd_repeticion}{sufijo}").unlink(missing_ok=True)


def construir_fuente(config: Configuracion) -> FuentePronostico:
    if config.modo is Modo.REPETICION:
        return RepeticionExcel(config.ruta_excel, config.zona_horaria)
    ajustes = AjustesOpenMeteo(
        config.open_meteo_url, config.zona_horaria, config.tiempo_espera_s, config.reintentos
    )
    return ConRespaldo(OpenMeteo(ajustes))


def _reloj_por_defecto(config: Configuracion) -> Reloj:
    if config.modo is Modo.REPETICION:
        return RelojRepeticion(config.fecha_repeticion)
    return RelojSistema(config.zona_horaria)


def _politica(config: Configuracion) -> Politica:
    return Politica(
        config.percentil,
        config.horizonte_h,
        config.paso_subida_mxn,
        config.minutos_para_actuar,
        config.riesgos,
    )


def construir_servicio(
    config: Configuracion, reloj: Reloj | None = None, notificador: Notificador | None = None
) -> Servicio:
    """Arma el servicio; `reloj` y `notificador` solo se pasan para sustituir los de siempre."""
    reloj = reloj or _reloj_por_defecto(config)
    notificador = notificador or NotificadorLog(logging.getLogger(NOMBRE_NOTIFICADOR))
    ruta_bd = config.ruta_bd_activa
    registro = RegistroJsonl(config.ruta_log_activa)
    referencia = SqliteReferencia(ruta_bd)
    preparar = PrepararBase(
        DependenciasPreparacion(
            esquema=SqliteEsquema(ruta_bd),
            parametros=JsonModulo1(config.ruta_parametros_modulo1, RUTA_ESQUEMA_MODULO1),
            zonas=ExcelZonas(config.ruta_excel),
            referencia=referencia,
        )
    )
    revisar = RevisarZonas(
        DependenciasRevision(
            referencia=referencia,
            alertas=SqliteAlertas(ruta_bd),
            fuente=construir_fuente(config),
            motor=MotorReglasModulo1(),
            reloj=reloj,
            registro=registro,
            politica=_politica(config),
        )
    )
    despachar = DespacharAvisos(
        DependenciasDespacho(
            bandeja=SqliteBandejaSalida(ruta_bd),
            notificador=notificador,
            reloj=reloj,
            registro=registro,
        )
    )
    return Servicio(preparar, revisar, despachar, PausaSistema(), reloj, config.frecuencia_min)


def _manejador(formato: str) -> logging.Handler:
    manejador = logging.StreamHandler(sys.stdout)
    manejador.setFormatter(logging.Formatter(formato))
    return manejador


def configurar_logging(config: Configuracion) -> None:
    """El notificador sale limpio por stdout; el resto lleva nivel y origen."""
    notificador = logging.getLogger(NOMBRE_NOTIFICADOR)
    notificador.handlers = [_manejador(FORMATO_NOTIFICADOR)]
    notificador.setLevel(NIVEL_NOTIFICADOR)
    notificador.propagate = False
    general = logging.getLogger()
    general.handlers = [_manejador(FORMATO_GENERAL)]
    general.setLevel(config.nivel_log)
