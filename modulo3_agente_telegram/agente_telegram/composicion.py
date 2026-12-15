"""Composición del agente: arma cada adaptador según las dos configuraciones y entrega un `Agente`."""

import dataclasses
import logging
import sys
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from agente_telegram.adaptadores.bitacora_jsonl import BitacoraJsonl
from agente_telegram.adaptadores.configuracion import Canal, ConfiguracionAgente
from agente_telegram.adaptadores.consola import CanalConsola
from agente_telegram.adaptadores.historico_excel import HistoricoExcel
from agente_telegram.adaptadores.impacto_excel import ImpactoExcel
from agente_telegram.adaptadores.impacto_open_meteo import ImpactoOpenMeteo, RegistroEventos
from agente_telegram.adaptadores.llm_langchain import (
    AjustesLLM,
    RedactorLangChain,
    cargar_prompts,
    construir_cadenas,
    modelo_gemini,
)
from agente_telegram.adaptadores.reintentos import ConReintentos, EntornoReintentos, ServicioRemoto
from agente_telegram.adaptadores.sqlite.alertas_del_dia import SqliteAlertasDelDia
from agente_telegram.adaptadores.sqlite.alucinaciones import SqliteAlucinaciones
from agente_telegram.adaptadores.sqlite.memoria import SqliteMemoriaEnvios
from agente_telegram.adaptadores.sqlite.similares import SqliteSimilares
from agente_telegram.adaptadores.telegram import AjustesTelegram, CanalTelegram
from agente_telegram.aplicacion.notificador_agente import DependenciasAgente, NotificadorAgente
from agente_telegram.aplicacion.preparar_agente import PrepararAgente
from agente_telegram.aplicacion.resumir_dia import DependenciasResumen, ResumirDia
from agente_telegram.dominio.tipos import Segundos
from agente_telegram.puertos import BitacoraAgente, CanalMensajeria, FuenteImpactoReal, RedactorMensaje
from motor_alertas.adaptadores.configuracion import Configuracion
from motor_alertas.adaptadores.open_meteo import AjustesOpenMeteo
from motor_alertas.adaptadores.reloj import PausaSistema
from motor_alertas.adaptadores.sqlite.bandeja import SqliteBandejaSalida
from motor_alertas.adaptadores.sqlite.referencia import SqliteReferencia
from motor_alertas.aplicacion.preparar_base import PrepararBase
from motor_alertas.composicion import Servicio, configurar_logging, construir_servicio, reloj_por_defecto
from motor_alertas.dominio.proyeccion import UNA_HORA
from motor_alertas.dominio.tipos import Modo, ResumenPreparacion
from motor_alertas.puertos import BandejaSalida, Reloj

CARPETA_PROMPTS = Path(__file__).resolve().parents[1] / "prompts"
TIEMPO_ESPERA_TELEGRAM_S = Segundos(10)
# httpx2 anota cada petición con su URL en INFO, y la de Telegram lleva el token en la ruta;
# LangChain y google-genai avisan en WARNING de respuestas vacías o bloqueadas, que el agente ya
# resuelve con la plantilla. Solo sus errores llegan a la salida.
BIBLIOTECAS_RUIDOSAS = ("httpx2", "httpx", "langchain_google_genai", "langchain_core", "google_genai")
NIVEL_BIBLIOTECAS = logging.ERROR
# La bandeja del Módulo 2 reserva lo que entrega; una reserva ya caducada solo lee, sin quitarle los
# avisos al siguiente proceso que despache.
RESERVA_SOLO_LECTURA = timedelta(0)
# `repetir` del Módulo 2 revisa una vez por hora del rango.
PASO_REPETICION = UNA_HORA


@dataclass(frozen=True, slots=True)
class Agente:
    """Lo que el CLI del agente ejecuta; el servicio ya lleva el notificador y el resumen diario."""

    servicio: Servicio
    resumir: ResumirDia
    preparar: PrepararAgente
    redactor: RedactorMensaje
    canal: CanalMensajeria
    pendientes: BandejaSalida


@dataclass(frozen=True, slots=True)
class _PrepararConAgente:
    """Paso 0 del motor y, con su referencia ya cargada, el precálculo de eventos similares.

    Va dentro de `Servicio.arrancar`, antes de despachar los pendientes, para que esos avisos ya
    tengan su contexto histórico.
    """

    motor: PrepararBase
    agente: PrepararAgente

    def ejecutar(self) -> ResumenPreparacion:
        resumen = self.motor.ejecutar()
        self.agente.ejecutar()
        return resumen


@dataclass(frozen=True, slots=True)
class _Compartidos:
    """Lo que usan varios adaptadores del agente: efectos (registro, reloj, reintentos) y fuentes."""

    bitacora: BitacoraAgente
    reloj: Reloj
    entorno_reintentos: EntornoReintentos
    referencia: SqliteReferencia
    historico: HistoricoExcel


def construir_redactor(config_agente: ConfiguracionAgente, entorno: EntornoReintentos) -> RedactorMensaje:
    ajustes = AjustesLLM(
        config_agente.gemini_url,
        config_agente.gemini_modelo,
        config_agente.gemini_api_key,
        config_agente.tiempo_espera_llm_s,
    )
    cadenas = construir_cadenas(cargar_prompts(CARPETA_PROMPTS), modelo_gemini(ajustes))
    reintentos = ConReintentos(config_agente.politica_llm, ServicioRemoto.LLM, entorno)
    return RedactorLangChain(cadenas, config_agente.gemini_modelo, reintentos)


def construir_canal(config_agente: ConfiguracionAgente, entorno: EntornoReintentos) -> CanalMensajeria:
    if config_agente.canal is Canal.CONSOLA:
        return CanalConsola(sys.stdout)
    ajustes = AjustesTelegram(
        config_agente.telegram_url,
        config_agente.telegram_bot_token,
        config_agente.telegram_chat_id,
        TIEMPO_ESPERA_TELEGRAM_S,
    )
    reintentos = ConReintentos(config_agente.politica_telegram, ServicioRemoto.TELEGRAM, entorno)
    return CanalTelegram(ajustes, reintentos)


def _fuente_reales(config: Configuracion, compartidos: _Compartidos) -> FuenteImpactoReal:
    """Repetición: lo que pasó según `RAW_DATA`; vivo: la lluvia observada en Open-Meteo (spec §6.9)."""
    if config.modo is Modo.REPETICION:
        return ImpactoExcel(compartidos.historico, config.zona_horaria)
    ajustes = AjustesOpenMeteo(
        config.open_meteo_url, config.zona_horaria, config.tiempo_espera_s, config.reintentos
    )
    return ImpactoOpenMeteo(
        ajustes,
        lambda: compartidos.referencia.leer().zonas,
        RegistroEventos(compartidos.bitacora, compartidos.reloj),
    )


def _compartidos(config: Configuracion, reloj: Reloj) -> _Compartidos:
    bitacora = BitacoraJsonl(config.ruta_log_activa)
    return _Compartidos(
        bitacora=bitacora,
        reloj=reloj,
        entorno_reintentos=EntornoReintentos(PausaSistema(), bitacora, reloj),
        referencia=SqliteReferencia(config.ruta_bd_activa),
        historico=HistoricoExcel(config.ruta_excel),
    )


def frecuencia_de_revision(config: Configuracion) -> timedelta:
    """Cada cuánto revisa el motor: la repetición avanza de hora en hora; en vivo, `FRECUENCIA_MIN`."""
    if config.modo is Modo.REPETICION:
        return PASO_REPETICION
    return timedelta(minutes=config.frecuencia_min)


def construir_agente(
    config: Configuracion, config_agente: ConfiguracionAgente, reloj: Reloj | None = None
) -> Agente:
    """Arma el agente sobre la base y el registro activos del Módulo 2; `reloj` solo para sustituirlo."""
    compartidos = _compartidos(config, reloj or reloj_por_defecto(config))
    ruta_bd = config.ruta_bd_activa
    memoria = SqliteMemoriaEnvios(ruta_bd)
    similares = SqliteSimilares(ruta_bd, compartidos.referencia)
    redactor = construir_redactor(config_agente, compartidos.entorno_reintentos)
    canal = construir_canal(config_agente, compartidos.entorno_reintentos)
    notificador = NotificadorAgente(
        DependenciasAgente(
            redactor=redactor,
            canal=canal,
            alucinaciones=SqliteAlucinaciones(ruta_bd),
            memoria=memoria,
            similares=similares,
            bitacora=compartidos.bitacora,
            reloj=compartidos.reloj,
            ventana=config_agente.ventana_memoria,
            frecuencia=frecuencia_de_revision(config),
        )
    )
    resumir = ResumirDia(
        DependenciasResumen(
            notificador=notificador,
            alertas=SqliteAlertasDelDia(ruta_bd),
            reales=_fuente_reales(config, compartidos),
            referencia=compartidos.referencia,
            memoria=memoria,
            canal=canal,
            bitacora=compartidos.bitacora,
            reloj=compartidos.reloj,
            modo=config.modo,
            hora_resumen=config_agente.hora_resumen,
        )
    )
    preparar = PrepararAgente(compartidos.historico, compartidos.referencia, similares)
    motor = construir_servicio(config, compartidos.reloj, notificador)
    servicio = dataclasses.replace(
        motor,
        preparar=_PrepararConAgente(motor.preparar, preparar),
        al_terminar_ciclo=resumir.si_toca,
    )
    pendientes = SqliteBandejaSalida(ruta_bd, RESERVA_SOLO_LECTURA)
    return Agente(servicio, resumir, preparar, redactor, canal, pendientes)


def configurar_logging_agente(config: Configuracion) -> None:
    """La del Módulo 2, sin el ruido (ni las URLs con token) de las bibliotecas de red y de LangChain."""
    configurar_logging(config)
    for nombre in BIBLIOTECAS_RUIDOSAS:
        logging.getLogger(nombre).setLevel(NIVEL_BIBLIOTECAS)
