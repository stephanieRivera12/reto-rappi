from datetime import datetime, timedelta

import pytest

from agente_telegram.aplicacion.notificador_agente import (
    REINTENTOS_POR_ALUCINACION,
    DependenciasAgente,
    NotificadorAgente,
)
from agente_telegram.dominio.cifras import cifras_accion, cifras_esperadas
from agente_telegram.dominio.datos_llm import datos_alerta
from agente_telegram.dominio.plantilla import mensaje_alerta, plantilla
from agente_telegram.dominio.tipos import (
    ContextoGrupo,
    EnvioCanal,
    EventosSimilares,
    NombreModelo,
    OrigenTexto,
    Redaccion,
    RespaldoRedaccion,
    SolicitudRedaccion,
    TextoMensaje,
    TipoEnvio,
    TipoSolicitud,
)
from agente_telegram.puertos import RedaccionFallida
from dobles_agente import (
    AlucinacionesEnLista,
    BitacoraEnLista,
    CanalEspia,
    CanalQueFalla,
    MemoriaEnLista,
    RedactorGuionado,
    RelojFijoAgente,
    SimilaresFijos,
)
from fabrica_avisos_agente import REVISION, aviso, grupo
from motor_alertas.dominio.tipos import NivelRiesgo, Ratio, TipoAviso
from motor_alertas.puertos import NotificacionFallida

AHORA = datetime(2026, 3, 12, 17, 5)
VENTANA = timedelta(minutes=90)
FRECUENCIA = timedelta(minutes=60)
PROXIMA = REVISION + FRECUENCIA
MODELO = NombreModelo("modelo-prueba")
SIMILARES_SANTIAGO = EventosSimilares(8, 6, Ratio(2.0))


def redaccion(texto: str) -> Redaccion:
    return Redaccion(TextoMensaje(texto), MODELO, 100, 40)


def texto_valido(g, contexto) -> str:
    return " ".join(c.texto for c in cifras_accion(g, contexto))


TEXTO_INVENTADO = "Sube a 999 MXN ya"
SIMILARES = {"Santiago": SIMILARES_SANTIAGO}


class Escenario:
    """`guion` recibe el texto válido para el grupo y devuelve las respuestas del redactor."""

    def __init__(self, guion=lambda valido: [], canal=None, previos=(), g=None):
        self.grupo = g or grupo(aviso())
        zonas = {p.aviso.zona for p in self.grupo.avisos}
        self.contexto = ContextoGrupo(eventos={z: SIMILARES.get(z) for z in zonas})
        self.redactor = RedactorGuionado(guion(self.valido()))
        self.canal = canal or CanalEspia()
        self.alucinaciones = AlucinacionesEnLista()
        self.memoria = MemoriaEnLista(previos)
        self.bitacora = BitacoraEnLista()
        self.similares = SimilaresFijos(SIMILARES)
        self.notificador = NotificadorAgente(
            DependenciasAgente(
                redactor=self.redactor,
                canal=self.canal,
                alucinaciones=self.alucinaciones,
                memoria=self.memoria,
                similares=self.similares,
                bitacora=self.bitacora,
                reloj=RelojFijoAgente(AHORA),
                ventana=VENTANA,
                frecuencia=FRECUENCIA,
            )
        )

    def valido(self) -> str:
        return texto_valido(self.grupo, self.contexto)

    def plantilla(self) -> str:
        return plantilla(self.grupo, PROXIMA)

    def con_accion(self, accion: str) -> TextoMensaje:
        return mensaje_alerta(self.grupo, accion, PROXIMA)

    def enviar(self) -> None:
        self.notificador.enviar(self.grupo)

    def origen_anotado(self) -> OrigenTexto:
        return self.memoria.envios[-1].origen


def test_llm_valido_publica_el_texto_del_llm():
    e = Escenario(lambda v: [redaccion(v)])
    e.enviar()
    assert e.canal.publicados == [e.con_accion(e.valido())]
    assert e.alucinaciones.guardadas == []
    assert e.origen_anotado() is OrigenTexto.LLM
    assert e.bitacora.nombres() == ["enviado"]


def test_la_accion_del_llm_va_dentro_del_mensaje_armado_por_el_codigo():
    e = Escenario(lambda v: [redaccion("1. Ajusta Santiago antes de las 19:30.")])
    e.enviar()
    publicado = e.canal.publicados[0]
    assert "🟠 ALTO — 1 zona" in publicado
    assert "📌 ACCIÓN DE OPERACIONES\n1. Ajusta Santiago antes de las 19:30." in publicado
    assert publicado.endswith("Próxima evaluación 18:00")


def test_la_accion_del_llm_no_puede_abrir_un_bloque_monoespaciado():
    e = Escenario(lambda v: [redaccion("```\n1. Ajusta Santiago.\n```")])
    e.enviar()
    assert "📌 ACCIÓN DE OPERACIONES\n1. Ajusta Santiago." in e.canal.publicados[0]
    assert e.canal.publicados[0].count("```") == 2


def test_alucina_y_corrige_publica_llm_corregido():
    e = Escenario(lambda v: [redaccion(TEXTO_INVENTADO), redaccion(v)])
    e.enviar()
    assert [a.intento for a in e.alucinaciones.guardadas] == [1]
    assert e.redactor.solicitudes[0].correccion is None
    assert e.redactor.solicitudes[1].correccion is not None
    assert e.canal.publicados == [e.con_accion(e.valido())]
    assert e.origen_anotado() is OrigenTexto.LLM_CORREGIDO
    assert e.bitacora.nombres() == ["alucinacion", "enviado"]


def test_alucina_dos_veces_publica_plantilla():
    e = Escenario(lambda v: [redaccion(TEXTO_INVENTADO)] * (1 + REINTENTOS_POR_ALUCINACION))
    e.enviar()
    assert [a.intento for a in e.alucinaciones.guardadas] == [1, 2]
    assert e.redactor.solicitudes[1].correccion is not None
    assert e.canal.publicados == [TextoMensaje(e.plantilla())]
    assert e.origen_anotado() is OrigenTexto.PLANTILLA_ALUCINACION
    assert e.bitacora.nombres() == ["alucinacion", "alucinacion", "enviado"]


def test_alucina_y_el_reintento_falla_publica_plantilla():
    e = Escenario(lambda v: [redaccion(TEXTO_INVENTADO), RedaccionFallida("cuota")])
    e.enviar()
    assert [a.intento for a in e.alucinaciones.guardadas] == [1]
    assert e.canal.publicados == [TextoMensaje(e.plantilla())]
    assert e.origen_anotado() is OrigenTexto.PLANTILLA_FALLO_LLM
    assert e.bitacora.nombres() == ["alucinacion", "fallo_llm", "enviado"]


def test_llm_falla_publica_plantilla_sin_alucinacion():
    e = Escenario(lambda v: [RedaccionFallida("tiempo")])
    e.enviar()
    assert e.alucinaciones.guardadas == []
    assert e.canal.publicados == [TextoMensaje(e.plantilla())]
    assert e.origen_anotado() is OrigenTexto.PLANTILLA_FALLO_LLM
    assert e.bitacora.nombres() == ["fallo_llm", "enviado"]


def test_alucinacion_guarda_texto_modelo_y_zonas():
    e = Escenario(lambda v: [redaccion(TEXTO_INVENTADO), redaccion(v)])
    e.enviar()
    guardada = e.alucinaciones.guardadas[0]
    assert guardada.texto_llm == TEXTO_INVENTADO
    assert guardada.modelo == MODELO
    assert guardada.zonas == ("Santiago",)
    assert guardada.revision_en == REVISION
    assert guardada.creada_en == AHORA
    assert "999" in guardada.verificacion.inventadas


def test_canal_falla_lanza_notificacion_fallida_y_no_anota_memoria():
    e = Escenario(lambda v: [redaccion(v)], canal=CanalQueFalla())
    with pytest.raises(NotificacionFallida):
        e.enviar()
    assert e.memoria.envios == []
    assert "enviado" not in e.bitacora.nombres()


def test_todo_silenciado_no_publica_y_registra_silenciado():
    previo = EnvioCanal(
        TipoEnvio.SUBE, "Santiago", NivelRiesgo.ALTO, 78.0, None,
        OrigenTexto.LLM, None, AHORA - timedelta(minutes=30),
    )
    e = Escenario(previos=(previo,), g=grupo(aviso(tipo=TipoAviso.SUBE)))
    e.enviar()
    assert e.canal.publicados == []
    assert e.redactor.solicitudes == []
    assert e.bitacora.nombres() == ["silenciado"]
    assert e.memoria.desde == [AHORA - VENTANA]


def test_anota_un_envio_por_bloque_publicado():
    g = grupo(aviso(), aviso(zona="Otra", tipo=TipoAviso.ESCALA, nivel=NivelRiesgo.CRITICO, pago_a=90))
    e = Escenario(lambda v: [redaccion(v)], g=g)
    e.enviar()
    assert [(x.tipo, x.zona, x.nivel, x.pago_a) for x in e.memoria.envios] == [
        (TipoEnvio.ABRE, "Santiago", NivelRiesgo.ALTO, 78.0),
        (TipoEnvio.ESCALA, "Otra", NivelRiesgo.CRITICO, 90.0),
    ]
    assert all(
        x.id_mensaje == "m1" and x.publicado_en == AHORA and x.fecha_resumen is None
        for x in e.memoria.envios
    )


def test_alerta_pide_tipo_alerta():
    e = Escenario(lambda v: [redaccion(v)])
    e.enviar()
    assert e.redactor.solicitudes[0].tipo is TipoSolicitud.ALERTA


def test_enviado_registra_origen_modelo_tokens_y_mensaje():
    e = Escenario(lambda v: [redaccion(v)])
    e.enviar()
    detalle = e.bitacora.eventos[-1].detalle
    assert detalle == {
        "zonas": ["Santiago"],
        "origen_texto": "llm",
        "modelo": MODELO,
        "tokens_entrada": 100,
        "tokens_salida": 40,
        "id_mensaje_canal": "m1",
    }


def test_redactar_verificado_es_publico_y_no_depende_del_grupo():
    e = Escenario(lambda v: [redaccion(v)])
    solicitud = SolicitudRedaccion(
        TipoSolicitud.RESUMEN, datos_alerta(e.grupo, e.contexto), cifras_esperadas(e.grupo, e.contexto)
    )
    respaldo = RespaldoRedaccion(TextoMensaje("respaldo"), REVISION, ("Santiago",))
    resultado = e.notificador.redactar_verificado(solicitud, respaldo)
    assert resultado == (TextoMensaje(e.valido()), OrigenTexto.LLM)
    assert e.redactor.solicitudes[0].tipo is TipoSolicitud.RESUMEN


def test_pide_similares_con_la_hora_objetivo_y_la_lluvia_del_aviso():
    e = Escenario(lambda v: [redaccion(v)])
    e.enviar()
    assert e.similares.llamadas == [("Santiago", datetime(2026, 3, 12, 18, 0), 7.2)]


def test_enviado_suma_tokens_de_los_dos_borradores_alucinados():
    e = Escenario(lambda v: [redaccion(TEXTO_INVENTADO)] * 2)
    e.enviar()
    detalle = e.bitacora.eventos[-1].detalle
    assert (detalle["modelo"], detalle["tokens_entrada"], detalle["tokens_salida"]) == (MODELO, 200, 80)


def test_enviado_cuenta_el_borrador_pagado_aunque_el_reintento_falle():
    e = Escenario(lambda v: [redaccion(TEXTO_INVENTADO), RedaccionFallida("cuota")])
    e.enviar()
    detalle = e.bitacora.eventos[-1].detalle
    assert (detalle["modelo"], detalle["tokens_entrada"], detalle["tokens_salida"]) == (MODELO, 100, 40)


def test_enviado_sin_borrador_no_tiene_modelo_y_cuenta_cero_tokens():
    e = Escenario(lambda v: [RedaccionFallida("tiempo")])
    e.enviar()
    detalle = e.bitacora.eventos[-1].detalle
    assert (detalle["modelo"], detalle["tokens_entrada"], detalle["tokens_salida"]) == (None, 0, 0)
    assert detalle["origen_texto"] == "plantilla_fallo_llm"
