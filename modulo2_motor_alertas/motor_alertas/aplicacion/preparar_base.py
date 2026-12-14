"""Paso 0: dejar la base al día y reemplazar la referencia del Módulo 1."""

from collections import Counter
from dataclasses import dataclass

from motor_alertas.dominio.tipos import (
    DatosModulo1,
    NombreZona,
    Referencia,
    ResumenPreparacion,
    ZonaGeografica,
    ZonaReferencia,
)
from motor_alertas.puertos import (
    EsquemaBD,
    FuenteParametrosModulo1,
    FuenteZonas,
    ReferenciaInvalida,
    RepositorioReferencia,
)

SEPARADOR_NOMBRES = ", "


@dataclass(frozen=True, slots=True)
class DependenciasPreparacion:
    esquema: EsquemaBD
    parametros: FuenteParametrosModulo1
    zonas: FuenteZonas
    referencia: RepositorioReferencia


def _nombres(nombres) -> str:
    return SEPARADOR_NOMBRES.join(sorted(nombres))


def _verificar_sin_duplicados(geograficas: tuple[ZonaGeografica, ...]) -> None:
    repetidas = [n for n, veces in Counter(z.nombre for z in geograficas).items() if veces > 1]
    if repetidas:
        raise ReferenciaInvalida(f"zonas duplicadas en el Excel: {_nombres(repetidas)}")


def _verificar_que_casan(datos: DatosModulo1, geograficas: tuple[ZonaGeografica, ...]) -> None:
    del_modulo_1 = set(datos.funciones)
    del_excel = {zona.nombre for zona in geograficas}
    if del_modulo_1 == del_excel:
        return
    raise ReferenciaInvalida(
        f"zonas del Excel sin función del Módulo 1: {_nombres(del_excel - del_modulo_1)}; "
        f"zonas del Módulo 1 sin geografía en el Excel: {_nombres(del_modulo_1 - del_excel)}"
    )


def _zona_unida(geografica: ZonaGeografica, datos: DatosModulo1) -> ZonaReferencia:
    funcion = datos.funciones[geografica.nombre]
    return ZonaReferencia(
        nombre=geografica.nombre,
        lat=geografica.lat,
        lon=geografica.lon,
        poligono_wkt=geografica.poligono_wkt,
        pendiente_pico=funcion.pendiente_pico,
        pendiente_fuera_pico=funcion.pendiente_fuera_pico,
        base_por_hora=funcion.base_por_hora,
        horas_pico=funcion.horas_pico,
        secundarias=funcion.secundarias,
    )


class PrepararBase:
    def __init__(self, dependencias: DependenciasPreparacion) -> None:
        self._dependencias = dependencias

    def ejecutar(self) -> ResumenPreparacion:
        """Migra la base, une funciones y geografía por nombre y reemplaza la referencia."""
        version_bd = self._dependencias.esquema.migrar()
        datos = self._dependencias.parametros.leer()
        geograficas = self._dependencias.zonas.leer()
        _verificar_sin_duplicados(geograficas)
        _verificar_que_casan(datos, geograficas)
        zonas = tuple(_zona_unida(geografica, datos) for geografica in geograficas)
        self._dependencias.referencia.reemplazar(Referencia(datos.parametros, zonas))
        reparadas: tuple[NombreZona, ...] = tuple(g.nombre for g in geograficas if g.reparada)
        return ResumenPreparacion(
            version_bd, len(zonas), reparadas, datos.parametros.version_esquema
        )
