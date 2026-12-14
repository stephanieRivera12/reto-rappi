"""Pruebas del despacho de la bandeja de salida."""

from datetime import datetime, timedelta

from dobles import BandejaEnMemoria, NotificadorEnMemoria, RegistroEnMemoria, RelojFijo

from motor_alertas.aplicacion.despachar_avisos import (
    EVENTO_ENVIADO,
    EVENTO_FALLO_ENVIO,
    DependenciasDespacho,
    DespacharAvisos,
)
from motor_alertas.dominio.tipos import (
    Accion,
    Aviso,
    Decision,
    Mxn,
    NivelRiesgo,
    NombreZona,
    Proyeccion,
    Ratio,
    MmPorHora,
    TipoAviso,
)

AHORA = datetime(2024, 3, 4, 18, 0)
PRIMERA = datetime(2024, 3, 4, 16, 20)
SEGUNDA = PRIMERA + timedelta(hours=1)
ZONA = NombreZona("Santiago")


def _decision_con_aviso() -> Decision:
    aviso = Aviso(
        ZONA, TipoAviso.ABRE, NivelRiesgo.ALTO, None, MmPorHora(10.0), Ratio(2.0),
        Mxn(45.0), Mxn(60.0), (), 1, 30,
    )
    proyeccion = Proyeccion(ZONA, PRIMERA, MmPorHora(10.0), Ratio(2.0), NivelRiesgo.ALTO, Mxn(60.0))
    return Decision(ZONA, Accion.ABRIR, proyeccion, None, aviso, "prueba")


class Escenario:
    def __init__(self, fallos: int = 0, revisiones=(PRIMERA,)) -> None:
        self.bandeja = BandejaEnMemoria()
        for revision in revisiones:
            self.bandeja.agregar(revision, (_decision_con_aviso(),))
        self.notificador = NotificadorEnMemoria(fallos)
        self.registro = RegistroEnMemoria()
        self.caso = DespacharAvisos(
            DependenciasDespacho(
                self.bandeja, self.notificador, RelojFijo(AHORA), self.registro
            )
        )


def test_despachar_envia_y_marca():
    escenario = Escenario()
    resultado = escenario.caso.ejecutar()
    assert (resultado.enviados, resultado.pendientes) == (1, 0)
    assert escenario.bandeja.pendientes() == ()
    assert escenario.bandeja.enviados[0][1] == AHORA
    assert escenario.registro.eventos() == [EVENTO_ENVIADO]


def test_despachar_notificador_falla_queda_pendiente():
    escenario = Escenario(fallos=1)
    resultado = escenario.caso.ejecutar()
    assert (resultado.enviados, resultado.pendientes) == (0, 1)
    assert len(escenario.bandeja.pendientes()) == 1
    assert escenario.bandeja.intentos[PRIMERA] == 1
    assert escenario.bandeja.ultimo_error[PRIMERA] == "sin conexión"
    assert escenario.registro.eventos() == [EVENTO_FALLO_ENVIO]


def test_despachar_reintenta_en_la_siguiente_corrida_sin_duplicar():
    escenario = Escenario(fallos=1)
    escenario.caso.ejecutar()
    resultado = escenario.caso.ejecutar()
    assert (resultado.enviados, resultado.pendientes) == (1, 0)
    assert len(escenario.notificador.recibidos) == 2
    assert len(escenario.bandeja.enviados) == 1
    assert escenario.caso.ejecutar().enviados == 0
    assert len(escenario.notificador.recibidos) == 2


def test_despachar_respeta_orden_y_se_detiene_al_fallar():
    escenario = Escenario(fallos=1, revisiones=(SEGUNDA, PRIMERA))
    resultado = escenario.caso.ejecutar()
    assert (resultado.enviados, resultado.pendientes) == (0, 2)
    assert [g.revision_en for g in escenario.notificador.recibidos] == [PRIMERA]
    escenario.caso.ejecutar()
    assert [g.revision_en for g in escenario.notificador.recibidos] == [PRIMERA, PRIMERA, SEGUNDA]
