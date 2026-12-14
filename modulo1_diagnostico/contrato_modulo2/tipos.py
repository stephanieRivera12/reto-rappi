"""Tipos del dominio del contrato: estimaciones, enums y la forma de parametros_modulo2.json."""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import NewType

from contrato_modulo2 import constantes

Zona = NewType("Zona", str)
Mxn = NewType("Mxn", float)
MmHora = NewType("MmHora", float)
Ratio = NewType("Ratio", float)
Hora = NewType("Hora", int)


class Tramo(StrEnum):
    SECO = "seco"
    LIGERA = "ligera"
    MODERADA = "moderada"
    FUERTE = "fuerte"


class NivelPago(StrEnum):
    NORMAL = "normal"
    RECARGO = "recargo"
    ALTO = "alto"


class CategoriaRatio(StrEnum):
    SOBRE_OFERTA = "sobre_oferta"
    HOLGURA = "holgura"
    SALUDABLE = "saludable"
    ZONA_DE_RIESGO = "zona_de_riesgo"
    SATURACION = "saturacion"


class GrupoSensibilidad(StrEnum):
    MAS_SENSIBLE = "mas_sensible"
    COMO_EL_RESTO = "como_el_resto"


class TipoUmbral(StrEnum):
    POR_ZONA = "por_zona"
    UNICO = "unico"
    GRUPO_SENSIBILIDAD = "grupo_sensibilidad"


class EstimacionInvalida(ValueError):
    """Una estimación con valor, IC o conteos imposibles."""


def _validar_valor(valor: float) -> None:
    if not math.isfinite(valor):
        raise EstimacionInvalida(constantes.MENSAJE_VALOR_NO_FINITO.format(valor=valor))


def _validar_ic(inferior: float | None, superior: float | None) -> None:
    extremos = {"inferior": inferior, "superior": superior}
    if inferior is None and superior is None:
        return
    if inferior is None or superior is None:
        raise EstimacionInvalida(constantes.MENSAJE_IC_A_MEDIAS.format(**extremos))
    if not (math.isfinite(inferior) and math.isfinite(superior)):
        raise EstimacionInvalida(constantes.MENSAJE_IC_NO_FINITO.format(**extremos))
    if inferior > superior:
        raise EstimacionInvalida(constantes.MENSAJE_IC_INVERTIDO.format(**extremos))


def _validar_conteos(n: int, dias: int) -> None:
    if n < 0:
        raise EstimacionInvalida(constantes.MENSAJE_N_NEGATIVO.format(n=n))
    if not 0 <= dias <= n:
        raise EstimacionInvalida(constantes.MENSAJE_DIAS_FUERA_DE_RANGO.format(n=n, dias=dias))


@dataclass(frozen=True)
class Estimacion:
    """Valor estimado con su IC (None si no se pudo calcular), observaciones y días distintos."""

    valor: float
    ic_inferior: float | None
    ic_superior: float | None
    n: int
    dias: int
    significativo: bool | None = None

    def __post_init__(self) -> None:
        _validar_valor(self.valor)
        _validar_ic(self.ic_inferior, self.ic_superior)
        _validar_conteos(self.n, self.dias)


@dataclass(frozen=True)
class CategoriaRatioRango:
    categoria: CategoriaRatio
    desde: Ratio
    hasta: Ratio | None


@dataclass(frozen=True)
class TramoLluviaRango:
    tramo: Tramo
    desde_mm_h: MmHora
    hasta_mm_h: MmHora | None


@dataclass(frozen=True)
class RangoEarnings:
    minimo_mxn: Mxn
    mediana_mxn: Mxn
    maximo_mxn: Mxn
    n: int


@dataclass(frozen=True)
class NivelPagoRango:
    nivel: NivelPago
    desde_mxn: Mxn
    hasta_mxn: Mxn
    tipico_mxn: Mxn
    n: int


@dataclass(frozen=True)
class UmbralLluvia:
    tipo: TipoUmbral
    unico_mm_h: Estimacion | None


@dataclass(frozen=True)
class FuncionRatio:
    base_por_hora: Mapping[Hora, Ratio]
    horas_pico: tuple[Hora, ...]
    pendiente_pico_por_mm_h: Estimacion
    pendiente_fuera_pico_por_mm_h: Estimacion


@dataclass(frozen=True)
class ParametrosZona:
    grupo_sensibilidad: GrupoSensibilidad
    diferencia_vs_resto: Estimacion
    vulnerable: bool
    umbral_mm_h: Estimacion | None
    funcion_ratio: FuncionRatio | None
    ratio_esperado: Mapping[Hora, Mapping[Tramo, Estimacion]]
    zonas_secundarias: tuple[Zona, ...]


@dataclass(frozen=True)
class EfectoPago:
    recargo: Mapping[Tramo, Estimacion]
    alto: Mapping[Tramo, Estimacion]
    agrupado: Mapping[NivelPago, Estimacion]


@dataclass(frozen=True)
class VariacionProyeccion:
    """Cuánto queda el ratio real por encima del proyectado (% del proyectado) en situación de alerta, en dos percentiles."""

    p80: Estimacion
    p90: Estimacion


@dataclass(frozen=True)
class ParametrosModulo2:
    version_esquema: str
    categorias_ratio: tuple[CategoriaRatioRango, ...]
    tramos_lluvia: tuple[TramoLluviaRango, ...]
    rango_normal_earnings: RangoEarnings
    horas_pico: tuple[Hora, ...]
    niveles_pago: tuple[NivelPagoRango, ...]
    efecto_lluvia_ratio: Mapping[Tramo, Estimacion]
    desfase_recomendado_h: int
    umbral_lluvia: UmbralLluvia
    zonas: Mapping[Zona, ParametrosZona]
    efecto_pago_repartidores_pct: EfectoPago
    variacion_proyeccion_pct: VariacionProyeccion
