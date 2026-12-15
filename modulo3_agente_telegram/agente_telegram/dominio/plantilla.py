"""Texto de respaldo: alerta agrupada por nivel y resumen diario agrupado por hora."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from agente_telegram.dominio.agregado_dia import agregado_del_dia
from agente_telegram.dominio.formato import (
    ETIQUETA_NIVEL,
    ICONO_NIVEL,
    ORDEN_NIVEL,
    AccionAviso,
    accion_de,
    cierra,
    fecha,
    formato_opcional,
    hora,
    hora_limite,
    intensidad,
    mm,
    mxn,
    nombre_visible,
    ratio,
    ratio_promedio,
    total_aciertos,
    total_en_seguimiento,
    total_falsos_positivos,
    total_saturaron,
)
from agente_telegram.dominio.tabla import MARCA_MONOESPACIO, tabla, tabla_con_pie
from agente_telegram.dominio.tipos import AgregadoDia, Desviacion, ImpactoDia, TextoMensaje
from motor_alertas.dominio.tipos import Aviso, GrupoAvisos, NivelRiesgo, TipoAviso

SEPARADOR_BLOQUES = "\n\n"
SEPARADOR_LINEAS = "\n"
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
PIE_BAJO = "🟢 Poca probabilidad de saturación"
FORMATO_PIE_AJUSTA = "⏰ Ajusta antes de las {hora}"
FORMATO_ACCION_VIGILA = "Vigila las zonas {nivel} hasta las {hora}."
FORMATO_ACCION_BAJO = "Sin cambios en las zonas {nivel}: poca probabilidad de saturación."
FORMATO_ACCION_AJUSTA = "Ajusta las zonas {nivel} antes de las {hora}."
FORMATO_NUMERADA = "{numero}. {accion}"
FORMATO_CAMBIO = "{vineta}{zona}: {antes}{flecha}{ahora}"
PRIMER_NUMERO = 1

ENCABEZADO_RESUMEN = "📊 RESUMEN DIARIO | MONTERREY"
SIN_ALERTAS = "sin alertas"
NOTA_VIVO = "Sin pedidos reales en vivo: solo se compara la lluvia."
ALERTA_SINGULAR, ALERTA_PLURAL = "alerta", "alertas"
SATURACION_SINGULAR, SATURACION_PLURAL = "saturación", "saturaciones"
FALSO_POSITIVO_SINGULAR, FALSO_POSITIVO_PLURAL = "falso positivo", "falsos positivos"
ACIERTO_SINGULAR, ACIERTO_PLURAL = "acierto", "aciertos"
FORMATO_SEGUIMIENTO = "{total} en seguimiento"
TITULO_BALANCE = "🔎 BALANCE DEL DÍA"
TITULO_RATIO = "📈 PROYECTADO VS. REAL"
COLUMNAS_RATIO = ("Hora", "Ratio proy.", "Ratio real")
ETIQUETA_PROMEDIO = "Prom."
NOTA_PROMEDIOS = "Promedios calculados sobre las alertas de cada horario."
TITULO_LLUVIA = "🌧️ LLUVIA PROYECTADA VS. REAL"
FORMATO_LLUVIA_HORA = "{hora} · {pronosticada} → {real} mm/h"
SIN_DATO = "sin dato"
TITULO_DESVIACIONES = "⚠️ PRINCIPALES DESVIACIONES"
FORMATO_DESVIACION_PRIMERA = "{vineta}{zona} {hora}: ratio {proyectado} proyectado vs. {real} real"
FORMATO_DESVIACION = "{vineta}{zona} {hora}: {proyectado} vs. {real}"
BALANCE_SIN_ALERTAS = "No hubo alertas de lluvia."
FORMATO_BALANCE_CONTEO = (
    "{saturaron} de {total} alertas saturaron: {aciertos} aciertos, {falsos} falsos positivos "
    "y {seguimiento} en seguimiento."
)
FORMATO_BALANCE_PROMEDIO = "Ratio promedio: {proyectado} proyectado vs. {real} real."
FORMATO_BALANCE_VIVO = "{falsos} de {total} alertas fueron falsos positivos: no llovió donde se pronosticó."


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
    return SEPARADOR_LINEAS.join((titulo, tabla(COLUMNAS_NIVEL, filas), _pie_seccion(seccion)))


def _pie_seccion(seccion: _Seccion) -> str:
    if seccion.nivel is NivelRiesgo.BAJO:
        return PIE_BAJO
    return (FORMATO_PIE_VIGILA if seccion.mantiene else FORMATO_PIE_AJUSTA).format(hora=hora(seccion.limite))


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
    if seccion.nivel is NivelRiesgo.BAJO:
        return FORMATO_ACCION_BAJO.format(nivel=ETIQUETA_NIVEL[seccion.nivel])
    formato = FORMATO_ACCION_VIGILA if seccion.mantiene else FORMATO_ACCION_AJUSTA
    return formato.format(nivel=ETIQUETA_NIVEL[seccion.nivel], hora=hora(seccion.limite))


def plantilla_resumen(impacto: ImpactoDia) -> TextoMensaje:
    """El resumen completo con el balance de respaldo (sin LLM)."""
    return mensaje_resumen(impacto, balance_respaldo(impacto))


def mensaje_resumen(impacto: ImpactoDia, balance: str) -> TextoMensaje:
    """Totales, el balance (del LLM o de respaldo) y el detalle por hora con cifras exactas."""
    agregado = agregado_del_dia(impacto)
    partes = (
        _cabecera_resumen(impacto),
        f"{TITULO_BALANCE}{SEPARADOR_LINEAS}{_sin_marcas(balance)}",
        _ratio_por_hora(agregado),
        _lluvia_por_hora(agregado),
        _desviaciones(agregado),
    )
    return TextoMensaje(SEPARADOR_BLOQUES.join(parte for parte in partes if parte))


def balance_respaldo(impacto: ImpactoDia) -> str:
    """El balance sin interpretar: conteos y, con ratio real, el promedio proyectado contra el real."""
    total = len(impacto.impactos)
    falsos = total_falsos_positivos(impacto)
    if not total:
        return BALANCE_SIN_ALERTAS
    if not impacto.con_ratio_real:
        return FORMATO_BALANCE_VIVO.format(falsos=falsos, total=total)
    conteo = FORMATO_BALANCE_CONTEO.format(
        saturaron=total_saturaron(impacto), total=total, aciertos=total_aciertos(impacto),
        falsos=falsos, seguimiento=total_en_seguimiento(impacto),
    )
    return SEPARADOR_LINEAS.join((conteo, *_promedio_balance(agregado_del_dia(impacto))))


def _promedio_balance(agregado: AgregadoDia) -> tuple[str, ...]:
    """Sin ratio real en las horas alertadas no hay con qué comparar."""
    if agregado.promedio_real is None:
        return ()
    return (
        FORMATO_BALANCE_PROMEDIO.format(
            proyectado=ratio_promedio(agregado.promedio_proyectado),
            real=ratio_promedio(agregado.promedio_real),
        ),
    )


def _cabecera_resumen(impacto: ImpactoDia) -> str:
    dia = fecha(impacto.fecha)
    if not impacto.impactos:
        return SEPARADOR_LINEAS.join((ENCABEZADO_RESUMEN, f"{dia}{SEPARADOR_PARTES}{SIN_ALERTAS}"))
    totales = SEPARADOR_PARTES.join((dia, *_totales_resumen(impacto)))
    nota = () if impacto.con_ratio_real else (NOTA_VIVO,)
    return SEPARADOR_LINEAS.join((ENCABEZADO_RESUMEN, totales, *nota))


def _totales_resumen(impacto: ImpactoDia) -> Iterable[str]:
    yield _contar(len(impacto.impactos), ALERTA_SINGULAR, ALERTA_PLURAL)
    if impacto.con_ratio_real:
        yield _contar(total_saturaron(impacto), SATURACION_SINGULAR, SATURACION_PLURAL)
        yield _contar(total_aciertos(impacto), ACIERTO_SINGULAR, ACIERTO_PLURAL)
    yield _contar(total_falsos_positivos(impacto), FALSO_POSITIVO_SINGULAR, FALSO_POSITIVO_PLURAL)
    if impacto.con_ratio_real and (seguimiento := total_en_seguimiento(impacto)):
        yield FORMATO_SEGUIMIENTO.format(total=seguimiento)


def _contar(cantidad: int, singular: str, plural: str) -> str:
    return f"{cantidad} {singular if cantidad == 1 else plural}"


def _ratio_por_hora(agregado: AgregadoDia) -> str:
    if agregado.promedio_real is None:
        return ""
    filas = tuple(
        (
            hora(h.hora),
            ratio_promedio(h.ratio_proyectado),
            formato_opcional(h.ratio_real, ratio_promedio) or SIN_DATO,
        )
        for h in agregado.por_hora
    )
    pie = (ETIQUETA_PROMEDIO, ratio_promedio(agregado.promedio_proyectado), ratio_promedio(agregado.promedio_real))
    cuadro = tabla_con_pie(COLUMNAS_RATIO, filas, pie)
    return SEPARADOR_LINEAS.join((TITULO_RATIO, cuadro, NOTA_PROMEDIOS))


def _lluvia_por_hora(agregado: AgregadoDia) -> str:
    if not agregado.por_hora:
        return ""
    lineas = (
        FORMATO_LLUVIA_HORA.format(
            hora=hora(h.hora),
            pronosticada=mm(h.mm_pronosticada),
            real=formato_opcional(h.mm_real, mm) or SIN_DATO,
        )
        for h in agregado.por_hora
    )
    return SEPARADOR_LINEAS.join((TITULO_LLUVIA, *lineas))


def _desviaciones(agregado: AgregadoDia) -> str:
    if not agregado.desviaciones:
        return ""
    primera, *resto = agregado.desviaciones
    lineas = (
        _linea_desviacion(primera, FORMATO_DESVIACION_PRIMERA),
        *(_linea_desviacion(d, FORMATO_DESVIACION) for d in resto),
    )
    return SEPARADOR_LINEAS.join((TITULO_DESVIACIONES, *lineas))


def _linea_desviacion(desviacion: Desviacion, formato: str) -> str:
    alerta = desviacion.alerta
    return formato.format(
        vineta=VINETA, zona=nombre_visible(alerta.zona), hora=hora(alerta.hora),
        proyectado=ratio(alerta.ratio), real=ratio(desviacion.ratio_real),
    )
