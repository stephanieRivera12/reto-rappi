"""Impacto real en modo vivo: lluvia ya observada del día en Open-Meteo, sin ratio (spec §6.9)."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from urllib.parse import quote, urlencode

from agente_telegram.dominio.tipos import EventoAgente, RealDeHora
from agente_telegram.puertos import BitacoraAgente
from motor_alertas.adaptadores.open_meteo import (
    CARACTERES_SEGUROS,
    PARAM_HORARIA,
    PARAM_LATITUD,
    PARAM_LONGITUD,
    PARAM_ZONA_HORARIA,
    SEPARADOR_LISTA,
    VARIABLE_HORARIA,
    AjustesOpenMeteo,
    _descargar,
    horario_valido,
    leer_json,
)
from motor_alertas.dominio.tipos import NombreZona, ZonaReferencia
from motor_alertas.puertos import PronosticoNoDisponible, Reloj

PARAM_DIAS_PASADOS = "past_days"
PARAM_DIAS_FUTUROS = "forecast_days"
DIAS_PASADOS = 1
DIAS_FUTUROS = 1
EVENTO_FALLO = "impacto_open_meteo_fallido"
CAMPO_FECHA = "fecha"
CAMPO_MOTIVO = "motivo"

Reales = Mapping[tuple[NombreZona, datetime], RealDeHora]


@dataclass(frozen=True, slots=True)
class RegistroEventos:
    """Dónde y cuándo se deja constancia de un fallo."""

    bitacora: BitacoraAgente
    reloj: Reloj


def _consulta(ajustes: AjustesOpenMeteo, zonas: tuple[ZonaReferencia, ...]) -> str:
    parametros = urlencode(
        {
            PARAM_LATITUD: SEPARADOR_LISTA.join(str(z.lat) for z in zonas),
            PARAM_LONGITUD: SEPARADOR_LISTA.join(str(z.lon) for z in zonas),
            PARAM_HORARIA: VARIABLE_HORARIA,
            PARAM_DIAS_PASADOS: DIAS_PASADOS,
            PARAM_DIAS_FUTUROS: DIAS_FUTUROS,
        },
        quote_via=quote,
        safe=CARACTERES_SEGUROS,
    )
    zona_horaria = quote(ajustes.zona_horaria.key, safe=CARACTERES_SEGUROS)
    return f"{ajustes.url}?{parametros}&{PARAM_ZONA_HORARIA}={zona_horaria}"


def _observadas(ajustes: AjustesOpenMeteo, fecha: date, zonas: tuple[ZonaReferencia, ...]) -> Reales:
    elementos = leer_json(_descargar(ajustes, _consulta(ajustes, zonas)), len(zonas))
    return {
        (zona.nombre, hora): RealDeHora(mm, None)
        for zona, elemento in zip(zonas, elementos, strict=True)
        for hora, mm in horario_valido(elemento, ajustes.zona_horaria).items()
        if hora.date() == fecha and mm is not None
    }


class ImpactoOpenMeteo:
    """Implementa `FuenteImpactoReal`; si Open-Meteo falla devuelve vacío y anota un evento."""

    def __init__(
        self,
        ajustes: AjustesOpenMeteo,
        zonas: Callable[[], tuple[ZonaReferencia, ...]],
        registro: RegistroEventos,
    ) -> None:
        self._ajustes = ajustes
        self._zonas = zonas
        self._registro = registro

    def reales(self, fecha: date, zonas: tuple[NombreZona, ...]) -> Reales:
        pedidas = tuple(zona for zona in self._zonas() if zona.nombre in zonas)
        if not pedidas:
            return {}
        try:
            return _observadas(self._ajustes, fecha, pedidas)
        except PronosticoNoDisponible as error:
            self._anotar_fallo(fecha, error)
            return {}

    def _anotar_fallo(self, fecha: date, error: PronosticoNoDisponible) -> None:
        detalle = {CAMPO_FECHA: fecha.isoformat(), CAMPO_MOTIVO: str(error)}
        self._registro.bitacora.anotar(EventoAgente(EVENTO_FALLO, self._registro.reloj.ahora(), detalle))
