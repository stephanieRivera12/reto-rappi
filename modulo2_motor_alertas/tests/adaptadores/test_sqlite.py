"""Pruebas del adaptador SQLite sobre una base real en un directorio temporal."""

import sqlite3
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from motor_alertas.adaptadores.sqlite.alertas import SqliteAlertas
from motor_alertas.adaptadores.sqlite.bandeja import SqliteBandejaSalida
from motor_alertas.adaptadores.sqlite.conexion import abrir
from motor_alertas.adaptadores.sqlite.esquema import SqliteEsquema
from motor_alertas.adaptadores.sqlite.referencia import SqliteReferencia
from motor_alertas.puertos import AlertasCambiaron, ReferenciaInvalida
from motor_alertas.dominio.tipos import (
    Accion,
    Alerta,
    Aviso,
    CambiosAlertas,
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
    "reservas_envio",
}
VERSION_ACTUAL = 4
VERSION_AGENTE = 4
VERSION_ANTERIOR_AGENTE = 3
TABLAS_AGENTE = {
    "alucinaciones": (
        "id", "revision_en", "zonas_json", "modelo", "intento", "texto_llm",
        "faltantes_json", "inventadas_json", "creada_en",
    ),
    "envios_canal": (
        "id", "tipo", "zona", "nivel", "pago_a_mxn", "fecha_resumen",
        "origen_texto", "id_mensaje_canal", "publicado_en",
    ),
    "eventos_similares": (
        "zona", "es_pico", "banda", "horas_parecidas", "horas_saturadas", "ratio_mediano",
    ),
}
VERSION_PREVIA = 2
CARPETA_MIGRACIONES = Path(__file__).parents[2] / "motor_alertas" / "adaptadores" / "sqlite" / "migraciones"
NIVELES_VALIDOS = ("BAJO", "MEDIO", "ALTO", "CRITICO")
NIVEL_INVALIDO = "OTRO"
INSERTAR_ALERTA = (
    "INSERT INTO alertas (zona_id, nivel, estado, mm_h, ratio_proyectado, abierta_en, actualizada_en) "
    "VALUES (1, ?, ?, 1, 1, 'x', 'x')"
)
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


def _guardar(repo: SqliteAlertas, revision: datetime, *decisiones: Decision) -> None:
    """Guarda con las abiertas de ahora como base, igual que una revisión sin interferencias."""
    repo.guardar(CambiosAlertas(revision, decisiones, repo.abiertas()))


def _filas(ruta: Path, tabla: str) -> int:
    conexion = abrir(ruta)
    try:
        return conexion.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]
    finally:
        conexion.close()


def test_migrar_crea_todas_las_tablas(tmp_path):
    ruta = tmp_path / "nueva" / "alertas.db"
    version = SqliteEsquema(ruta).migrar()
    conexion = abrir(ruta)
    tablas = {f[0] for f in conexion.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    guardada = conexion.execute("PRAGMA user_version").fetchone()[0]
    conexion.close()
    assert TABLAS_ESPERADAS <= tablas
    assert version == guardada == VERSION_ACTUAL


def test_migrar_tolera_tablas_ya_creadas_por_otro_proceso(tmp_path):
    """Dos arranques simultáneos: el segundo ve user_version 0 pero las tablas ya existen."""
    ruta = tmp_path / "alertas.db"
    SqliteEsquema(ruta).migrar()
    conexion = abrir(ruta)
    conexion.execute("PRAGMA user_version = 0")
    conexion.close()

    version = SqliteEsquema(ruta).migrar()

    assert version == VERSION_ACTUAL


def test_migrar_dos_veces_no_cambia_nada(con_referencia, referencia_real):
    zona = _nombre(referencia_real)
    _guardar(SqliteAlertas(con_referencia), REVISION_1, _decision(zona))
    version = SqliteEsquema(con_referencia).migrar()
    assert version == VERSION_ACTUAL
    assert list(SqliteAlertas(con_referencia).abiertas()) == [zona]


def _zona_minima(conexion: sqlite3.Connection) -> None:
    conexion.execute(
        "INSERT INTO zonas (id, nombre, lat, lon, poligono_wkt, pendiente_pico_mm_h, "
        "pendiente_fuera_pico_mm_h) VALUES (1, 'Z', 0, 0, 'P', 1, 1)"
    )


def test_migrar_llega_a_la_version_4(tmp_path):
    assert SqliteEsquema(tmp_path / "alertas.db").migrar() == VERSION_AGENTE


def test_alertas_acepta_los_cuatro_niveles_y_rechaza_otro(tmp_path):
    ruta = tmp_path / "alertas.db"
    SqliteEsquema(ruta).migrar()
    conexion = abrir(ruta)
    _zona_minima(conexion)
    for nivel in NIVELES_VALIDOS:
        conexion.execute(INSERTAR_ALERTA, (nivel, "cerrada"))
    with pytest.raises(sqlite3.IntegrityError):
        conexion.execute(INSERTAR_ALERTA, (NIVEL_INVALIDO, "cerrada"))
    conexion.close()


def _base_en_version_2(ruta: Path) -> None:
    conexion = abrir(ruta)
    for archivo in sorted(CARPETA_MIGRACIONES.glob("00[12]_*.sql")):
        conexion.executescript(archivo.read_text(encoding="utf-8"))
    conexion.execute(f"PRAGMA user_version = {VERSION_PREVIA}")
    conexion.close()


def test_migrar_desde_la_version_2_conserva_alertas_mensajes_e_indice(tmp_path):
    ruta = tmp_path / "alertas.db"
    _base_en_version_2(ruta)
    conexion = abrir(ruta)
    _zona_minima(conexion)
    conexion.execute(INSERTAR_ALERTA, ("ALTO", "abierta"))
    conexion.execute(
        "INSERT INTO mensajes (alerta_id, revision_en, tipo, aviso_json, creado_en) "
        "VALUES (1, 'r', 'abre', '{}', 'c')"
    )
    antes = tuple(conexion.execute("SELECT * FROM alertas").fetchone())
    mensaje = tuple(conexion.execute("SELECT * FROM mensajes").fetchone())
    conexion.close()

    assert SqliteEsquema(ruta).migrar() == VERSION_ACTUAL

    conexion = abrir(ruta)
    assert tuple(conexion.execute("SELECT * FROM alertas").fetchone()) == antes
    assert tuple(conexion.execute("SELECT * FROM mensajes").fetchone()) == mensaje
    with pytest.raises(sqlite3.IntegrityError):
        conexion.execute(INSERTAR_ALERTA, ("MEDIO", "abierta"))
    assert conexion.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert conexion.execute("PRAGMA foreign_key_check").fetchall() == []
    conexion.close()


def test_migrar_con_claves_foraneas_rotas_hace_rollback_y_nombra_la_migracion(tmp_path):
    ruta = tmp_path / "alertas.db"
    _base_en_version_2(ruta)
    conexion = abrir(ruta)
    conexion.execute("PRAGMA foreign_keys = OFF")
    conexion.execute(
        "INSERT INTO mensajes (alerta_id, revision_en, tipo, aviso_json, creado_en) "
        "VALUES (99, 'r', 'abre', '{}', 'c')"
    )
    conexion.close()

    with pytest.raises(sqlite3.IntegrityError, match="003_cuatro_niveles"):
        SqliteEsquema(ruta).migrar()

    conexion = abrir(ruta)
    assert conexion.execute("PRAGMA user_version").fetchone()[0] == VERSION_PREVIA
    conexion.close()


def test_guardar_y_leer_alerta_critico(con_referencia, referencia_real):
    zona = _nombre(referencia_real)
    repo = SqliteAlertas(con_referencia)
    critico = replace(_aviso(zona), nivel=NivelRiesgo.CRITICO)
    decision = replace(_decision(zona, nivel=NivelRiesgo.CRITICO), aviso=critico)
    _guardar(repo, REVISION_1, decision)
    assert repo.abiertas()[zona].nivel is NivelRiesgo.CRITICO
    pendiente = next(iter(SqliteBandejaSalida(con_referencia).pendientes()))
    assert pendiente.avisos[0].aviso.nivel is NivelRiesgo.CRITICO


def test_indice_rechaza_segunda_alerta_abierta(con_referencia, referencia_real):
    zona = _nombre(referencia_real)
    _guardar(SqliteAlertas(con_referencia), REVISION_1, _decision(zona))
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
    _guardar(SqliteAlertas(con_referencia), REVISION_1, _decision(zona))
    antes = abrir(con_referencia).execute("SELECT id FROM zonas WHERE nombre = ?", (zona,)).fetchone()[0]
    SqliteReferencia(con_referencia).reemplazar(referencia_real)
    despues = abrir(con_referencia).execute("SELECT id FROM zonas WHERE nombre = ?", (zona,)).fetchone()[0]
    assert antes == despues
    assert zona in SqliteAlertas(con_referencia).abiertas()
    assert _filas(con_referencia, "base_ratio") == FILAS_BASE_RATIO


def _sin_secundarias(referencia, cuantas: int):
    zonas = tuple(replace(z, secundarias=()) for z in referencia.zonas[:cuantas])
    return replace(referencia, zonas=zonas)


def test_recargar_con_menos_zonas_borra_las_que_no_tienen_alertas(ruta, referencia_real):
    repo = SqliteReferencia(ruta)
    repo.reemplazar(_sin_secundarias(referencia_real, 2))
    repo.reemplazar(_sin_secundarias(referencia_real, 1))
    assert [z.nombre for z in repo.leer().zonas] == [_nombre(referencia_real)]


def test_recargar_sin_una_zona_con_alertas_falla_nombrandola(ruta, referencia_real):
    repo = SqliteReferencia(ruta)
    repo.reemplazar(_sin_secundarias(referencia_real, 2))
    con_alerta = _nombre(referencia_real, 1)
    _guardar(SqliteAlertas(ruta), REVISION_1, _decision(con_alerta))
    with pytest.raises(ReferenciaInvalida, match=con_alerta):
        repo.reemplazar(_sin_secundarias(referencia_real, 1))
    assert len(repo.leer().zonas) == 2  # nada cambió


def test_leer_referencia_ida_y_vuelta(con_referencia, referencia_real):
    leida = SqliteReferencia(con_referencia).leer()
    assert len(leida.zonas) == ZONAS_REALES
    assert _filas(con_referencia, "base_ratio") == FILAS_BASE_RATIO
    assert leida.parametros == referencia_real.parametros
    assert leida.zonas == referencia_real.zonas


def test_leer_sin_referencia_avisa(ruta):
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
    _guardar(repo, REVISION_1, _decision(zona))
    abierta = repo.abiertas()[zona]
    assert abierta.id is not None and abierta.earnings_mxn is None
    subida = _alerta(zona, NivelRiesgo.ALTO, Mxn(60.0), REVISION_2)
    _guardar(
        repo,
        REVISION_2,
        replace(_decision(zona, Accion.SUBIR, TipoAviso.SUBE), alerta=subida),
    )
    actual = repo.abiertas()[zona]
    assert (actual.id, actual.nivel, actual.earnings_mxn) == (abierta.id, NivelRiesgo.ALTO, 60.0)
    assert actual.actualizada_en == REVISION_2
    _guardar(repo, REVISION_2, _decision(zona, Accion.CERRAR, TipoAviso.CIERRA))
    assert repo.abiertas() == {}
    cerrada = abrir(con_referencia).execute("SELECT estado, cerrada_en FROM alertas").fetchone()
    assert tuple(cerrada) == ("cerrada", REVISION_2.isoformat())


def test_nada_no_escribe(con_referencia, referencia_real):
    zona = _nombre(referencia_real)
    sin_aviso = replace(_decision(zona, Accion.NADA), alerta=None, aviso=None)
    _guardar(SqliteAlertas(con_referencia), REVISION_1, sin_aviso)
    assert _filas(con_referencia, "alertas") == _filas(con_referencia, "mensajes") == 0


def test_guardar_es_atomico(con_referencia, referencia_real):
    primera, segunda = _nombre(referencia_real, 0), _nombre(referencia_real, 1)
    duplicada = (_decision(primera), _decision(segunda), _decision(segunda))
    with pytest.raises(sqlite3.IntegrityError):
        _guardar(SqliteAlertas(con_referencia), REVISION_1, *duplicada)
    assert _filas(con_referencia, "alertas") == 0
    assert _filas(con_referencia, "mensajes") == 0


def _guardar_dos_revisiones(ruta: Path, referencia) -> None:
    repo = SqliteAlertas(ruta)
    _guardar(repo, REVISION_2, _decision(_nombre(referencia, 2)))
    _guardar(repo, REVISION_1, _decision(_nombre(referencia, 0)), _decision(_nombre(referencia, 1)))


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


def test_otra_bandeja_no_ve_los_grupos_que_ya_tomo_la_primera(con_referencia, referencia_real):
    _guardar_dos_revisiones(con_referencia, referencia_real)
    assert len(SqliteBandejaSalida(con_referencia).pendientes()) == 2
    assert SqliteBandejaSalida(con_referencia).pendientes() == ()


def test_un_grupo_que_fallo_queda_libre_para_otra_bandeja(con_referencia, referencia_real):
    _guardar_dos_revisiones(con_referencia, referencia_real)
    primera = SqliteBandejaSalida(con_referencia)
    fallido = primera.pendientes()[0]
    primera.anotar_fallo(fallido, ERROR_DE_ENVIO)
    assert SqliteBandejaSalida(con_referencia).pendientes() == (fallido,)


def test_la_reserva_de_un_proceso_que_murio_caduca(con_referencia, referencia_real):
    _guardar_dos_revisiones(con_referencia, referencia_real)
    SqliteBandejaSalida(con_referencia, caducidad=timedelta(0)).pendientes()
    assert len(SqliteBandejaSalida(con_referencia).pendientes()) == 2


def test_guardar_rechaza_si_las_abiertas_cambiaron_desde_la_decision(con_referencia, referencia_real):
    zona = _nombre(referencia_real)
    repo = SqliteAlertas(con_referencia)
    _guardar(repo, REVISION_1, _decision(zona))
    base = repo.abiertas()
    _guardar(SqliteAlertas(con_referencia), REVISION_2, _decision(zona, Accion.CERRAR, TipoAviso.CIERRA))
    mensajes = _filas(con_referencia, "mensajes")

    with pytest.raises(AlertasCambiaron):
        repo.guardar(CambiosAlertas(REVISION_2, (_decision(_nombre(referencia_real, 1)),), base))

    assert _filas(con_referencia, "mensajes") == mensajes
    assert _filas(con_referencia, "alertas") == 1


@pytest.mark.parametrize(
    ("accion", "tipo"),
    [(Accion.ESCALAR, TipoAviso.ESCALA), (Accion.SUBIR, TipoAviso.SUBE), (Accion.CERRAR, TipoAviso.CIERRA)],
)
def test_actualizar_o_cerrar_sin_alerta_abierta_es_conflicto_no_typeerror(
    con_referencia, referencia_real, accion, tipo
):
    zona = _nombre(referencia_real)
    with pytest.raises(AlertasCambiaron):
        _guardar(SqliteAlertas(con_referencia), REVISION_1, _decision(zona, accion, tipo))
    assert _filas(con_referencia, "mensajes") == 0


def test_migracion_004_crea_tablas_del_agente(tmp_path):
    ruta = tmp_path / "alertas.db"
    assert SqliteEsquema(ruta).migrar() == VERSION_AGENTE
    conexion = abrir(ruta)
    columnas = {
        tabla: tuple(fila[1] for fila in conexion.execute(f"PRAGMA table_info({tabla})"))
        for tabla in TABLAS_AGENTE
    }
    conexion.close()
    assert columnas == TABLAS_AGENTE


def test_migracion_004_desde_la_version_3_conserva_los_datos(tmp_path):
    ruta = tmp_path / "alertas.db"
    conexion = abrir(ruta)
    for archivo in sorted(CARPETA_MIGRACIONES.glob("00[123]_*.sql")):
        conexion.executescript(archivo.read_text(encoding="utf-8"))
    conexion.execute(f"PRAGMA user_version = {VERSION_ANTERIOR_AGENTE}")
    _zona_minima(conexion)
    conexion.execute(INSERTAR_ALERTA, ("ALTO", "abierta"))
    antes = tuple(conexion.execute("SELECT * FROM alertas").fetchone())
    conexion.close()

    assert SqliteEsquema(ruta).migrar() == VERSION_AGENTE

    conexion = abrir(ruta)
    assert tuple(conexion.execute("SELECT * FROM alertas").fetchone()) == antes
    conexion.close()
