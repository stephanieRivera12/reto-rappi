from datetime import date, datetime, timedelta

from agente_telegram.aplicacion.notificador_agente import DependenciasAgente, NotificadorAgente
from agente_telegram.aplicacion.resumir_dia import DependenciasResumen, ResumirDia
from agente_telegram.dominio.cifras import cifras_resumen
from agente_telegram.dominio.impacto import impacto_del_dia
from agente_telegram.dominio.plantilla import mensaje_resumen, plantilla_resumen
from agente_telegram.dominio.tipos import (
    AlertaDelDia,
    EnvioCanal,
    NombreModelo,
    OrigenTexto,
    Redaccion,
    RealDeHora,
    TextoMensaje,
    TipoEnvio,
    TipoSolicitud,
)
from dobles_agente import (
    AlertasDelDiaFijas,
    AlucinacionesEnLista,
    BitacoraEnLista,
    CanalEspia,
    CanalQueFalla,
    CanalQueFallaAntesDeFuncionar,
    ImpactoRealFijo,
    MemoriaEnLista,
    RedactorGuionado,
    ReferenciaFija,
    RelojFijoAgente,
    SimilaresFijos,
)
from fabrica_avisos_agente import CORTE_SATURACION, SANTIAGO, referencia_agente
from motor_alertas.dominio.tipos import MmPorHora, Modo, NivelRiesgo, Ratio

HOY = date(2026, 3, 12)
HORA_RESUMEN = 21
HORA_ALERTA = datetime(2026, 3, 12, 19, 0)
FRECUENCIA = timedelta(minutes=60)
VENTANA = timedelta(minutes=90)
MODELO = NombreModelo("modelo-prueba")
ALERTA = AlertaDelDia(SANTIAGO, HORA_ALERTA, NivelRiesgo.ALTO, MmPorHora(7.2), Ratio(1.9))
REAL_CON_RATIO = {(SANTIAGO, HORA_ALERTA): RealDeHora(MmPorHora(6.8), Ratio(2.1))}
REAL_EN_VIVO = {(SANTIAGO, HORA_ALERTA): RealDeHora(MmPorHora(6.8), None)}


def redaccion(texto: str) -> Redaccion:
    return Redaccion(TextoMensaje(texto), MODELO, 100, 40)


class Escenario:
    def __init__(
        self, hora=22, alertas=(ALERTA,), reales=REAL_CON_RATIO, modo=Modo.REPETICION,
        canal=None, memoria=None, guion=lambda valido: [redaccion(valido)],
    ):
        self.canal = canal or CanalEspia()
        self.memoria = memoria or MemoriaEnLista()
        self.bitacora = BitacoraEnLista()
        self.alertas = AlertasDelDiaFijas(alertas)
        self.reales = ImpactoRealFijo(reales)
        self.impacto = impacto_del_dia(HOY, alertas, reales, CORTE_SATURACION)
        self.modo = modo
        self.redactor = RedactorGuionado(guion(self.valido()))
        reloj = RelojFijoAgente(datetime(2026, 3, 12, hora, 0))
        notificador = NotificadorAgente(
            DependenciasAgente(
                redactor=self.redactor, canal=self.canal, alucinaciones=AlucinacionesEnLista(),
                memoria=self.memoria, similares=SimilaresFijos(), bitacora=self.bitacora,
                reloj=reloj, ventana=VENTANA, frecuencia=FRECUENCIA,
            )
        )
        self.resumir = ResumirDia(
            DependenciasResumen(
                notificador=notificador, alertas=self.alertas, reales=self.reales,
                referencia=ReferenciaFija(referencia_agente()), memoria=self.memoria,
                canal=self.canal, bitacora=self.bitacora, reloj=reloj,
                modo=modo, hora_resumen=HORA_RESUMEN,
            )
        )

    def valido(self) -> str:
        return " ".join(c.texto for c in cifras_resumen(self.impacto))

    def mensaje(self) -> TextoMensaje:
        """Lo que se publica cuando el LLM escribe un balance válido."""
        return mensaje_resumen(self.impacto, self.valido())


def test_si_toca_antes_de_la_hora_no_envia():
    e = Escenario(hora=HORA_RESUMEN - 1)
    e.resumir.si_toca()
    assert e.canal.publicados == []
    assert e.memoria.envios == []


def test_si_toca_despues_de_la_hora_envia_una_vez():
    e = Escenario(guion=lambda v: [redaccion(v), redaccion(v)])
    e.resumir.si_toca()
    e.resumir.si_toca()
    assert e.canal.publicados == [e.mensaje()]
    assert len(e.memoria.envios) == 1


def test_resumen_publicado_se_anota_como_resumen_del_dia():
    e = Escenario()
    e.resumir.si_toca()
    envio = e.memoria.envios[0]
    assert envio == EnvioCanal(
        tipo=TipoEnvio.RESUMEN, zona=None, nivel=None, pago_a=None, fecha_resumen=HOY,
        origen=OrigenTexto.LLM, id_mensaje="m1", publicado_en=datetime(2026, 3, 12, 22, 0),
    )
    assert e.bitacora.nombres() == ["resumen_enviado"]
    assert e.alertas.fechas == [HOY]
    assert e.reales.zonas == [(SANTIAGO,)]


def test_resumen_ya_enviado_no_se_repite():
    previo = EnvioCanal(
        TipoEnvio.RESUMEN, None, None, None, HOY, OrigenTexto.LLM, None,
        datetime(2026, 3, 12, 21, 5),
    )
    e = Escenario(memoria=MemoriaEnLista((previo,)))
    e.resumir.si_toca()
    assert e.resumir.enviar(HOY) is False
    assert e.canal.publicados == []
    assert e.redactor.solicitudes == []


def test_enviar_dice_si_publico_el_resumen():
    e = Escenario()
    assert e.resumir.enviar(HOY) is True
    assert e.resumir.enviar(HOY) is False


def test_resumen_sin_alertas_envia_sin_alertas():
    e = Escenario(alertas=(), reales={})
    e.resumir.si_toca()
    solicitud = e.redactor.solicitudes[0]
    assert e.canal.publicados == [e.mensaje()]
    assert e.valido() == "12/03 0 0"
    assert solicitud.datos["por_hora"] == []
    assert solicitud.datos["totales"]["alertas"] == "0"


def test_el_llm_escribe_solo_el_balance_y_el_codigo_arma_el_resto():
    balance = "Ninguna alerta fue falso positivo. Mantén la calibración."
    e = Escenario(guion=lambda _v: [redaccion(balance)])
    e.resumir.si_toca()
    lineas = e.canal.publicados[0].splitlines()
    assert lineas[:5] == [
        "📊 RESUMEN DIARIO | MONTERREY",
        "12/03 · 1 alerta · 1 saturación · 1 acierto · 0 falsos positivos",
        "",
        "🔎 BALANCE DEL DÍA",
        balance,
    ]
    assert "📈 PROYECTADO VS. REAL" in lineas
    assert e.memoria.envios[0].origen is OrigenTexto.LLM


def test_resumen_pide_tipo_resumen_con_las_cifras_del_dia():
    e = Escenario()
    e.resumir.si_toca()
    solicitud = e.redactor.solicitudes[0]
    assert solicitud.tipo is TipoSolicitud.RESUMEN
    assert solicitud.cifras == cifras_resumen(e.impacto)
    assert solicitud.datos["tipo"] == "resumen"


def test_resumen_que_falla_al_publicar_no_queda_anotado():
    e = Escenario(canal=CanalQueFalla())
    e.resumir.si_toca()
    assert e.memoria.envios == []
    assert e.bitacora.nombres() == ["resumen_fallido"]
    assert e.bitacora.eventos[0].detalle == {"fecha": "2026-03-12", "error": "PublicacionFallida"}
    assert not e.memoria.resumen_enviado(HOY)


def test_resumen_que_fallo_se_reintenta_en_el_siguiente_ciclo():
    e = Escenario(
        canal=CanalQueFallaAntesDeFuncionar(fallos=1),
        guion=lambda v: [redaccion(v), redaccion(v)],
    )
    e.resumir.si_toca()
    assert e.memoria.envios == []
    assert e.bitacora.nombres() == ["resumen_fallido"]

    e.resumir.si_toca()
    e.resumir.si_toca()

    assert e.canal.publicados == [e.mensaje()]
    assert len(e.memoria.envios) == 1
    assert e.bitacora.nombres() == ["resumen_fallido", "resumen_enviado"]


def test_resumen_con_llm_inventado_publica_plantilla():
    e = Escenario(guion=lambda v: [redaccion("Saturaron 99")] * 2)
    e.resumir.si_toca()
    assert e.canal.publicados == [plantilla_resumen(e.impacto)]
    assert e.memoria.envios[0].origen is OrigenTexto.PLANTILLA_ALUCINACION


def test_dia_en_vivo_datos_plantilla_y_cifras_coinciden():
    e = Escenario(reales=REAL_EN_VIVO, modo=Modo.VIVO)
    e.resumir.si_toca()
    solicitud = e.redactor.solicitudes[0]
    assert solicitud.datos["totales"]["saturaron"] is None
    assert all(c.etiqueta != "saturaron" for c in solicitud.cifras)
    assert "aturaci" not in plantilla_resumen(e.impacto)
    assert e.canal.publicados == [e.mensaje()]
    assert e.memoria.envios[0].origen is OrigenTexto.LLM


def test_repeticion_sin_ratio_real_datos_plantilla_y_cifras_coinciden():
    e = Escenario(reales=REAL_EN_VIVO, modo=Modo.REPETICION)
    e.resumir.si_toca()
    solicitud = e.redactor.solicitudes[0]
    assert solicitud.datos["modo"] == "repeticion"
    assert solicitud.datos["totales"]["saturaron"] is None
    assert solicitud.datos["por_hora"][0]["ratio_real"] is None
    assert all(c.etiqueta != "saturaron" for c in solicitud.cifras)
    assert "aturaron" not in plantilla_resumen(e.impacto)
    assert e.memoria.envios[0].origen is OrigenTexto.LLM
