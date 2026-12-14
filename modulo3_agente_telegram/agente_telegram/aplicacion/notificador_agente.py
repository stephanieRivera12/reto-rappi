"""`NotificadorAgente`: implementa el `Notificador` del Módulo 2 con redacción del LLM (spec §6.4)."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from agente_telegram.dominio.cifras import cifras_esperadas
from agente_telegram.dominio.datos_llm import datos_alerta
from agente_telegram.dominio.memoria import filtrar_por_memoria
from agente_telegram.dominio.plantilla import plantilla
from agente_telegram.dominio.tipos import (
    Alucinacion,
    ContextoGrupo,
    EnvioCanal,
    EventoAgente,
    IdMensajeCanal,
    OrigenTexto,
    Redaccion,
    ResultadoVerificacion,
    SolicitudRedaccion,
    TextoMensaje,
    TipoEnvio,
    TipoSolicitud,
)
from agente_telegram.dominio.verificacion import solicitud_corregida, verificar
from agente_telegram.puertos import (
    BitacoraAgente,
    CanalMensajeria,
    FuenteEventosSimilares,
    MemoriaEnvios,
    PublicacionFallida,
    RedaccionFallida,
    RedactorMensaje,
    RepositorioAlucinaciones,
)
from motor_alertas.dominio.tipos import Aviso, GrupoAvisos, NombreZona
from motor_alertas.puertos import NotificacionFallida, Reloj

REINTENTOS_POR_ALUCINACION = 1
EVENTO_SILENCIADO = "silenciado"
EVENTO_FALLO_LLM = "fallo_llm"
EVENTO_ALUCINACION = "alucinacion"
EVENTO_ENVIADO = "enviado"


@dataclass(frozen=True, slots=True)
class DependenciasAgente:
    redactor: RedactorMensaje
    canal: CanalMensajeria
    alucinaciones: RepositorioAlucinaciones
    memoria: MemoriaEnvios
    similares: FuenteEventosSimilares
    bitacora: BitacoraAgente
    reloj: Reloj
    ventana: timedelta


@dataclass(frozen=True, slots=True)
class _Redactado:
    texto: TextoMensaje
    origen: OrigenTexto
    redaccion: Redaccion | None


class NotificadorAgente:
    def __init__(self, dependencias: DependenciasAgente) -> None:
        self._d = dependencias

    def enviar(self, grupo: GrupoAvisos) -> None:
        pendientes = self._sin_repetidos(grupo)
        if not pendientes.avisos:
            self._anotar_evento(EVENTO_SILENCIADO, {"zonas": list(_zonas(grupo.avisos))})
            return
        contexto = self._contexto(pendientes)
        solicitud = SolicitudRedaccion(
            TipoSolicitud.ALERTA, datos_alerta(pendientes, contexto), cifras_esperadas(pendientes, contexto)
        )
        redactado = self._redactar(
            solicitud, plantilla(pendientes, contexto), pendientes.revision_en, _zonas(pendientes.avisos)
        )
        id_mensaje = self._publicar(redactado.texto)
        self._d.memoria.anotar(self._envios(pendientes, redactado.origen, id_mensaje))
        self._anotar_enviado(pendientes, redactado, id_mensaje)

    def redactar_verificado(
        self,
        solicitud: SolicitudRedaccion,
        plantilla_texto: TextoMensaje,
        revision_en: datetime,
        zonas: tuple[NombreZona, ...],
    ) -> tuple[TextoMensaje, OrigenTexto]:
        """Texto del LLM verificado o, si no se puede, la plantilla; con su origen."""
        redactado = self._redactar(solicitud, plantilla_texto, revision_en, zonas)
        return redactado.texto, redactado.origen

    def _redactar(
        self,
        solicitud: SolicitudRedaccion,
        plantilla_texto: TextoMensaje,
        revision_en: datetime,
        zonas: tuple[NombreZona, ...],
    ) -> _Redactado:
        try:
            return self._intentar(solicitud, plantilla_texto, revision_en, zonas, intento=1)
        except RedaccionFallida as error:
            self._anotar_evento(
                EVENTO_FALLO_LLM, {"zonas": list(zonas), "error": type(error).__name__}
            )
            return _Redactado(plantilla_texto, OrigenTexto.PLANTILLA_FALLO_LLM, None)

    def _intentar(
        self,
        solicitud: SolicitudRedaccion,
        plantilla_texto: TextoMensaje,
        revision_en: datetime,
        zonas: tuple[NombreZona, ...],
        intento: int,
    ) -> _Redactado:
        redaccion = self._d.redactor.redactar(solicitud)
        verificacion = verificar(redaccion.texto, solicitud.cifras)
        if verificacion.valido:
            origen = OrigenTexto.LLM if intento == 1 else OrigenTexto.LLM_CORREGIDO
            return _Redactado(redaccion.texto, origen, redaccion)
        self._registrar_alucinacion(redaccion, verificacion, revision_en, zonas, intento)
        if intento > REINTENTOS_POR_ALUCINACION:
            return _Redactado(plantilla_texto, OrigenTexto.PLANTILLA_ALUCINACION, redaccion)
        corregida = solicitud_corregida(solicitud, verificacion)
        return self._intentar(corregida, plantilla_texto, revision_en, zonas, intento + 1)

    def _registrar_alucinacion(
        self,
        redaccion: Redaccion,
        verificacion: ResultadoVerificacion,
        revision_en: datetime,
        zonas: tuple[NombreZona, ...],
        intento: int,
    ) -> None:
        ahora = self._d.reloj.ahora()
        self._d.alucinaciones.guardar(
            Alucinacion(revision_en, zonas, redaccion.modelo, intento, redaccion.texto, verificacion, ahora)
        )
        self._anotar_evento(
            EVENTO_ALUCINACION,
            {
                "zonas": list(zonas),
                "intento": intento,
                "faltan": [c.texto for c in verificacion.faltantes],
                "sobran": list(verificacion.inventadas),
            },
        )

    def _sin_repetidos(self, grupo: GrupoAvisos) -> GrupoAvisos:
        previos = self._d.memoria.recientes(self._d.reloj.ahora() - self._d.ventana)
        return filtrar_por_memoria(grupo, previos)

    def _contexto(self, grupo: GrupoAvisos) -> ContextoGrupo:
        return ContextoGrupo(
            eventos={
                p.aviso.zona: self._d.similares.similares(
                    p.aviso.zona,
                    grupo.revision_en + timedelta(hours=p.aviso.horizonte_h),
                    p.aviso.mm,
                )
                for p in grupo.avisos
            }
        )

    def _publicar(self, texto: TextoMensaje) -> IdMensajeCanal:
        try:
            return self._d.canal.publicar(texto)
        except PublicacionFallida as error:
            raise NotificacionFallida(str(error)) from error

    def _envios(
        self, grupo: GrupoAvisos, origen: OrigenTexto, id_mensaje: IdMensajeCanal
    ) -> tuple[EnvioCanal, ...]:
        publicado_en = self._d.reloj.ahora()
        return tuple(
            _envio(p.aviso, origen, id_mensaje, publicado_en) for p in grupo.avisos
        )

    def _anotar_enviado(self, grupo: GrupoAvisos, redactado: _Redactado, id_mensaje: IdMensajeCanal) -> None:
        redaccion = redactado.redaccion
        self._anotar_evento(
            EVENTO_ENVIADO,
            {
                "zonas": list(_zonas(grupo.avisos)),
                "origen_texto": redactado.origen.value,
                "modelo": redaccion.modelo if redaccion else None,
                "tokens_entrada": redaccion.tokens_entrada if redaccion else None,
                "tokens_salida": redaccion.tokens_salida if redaccion else None,
                "id_mensaje_canal": id_mensaje,
            },
        )

    def _anotar_evento(self, nombre: str, detalle: dict[str, object]) -> None:
        self._d.bitacora.anotar(EventoAgente(nombre, self._d.reloj.ahora(), detalle))


def _zonas(avisos) -> tuple[NombreZona, ...]:
    return tuple(dict.fromkeys(p.aviso.zona for p in avisos))


def _envio(aviso: Aviso, origen: OrigenTexto, id_mensaje: IdMensajeCanal, publicado_en: datetime) -> EnvioCanal:
    return EnvioCanal(
        tipo=TipoEnvio(aviso.tipo.value),
        zona=aviso.zona,
        nivel=aviso.nivel,
        pago_a=aviso.pago_a,
        fecha_resumen=None,
        origen=origen,
        id_mensaje=id_mensaje,
        publicado_en=publicado_en,
    )
