"""`NotificadorAgente`: implementa el `Notificador` del Módulo 2 con redacción del LLM (spec §6.4)."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from agente_telegram.dominio.cifras import cifras_accion
from agente_telegram.dominio.datos_llm import datos_alerta
from agente_telegram.dominio.memoria import filtrar_por_memoria
from agente_telegram.dominio.plantilla import accion_respaldo, mensaje_alerta
from agente_telegram.dominio.tipos import (
    Alucinacion,
    ContextoGrupo,
    EnvioCanal,
    EventoAgente,
    IdMensajeCanal,
    NombreModelo,
    OrigenTexto,
    Redaccion,
    RespaldoRedaccion,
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
from motor_alertas.dominio.proyeccion import hora_objetivo
from motor_alertas.dominio.tipos import Aviso, AvisoPendiente, GrupoAvisos, NombreZona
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
    frecuencia: timedelta  # entre revisiones: da la hora de la próxima evaluación


@dataclass(frozen=True, slots=True)
class _Consumo:
    """Lo gastado en el LLM por un mensaje: todos los borradores, también los rechazados."""

    modelo: NombreModelo | None
    tokens_entrada: int
    tokens_salida: int

    def con(self, redaccion: Redaccion) -> "_Consumo":
        return _Consumo(
            redaccion.modelo,
            self.tokens_entrada + redaccion.tokens_entrada,
            self.tokens_salida + redaccion.tokens_salida,
        )


SIN_CONSUMO = _Consumo(None, 0, 0)


@dataclass(frozen=True, slots=True)
class _Redactado:
    texto: TextoMensaje
    origen: OrigenTexto
    consumo: _Consumo


@dataclass(frozen=True, slots=True)
class _Borrador:
    redaccion: Redaccion
    verificacion: ResultadoVerificacion


@dataclass(frozen=True, slots=True)
class _Publicacion:
    origen: OrigenTexto
    id_mensaje: IdMensajeCanal
    publicado_en: datetime


class NotificadorAgente:
    def __init__(self, dependencias: DependenciasAgente) -> None:
        self._d = dependencias

    def enviar(self, grupo: GrupoAvisos) -> None:
        pendientes = self._sin_repetidos(grupo)
        if not pendientes.avisos:
            self._anotar_evento(EVENTO_SILENCIADO, {"zonas": list(_zonas(grupo.avisos))})
            return
        contexto = self._contexto(pendientes)
        respaldo = RespaldoRedaccion(
            TextoMensaje(accion_respaldo(pendientes)), pendientes.revision_en, _zonas(pendientes.avisos)
        )
        redactado = self._redactar(_solicitud(pendientes, contexto), respaldo)
        proxima = pendientes.revision_en + self._d.frecuencia
        id_mensaje = self._publicar(mensaje_alerta(pendientes, redactado.texto, proxima))
        self._d.memoria.anotar(self._envios(pendientes, redactado.origen, id_mensaje))
        self._anotar_enviado(pendientes, redactado, id_mensaje)

    def redactar_verificado(
        self, solicitud: SolicitudRedaccion, respaldo: RespaldoRedaccion
    ) -> tuple[TextoMensaje, OrigenTexto]:
        """Texto del LLM verificado o, si no se puede, la plantilla; con su origen."""
        redactado = self._redactar(solicitud, respaldo)
        return redactado.texto, redactado.origen

    def _redactar(self, solicitud: SolicitudRedaccion, respaldo: RespaldoRedaccion) -> _Redactado:
        return self._intentar(solicitud, respaldo, _Intento(1, SIN_CONSUMO))

    def _intentar(
        self, solicitud: SolicitudRedaccion, respaldo: RespaldoRedaccion, intento: "_Intento"
    ) -> _Redactado:
        try:
            redaccion = self._d.redactor.redactar(solicitud)
        except RedaccionFallida as error:
            return self._fallo_llm(respaldo, intento.consumo, error)
        consumo = intento.consumo.con(redaccion)
        verificacion = verificar(redaccion.texto, solicitud.cifras)
        if verificacion.valido:
            return _Redactado(redaccion.texto, intento.origen_valido(), consumo)
        self._registrar_alucinacion(_Borrador(redaccion, verificacion), respaldo, intento.numero)
        if intento.numero > REINTENTOS_POR_ALUCINACION:
            return _Redactado(respaldo.plantilla_texto, OrigenTexto.PLANTILLA_ALUCINACION, consumo)
        corregida = solicitud_corregida(solicitud, verificacion)
        return self._intentar(corregida, respaldo, _Intento(intento.numero + 1, consumo))

    def _fallo_llm(
        self, respaldo: RespaldoRedaccion, consumo: _Consumo, error: RedaccionFallida
    ) -> _Redactado:
        self._anotar_evento(
            EVENTO_FALLO_LLM, {"zonas": list(respaldo.zonas), "error": type(error).__name__}
        )
        return _Redactado(respaldo.plantilla_texto, OrigenTexto.PLANTILLA_FALLO_LLM, consumo)

    def _registrar_alucinacion(
        self, borrador: _Borrador, respaldo: RespaldoRedaccion, intento: int
    ) -> None:
        redaccion, verificacion = borrador.redaccion, borrador.verificacion
        self._d.alucinaciones.guardar(
            Alucinacion(
                respaldo.revision_en, respaldo.zonas, redaccion.modelo, intento,
                redaccion.texto, verificacion, self._d.reloj.ahora(),
            )
        )
        self._anotar_evento(
            EVENTO_ALUCINACION,
            {
                "zonas": list(respaldo.zonas),
                "intento": intento,
                "faltan": [c.texto for c in verificacion.faltantes],
                "sobran": list(verificacion.inventadas),
            },
        )

    def _sin_repetidos(self, grupo: GrupoAvisos) -> GrupoAvisos:
        previos = self._d.memoria.recientes(self._d.reloj.ahora() - self._d.ventana)
        return filtrar_por_memoria(grupo, previos)

    def _contexto(self, grupo: GrupoAvisos) -> ContextoGrupo:
        hora = hora_objetivo(grupo.revision_en)
        return ContextoGrupo(
            eventos={
                p.aviso.zona: self._d.similares.similares(p.aviso.zona, hora, p.aviso.mm)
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
        publicacion = _Publicacion(origen, id_mensaje, self._d.reloj.ahora())
        return tuple(_envio(p.aviso, publicacion) for p in grupo.avisos)

    def _anotar_enviado(
        self, grupo: GrupoAvisos, redactado: _Redactado, id_mensaje: IdMensajeCanal
    ) -> None:
        consumo = redactado.consumo
        self._anotar_evento(
            EVENTO_ENVIADO,
            {
                "zonas": list(_zonas(grupo.avisos)),
                "origen_texto": redactado.origen.value,
                "modelo": consumo.modelo,
                "tokens_entrada": consumo.tokens_entrada,
                "tokens_salida": consumo.tokens_salida,
                "id_mensaje_canal": id_mensaje,
            },
        )

    def _anotar_evento(self, nombre: str, detalle: dict[str, object]) -> None:
        self._d.bitacora.anotar(EventoAgente(nombre, self._d.reloj.ahora(), detalle))


@dataclass(frozen=True, slots=True)
class _Intento:
    numero: int
    consumo: _Consumo

    def origen_valido(self) -> OrigenTexto:
        return OrigenTexto.LLM if self.numero == 1 else OrigenTexto.LLM_CORREGIDO


def _solicitud(grupo: GrupoAvisos, contexto: ContextoGrupo) -> SolicitudRedaccion:
    return SolicitudRedaccion(
        TipoSolicitud.ALERTA, datos_alerta(grupo, contexto), cifras_accion(grupo, contexto)
    )


def _zonas(avisos: tuple[AvisoPendiente, ...]) -> tuple[NombreZona, ...]:
    return tuple(dict.fromkeys(p.aviso.zona for p in avisos))


def _envio(aviso: Aviso, publicacion: _Publicacion) -> EnvioCanal:
    return EnvioCanal(
        tipo=TipoEnvio(aviso.tipo.value),
        zona=aviso.zona,
        nivel=aviso.nivel,
        pago_a=aviso.pago_a,
        fecha_resumen=None,
        origen=publicacion.origen,
        id_mensaje=publicacion.id_mensaje,
        publicado_en=publicacion.publicado_en,
    )
