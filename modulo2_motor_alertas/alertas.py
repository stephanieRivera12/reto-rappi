"""CLI del Módulo 2: `servir`, `revisar` y `repetir`.

Códigos de salida: 0 todo bien; 1 la revisión no tuvo dato; 2 configuración o paso 0 inválidos;
3 falló la base de datos o el disco durante la operación.
"""

import argparse
import dataclasses
import sqlite3
import sys
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from datetime import datetime, timedelta

from motor_alertas.adaptadores.configuracion import (
    FIN_REPETICION,
    FORMATO_FECHA_REPETICION,
    INICIO_REPETICION,
    Configuracion,
    ConfiguracionInvalida,
    cargar_configuracion,
    leer_entorno,
)
from motor_alertas.composicion import (
    RAIZ_REPOSITORIO,
    RelojConmutable,
    Servicio,
    configurar_logging,
    construir_servicio,
    exigir_modo_vivo,
    reiniciar_bd_repeticion,
)
from motor_alertas.dominio.tipos import Modo, ResultadoRevision, ResumenPreparacion, TipoAviso
from motor_alertas.puertos import ReferenciaInvalida, Reloj

SALIDA_OK = 0
SALIDA_SIN_DATO = 1
SALIDA_INVALIDA = 2
SALIDA_ERROR_OPERACION = 3
RUTA_ENV = "modulo2_motor_alertas/.env"
COMANDO_SERVIR = "servir"
COMANDO_REVISAR = "revisar"
COMANDO_REPETIR = "repetir"
UNA_HORA = timedelta(hours=1)
ConstruirServicio = Callable[[Configuracion, Reloj | None], Servicio]
PLANTILLA_RESUMEN = (
    "Resumen: {bloques} bloques = {aperturas} aperturas + {escalamientos} escalamientos "
    "+ {subidas} subidas + {cierres} cierres; {con_salida} de {total} revisiones con salida"
)
PLANTILLA_ERROR = "Error: {motivo}"
PLANTILLA_PREPARADO = "Base lista: {zonas} zonas (esquema {version_esquema}, BD v{version_bd})"
PLANTILLA_REPARADAS = "Polígonos reparados: {zonas}"
SEPARADOR_NOMBRES = ", "
PLANTILLA_SIN_DATO = "Sin pronóstico para las {hora:%H}h: la revisión queda sin dato"
PLANTILLA_SIN_AVISOS = "Sin avisos para las {hora:%H}h"
MENSAJE_INTERRUPCION = "Servicio detenido"
MENSAJE_RANGO_INVERTIDO = "--desde no puede ser posterior a --hasta"
PLANTILLA_FECHA_FUERA = "debe estar entre {inicio} y {fin}"
AYUDA_FECHA = "AAAA-MM-DDTHH"
AYUDA_CICLOS = "número de ciclos; sin él, no se detiene"


def _hora_del_argumento(texto: str) -> datetime:
    try:
        hora = datetime.strptime(texto, FORMATO_FECHA_REPETICION)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{texto}' no tiene formato {AYUDA_FECHA}") from None
    inicio = datetime.strptime(INICIO_REPETICION, FORMATO_FECHA_REPETICION)
    fin = datetime.strptime(FIN_REPETICION, FORMATO_FECHA_REPETICION)
    if not inicio <= hora <= fin:
        motivo = PLANTILLA_FECHA_FUERA.format(inicio=INICIO_REPETICION, fin=FIN_REPETICION)
        raise argparse.ArgumentTypeError(f"'{texto}' {motivo}")
    return hora


def _armar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="alertas.py")
    comandos = parser.add_subparsers(dest="comando", required=True)
    servir = comandos.add_parser(COMANDO_SERVIR, help="revisa cada FRECUENCIA_MIN minutos")
    servir.add_argument("--ciclos", type=int, default=None, help=AYUDA_CICLOS)
    comandos.add_parser(COMANDO_REVISAR, help="hace una revisión y termina")
    repetir = comandos.add_parser(COMANDO_REPETIR, help="repite horas de marzo de 2024")
    repetir.add_argument("--desde", type=_hora_del_argumento, required=True, help=AYUDA_FECHA)
    repetir.add_argument("--hasta", type=_hora_del_argumento, required=True, help=AYUDA_FECHA)
    return parser


def horas_del_rango(desde: datetime, hasta: datetime) -> Iterator[datetime]:
    """Horas en punto de `desde` a `hasta`, ambas incluidas."""
    hora = desde
    while hora <= hasta:
        yield hora
        hora += UNA_HORA


def resumir_repeticion(resultados: Sequence[ResultadoRevision]) -> str:
    tipos = Counter(aviso.tipo for resultado in resultados for aviso in resultado.avisos)
    return PLANTILLA_RESUMEN.format(
        bloques=tipos.total(),
        aperturas=tipos[TipoAviso.ABRE],
        escalamientos=tipos[TipoAviso.ESCALA],
        subidas=tipos[TipoAviso.SUBE],
        cierres=tipos[TipoAviso.CIERRA],
        con_salida=sum(1 for resultado in resultados if resultado.avisos),
        total=len(resultados),
    )


def informar_preparacion(resumen: ResumenPreparacion) -> None:
    print(
        PLANTILLA_PREPARADO.format(
            zonas=resumen.zonas,
            version_esquema=resumen.version_esquema,
            version_bd=resumen.version_bd,
        )
    )
    if resumen.poligonos_reparados:
        nombres = SEPARADOR_NOMBRES.join(resumen.poligonos_reparados)
        print(PLANTILLA_REPARADAS.format(zonas=nombres))


def servir(config: Configuracion, ciclos: int | None, construir: ConstruirServicio) -> int:
    exigir_modo_vivo(config)
    servicio = construir(config, None)
    informar_preparacion(servicio.arrancar())
    try:
        servicio.servir(ciclos)
    except KeyboardInterrupt:
        print(MENSAJE_INTERRUPCION)
    return SALIDA_OK


def revisar(config: Configuracion, construir: ConstruirServicio) -> int:
    servicio = construir(config, None)
    informar_preparacion(servicio.arrancar())
    resultado = servicio.ciclo()
    if resultado.sin_dato:
        print(PLANTILLA_SIN_DATO.format(hora=resultado.hora_objetivo), file=sys.stderr)
        return SALIDA_SIN_DATO
    if not resultado.avisos:
        print(PLANTILLA_SIN_AVISOS.format(hora=resultado.hora_objetivo))
    return SALIDA_OK


def repetir(
    config: Configuracion, desde: datetime, hasta: datetime, construir: ConstruirServicio
) -> int:
    """Siempre usa la fuente y la base de repetición, sea cual sea `MODO`."""
    en_repeticion = dataclasses.replace(config, modo=Modo.REPETICION)
    reiniciar_bd_repeticion(en_repeticion)
    zona = config.zona_horaria
    horas = [hora.replace(tzinfo=zona) for hora in horas_del_rango(desde, hasta)]
    reloj = RelojConmutable(horas[0])
    servicio = construir(en_repeticion, reloj)
    informar_preparacion(servicio.arrancar())
    resultados = []
    for hora in horas:
        reloj.fijar(hora)
        resultados.append(servicio.ciclo())
    print(resumir_repeticion(resultados))
    return SALIDA_OK


def _verificar_rango(argumentos: argparse.Namespace) -> None:
    if argumentos.comando == COMANDO_REPETIR and argumentos.desde > argumentos.hasta:
        raise ConfiguracionInvalida(MENSAJE_RANGO_INVERTIDO)


def _ejecutar(argumentos: argparse.Namespace, config: Configuracion, construir: ConstruirServicio) -> int:
    configurar_logging(config)
    if argumentos.comando == COMANDO_SERVIR:
        return servir(config, argumentos.ciclos, construir)
    if argumentos.comando == COMANDO_REVISAR:
        return revisar(config, construir)
    return repetir(config, argumentos.desde, argumentos.hasta, construir)


def _en_una_linea(error: Exception) -> str:
    return PLANTILLA_ERROR.format(motivo=" ".join(str(error).split()))


def main(argumentos: Sequence[str] | None = None, construir: ConstruirServicio = construir_servicio) -> int:
    parser = _armar_parser()
    leidos = parser.parse_args(argumentos)
    try:
        _verificar_rango(leidos)
        entorno = leer_entorno(RAIZ_REPOSITORIO / RUTA_ENV)
        config = cargar_configuracion(entorno, RAIZ_REPOSITORIO)
        return _ejecutar(leidos, config, construir)
    except (ConfiguracionInvalida, ReferenciaInvalida) as error:
        print(_en_una_linea(error), file=sys.stderr)
        return SALIDA_INVALIDA
    except (sqlite3.Error, OSError) as error:
        print(_en_una_linea(error), file=sys.stderr)
        return SALIDA_ERROR_OPERACION


if __name__ == "__main__":
    sys.exit(main())
