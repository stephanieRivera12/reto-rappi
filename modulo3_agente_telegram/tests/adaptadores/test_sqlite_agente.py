"""Pruebas de los adaptadores SQLite del agente sobre una base real migrada en un directorio temporal."""

import json
import sqlite3
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from agente_telegram.adaptadores.sqlite.alertas_del_dia import SqliteAlertasDelDia
from agente_telegram.adaptadores.sqlite.alucinaciones import SqliteAlucinaciones
from agente_telegram.adaptadores.sqlite.memoria import SqliteMemoriaEnvios
from agente_telegram.adaptadores.sqlite.similares import SqliteSimilares
from agente_telegram.dominio.similares import ClaveSimilar
from agente_telegram.dominio.tipos import (
    AlertaDelDia,
    Alucinacion,
    BandaLluvia,
    Cifra,
    EnvioCanal,
    EventosSimilares,
    IdMensajeCanal,
    NombreModelo,
    OrigenTexto,
    ResultadoVerificacion,
    TextoMensaje,
    TipoEnvio,
)
from fabrica_avisos_agente import SANTIAGO, aviso, referencia_agente
from motor_alertas.adaptadores.sqlite.aviso_json import a_json
from motor_alertas.adaptadores.sqlite.conexion import abrir
from motor_alertas.adaptadores.sqlite.esquema import SqliteEsquema
from motor_alertas.adaptadores.sqlite.referencia import SqliteReferencia
from motor_alertas.dominio.tipos import (
    MmPorHora,
    Mxn,
    NivelRiesgo,
    Ratio,
    TipoAviso,
)

MONTERREY = ZoneInfo("America/Monterrey")
AHORA = datetime(2026, 3, 12, 17, 5, tzinfo=MONTERREY)
HORAS_DEL_DIA = 24
HORAS_PICO = frozenset({18, 19, 20})
SQL_ALERTA = (
    "INSERT INTO alertas (zona_id, nivel, estado, mm_h, ratio_proyectado, abierta_en, actualizada_en) "
    "VALUES ((SELECT id FROM zonas WHERE nombre = ?), 'ALTO', 'cerrada', 1, 1, 'x', 'x')"
)
SQL_MENSAJE = (
    "INSERT INTO mensajes (alerta_id, revision_en, tipo, aviso_json, creado_en) "
    "VALUES (?, ?, ?, ?, 'x')"
)


@pytest.fixture
def ruta(tmp_path: Path) -> Path:
    destino = tmp_path / "agente.db"
    SqliteEsquema(destino).migrar()
    return destino


def _filas(ruta: Path, tabla: str) -> list[sqlite3.Row]:
    conexion = abrir(ruta)
    try:
        return conexion.execute(f"SELECT * FROM {tabla} ORDER BY 1").fetchall()  # noqa: S608
    finally:
        conexion.close()


def _envio(
    tipo: TipoEnvio = TipoEnvio.ABRE,
    publicado_en: datetime = AHORA,
    fecha_resumen: date | None = None,
    zona: str | None = "Santiago",
    pago_a: float | None = 78,
) -> EnvioCanal:
    return EnvioCanal(
        tipo=tipo,
        zona=None if zona is None else SANTIAGO,
        nivel=NivelRiesgo.ALTO,
        pago_a=None if pago_a is None else Mxn(pago_a),
        fecha_resumen=fecha_resumen,
        origen=OrigenTexto.LLM,
        id_mensaje=IdMensajeCanal("42"),
        publicado_en=publicado_en,
    )


def _resumen(fecha: date) -> EnvioCanal:
    return _envio(TipoEnvio.RESUMEN, fecha_resumen=fecha, zona=None, pago_a=None)


def test_guarda_alucinacion_con_listas_json(ruta):
    alucinacion = Alucinacion(
        revision_en=AHORA,
        zonas=(SANTIAGO,),
        modelo=NombreModelo("gemini-flash"),
        intento=2,
        texto_llm=TextoMensaje("Pago 99 en Santiago"),
        verificacion=ResultadoVerificacion(
            faltantes=(Cifra("pago_a", "78", True),), inventadas=("99",)
        ),
        creada_en=AHORA + timedelta(seconds=3),
    )
    SqliteAlucinaciones(ruta).guardar(alucinacion)

    (fila,) = _filas(ruta, "alucinaciones")
    assert fila["revision_en"] == AHORA.isoformat()
    assert json.loads(fila["zonas_json"]) == ["Santiago"]
    assert fila["modelo"] == "gemini-flash"
    assert fila["intento"] == 2
    assert fila["texto_llm"] == "Pago 99 en Santiago"
    assert json.loads(fila["faltantes_json"]) == [{"etiqueta": "pago_a", "texto": "78"}]
    assert json.loads(fila["inventadas_json"]) == ["99"]
    assert fila["creada_en"] == (AHORA + timedelta(seconds=3)).isoformat()


def test_memoria_recientes_respeta_desde(ruta):
    memoria = SqliteMemoriaEnvios(ruta)
    viejo = _envio(publicado_en=AHORA - timedelta(minutes=90))
    limite = _envio(publicado_en=AHORA - timedelta(minutes=60))
    nuevo = _envio(TipoEnvio.ESCALA, publicado_en=AHORA - timedelta(minutes=5))
    memoria.anotar((viejo, limite, nuevo))

    recientes = memoria.recientes(AHORA - timedelta(minutes=60))

    assert recientes == (limite, nuevo)


def test_memoria_compara_instantes_aunque_cambie_el_desfase(ruta):
    memoria = SqliteMemoriaEnvios(ruta)
    en_utc = _envio(publicado_en=(AHORA - timedelta(minutes=10)).astimezone(UTC))
    memoria.anotar((en_utc,))

    assert len(memoria.recientes(AHORA - timedelta(minutes=30))) == 1
    assert memoria.recientes(AHORA - timedelta(minutes=5)) == ()


def test_memoria_conserva_los_campos_de_un_envio(ruta):
    memoria = SqliteMemoriaEnvios(ruta)
    sin_zona = replace(_resumen(date(2026, 3, 12)), id_mensaje=None)
    memoria.anotar((sin_zona,))

    assert memoria.recientes(AHORA - timedelta(hours=1)) == (sin_zona,)


def test_memoria_resumen_enviado(ruta):
    memoria = SqliteMemoriaEnvios(ruta)
    dia = date(2026, 3, 12)
    assert not memoria.resumen_enviado(dia)

    memoria.anotar((_envio(), _resumen(dia)))

    assert memoria.resumen_enviado(dia)
    assert not memoria.resumen_enviado(date(2026, 3, 13))


def test_segundo_resumen_del_mismo_dia_es_rechazado(ruta):
    memoria = SqliteMemoriaEnvios(ruta)
    dia = date(2026, 3, 12)
    memoria.anotar((_resumen(dia),))

    with pytest.raises(sqlite3.IntegrityError):
        memoria.anotar((_envio(), _resumen(dia)))

    assert len(_filas(ruta, "envios_canal")) == 1


def _con_referencia(ruta: Path) -> SqliteReferencia:
    base = referencia_agente()
    zona = replace(base.zonas[0], base_por_hora=(Ratio(1.0),) * HORAS_DEL_DIA)
    referencia = SqliteReferencia(ruta)
    referencia.reemplazar(replace(base, zonas=(zona,)))
    return referencia


def _similares(horas: int) -> EventosSimilares:
    return EventosSimilares(horas_parecidas=horas, horas_saturadas=horas - 1, ratio_mediano=Ratio(2.0))


def test_similares_reemplaza_y_consulta_por_banda_y_pico(ruta):
    referencia = _con_referencia(ruta)
    similares = SqliteSimilares(ruta, referencia)
    pico_moderada = _similares(8)
    fuera_moderada = _similares(6)
    pico_fuerte = _similares(5)
    similares.reemplazar(
        {
            ClaveSimilar(SANTIAGO, True, BandaLluvia.MODERADA): pico_moderada,
            ClaveSimilar(SANTIAGO, False, BandaLluvia.MODERADA): fuera_moderada,
            ClaveSimilar(SANTIAGO, True, BandaLluvia.FUERTE): pico_fuerte,
        }
    )

    pico = datetime(2026, 3, 12, 19, tzinfo=MONTERREY)
    fuera = datetime(2026, 3, 12, 11, tzinfo=MONTERREY)
    assert similares.similares(SANTIAGO, pico, MmPorHora(4.0)) == pico_moderada
    assert similares.similares(SANTIAGO, fuera, MmPorHora(4.0)) == fuera_moderada
    assert similares.similares(SANTIAGO, pico, MmPorHora(9.0)) == pico_fuerte
    assert similares.similares(SANTIAGO, fuera, MmPorHora(9.0)) is None
    assert similares.similares(SANTIAGO, pico, MmPorHora(1.0)) is None


def test_similares_reemplazar_descarta_lo_anterior(ruta):
    similares = SqliteSimilares(ruta, _con_referencia(ruta))
    pico = datetime(2026, 3, 12, 19, tzinfo=MONTERREY)
    similares.reemplazar({ClaveSimilar(SANTIAGO, True, BandaLluvia.LIGERA): _similares(7)})
    similares.reemplazar({ClaveSimilar(SANTIAGO, True, BandaLluvia.FUERTE): _similares(5)})

    assert similares.similares(SANTIAGO, pico, MmPorHora(1.0)) is None
    assert similares.similares(SANTIAGO, pico, MmPorHora(9.0)) == _similares(5)


def test_similares_lluvia_cero_devuelve_none(ruta):
    similares = SqliteSimilares(ruta, _con_referencia(ruta))
    similares.reemplazar({ClaveSimilar(SANTIAGO, True, BandaLluvia.LIGERA): _similares(7)})
    pico = datetime(2026, 3, 12, 19, tzinfo=MONTERREY)

    assert similares.similares(SANTIAGO, pico, MmPorHora(0.0)) is None


def test_similares_zona_desconocida_devuelve_none(ruta):
    similares = SqliteSimilares(ruta, _con_referencia(ruta))
    otra = replace(aviso(), zona="Otra").zona
    pico = datetime(2026, 3, 12, 19, tzinfo=MONTERREY)

    assert similares.similares(otra, pico, MmPorHora(4.0)) is None


def _mensaje(ruta: Path, revision: datetime, tipo: TipoAviso, mm: float = 7.2, ratio: float = 1.9):
    nivel = NivelRiesgo.ALTO
    avis = aviso(tipo=tipo, nivel=nivel, mm=mm, ratio=ratio)
    conexion = abrir(ruta)
    try:
        alerta_id = conexion.execute(SQL_ALERTA, (SANTIAGO,)).lastrowid
        conexion.execute(SQL_MENSAJE, (alerta_id, revision.isoformat(), tipo.value, a_json(avis)))
    finally:
        conexion.close()


def test_alertas_del_dia_lee_solo_esa_fecha_sin_cierres(ruta):
    _con_referencia(ruta)
    dia = datetime(2026, 3, 12, 17, 5, tzinfo=MONTERREY)
    _mensaje(ruta, dia, TipoAviso.ABRE, mm=7.2, ratio=1.9)
    _mensaje(ruta, dia + timedelta(hours=1), TipoAviso.SUBE, mm=8.0, ratio=2.2)
    _mensaje(ruta, dia + timedelta(hours=2), TipoAviso.ESCALA)
    _mensaje(ruta, dia + timedelta(hours=3), TipoAviso.CIERRA)
    _mensaje(ruta, dia + timedelta(days=1), TipoAviso.ABRE)
    _mensaje(ruta, dia - timedelta(days=1), TipoAviso.ABRE)

    alertas = SqliteAlertasDelDia(ruta).del_dia(date(2026, 3, 12))

    assert alertas == (
        AlertaDelDia(SANTIAGO, datetime(2026, 3, 12, 18, tzinfo=MONTERREY), NivelRiesgo.ALTO, MmPorHora(7.2), Ratio(1.9)),
        AlertaDelDia(SANTIAGO, datetime(2026, 3, 12, 19, tzinfo=MONTERREY), NivelRiesgo.ALTO, MmPorHora(8.0), Ratio(2.2)),
        AlertaDelDia(SANTIAGO, datetime(2026, 3, 12, 20, tzinfo=MONTERREY), NivelRiesgo.ALTO, MmPorHora(7.2), Ratio(1.9)),
    )


def test_alertas_del_dia_sin_mensajes_devuelve_vacio(ruta):
    assert SqliteAlertasDelDia(ruta).del_dia(date(2026, 3, 12)) == ()
