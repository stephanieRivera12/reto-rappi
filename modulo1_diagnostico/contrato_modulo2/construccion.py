"""Construcción pura de ParametrosModulo2 desde `hallazgos` y su conversión a diccionario."""

import math
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from enum import StrEnum
from numbers import Integral, Real
from typing import Any

from contrato_modulo2 import constantes
from contrato_modulo2.tipos import (
    CategoriaRatio,
    CategoriaRatioRango,
    EfectoPago,
    Estimacion,
    FuncionRatio,
    GrupoSensibilidad,
    Hora,
    NivelPago,
    NivelPagoRango,
    ParametrosModulo2,
    ParametrosZona,
    RangoEarnings,
    Tramo,
    TramoLluviaRango,
    TipoUmbral,
    UmbralLluvia,
    VariacionProyeccion,
    Zona,
)

Hallazgos = Mapping[str, object]
TRAMOS_CON_LLUVIA = tuple(t for t in Tramo if t is not Tramo.SECO)
NIVELES_CON_EFECTO_PAGO = (NivelPago.RECARGO, NivelPago.ALTO)


class HallazgoFaltante(KeyError):
    def __init__(self, clave: str) -> None:
        super().__init__(constantes.MENSAJE_HALLAZGO_FALTANTE.format(clave=clave))

    def __str__(self) -> str:
        return self.args[0]


class HallazgoInvalido(TypeError):
    def __init__(self, clave: str, esperado: str, recibido: object) -> None:
        super().__init__(
            constantes.MENSAJE_HALLAZGO_INVALIDO.format(clave=clave, esperado=esperado, recibido=recibido)
        )


# --- Lectores: validan presencia y tipo, y convierten a tipos nativos ---

def _requerir(h: Hallazgos, clave: str) -> object:
    if clave not in h:
        raise HallazgoFaltante(clave)
    return h[clave]


def _a_real(valor: object, clave: str) -> float:
    if isinstance(valor, bool) or not isinstance(valor, Real) or not math.isfinite(valor):
        raise HallazgoInvalido(clave, constantes.ESPERADO_REAL, valor)
    return float(valor)


def _a_entero(valor: object, clave: str) -> int:
    if isinstance(valor, bool) or not isinstance(valor, Integral):
        raise HallazgoInvalido(clave, constantes.ESPERADO_ENTERO, valor)
    return int(valor)


def _real(h: Hallazgos, clave: str) -> float:
    return _a_real(_requerir(h, clave), clave)


def _entero(h: Hallazgos, clave: str) -> int:
    return _a_entero(_requerir(h, clave), clave)


def _booleano(h: Hallazgos, clave: str) -> bool:
    valor = _requerir(h, clave)
    if not _es_booleano(valor):
        raise HallazgoInvalido(clave, constantes.ESPERADO_BOOLEANO, valor)
    return bool(valor)


def _es_booleano(valor: object) -> bool:
    """Acepta bool nativo y booleanos de numpy (por dtype, sin importar numpy)."""
    tipo_numpy = getattr(getattr(valor, "dtype", None), "kind", None)
    return isinstance(valor, bool) or tipo_numpy == constantes.DTYPE_KIND_BOOLEANO


def _estimacion(h: Hallazgos, clave: str) -> Estimacion:
    valor = _requerir(h, clave)
    if not isinstance(valor, Estimacion):
        raise HallazgoInvalido(clave, constantes.ESPERADO_ESTIMACION, valor)
    return valor


def _estimacion_opcional(h: Hallazgos, clave: str) -> Estimacion | None:
    valor = _requerir(h, clave)
    if valor is not None and not isinstance(valor, Estimacion):
        raise HallazgoInvalido(clave, constantes.ESPERADO_ESTIMACION_O_NONE, valor)
    return valor


def _texto_de[E: StrEnum](h: Hallazgos, clave: str, enum: type[E]) -> E:
    valor = _requerir(h, clave)
    if not isinstance(valor, str) or valor not in set(enum):
        esperado = constantes.ESPERADO_VALOR_DE.format(valores=[e.value for e in enum])
        raise HallazgoInvalido(clave, esperado, valor)
    return enum(valor)


def _secuencia(h: Hallazgos, clave: str, esperado: str) -> tuple[object, ...]:
    valor = _requerir(h, clave)
    if not isinstance(valor, (tuple, list)):
        raise HallazgoInvalido(clave, esperado, valor)
    return tuple(valor)


def _reales(h: Hallazgos, clave: str, cantidad: int) -> tuple[float, ...]:
    elementos = _secuencia(h, clave, constantes.ESPERADO_SECUENCIA.format(cantidad=cantidad))
    if len(elementos) != cantidad:
        raise HallazgoInvalido(clave, constantes.ESPERADO_SECUENCIA.format(cantidad=cantidad), elementos)
    return tuple(_a_real(e, clave) for e in elementos)


def _enteros(h: Hallazgos, clave: str) -> tuple[int, ...]:
    return tuple(_a_entero(e, clave) for e in _secuencia(h, clave, constantes.ESPERADO_SECUENCIA_ENTEROS))


def _textos(h: Hallazgos, clave: str) -> tuple[str, ...]:
    elementos = _secuencia(h, clave, constantes.ESPERADO_TEXTO)
    if not all(isinstance(e, str) for e in elementos):
        raise HallazgoInvalido(clave, constantes.ESPERADO_TEXTO, elementos)
    return tuple(elementos)


def _base_por_hora(h: Hallazgos, clave: str) -> dict[Hora, float] | None:
    valor = _requerir(h, clave)
    if valor is None:
        return None
    if not isinstance(valor, Mapping):
        raise HallazgoInvalido(clave, constantes.ESPERADO_MAPA_HORA_REAL, valor)
    base = {Hora(_a_entero(k, clave)): _a_real(v, clave) for k, v in valor.items()}
    return dict(sorted(base.items()))


def _ratio_esperado(h: Hallazgos, clave: str) -> dict[Hora, dict[Tramo, Estimacion]]:
    valor = _requerir(h, clave)
    if not isinstance(valor, Mapping):
        raise HallazgoInvalido(clave, constantes.ESPERADO_MAPA_HORA_TRAMO, valor)
    por_hora: dict[Hora, dict[Tramo, Estimacion]] = defaultdict(dict)
    for celda, estimacion in sorted(valor.items(), key=lambda par: _orden_celda(par[0], clave)):
        hora, tramo = _celda(celda, clave)
        if not isinstance(estimacion, Estimacion):
            raise HallazgoInvalido(clave, constantes.ESPERADO_MAPA_HORA_TRAMO, estimacion)
        por_hora[hora][tramo] = estimacion
    return dict(por_hora)


def _celda(celda: object, clave: str) -> tuple[Hora, Tramo]:
    if not (isinstance(celda, tuple) and len(celda) == 2):
        raise HallazgoInvalido(clave, constantes.ESPERADO_MAPA_HORA_TRAMO, celda)
    hora, tramo = celda
    if tramo not in set(Tramo):
        raise HallazgoInvalido(clave, constantes.ESPERADO_MAPA_HORA_TRAMO, celda)
    return Hora(_a_entero(hora, clave)), Tramo(tramo)


def _orden_celda(celda: object, clave: str) -> tuple[int, int]:
    hora, tramo = _celda(celda, clave)
    return hora, list(Tramo).index(tramo)


# --- Construcción ---

def _categorias_ratio(h: Hallazgos) -> tuple[CategoriaRatioRango, ...]:
    cortes = _reales(h, constantes.CLAVE_CORTES_RATIO, constantes.CANTIDAD_CORTES_RATIO)
    desdes = (constantes.LIMITE_INFERIOR, *cortes)
    hastas = (*cortes, None)
    return tuple(
        CategoriaRatioRango(categoria, desde, hasta)
        for categoria, desde, hasta in zip(CategoriaRatio, desdes, hastas, strict=True)
    )


def _tramos_lluvia(h: Hallazgos) -> tuple[TramoLluviaRango, ...]:
    ligera, moderada = _reales(h, constantes.CLAVE_CORTES_LLUVIA, constantes.CANTIDAD_CORTES_LLUVIA)
    desdes = (constantes.LIMITE_INFERIOR, constantes.LIMITE_INFERIOR, ligera, moderada)
    hastas = (constantes.LIMITE_INFERIOR, ligera, moderada, None)
    return tuple(
        TramoLluviaRango(tramo, desde, hasta) for tramo, desde, hasta in zip(Tramo, desdes, hastas, strict=True)
    )


def _rango_normal(h: Hallazgos) -> RangoEarnings:
    return RangoEarnings(
        minimo_mxn=_real(h, constantes.CLAVE_RANGO_NORMAL_MINIMO),
        mediana_mxn=_real(h, constantes.CLAVE_RANGO_NORMAL_MEDIANA),
        maximo_mxn=_real(h, constantes.CLAVE_RANGO_NORMAL_MAXIMO),
        n=_entero(h, constantes.CLAVE_RANGO_NORMAL_N),
    )


def _nivel_pago(h: Hallazgos, nivel: NivelPago) -> NivelPagoRango:
    def clave(plantilla: str) -> str:
        return plantilla.format(nivel=nivel.value)

    return NivelPagoRango(
        nivel=nivel,
        desde_mxn=_real(h, clave(constantes.CLAVE_NIVEL_DESDE)),
        hasta_mxn=_real(h, clave(constantes.CLAVE_NIVEL_HASTA)),
        tipico_mxn=_real(h, clave(constantes.CLAVE_NIVEL_TIPICO)),
        n=_entero(h, clave(constantes.CLAVE_NIVEL_N)),
    )


def _efecto_lluvia(h: Hallazgos) -> dict[Tramo, Estimacion]:
    return {
        tramo: _estimacion(h, constantes.CLAVE_EFECTO_LLUVIA.format(tramo=tramo.value))
        for tramo in TRAMOS_CON_LLUVIA
    }


def _umbral_lluvia(h: Hallazgos) -> UmbralLluvia:
    return UmbralLluvia(
        tipo=_texto_de(h, constantes.CLAVE_TIPO_UMBRAL, TipoUmbral),
        unico_mm_h=_estimacion_opcional(h, constantes.CLAVE_UMBRAL_UNICO),
    )


PLANTILLAS_FUNCION_RATIO = (
    constantes.CLAVE_BASE_POR_HORA,
    constantes.CLAVE_HORAS_PICO_ZONA,
    constantes.CLAVE_PENDIENTE_PICO,
    constantes.CLAVE_PENDIENTE_FUERA_PICO,
)


def _funcion_ratio(h: Hallazgos, zona: str) -> FuncionRatio | None:
    """Las cuatro piezas de la función van juntas: todas presentes (función) o todas nulas (None)."""
    clave_base, clave_horas, clave_pico, clave_fuera = (p.format(zona=zona) for p in PLANTILLAS_FUNCION_RATIO)
    nulas = [clave for clave in (clave_base, clave_horas, clave_pico, clave_fuera) if _requerir(h, clave) is None]
    if len(nulas) == len(PLANTILLAS_FUNCION_RATIO):
        return None
    if nulas:
        raise HallazgoInvalido(nulas[0], constantes.ESPERADO_FUNCION_COMPLETA, None)
    return FuncionRatio(
        base_por_hora=_base_por_hora(h, clave_base),
        horas_pico=tuple(Hora(x) for x in _enteros(h, clave_horas)),
        pendiente_pico_por_mm_h=_estimacion(h, clave_pico),
        pendiente_fuera_pico_por_mm_h=_estimacion(h, clave_fuera),
    )


def _parametros_zona(h: Hallazgos, zona: str) -> ParametrosZona:
    def clave(plantilla: str) -> str:
        return plantilla.format(zona=zona)

    return ParametrosZona(
        grupo_sensibilidad=_texto_de(h, clave(constantes.CLAVE_GRUPO), GrupoSensibilidad),
        diferencia_vs_resto=_estimacion(h, clave(constantes.CLAVE_DIFERENCIA_VS_RESTO)),
        vulnerable=_booleano(h, clave(constantes.CLAVE_VULNERABLE)),
        umbral_mm_h=_estimacion_opcional(h, clave(constantes.CLAVE_UMBRAL_ZONA)),
        funcion_ratio=_funcion_ratio(h, zona),
        ratio_esperado=_ratio_esperado(h, clave(constantes.CLAVE_RATIO_ESPERADO)),
        zonas_secundarias=tuple(Zona(z) for z in _textos(h, clave(constantes.CLAVE_ZONAS_SECUNDARIAS))),
    )


def _efecto_por_tramo(h: Hallazgos, nivel: NivelPago) -> dict[Tramo, Estimacion]:
    return {
        tramo: _estimacion(h, constantes.CLAVE_EFECTO_PAGO.format(nivel=nivel.value, tramo=tramo.value))
        for tramo in Tramo
    }


def _efecto_pago(h: Hallazgos) -> EfectoPago:
    return EfectoPago(
        recargo=_efecto_por_tramo(h, NivelPago.RECARGO),
        alto=_efecto_por_tramo(h, NivelPago.ALTO),
        agrupado={
            nivel: _estimacion(h, constantes.CLAVE_EFECTO_PAGO_AGRUPADO.format(nivel=nivel.value))
            for nivel in NIVELES_CON_EFECTO_PAGO
        },
    )


def _variacion_proyeccion(h: Hallazgos) -> VariacionProyeccion:
    return VariacionProyeccion(**{
        campo.name: _estimacion(h, constantes.CLAVE_VARIACION_PROYECCION.format(percentil=campo.name))
        for campo in fields(VariacionProyeccion)
    })


def construir_parametros(hallazgos: Hallazgos) -> ParametrosModulo2:
    zonas = _textos(hallazgos, constantes.CLAVE_ZONAS)
    return ParametrosModulo2(
        version_esquema=constantes.VERSION_ESQUEMA,
        categorias_ratio=_categorias_ratio(hallazgos),
        tramos_lluvia=_tramos_lluvia(hallazgos),
        rango_normal_earnings=_rango_normal(hallazgos),
        horas_pico=tuple(Hora(x) for x in _enteros(hallazgos, constantes.CLAVE_HORAS_PICO)),
        niveles_pago=tuple(_nivel_pago(hallazgos, nivel) for nivel in NivelPago),
        efecto_lluvia_ratio=_efecto_lluvia(hallazgos),
        desfase_recomendado_h=_entero(hallazgos, constantes.CLAVE_DESFASE_RECOMENDADO),
        umbral_lluvia=_umbral_lluvia(hallazgos),
        zonas={Zona(z): _parametros_zona(hallazgos, z) for z in zonas},
        efecto_pago_repartidores_pct=_efecto_pago(hallazgos),
        variacion_proyeccion_pct=_variacion_proyeccion(hallazgos),
    )


# --- Serialización a diccionario: los nombres salen de los campos de los dataclasses ---

def _clave_json(clave: object) -> str:
    return clave.value if isinstance(clave, StrEnum) else str(clave)


def _a_plano(valor: object) -> Any:
    if isinstance(valor, StrEnum):
        return valor.value
    if is_dataclass(valor) and not isinstance(valor, type):
        return {campo.name: _a_plano(getattr(valor, campo.name)) for campo in fields(valor)}
    if isinstance(valor, Mapping):
        return {_clave_json(k): _a_plano(v) for k, v in valor.items()}
    if isinstance(valor, (tuple, list)):
        return [_a_plano(v) for v in valor]
    return valor


def a_diccionario(parametros: ParametrosModulo2) -> dict[str, Any]:
    return _a_plano(parametros)
