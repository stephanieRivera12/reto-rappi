"""`ResumirDia`: resumen diario de proyectado contra real, una vez al día (spec §6.9)."""

from dataclasses import dataclass
from datetime import date

from agente_telegram.aplicacion.notificador_agente import NotificadorAgente
from agente_telegram.dominio.cifras import cifras_resumen
from agente_telegram.dominio.datos_llm import datos_resumen
from agente_telegram.dominio.impacto import impacto_del_dia
from agente_telegram.dominio.plantilla import balance_respaldo, mensaje_resumen
from agente_telegram.dominio.tipos import (
    EnvioCanal,
    EventoAgente,
    IdMensajeCanal,
    ImpactoDia,
    OrigenTexto,
    RespaldoRedaccion,
    SolicitudRedaccion,
    TextoMensaje,
    TipoEnvio,
    TipoSolicitud,
)
from agente_telegram.puertos import (
    BitacoraAgente,
    CanalMensajeria,
    FuenteAlertasDelDia,
    FuenteImpactoReal,
    MemoriaEnvios,
    PublicacionFallida,
)
from motor_alertas.dominio.tipos import Modo, NombreZona
from motor_alertas.puertos import RepositorioReferencia, Reloj

EVENTO_RESUMEN_ENVIADO = "resumen_enviado"
EVENTO_RESUMEN_FALLIDO = "resumen_fallido"


@dataclass(frozen=True, slots=True)
class DependenciasResumen:
    notificador: NotificadorAgente
    alertas: FuenteAlertasDelDia
    reales: FuenteImpactoReal
    referencia: RepositorioReferencia
    memoria: MemoriaEnvios
    canal: CanalMensajeria
    bitacora: BitacoraAgente
    reloj: Reloj
    modo: Modo
    hora_resumen: int


class ResumirDia:
    def __init__(self, dependencias: DependenciasResumen) -> None:
        self._d = dependencias

    def si_toca(self) -> None:
        """Hook de fin de ciclo: pasada la hora, envía el de hoy; un fallo del canal se reintenta luego.

        Cada reintento vuelve a redactar con el LLM mientras Telegram siga caído (aceptado, YAGNI).
        """
        ahora = self._d.reloj.ahora()
        if ahora.hour < self._d.hora_resumen:
            return
        hoy = ahora.date()
        try:
            self.enviar(hoy)
        except PublicacionFallida as error:
            detalle = {"fecha": hoy.isoformat(), "error": type(error).__name__}
            self._anotar_evento(EVENTO_RESUMEN_FALLIDO, detalle)

    def enviar(self, fecha: date) -> bool:
        """True si lo publicó; False si ya se había enviado.

        Lanza `PublicacionFallida` sin anotar nada, para reintentar en el siguiente ciclo."""
        if self._d.memoria.resumen_enviado(fecha):
            return False
        impacto = self._impacto(fecha)
        texto, origen = self._redactar(impacto)
        id_mensaje = self._d.canal.publicar(texto)
        self._d.memoria.anotar((self._envio(fecha, origen, id_mensaje),))
        self._anotar_evento(
            EVENTO_RESUMEN_ENVIADO,
            {"fecha": fecha.isoformat(), "origen_texto": origen.value, "id_mensaje_canal": id_mensaje},
        )
        return True

    def _impacto(self, fecha: date) -> ImpactoDia:
        alertas = self._d.alertas.del_dia(fecha)
        zonas = tuple(dict.fromkeys(a.zona for a in alertas))
        reales = self._d.reales.reales(fecha, zonas)
        corte = self._d.referencia.leer().parametros.corte_saturacion
        return impacto_del_dia(fecha, alertas, reales, corte)

    def _redactar(self, impacto: ImpactoDia) -> tuple[TextoMensaje, OrigenTexto]:
        """El LLM escribe el balance; el código arma alrededor los totales y el detalle por hora."""
        solicitud = SolicitudRedaccion(
            TipoSolicitud.RESUMEN, datos_resumen(impacto, self._d.modo), cifras_resumen(impacto)
        )
        zonas: tuple[NombreZona, ...] = tuple(dict.fromkeys(i.alerta.zona for i in impacto.impactos))
        respaldo = RespaldoRedaccion(TextoMensaje(balance_respaldo(impacto)), self._d.reloj.ahora(), zonas)
        balance, origen = self._d.notificador.redactar_verificado(solicitud, respaldo)
        return mensaje_resumen(impacto, balance), origen

    def _envio(self, fecha: date, origen: OrigenTexto, id_mensaje: IdMensajeCanal) -> EnvioCanal:
        return EnvioCanal(
            tipo=TipoEnvio.RESUMEN, zona=None, nivel=None, pago_a=None, fecha_resumen=fecha,
            origen=origen, id_mensaje=id_mensaje, publicado_en=self._d.reloj.ahora(),
        )

    def _anotar_evento(self, nombre: str, detalle: dict[str, object]) -> None:
        self._d.bitacora.anotar(EventoAgente(nombre, self._d.reloj.ahora(), detalle))
