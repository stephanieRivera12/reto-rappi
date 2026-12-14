"""Pruebas de `OpenMeteo` contra un servidor HTTP local programable."""

import http.client
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from motor_alertas.adaptadores.open_meteo import AjustesOpenMeteo, OpenMeteo
from motor_alertas.dominio.tipos import MmPorHora, NombreZona, OrigenPronostico
from motor_alertas.puertos import PronosticoNoDisponible
from servidor_clima import (
    RespuestaProgramada,
    celda_open_meteo,
    respuesta_json,
)

ZONA_HORARIA = "America/Monterrey"
MONTERREY = ZoneInfo(ZONA_HORARIA)
HORA_OBJETIVO = datetime(2026, 12, 14, 20, tzinfo=MONTERREY)
HORAS_RECIBIDAS = 5
MM_BASE = 0.5
ESTADO_ERROR_SERVIDOR = 500
ESTADO_PETICION_MALA = 400
ESTADO_LIMITE = 429
REINTENTOS = 2
TIEMPO_ESPERA_S = 5.0
TIEMPO_ESPERA_CORTO_S = 0.2
DEMORA_LARGA_S = 1.0
ZONA_FUERA = "Independencia"
ZONA_VECINA = "Centro"
DESFASE_ERRONEO_S = -18000
UNIDAD_ERRONEA = "inch"
FORECAST_HORAS_ESPERADAS = "5"
VARIABLE_PEDIDA = "precipitation"
URL_SIN_SERVIDOR = "http://127.0.0.1:1/v1/forecast"  # el puerto 1 no escucha


def _ajustes(servidor, reintentos: int = 0, espera: float = TIEMPO_ESPERA_S) -> AjustesOpenMeteo:
    return AjustesOpenMeteo(
        url=servidor.url,
        zona_horaria=MONTERREY,
        tiempo_espera_s=espera,
        reintentos=reintentos,
    )


def _horarios(valor: float, desde: datetime = HORA_OBJETIVO) -> dict:
    return {desde + timedelta(hours=i): valor for i in range(HORAS_RECIBIDAS)}


def _cuerpo(zonas, *, coordenadas=None, valores=None) -> list[dict]:
    """Un elemento por zona; el valor de cada una es `MM_BASE + posición` salvo que se dé otro."""
    coordenadas = coordenadas or {}
    resultado = []
    for i, zona in enumerate(zonas):
        lat, lon = coordenadas.get(zona.nombre, (zona.lat, zona.lon))
        valor = valores[i] if valores else MM_BASE + i
        resultado.append(celda_open_meteo(lat, lon, _horarios(valor)))
    return resultado


def test_respuesta_buena_asigna_por_posicion(servidor_clima, zonas_reales):
    servidor_clima.programar(respuesta_json(_cuerpo(zonas_reales)))

    pronostico = OpenMeteo(_ajustes(servidor_clima)).pronosticar(zonas_reales, (HORA_OBJETIVO,))

    assert pronostico.origen is OrigenPronostico.VIVO
    for i, zona in enumerate(zonas_reales):
        assert pronostico.lluvias[zona.nombre][HORA_OBJETIVO] == MmPorHora(MM_BASE + i)
    horas_zona = pronostico.lluvias[zonas_reales[0].nombre]
    assert len(horas_zona) == HORAS_RECIBIDAS
    assert all(hora.tzinfo is not None for hora in horas_zona)


def test_pide_las_14_zonas_en_una_llamada(servidor_clima, zonas_reales):
    servidor_clima.programar(respuesta_json(_cuerpo(zonas_reales)))

    OpenMeteo(_ajustes(servidor_clima)).pronosticar(zonas_reales, (HORA_OBJETIVO,))

    (peticion,) = servidor_clima.peticiones
    assert peticion.parametros["latitude"].split(",") == [str(z.lat) for z in zonas_reales]
    assert peticion.parametros["longitude"].split(",") == [str(z.lon) for z in zonas_reales]
    assert peticion.parametros["hourly"] == VARIABLE_PEDIDA
    assert peticion.parametros["timezone"] == ZONA_HORARIA
    assert peticion.parametros["forecast_hours"] == FORECAST_HORAS_ESPERADAS


def _sin_zona(zonas, _horas):
    return _cuerpo(zonas)[:-1]


def _con_desfase_erroneo(zonas, _horas):
    cuerpo = _cuerpo(zonas)
    cuerpo[0]["utc_offset_seconds"] = DESFASE_ERRONEO_S
    return cuerpo


def _con_unidad_erronea(zonas, _horas):
    cuerpo = _cuerpo(zonas)
    cuerpo[0]["hourly_units"]["precipitation"] = UNIDAD_ERRONEA
    return cuerpo


def _sin_la_hora_pedida(zonas, _horas):
    cuerpo = _cuerpo(zonas)
    cuerpo[3]["hourly"]["time"] = cuerpo[3]["hourly"]["time"][1:]
    cuerpo[3]["hourly"]["precipitation"] = cuerpo[3]["hourly"]["precipitation"][1:]
    return cuerpo


def _con_nulo_en_la_hora_pedida(zonas, _horas):
    cuerpo = _cuerpo(zonas)
    cuerpo[2]["hourly"]["precipitation"][0] = None
    return cuerpo


def _no_es_lista(zonas, _horas):
    return {"error": True, "reason": "otra forma"}


@pytest.mark.parametrize(
    "construir",
    [
        _sin_zona,
        _con_desfase_erroneo,
        _con_unidad_erronea,
        _sin_la_hora_pedida,
        _con_nulo_en_la_hora_pedida,
        _no_es_lista,
    ],
    ids=["13_elementos", "offset_-18000", "unidad_inch", "hora_faltante", "null", "no_es_lista"],
)
def test_rechaza_respuesta_invalida(servidor_clima, zonas_reales, construir):
    servidor_clima.programar(respuesta_json(construir(zonas_reales, (HORA_OBJETIVO,))))

    with pytest.raises(PronosticoNoDisponible):
        OpenMeteo(_ajustes(servidor_clima)).pronosticar(zonas_reales, (HORA_OBJETIVO,))


def _con_mm_no_numerico(zonas, _horas):
    cuerpo = _cuerpo(zonas)
    cuerpo[1]["hourly"]["precipitation"][0] = "mucha"
    return cuerpo


def _con_mm_negativo(zonas, _horas):
    cuerpo = _cuerpo(zonas)
    cuerpo[1]["hourly"]["precipitation"][0] = -0.4
    return cuerpo


def _con_latitud_nula(zonas, _horas):
    cuerpo = _cuerpo(zonas)
    cuerpo[0]["latitude"] = None
    return cuerpo


def _con_longitud_de_texto(zonas, _horas):
    cuerpo = _cuerpo(zonas)
    cuerpo[0]["longitude"] = "este"
    return cuerpo


@pytest.mark.parametrize(
    "construir",
    [_con_mm_no_numerico, _con_mm_negativo, _con_latitud_nula, _con_longitud_de_texto],
    ids=["mm_texto", "mm_negativo", "latitud_nula", "longitud_texto"],
)
def test_rechaza_valores_ilegibles_sin_excepcion_ajena(servidor_clima, zonas_reales, construir):
    servidor_clima.programar(respuesta_json(construir(zonas_reales, (HORA_OBJETIVO,))))

    with pytest.raises(PronosticoNoDisponible):
        OpenMeteo(_ajustes(servidor_clima)).pronosticar(zonas_reales, (HORA_OBJETIVO,))


def test_lectura_incompleta_es_pronostico_no_disponible(monkeypatch, zonas_reales):
    def cortada(*_args, **_kwargs):
        raise http.client.IncompleteRead(b"[{", 100)

    monkeypatch.setattr("motor_alertas.adaptadores.open_meteo.urlopen", cortada)
    ajustes = AjustesOpenMeteo(
        url=URL_SIN_SERVIDOR, zona_horaria=MONTERREY, tiempo_espera_s=TIEMPO_ESPERA_S, reintentos=0
    )

    with pytest.raises(PronosticoNoDisponible):
        OpenMeteo(ajustes).pronosticar(zonas_reales, (HORA_OBJETIVO,))


def test_rechaza_cuerpo_que_no_es_json(servidor_clima, zonas_reales):
    servidor_clima.programar(RespuestaProgramada(cuerpo=b"<html>"))

    with pytest.raises(PronosticoNoDisponible):
        OpenMeteo(_ajustes(servidor_clima)).pronosticar(zonas_reales, (HORA_OBJETIVO,))


def test_nulo_en_hora_no_pedida_se_ignora(servidor_clima, zonas_reales):
    cuerpo = _cuerpo(zonas_reales)
    cuerpo[0]["hourly"]["precipitation"][-1] = None
    servidor_clima.programar(respuesta_json(cuerpo))

    pronostico = OpenMeteo(_ajustes(servidor_clima)).pronosticar(zonas_reales, (HORA_OBJETIVO,))

    assert len(pronostico.lluvias[zonas_reales[0].nombre]) == HORAS_RECIBIDAS - 1


def test_reintenta_y_luego_falla(servidor_clima, zonas_reales):
    servidor_clima.programar(RespuestaProgramada(estado=ESTADO_ERROR_SERVIDOR))

    with pytest.raises(PronosticoNoDisponible):
        OpenMeteo(_ajustes(servidor_clima, reintentos=REINTENTOS)).pronosticar(
            zonas_reales, (HORA_OBJETIVO,)
        )

    assert servidor_clima.llamadas == REINTENTOS + 1


def test_reintento_exitoso_tras_limite_de_cupo(servidor_clima, zonas_reales):
    servidor_clima.programar(
        RespuestaProgramada(estado=ESTADO_LIMITE),
        respuesta_json(_cuerpo(zonas_reales)),
    )

    pronostico = OpenMeteo(_ajustes(servidor_clima, reintentos=REINTENTOS)).pronosticar(
        zonas_reales, (HORA_OBJETIVO,)
    )

    assert servidor_clima.llamadas == 2
    assert pronostico.origen is OrigenPronostico.VIVO


def test_400_no_se_reintenta_y_falla(servidor_clima, zonas_reales):
    servidor_clima.programar(RespuestaProgramada(estado=ESTADO_PETICION_MALA))

    with pytest.raises(PronosticoNoDisponible):
        OpenMeteo(_ajustes(servidor_clima, reintentos=REINTENTOS)).pronosticar(
            zonas_reales, (HORA_OBJETIVO,)
        )

    assert servidor_clima.llamadas == 1


def test_timeout(servidor_clima, zonas_reales):
    servidor_clima.programar(RespuestaProgramada(demora_s=DEMORA_LARGA_S))

    with pytest.raises(PronosticoNoDisponible):
        OpenMeteo(_ajustes(servidor_clima, espera=TIEMPO_ESPERA_CORTO_S)).pronosticar(
            zonas_reales, (HORA_OBJETIVO,)
        )


def test_sin_conexion_falla(zonas_reales):
    ajustes = AjustesOpenMeteo(
        url=URL_SIN_SERVIDOR,
        zona_horaria=MONTERREY,
        tiempo_espera_s=TIEMPO_ESPERA_S,
        reintentos=0,
    )

    with pytest.raises(PronosticoNoDisponible):
        OpenMeteo(ajustes).pronosticar(zonas_reales, (HORA_OBJETIVO,))


def test_celda_fuera_de_la_zona_avisa(servidor_clima, zonas_reales, caplog):
    vecina = next(z for z in zonas_reales if z.nombre == NombreZona(ZONA_VECINA))
    coordenadas = {NombreZona(ZONA_FUERA): (vecina.lat, vecina.lon)}
    servidor_clima.programar(respuesta_json(_cuerpo(zonas_reales, coordenadas=coordenadas)))

    with caplog.at_level(logging.WARNING):
        pronostico = OpenMeteo(_ajustes(servidor_clima)).pronosticar(
            zonas_reales, (HORA_OBJETIVO,)
        )

    avisos = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(avisos) == 1
    assert ZONA_FUERA in avisos[0].getMessage()
    assert NombreZona(ZONA_FUERA) in pronostico.lluvias  # no se reasigna ni se descarta


@pytest.mark.red
def test_open_meteo_real_responde_14_zonas(zonas_reales):
    ajustes = AjustesOpenMeteo(
        url="https://api.open-meteo.com/v1/forecast",
        zona_horaria=MONTERREY,
        tiempo_espera_s=TIEMPO_ESPERA_S,
        reintentos=REINTENTOS,
    )
    ahora = datetime.now(MONTERREY)
    siguiente = ahora.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)

    pronostico = OpenMeteo(ajustes).pronosticar(zonas_reales, (siguiente,))

    assert set(pronostico.lluvias) == {z.nombre for z in zonas_reales}
    assert all(siguiente in horas for horas in pronostico.lluvias.values())
