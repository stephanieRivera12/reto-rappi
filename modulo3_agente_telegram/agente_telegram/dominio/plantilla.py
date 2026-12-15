"""Texto de respaldo: alerta agrupada por nivel y resumen diario."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from agente_telegram.dominio.formato import (
    ETIQUETA_NIVEL,
    ICONO_NIVEL,
    ORDEN_NIVEL,
    AccionAviso,
    accion_de,
    cierra,
    fecha,
    hora,
    hora_limite,
    intensidad,
    mm,
    mxn,
    nombre_visible,
    ratio,
    total_falsos_positivos,
    total_saturaron,
)
from agente_telegram.dominio.tabla import MARCA_MONOESPACIO, tabla
from agente_telegram.dominio.tipos import ImpactoAlerta, ImpactoDia, TextoMensaje
from motor_alertas.dominio.tipos import Aviso, GrupoAvisos, NivelRiesgo, TipoAviso

SEPARADOR_BLOQUES = "\n\n"
SEPARADOR_LINEAS = "\n"
ETIQUETA_FALSO_POSITIVO = "falso positivo"
SEPARADOR_PARTES = " · "

ENCABEZADO = "🚨 ALERTA OPERATIVA | MONTERREY"
TITULO_CAMBIOS = "⚠️ CAMBIOS RELEVANTES"
TITULO_ACCION = "📌 ACCIÓN DE OPERACIONES"
FORMATO_TITULO_TERMINAN = "✅ TERMINAN — {zonas}"
COLUMNAS_NIVEL = ("Zona", "Earnings", "Ratio")
COLUMNAS_TERMINAN = ("Zona", "Earnings")
FLECHA = " → "
VINETA = "• "
MAXIMO_ACCIONES = 3
ACCION_TERMINAN = "Regresa los earnings de las zonas que terminan."
FORMATO_ACTUALIZACION = "Actualización {hora}"
FORMATO_PROXIMA = "Próxima evaluación {hora}"
FORMATO_LLUVIA = "lluvia {intensidad}"
FORMATO_MM = "{hasta}{mm} mm/h"
PREFIJO_HASTA = "hasta "
FORMATO_ZONA = "{total} zona"
FORMATO_ZONAS = "{total} zonas"
FORMATO_TITULO_SECCION = "{icono} {nivel} — {zonas}"
FORMATO_PIE_VIGILA = "👀 Mantén y vigila hasta las {hora}"
FORMATO_PIE_AJUSTA = "⏰ Ajusta antes de las {hora}"
FORMATO_ACCION_VIGILA = "Vigila las zonas {nivel} hasta las {hora}."
FORMATO_ACCION_AJUSTA = "Ajusta las zonas {nivel} antes de las {hora}."
FORMATO_NUMERADA = "{numero}. {accion}"
FORMATO_CAMBIO = "{vineta}{zona}: {antes}{flecha}{ahora}"
PRIMER_NUMERO = 1


@dataclass(frozen=True, slots=True)
class _ClaveSeccion:
    """Zonas con el mismo nivel y la misma hora límite van juntas."""

    nivel: NivelRiesgo
    limite: datetime

    @property
    def orden(self) -> tuple[int, datetime]:
        """La más grave primero; en el mismo nivel, la hora límite más próxima primero."""
        return -ORDEN_NIVEL[self.nivel], self.limite


@dataclass(frozen=True, slots=True)
class _Seccion:
    nivel: NivelRiesgo
    limite: datetime
    avisos: tuple[Aviso, ...]

    @property
    def mantiene(self) -> bool:
        return accion_de(self.avisos[0]) is AccionAviso.MANTENER


def plantilla(grupo: GrupoAvisos, proxima: datetime) -> TextoMensaje:
    """El mensaje completo con la acción de respaldo (sin LLM)."""
    return mensaje_alerta(grupo, accion_respaldo(grupo), proxima)


def mensaje_alerta(grupo: GrupoAvisos, accion: str, proxima: datetime) -> TextoMensaje:
    """Cuerpo con cifras exactas, la acción (del LLM o de respaldo) y la próxima evaluación.

    Tres parámetros: el grupo, el texto de la acción y la hora de la próxima evaluación vienen de
    fuentes distintas (motor, LLM o respaldo, configuración).
    """
    partes = (
        _encabezado(grupo),
        *(_texto_seccion(s) for s in _secciones(grupo)),
        _terminan(grupo),
        _cambios(grupo),
        f"{TITULO_ACCION}{SEPARADOR_LINEAS}{_sin_marcas(accion)}",
        FORMATO_PROXIMA.format(hora=hora(proxima)),
    )
    return TextoMensaje(SEPARADOR_BLOQUES.join(parte for parte in partes if parte))


def _sin_marcas(accion: str) -> str:
    """La acción viene del LLM: no puede abrir ni cerrar un bloque monoespaciado."""
    lineas = (linea for linea in accion.split(SEPARADOR_LINEAS) if MARCA_MONOESPACIO not in linea)
    return SEPARADOR_LINEAS.join(lineas)


def accion_respaldo(grupo: GrupoAvisos) -> str:
    """Hasta tres acciones numeradas, de la sección más grave a la menos grave."""
    terminan = (ACCION_TERMINAN,) if _cierres(grupo) else ()
    acciones = (*(_accion_seccion(s) for s in _secciones(grupo)), *terminan)
    return SEPARADOR_LINEAS.join(
        FORMATO_NUMERADA.format(numero=numero, accion=accion)
        for numero, accion in enumerate(acciones[:MAXIMO_ACCIONES], start=PRIMER_NUMERO)
    )


def _vigentes(grupo: GrupoAvisos) -> tuple[Aviso, ...]:
    return tuple(p.aviso for p in grupo.avisos if not cierra(p.aviso))


def _cierres(grupo: GrupoAvisos) -> tuple[Aviso, ...]:
    return tuple(p.aviso for p in grupo.avisos if cierra(p.aviso))


def _encabezado(grupo: GrupoAvisos) -> str:
    total = len(grupo.avisos)
    actualizacion = FORMATO_ACTUALIZACION.format(hora=hora(grupo.revision_en))
    partes = (actualizacion, *_lluvia(_vigentes(grupo)), _zonas(total))
    return f"{ENCABEZADO}{SEPARADOR_LINEAS}{SEPARADOR_PARTES.join(partes)}"


def _lluvia(avisos: tuple[Aviso, ...]) -> tuple[str, ...]:
    """Intensidad y mm/h de la zona con más lluvia; "hasta" si las zonas difieren."""
    con_lluvia = [a for a in avisos if intensidad(a)]
    if not con_lluvia:
        return ()
    mayor = max(con_lluvia, key=lambda a: a.mm)
    hasta = PREFIJO_HASTA if len({mm(a.mm) for a in con_lluvia}) > 1 else ""
    return (
        FORMATO_LLUVIA.format(intensidad=intensidad(mayor)),
        FORMATO_MM.format(hasta=hasta, mm=mm(mayor.mm)),
    )


def _zonas(total: int) -> str:
    return (FORMATO_ZONA if total == 1 else FORMATO_ZONAS).format(total=total)


def _secciones(grupo: GrupoAvisos) -> tuple[_Seccion, ...]:
    claves = sorted({_clave(grupo, a) for a in _vigentes(grupo)}, key=lambda c: c.orden)
    return tuple(_Seccion(c.nivel, c.limite, _de_la_clave(grupo, c)) for c in claves)


def _clave(grupo: GrupoAvisos, aviso: Aviso) -> _ClaveSeccion:
    return _ClaveSeccion(aviso.nivel, hora_limite(grupo.revision_en, aviso))


def _de_la_clave(grupo: GrupoAvisos, clave: _ClaveSeccion) -> tuple[Aviso, ...]:
    return tuple(a for a in _vigentes(grupo) if _clave(grupo, a) == clave)


def _texto_seccion(seccion: _Seccion) -> str:
    titulo = FORMATO_TITULO_SECCION.format(
        icono=ICONO_NIVEL[seccion.nivel],
        nivel=ETIQUETA_NIVEL[seccion.nivel],
        zonas=_zonas(len(seccion.avisos)),
    )
    filas = tuple((nombre_visible(a.zona), _earnings(a), ratio(a.ratio)) for a in seccion.avisos)
    pie = (FORMATO_PIE_VIGILA if seccion.mantiene else FORMATO_PIE_AJUSTA).format(hora=hora(seccion.limite))
    return SEPARADOR_LINEAS.join((titulo, tabla(COLUMNAS_NIVEL, filas), pie))


def _earnings(aviso: Aviso) -> str:
    if not accion_de(aviso).muestra_pago_a:
        return mxn(aviso.pago_de)
    return f"{mxn(aviso.pago_de)}{FLECHA}{mxn(aviso.pago_a)}"


def _terminan(grupo: GrupoAvisos) -> str:
    cierres = _cierres(grupo)
    if not cierres:
        return ""
    filas = tuple((nombre_visible(a.zona), _earnings(a)) for a in cierres)
    titulo = FORMATO_TITULO_TERMINAN.format(zonas=_zonas(len(cierres)))
    return SEPARADOR_LINEAS.join((titulo, tabla(COLUMNAS_TERMINAN, filas)))


def _cambios(grupo: GrupoAvisos) -> str:
    escaladas = [a for a in _vigentes(grupo) if a.tipo is TipoAviso.ESCALA and a.nivel_anterior]
    if not escaladas:
        return ""
    lineas = (
        FORMATO_CAMBIO.format(
            vineta=VINETA, zona=nombre_visible(a.zona), flecha=FLECHA,
            antes=ETIQUETA_NIVEL[a.nivel_anterior], ahora=ETIQUETA_NIVEL[a.nivel],
        )
        for a in escaladas
    )
    return SEPARADOR_LINEAS.join((TITULO_CAMBIOS, *lineas))


def _accion_seccion(seccion: _Seccion) -> str:
    formato = FORMATO_ACCION_VIGILA if seccion.mantiene else FORMATO_ACCION_AJUSTA
    return formato.format(nivel=ETIQUETA_NIVEL[seccion.nivel], hora=hora(seccion.limite))


def plantilla_resumen(impacto: ImpactoDia) -> TextoMensaje:
    if not impacto.impactos:
        return TextoMensaje(f"📊 Resumen {fecha(impacto.fecha)} · sin alertas")
    total = len(impacto.impactos)
    encabezado = f"📊 Resumen {fecha(impacto.fecha)} · {total} {_alertas(total)}"
    renglones = (_renglon_resumen(i, impacto.con_ratio_real) for i in impacto.impactos)
    lineas = (encabezado, *renglones, _totales(impacto))
    return TextoMensaje(SEPARADOR_LINEAS.join(lineas))


def _alertas(total: int) -> str:
    return "alerta" if total == 1 else "alertas"


def _renglon_resumen(impacto: ImpactoAlerta, con_ratio_real: bool) -> str:
    alerta = impacto.alerta
    partes = [f"{alerta.zona} {hora(alerta.hora)}"]
    partes.extend(_partes_proyeccion(impacto, con_ratio_real))
    if impacto.falso_positivo:
        partes.append(ETIQUETA_FALSO_POSITIVO)
    return SEPARADOR_PARTES.join(partes)


def _partes_proyeccion(impacto: ImpactoAlerta, con_ratio_real: bool) -> Iterable[str]:
    alerta, real = impacto.alerta, impacto.real
    if con_ratio_real and real is not None and real.ratio is not None:
        yield f"ratio {ratio(alerta.ratio)} → real {ratio(real.ratio)}"
    real_mm = mm(real.mm) if real is not None else "sin dato"
    yield f"lluvia {mm(alerta.mm)} → {real_mm} mm/h"


def _totales(impacto: ImpactoDia) -> str:
    total = len(impacto.impactos)
    falsos = total_falsos_positivos(impacto)
    if not impacto.con_ratio_real:
        return f"Falsos positivos {falsos} de {total} · sin pedidos reales en vivo"
    saturaron = total_saturaron(impacto)
    return f"Saturaron {saturaron} de {total} · falsos positivos {falsos}"

