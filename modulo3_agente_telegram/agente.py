"""CLI del Módulo 3: `servir`, `revisar`, `repetir`, `resumen` y `probar`.

Los mismos flujos y códigos de salida del Módulo 2, con los avisos redactados por el agente:
0 todo bien; 1 la revisión no tuvo dato, el canal no publicó o `probar` encontró un fallo;
2 configuración o paso 0 inválidos; 3 falló la base de datos o el disco durante la operación.
"""

import argparse
import dataclasses
import sqlite3
import sys
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

# Ejecutado como script (`uv run python modulo3_agente_telegram/agente.py`) solo su carpeta está en
# `sys.path`; el Módulo 2 se usa como librería, igual que en las pruebas (`pythonpath` de pytest).
RUTA_MODULO2 = Path(__file__).resolve().parents[1] / "modulo2_motor_alertas"
sys.path.append(str(RUTA_MODULO2))

import alertas  # noqa: E402
from agente_telegram.adaptadores.configuracion import (  # noqa: E402
    Canal,
    ConfiguracionAgente,
    cargar_configuracion_agente,
)
from agente_telegram.composicion import Agente, configurar_logging_agente, construir_agente  # noqa: E402
from agente_telegram.dominio.tipos import SolicitudRedaccion, TextoMensaje, TipoSolicitud  # noqa: E402
from agente_telegram.puertos import PublicacionFallida, RedaccionFallida  # noqa: E402
from motor_alertas.adaptadores.configuracion import (  # noqa: E402
    FIN_REPETICION,
    FORMATO_FECHA_REPETICION,
    INICIO_REPETICION,
    Configuracion,
    ConfiguracionInvalida,
    cargar_configuracion,
    leer_entorno,
)
from motor_alertas.composicion import RAIZ_REPOSITORIO, Servicio  # noqa: E402
from motor_alertas.dominio.tipos import Modo  # noqa: E402
from motor_alertas.puertos import ReferenciaInvalida, Reloj  # noqa: E402

SALIDA_OK = alertas.SALIDA_OK
SALIDA_FALLO = alertas.SALIDA_SIN_DATO
SALIDA_INVALIDA = alertas.SALIDA_INVALIDA
SALIDA_ERROR_OPERACION = alertas.SALIDA_ERROR_OPERACION
RUTA_ENV_MOTOR = "modulo2_motor_alertas/.env"
RUTA_ENV_AGENTE = "modulo3_agente_telegram/.env"
COMANDO_SERVIR = alertas.COMANDO_SERVIR
COMANDO_REVISAR = alertas.COMANDO_REVISAR
COMANDO_REPETIR = alertas.COMANDO_REPETIR
COMANDO_RESUMEN = "resumen"
COMANDO_PROBAR = "probar"
FORMATO_FECHA_RESUMEN = "%Y-%m-%d"
AYUDA_FECHA_RESUMEN = "AAAA-MM-DD"
PLANTILLA_FECHA_SIN_DATOS = "--fecha {fecha} {motivo} en modo repetición"
MENSAJE_PRUEBA = TextoMensaje("✅ Prueba del agente de alertas Rappi: Telegram conectado")
# Un cierre: la redacción más corta posible con el prompt de alerta.
SOLICITUD_PRUEBA = SolicitudRedaccion(
    TipoSolicitud.ALERTA,
    {
        "tipo": "alerta",
        "bloques": [
            {"zona": "Prueba", "aviso": "cierra", "nivel": "ALTO", "accion": "volver",
             "pago_de": "78", "pago_a": "55"}
        ],
    },
    (),
)
NOMBRE_CANAL = {Canal.TELEGRAM: "Telegram", Canal.CONSOLA: "Consola"}
PLANTILLA_OK = "{servicio}: ok"
PLANTILLA_OK_MODELO = "{servicio}: ok ({modelo})"
PLANTILLA_FALLO = "{servicio}: falló ({motivo})"
NOMBRE_GEMINI = "Gemini"
PLANTILLA_RESUMEN_YA_ENVIADO = "el resumen del {fecha} ya se envió"
PLANTILLA_PENDIENTES = "{n} avisos pendientes de publicar"
ConstruirAgente = Callable[[Configuracion, ConfiguracionAgente, Reloj | None], Agente]


def _fecha_del_argumento(texto: str) -> date:
    try:
        return datetime.strptime(texto, FORMATO_FECHA_RESUMEN).date()
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{texto}' no tiene formato {AYUDA_FECHA_RESUMEN}") from None


def _armar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agente.py")
    comandos = parser.add_subparsers(dest="comando", required=True)
    servir = comandos.add_parser(COMANDO_SERVIR, help="revisa cada FRECUENCIA_MIN minutos")
    servir.add_argument("--ciclos", type=int, default=None, help=alertas.AYUDA_CICLOS)
    comandos.add_parser(COMANDO_REVISAR, help="hace una revisión y termina")
    repetir = comandos.add_parser(COMANDO_REPETIR, help="repite horas de marzo de 2024")
    repetir.add_argument("--desde", type=alertas.hora_del_argumento, required=True, help=alertas.AYUDA_FECHA)
    repetir.add_argument("--hasta", type=alertas.hora_del_argumento, required=True, help=alertas.AYUDA_FECHA)
    resumen = comandos.add_parser(COMANDO_RESUMEN, help="envía el resumen de un día")
    resumen.add_argument("--fecha", type=_fecha_del_argumento, required=True, help=AYUDA_FECHA_RESUMEN)
    comandos.add_parser(COMANDO_PROBAR, help="prueba Telegram y Gemini antes de la demo")
    return parser


@dataclass(frozen=True, slots=True)
class _Fabrica:
    """Las dos configuraciones y cómo armar el agente con ellas."""

    config: Configuracion
    config_agente: ConfiguracionAgente
    construir: ConstruirAgente

    def __call__(self, config: Configuracion, reloj: Reloj | None = None) -> Agente:
        return self.construir(config, self.config_agente, reloj)


def _sin_gancho() -> None:
    """Fin de ciclo que no hace nada."""


@dataclass(slots=True)
class _Recordar:
    """Arma el agente para un flujo del Módulo 2 y lo guarda para usarlo cuando el flujo termina."""

    fabrica: _Fabrica
    ultimo: Agente | None = None

    def servicio(self, config: Configuracion, reloj: Reloj | None = None) -> Servicio:
        """La firma que esperan los flujos del Módulo 2 (`alertas.servir/revisar/repetir`)."""
        self.ultimo = self.fabrica(config, reloj)
        return self.ultimo.servicio

    def servicio_sin_gancho(self, config: Configuracion, reloj: Reloj | None = None) -> Servicio:
        return dataclasses.replace(self.servicio(config, reloj), al_terminar_ciclo=_sin_gancho)


def fechas_del_rango(desde: datetime, hasta: datetime) -> Iterator[date]:
    return (date.fromordinal(dia) for dia in range(desde.toordinal(), hasta.toordinal() + 1))


def repetir(argumentos: argparse.Namespace, fabrica: _Fabrica) -> int:
    """Lo del Módulo 2 y, al final, el resumen de cada fecha del rango (spec §5).

    `alertas.repetir` arma el agente con la configuración de repetición; se guarda para el resumen.
    El servicio va sin el resumen de fin de ciclo: pasada `HORA_RESUMEN` a media repetición mandaría
    uno parcial, y el de la fecha ya no se repetiría al final.
    """
    recordar = _Recordar(fabrica)
    codigo = alertas.repetir(fabrica.config, argumentos.desde, argumentos.hasta, recordar.servicio_sin_gancho)
    resumir = recordar.ultimo.resumir
    for fecha in fechas_del_rango(argumentos.desde, argumentos.hasta):
        resumir.enviar(fecha)
    return codigo


def _avisando_pendientes(flujo: Callable[[alertas.ConstruirServicio], int], fabrica: _Fabrica) -> int:
    """Corre un flujo del Módulo 2 y, si el canal dejó avisos sin publicar, lo dice en stderr.

    El código de salida no cambia: el grupo queda en la bandeja y se reenvía en el siguiente ciclo.
    """
    recordar = _Recordar(fabrica)
    codigo = flujo(recordar.servicio)
    pendientes = sum(len(grupo.avisos) for grupo in recordar.ultimo.pendientes.pendientes())
    if pendientes:
        print(PLANTILLA_PENDIENTES.format(n=pendientes), file=sys.stderr)
    return codigo


def _dia_de(texto: str) -> date:
    return datetime.strptime(texto, FORMATO_FECHA_REPETICION).date()


def _exigir_fecha_con_datos(fecha: date, config: Configuracion) -> None:
    """En repetición solo hay datos del rango de `repetir`; fuera de él se rechaza como en el Módulo 2."""
    inicio, fin = _dia_de(INICIO_REPETICION), _dia_de(FIN_REPETICION)
    if config.modo is Modo.REPETICION and not inicio <= fecha <= fin:
        motivo = alertas.PLANTILLA_FECHA_FUERA.format(inicio=inicio, fin=fin)
        raise ConfiguracionInvalida(PLANTILLA_FECHA_SIN_DATOS.format(fecha=fecha, motivo=motivo))


def resumen(fecha: date, fabrica: _Fabrica) -> int:
    _exigir_fecha_con_datos(fecha, fabrica.config)
    agente = fabrica(fabrica.config)
    alertas.informar_preparacion(agente.servicio.arrancar())
    if not agente.resumir.enviar(fecha):
        print(PLANTILLA_RESUMEN_YA_ENVIADO.format(fecha=fecha.isoformat()))
    return SALIDA_OK


def _probar_canal(agente: Agente, nombre: str) -> bool:
    try:
        agente.canal.publicar(MENSAJE_PRUEBA)
    except PublicacionFallida as error:
        print(PLANTILLA_FALLO.format(servicio=nombre, motivo=error))
        return False
    print(PLANTILLA_OK.format(servicio=nombre))
    return True


def _probar_redactor(agente: Agente) -> bool:
    try:
        redaccion = agente.redactor.redactar(SOLICITUD_PRUEBA)
    except RedaccionFallida as error:
        print(PLANTILLA_FALLO.format(servicio=NOMBRE_GEMINI, motivo=error))
        return False
    print(PLANTILLA_OK_MODELO.format(servicio=NOMBRE_GEMINI, modelo=redaccion.modelo))
    return True


def probar(fabrica: _Fabrica) -> int:
    """Prueba los dos servicios aunque el primero falle; no toca la base."""
    agente = fabrica(fabrica.config)
    resultados = (
        _probar_canal(agente, NOMBRE_CANAL[fabrica.config_agente.canal]),
        _probar_redactor(agente),
    )
    return SALIDA_OK if all(resultados) else SALIDA_FALLO


def _ejecutar(argumentos: argparse.Namespace, fabrica: _Fabrica) -> int:
    config = fabrica.config
    configurar_logging_agente(config)
    comandos = {
        COMANDO_SERVIR: lambda: _avisando_pendientes(
            lambda construir: alertas.servir(config, argumentos.ciclos, construir), fabrica
        ),
        COMANDO_REVISAR: lambda: _avisando_pendientes(lambda construir: alertas.revisar(config, construir), fabrica),
        COMANDO_REPETIR: lambda: repetir(argumentos, fabrica),
        COMANDO_RESUMEN: lambda: resumen(argumentos.fecha, fabrica),
        COMANDO_PROBAR: lambda: probar(fabrica),
    }
    return comandos[argumentos.comando]()


def _entorno() -> dict[str, str]:
    """Los dos `.env`; el del agente pisa al del motor y las variables del proceso ganan a ambos."""
    return {
        **leer_entorno(RAIZ_REPOSITORIO / RUTA_ENV_MOTOR),
        **leer_entorno(RAIZ_REPOSITORIO / RUTA_ENV_AGENTE),
    }


def main(argumentos: Sequence[str] | None = None, construir: ConstruirAgente = construir_agente) -> int:
    leidos = _armar_parser().parse_args(argumentos)
    try:
        alertas.verificar_rango(leidos)
        entorno = _entorno()
        config = cargar_configuracion(entorno, RAIZ_REPOSITORIO)
        fabrica = _Fabrica(config, cargar_configuracion_agente(entorno), construir)
        return _ejecutar(leidos, fabrica)
    except (ConfiguracionInvalida, ReferenciaInvalida) as error:
        print(alertas.en_una_linea(error), file=sys.stderr)
        return SALIDA_INVALIDA
    except PublicacionFallida as error:
        print(alertas.en_una_linea(error), file=sys.stderr)
        return SALIDA_FALLO
    except (sqlite3.Error, OSError) as error:
        print(alertas.en_una_linea(error), file=sys.stderr)
        return SALIDA_ERROR_OPERACION


if __name__ == "__main__":
    sys.exit(main())
