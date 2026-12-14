from datetime import date, datetime
from urllib.parse import parse_qs
from zoneinfo import ZoneInfo

from agente_telegram.adaptadores.impacto_open_meteo import ImpactoOpenMeteo, RegistroEventos
from agente_telegram.dominio.tipos import RealDeHora
from motor_alertas.adaptadores.open_meteo import AjustesOpenMeteo
from motor_alertas.dominio.tipos import MmPorHora, NombreZona, Ratio, ZonaReferencia

from dobles_reintentos import BitacoraEspia, RelojQuieto
from servidor_http import RespuestaProgramada, respuesta_json, servidor_http_local

MONTERREY = ZoneInfo("America/Monterrey")
FECHA = date(2026, 12, 14)
ZONA = NombreZona("Centro")
OTRA = NombreZona("Apodaca")
DESFASE_S = -21600
ETIQUETAS = ["2026-12-13T23:00", "2026-12-14T00:00", "2026-12-14T01:00", "2026-12-14T02:00"]
MM = [9.0, 0.4, None, 3.2]
EVENTO_FALLO = "impacto_open_meteo_fallido"
SIN_REINTENTOS = 0


def _zona(nombre: NombreZona) -> ZonaReferencia:
    return ZonaReferencia(nombre, 25.67, -100.31, "POLYGON EMPTY", 1.0, 1.0, (), frozenset(), ())


def _elemento() -> dict:
    return {
        "latitude": 25.67,
        "longitude": -100.31,
        "utc_offset_seconds": DESFASE_S,
        "hourly_units": {"time": "iso8601", "precipitation": "mm"},
        "hourly": {"time": ETIQUETAS, "precipitation": MM},
    }


def _fuente(url: str, bitacora: BitacoraEspia) -> ImpactoOpenMeteo:
    ajustes = AjustesOpenMeteo(url, MONTERREY, tiempo_espera_s=2.0, reintentos=SIN_REINTENTOS)
    registro = RegistroEventos(bitacora, RelojQuieto())
    return ImpactoOpenMeteo(ajustes, lambda: (_zona(ZONA), _zona(OTRA)), registro)


def test_impacto_open_meteo_pide_past_days_y_devuelve_lluvia_observada():
    bitacora = BitacoraEspia()
    with servidor_http_local() as servidor:
        servidor.programar(respuesta_json([_elemento()]))

        reales = _fuente(servidor.url, bitacora).reales(FECHA, (ZONA,))

        consulta = parse_qs(servidor.peticiones[0].consulta)
    assert (consulta["past_days"], consulta["forecast_days"], consulta["hourly"]) == (["1"], ["1"], ["precipitation"])
    assert len(consulta["latitude"][0].split(",")) == 1  # solo la zona pedida
    assert reales == {
        (ZONA, datetime(2026, 12, 14, 0, tzinfo=MONTERREY)): RealDeHora(MmPorHora(0.4), None),
        (ZONA, datetime(2026, 12, 14, 2, tzinfo=MONTERREY)): RealDeHora(MmPorHora(3.2), None),
    }
    assert bitacora.eventos == []


def test_impacto_open_meteo_sin_respuesta_devuelve_vacio_y_anota_evento():
    bitacora = BitacoraEspia()
    with servidor_http_local() as servidor:
        servidor.programar(RespuestaProgramada(estado=500))

        reales = _fuente(servidor.url, bitacora).reales(FECHA, (ZONA,))

    assert reales == {}
    (evento,) = bitacora.eventos
    assert evento.evento == EVENTO_FALLO
    assert evento.momento == RelojQuieto().ahora()
    assert evento.detalle["fecha"] == FECHA.isoformat()


def test_impacto_open_meteo_sin_zonas_conocidas_no_llama_a_la_red():
    bitacora = BitacoraEspia()
    with servidor_http_local() as servidor:
        reales = _fuente(servidor.url, bitacora).reales(FECHA, (NombreZona("Inexistente"),))

        assert (reales, servidor.llamadas) == ({}, 0)
