import pytest

from agente_telegram.adaptadores.reintentos import ErrorTransitorio, ServicioRemoto
from agente_telegram.dominio.tipos import Segundos
from dobles_reintentos import con_reintentos_espia


class Operacion:
    """Lanza, en orden, lo guionado; si es un valor, lo devuelve. Cuenta las llamadas."""

    def __init__(self, *resultados: object) -> None:
        self._resultados = list(resultados)
        self.llamadas = 0

    def __call__(self) -> object:
        resultado = self._resultados[min(self.llamadas, len(self._resultados) - 1)]
        self.llamadas += 1
        if isinstance(resultado, Exception):
            raise resultado
        return resultado


def test_con_reintentos_espera_1_2_4_y_relanza():
    reintentos, pausa, _ = con_reintentos_espia(reintentos=3)
    ultimo = ErrorTransitorio("cuota 429")
    operacion = Operacion(ErrorTransitorio("cuota 429"), ultimo)

    with pytest.raises(ErrorTransitorio) as error:
        reintentos.ejecutar(operacion)

    assert pausa.segundos == [1, 2, 4]
    assert operacion.llamadas == 4
    assert error.value is ultimo


def test_con_reintentos_devuelve_el_resultado_cuando_acierta():
    reintentos, pausa, _ = con_reintentos_espia(reintentos=3)
    operacion = Operacion(ErrorTransitorio("503"), "listo")

    assert reintentos.ejecutar(operacion) == "listo"
    assert operacion.llamadas == 2
    assert pausa.segundos == [1]


def test_con_reintentos_respeta_espera_minima_sin_pasar_el_maximo():
    reintentos, pausa, _ = con_reintentos_espia(reintentos=1)
    operacion = Operacion(ErrorTransitorio("429", espera_minima=Segundos(30)), "listo")

    reintentos.ejecutar(operacion)

    assert pausa.segundos == [16]


def test_con_reintentos_usa_la_espera_minima_si_supera_el_backoff():
    reintentos, pausa, _ = con_reintentos_espia(reintentos=1)
    operacion = Operacion(ErrorTransitorio("429", espera_minima=Segundos(5)), "listo")

    reintentos.ejecutar(operacion)

    assert pausa.segundos == [5]


def test_con_reintentos_no_reintenta_otro_error():
    reintentos, pausa, _ = con_reintentos_espia(reintentos=3)
    operacion = Operacion(ValueError("400"))

    with pytest.raises(ValueError):
        reintentos.ejecutar(operacion)

    assert operacion.llamadas == 1
    assert pausa.minutos == []


def test_con_reintentos_cero_reintentos_llama_una_vez():
    reintentos, pausa, _ = con_reintentos_espia(reintentos=0)
    operacion = Operacion(ErrorTransitorio("503"))

    with pytest.raises(ErrorTransitorio):
        reintentos.ejecutar(operacion)

    assert operacion.llamadas == 1
    assert pausa.minutos == []


def test_con_reintentos_anota_cada_reintento_en_la_bitacora():
    reintentos, _, bitacora = con_reintentos_espia(reintentos=2, servicio=ServicioRemoto.TELEGRAM)
    operacion = Operacion(ErrorTransitorio("error de red"), ErrorTransitorio("503"), "listo")

    reintentos.ejecutar(operacion)

    assert [evento.evento for evento in bitacora.eventos] == ["reintento", "reintento"]
    assert [evento.detalle for evento in bitacora.eventos] == [
        {"servicio": "telegram", "intento": 1, "espera_s": 1, "motivo": "error de red"},
        {"servicio": "telegram", "intento": 2, "espera_s": 2, "motivo": "503"},
    ]
