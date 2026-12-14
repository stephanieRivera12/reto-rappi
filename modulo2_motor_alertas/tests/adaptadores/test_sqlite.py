"""Pruebas del adaptador SQLite sobre una base real en un directorio temporal."""

import sqlite3
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from motor_alertas.adaptadores.sqlite.alertas import SqliteAlertas
from motor_alertas.adaptadores.sqlite.bandeja import SqliteBandejaSalida
from motor_alertas.adaptadores.sqlite.conexion import abrir
from motor_alertas.adaptadores.sqlite.esquema import SqliteEsquema
from motor_alertas.adaptadores.sqlite.referencia import SqliteReferencia
from motor_alertas.dominio.tipos import (
    Accion,
    Alerta,
    Aviso,
    Decision,
    MmPorHora,
    Mxn,
    NivelRiesgo,
    NombreZona,
    Proyeccion,
    Ratio,
    TipoAviso,
)

TABLAS_ESPERADAS = {
    "zonas",
    "base_ratio",
    "zonas_secundarias",
    "parametros_modulo1",
    "alertas",
    "mensajes",
}
VERSION_INICIAL = 1
ZONAS_REALES = 14
FILAS_BASE_RATIO = 14 * 24
REVISION_1 = datetime(2026, 3, 10, 20, 0, tzinfo=UTC)
REVISION_2 = datetime(2026, 3, 10, 21, 0, tzinfo=UTC)
HORIZONTE_H = 1
MINUTOS_PARA_ACTUAR = 45
NOMBRE_HOSTIL = 'O\'Higgins"; DROP TABLE zonas;--'
ERROR_DE_ENVIO = "sin conexión"


@pytest.fixture
def ruta(tmp_path: Path) -> Path:
    SqliteEsquema(tmp_path / "alertas.db").migrar()
    return tmp_path / "alertas.db"


@pytest.fixture
def con_referencia(ruta: Path, referencia_real) -> Path:
    SqliteReferencia(ruta).reemplazar(referencia_real)
    return ruta


def _nombre(referencia, posicion: int = 0) -> NombreZona:
    return referencia.zonas[posicion].nombre


def _alerta(zona: NombreZona, nivel=NivelRiesgo.MEDIO, earnings=None, momento=REVISION_1) -> Alerta:
    return Alerta(None, zona, nivel, MmPorHora(2.5), Ratio(1.3), earnings, REVISION_1, momento)


def _aviso(zona: NombreZona, tipo=TipoAviso.ABRE, pago_a=None) -> Aviso:
    return Aviso(
        zona=zona,
        tipo=tipo,
        nivel=NivelRiesgo.MEDIO,
        nivel_anterior=None,
        mm=MmPorHora(2.5),
        ratio=Ratio(1.3),
        pago_de=Mxn(42.0),
        pago_a=pago_a,
        secundarias=(NombreZona("Vecina Ñandú"),),
        horizonte_h=HORIZONTE_H,
        minutos_para_actuar=MINUTOS_PARA_ACTUAR,
    )


def _decision(zona: NombreZona, accion=Accion.ABRIR, tipo=TipoAviso.ABRE, **extra) -> Decision:
    alerta = _alerta(zona, **extra)
    proyeccion = Proyeccion(zona, REVISION_2, alerta.mm, alerta.ratio, alerta.nivel, None)
    return Decision(zona, accion, proyeccion, alerta, _aviso(zona, tipo), "prueba")


def _filas(ruta: Path, tabla: str) -> int:
    conexion = abrir(ruta)
    try:
        return conexion.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]
    finally:
        conexion.close()


def test_migrar_crea_las_seis_tablas(tmp_path):
    ruta = tmp_path / "nueva" / "alertas.db"
    version = SqliteEsquema(ruta).migrar()
    conexion = abrir(ruta)
    tablas = {f[0] for f in conexion.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    guardada = conexion.execute("PRAGMA user_version").fetchone()[0]
    conexion.close()
    assert TABLAS_ESPERADAS <= tablas
    assert version == guardada == VERSION_INICIAL


def test_migrar_dos_veces_no_cambia_nada(con_referencia, referencia_real):
    zona = _nombre(referencia_real)
    SqliteAlertas(con_referencia).guardar(REVISION_1, (_decision(zona),))
    version = SqliteEsquema(con_referencia).migrar()
    assert version == VERSION_INICIAL
    assert list(SqliteAlertas(con_referencia).abiertas()) == [zona]


def test_indice_rechaza_segunda_alerta_abierta(con_referencia, referencia_real):
    zona = _nombre(referencia_real)
    SqliteAlertas(con_referencia).guardar(REVISION_1, (_decision(zona),))
    conexion = abrir(con_referencia)
    with pytest.raises(sqlite3.IntegrityError):
        conexion.execute(
            "INSERT INTO alertas (zona_id, nivel, estado, mm_h, ratio_proyectado, abierta_en, "
            "actualizada_en) SELECT id, 'MEDIO', 'abierta', 1, 1, 'x', 'x' FROM zonas WHERE nombre = ?",
            (zona,),
        )
    conexion.close()


def test_reemplazar_referencia_conserva_ids_y_alertas(con_referencia, referencia_real):
    zona = _nombre(referencia_real)
    SqliteAlertas(con_referencia).guardar(REVISION_1, (_decision(zona),))
    antes = abrir(con_referencia).execute("SELECT id FROM zonas WHERE nombre = ?", (zona,)).fetchone()[0]
    SqliteReferencia(con_referencia).reemplazar(referencia_real)
    despues = abrir(con_referencia).execute("SELECT id FROM zonas WHERE nombre = ?", (zona,)).fetchone()[0]
    assert antes == despues
    assert zona in SqliteAlertas(con_referencia).abiertas()
    assert _filas(con_referencia, "base_ratio") == FILAS_BASE_RATIO


def test_leer_referencia_ida_y_vuelta(con_referencia, referencia_real):
    leida = SqliteReferencia(con_referencia).leer()
    assert len(leida.zonas) == ZONAS_REALES
    assert _filas(con_referencia, "base_ratio") == FILAS_BASE_RATIO
    assert leida.parametros == referencia_real.parametros
    assert leida.zonas == referencia_real.zonas


def test_leer_sin_referencia_avisa(ruta):
    from motor_alertas.puertos import ReferenciaInvalida

    with pytest.raises(ReferenciaInvalida):
        SqliteReferencia(ruta).leer()


def test_nombre_con_comillas_no_rompe_sql(ruta, referencia_real):
    zona = replace(referencia_real.zonas[0], nombre=NombreZona(NOMBRE_HOSTIL), secundarias=())
    resto = tuple(replace(z, secundarias=()) for z in referencia_real.zonas[1:])
    referencia = replace(referencia_real, zonas=(zona, *resto))
    SqliteReferencia(ruta).reemplazar(referencia)
    assert SqliteReferencia(ruta).leer().zonas[0].nombre == NOMBRE_HOSTIL
    assert _filas(ruta, "zonas") == ZONAS_REALES


def test_guardar_ciclo_abrir_subir_cerrar(con_referencia, referencia_real):
    zona = _nombre(referencia_real)
    repo = SqliteAlertas(con_referencia)
    repo.guardar(REVISION_1, (_decision(zona),))
    abierta = repo.abiertas()[zona]
    assert abierta.id is not None and abierta.earnings_mxn is None
    subida = _alerta(zona, NivelRiesgo.ALTO, Mxn(60.0), REVISION_2)
    repo.guardar(
        REVISION_2,
        (replace(_decision(zona, Accion.SUBIR, TipoAviso.SUBE), alerta=subida),),
    )
    actual = repo.abiertas()[zona]
    assert (actual.id, actual.nivel, actual.earnings_mxn) == (abierta.id, NivelRiesgo.ALTO, 60.0)
    assert actual.actualizada_en == REVISION_2
    repo.guardar(REVISION_2, (_decision(zona, Accion.CERRAR, TipoAviso.CIERRA),))
    assert repo.abiertas() == {}
    cerrada = abrir(con_referencia).execute("SELECT estado, cerrada_en FROM alertas").fetchone()
    assert tuple(cerrada) == ("cerrada", REVISION_2.isoformat())


def test_nada_no_escribe(con_referencia, referencia_real):
    zona = _nombre(referencia_real)
    sin_aviso = replace(_decision(zona, Accion.NADA), alerta=None, aviso=None)
    SqliteAlertas(con_referencia).guardar(REVISION_1, (sin_aviso,))
    assert _filas(con_referencia, "alertas") == _filas(con_referencia, "mensajes") == 0


def test_guardar_es_atomico(con_referencia, referencia_real):
    primera, segunda = _nombre(referencia_real, 0), _nombre(referencia_real, 1)
    duplicada = (_decision(primera), _decision(segunda), _decision(segunda))
    with pytest.raises(sqlite3.IntegrityError):
        SqliteAlertas(con_referencia).guardar(REVISION_1, duplicada)
    assert _filas(con_referencia, "alertas") == 0
    assert _filas(con_referencia, "mensajes") == 0


def _guardar_dos_revisiones(ruta: Path, referencia) -> None:
    repo = SqliteAlertas(ruta)
    repo.guardar(REVISION_2, (_decision(_nombre(referencia, 2)),))
    repo.guardar(REVISION_1, (_decision(_nombre(referencia, 0)), _decision(_nombre(referencia, 1))))


def test_pendientes_agrupados_por_revision(con_referencia, referencia_real):
    _guardar_dos_revisiones(con_referencia, referencia_real)
    grupos = SqliteBandejaSalida(con_referencia).pendientes()
    assert [g.revision_en for g in grupos] == [REVISION_1, REVISION_2]
    assert [len(g.avisos) for g in grupos] == [2, 1]
    ids = [a.id_mensaje for a in grupos[0].avisos]
    assert ids == sorted(ids)
    assert grupos[0].avisos[0].aviso == _aviso(_nombre(referencia_real, 0))


def test_marcar_enviado(con_referencia, referencia_real):
    _guardar_dos_revisiones(con_referencia, referencia_real)
    bandeja = SqliteBandejaSalida(con_referencia)
    primero = bandeja.pendientes()[0]
    bandeja.marcar_enviado(primero, REVISION_2)
    restantes = bandeja.pendientes()
    assert [g.revision_en for g in restantes] == [REVISION_2]
    enviados = abrir(con_referencia).execute(
        "SELECT enviado_en FROM mensajes WHERE revision_en = ?", (REVISION_1.isoformat(),)
    ).fetchall()
    assert [f[0] for f in enviados] == [REVISION_2.isoformat()] * 2


def test_anotar_fallo_suma_intentos(con_referencia, referencia_real):
    _guardar_dos_revisiones(con_referencia, referencia_real)
    bandeja = SqliteBandejaSalida(con_referencia)
    grupo = bandeja.pendientes()[0]
    bandeja.anotar_fallo(grupo, "primero")
    bandeja.anotar_fallo(grupo, ERROR_DE_ENVIO)
    filas = abrir(con_referencia).execute(
        "SELECT intentos, ultimo_error, enviado_en FROM mensajes WHERE revision_en = ?",
        (REVISION_1.isoformat(),),
    ).fetchall()
    assert [tuple(f) for f in filas] == [(2, ERROR_DE_ENVIO, None)] * 2
    assert len(bandeja.pendientes()) == 2
