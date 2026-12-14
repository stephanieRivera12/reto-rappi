"""E2E de `revisar`: repetición, vivo contra el servidor local, paso 0 y bandeja de salida."""

from datetime import datetime, timedelta

import pytest
from conftest import MM_SECO, ZONA_HORARIA, cuerpo_de_lluvia
from servidor_clima import celda_open_meteo, respuesta_json

from motor_alertas.adaptadores.json_modulo1 import JsonModulo1
from motor_alertas.adaptadores.sqlite.conexion import abrir
from motor_alertas.adaptadores.sqlite.esquema import CARPETA_MIGRACIONES
from motor_alertas.composicion import RUTA_ESQUEMA_MODULO1
from motor_alertas.dominio.proyeccion import mm_para_ratio
from motor_alertas.dominio.tipos import MmPorHora, Ratio

pytestmark = pytest.mark.e2e

HORA_CON_LLUVIA = "2024-03-12T19"
MODO_REPETICION = {"MODO": "repeticion", "FECHA_REPETICION": HORA_CON_LLUVIA}
LINEAS_DEL_AVISO = ("Zona:", "Riesgo:", "Acción recomendada:")
TEXTO_SIN_AVISOS = "Sin avisos para las"
TEXTO_SIN_DATO = "la revisión queda sin dato"
EVENTO_SIN_DATO = "sin_dato"
ZONAS = 14
FILAS_BASE_RATIO = 336
VERSION_ESQUEMA = 3
HORA_CON_LLOVIZNA = "2024-03-12T15"
RIESGO_BAJO = "Riesgo: BAJO"
RIESGO_CRITICO = "Riesgo: CRÍTICO"
MARCA_TOPE = "(tope histórico)"
RIESGO_ALTO_ANTES_BAJO = "Riesgo: ALTO, antes BAJO"
MM_EXTREMO = 200.0
MM_LLOVIZNA = MmPorHora(0.1)
# En horas pico ninguna zona real queda bajo el objetivo (~1.51): la zona de la prueba tiene una
# base tranquila todo el día para que el caso no dependa de la hora a la que corre.
ZONA_QUE_ESCALA = "Centro"
BASE_TRANQUILA = 0.5
HORAS_DEL_DIA = 24
# Entre el corte 1.8 y ~3.73 (donde el pago pasaría el tope): ALTO lejos de los bordes.
RATIO_ALTO = Ratio(2.5)
HORAS_CON_LLUVIA = 3
VERSION_PREVIA = 2
MIGRACIONES_HASTA_V2 = "00[12]_*.sql"
ZONA_CON_ALERTA_VIEJA = "Centro"
SQL_ZONA_VIEJA = (
    "INSERT INTO zonas (nombre, lat, lon, poligono_wkt, pendiente_pico_mm_h, pendiente_fuera_pico_mm_h) "
    "VALUES (?, 0, 0, 'POINT (0 0)', 0, 0)"
)
SQL_ALERTA_VIEJA = (
    "INSERT INTO alertas (zona_id, nivel, estado, mm_h, ratio_proyectado, earnings_mxn, "
    "abierta_en, actualizada_en) VALUES (1, 'ALTO', 'abierta', 5.0, 2.0, 75, '2024-03-12T19:30', '2024-03-12T19:30')"
)
SQL_ABIERTA_DE_LA_ZONA = (
    "SELECT a.id FROM alertas a JOIN zonas z ON z.id = a.zona_id "
    "WHERE a.estado = 'abierta' AND z.nombre = '{zona}'"
)
SQL_ZONAS = "SELECT COUNT(*) FROM zonas"
SQL_BASE = "SELECT COUNT(*) FROM base_ratio"
SQL_VERSION = "PRAGMA user_version"
SQL_ABIERTAS = "SELECT id, zona_id FROM alertas WHERE estado = 'abierta' ORDER BY id"
SQL_CERRADAS = "SELECT COUNT(*) FROM alertas WHERE estado = 'cerrada'"
SQL_ALERTAS = "SELECT COUNT(*) FROM alertas"
SQL_MENSAJES = "SELECT COUNT(*) FROM mensajes"
SQL_PENDIENTES = "SELECT COUNT(*) FROM mensajes WHERE enviado_en IS NULL"
SQL_UN_MENSAJE = "SELECT id FROM mensajes ORDER BY id LIMIT 1"
SQL_ZONA_DE_MENSAJE = "SELECT json_extract(aviso_json, '$.zona') FROM mensajes WHERE id = {id}"
SQL_ENVIADO_EN = "SELECT enviado_en FROM mensajes WHERE id = {id}"
SQL_SIMULAR_CAIDA = "UPDATE mensajes SET enviado_en = NULL WHERE id = {id}"
ZONA_DEL_PENDIENTE = "Zona Pendiente"
SQL_PENDIENTE_NUEVO = """
INSERT INTO mensajes (alerta_id, revision_en, tipo, earnings_de_mxn, earnings_a_mxn,
                      aviso_json, creado_en, enviado_en)
SELECT alerta_id, revision_en, tipo, earnings_de_mxn, earnings_a_mxn,
       json_set(aviso_json, '$.zona', '{zona}'), creado_en, NULL
FROM mensajes ORDER BY id LIMIT 1
"""


def _cuenta(escenario, sql: str) -> int:
    return escenario.consultar(escenario.bd, sql)[0][0]


def test_revisar_en_repeticion_imprime_el_aviso_completo(escenario):
    proceso = escenario.correr("revisar", **MODO_REPETICION)
    assert proceso.returncode == 0, proceso.stderr
    assert all(linea in proceso.stdout for linea in LINEAS_DEL_AVISO)


def test_misma_hora_dos_veces_no_repite_avisos(escenario):
    escenario.correr("revisar", **MODO_REPETICION)
    segunda = escenario.correr("revisar", **MODO_REPETICION)
    assert segunda.returncode == 0, segunda.stderr
    assert TEXTO_SIN_AVISOS in segunda.stdout
    assert not any(linea in segunda.stdout for linea in LINEAS_DEL_AVISO)


def test_vivo_con_lluvia_abre_alerta_y_sale_con_0(escenario, clima):
    proceso = escenario.correr("revisar", OPEN_METEO_URL=clima.url)
    assert proceso.returncode == 0, proceso.stderr
    assert all(linea in proceso.stdout for linea in LINEAS_DEL_AVISO)
    assert _cuenta(escenario, SQL_ALERTAS) > 0


def test_vivo_sin_lluvia_no_emite_avisos(escenario, clima, zonas_excel):
    clima.programar(respuesta_json(cuerpo_de_lluvia(zonas_excel, MM_SECO)))
    proceso = escenario.correr("revisar", OPEN_METEO_URL=clima.url)
    assert proceso.returncode == 0, proceso.stderr
    assert TEXTO_SIN_AVISOS in proceso.stdout
    assert _cuenta(escenario, SQL_ALERTAS) == 0


def test_servidor_caido_sale_con_1_sin_cerrar_alertas_y_deja_sin_dato(
    escenario, clima, url_sin_servidor
):
    escenario.correr("revisar", OPEN_METEO_URL=clima.url)
    abiertas = escenario.consultar(escenario.bd, SQL_ABIERTAS)
    assert abiertas
    proceso = escenario.correr("revisar", OPEN_METEO_URL=url_sin_servidor, REINTENTOS="0")
    assert proceso.returncode == 1
    assert TEXTO_SIN_DATO in proceso.stderr
    assert escenario.consultar(escenario.bd, SQL_ABIERTAS) == abiertas
    assert _cuenta(escenario, SQL_CERRADAS) == 0
    assert any(e["evento"] == EVENTO_SIN_DATO for e in escenario.entradas_log())


def test_paso_0_crea_la_base_con_14_zonas_y_336_filas(escenario, clima):
    escenario.correr("revisar", OPEN_METEO_URL=clima.url)
    assert _cuenta(escenario, SQL_ZONAS) == ZONAS
    assert _cuenta(escenario, SQL_BASE) == FILAS_BASE_RATIO
    assert _cuenta(escenario, SQL_VERSION) == VERSION_ESQUEMA


def test_paso_0_con_alerta_abierta_la_deja_abierta_con_los_mismos_ids(escenario, clima):
    escenario.correr("revisar", OPEN_METEO_URL=clima.url)
    abiertas = escenario.consultar(escenario.bd, SQL_ABIERTAS)
    segunda = escenario.correr("revisar", OPEN_METEO_URL=clima.url)
    assert segunda.returncode == 0, segunda.stderr
    assert abiertas and escenario.consultar(escenario.bd, SQL_ABIERTAS) == abiertas
    assert not any(linea in segunda.stdout for linea in LINEAS_DEL_AVISO)


def test_mensaje_que_quedo_sin_emitir_sale_al_arrancar_y_se_marca(escenario, clima):
    escenario.correr("revisar", OPEN_METEO_URL=clima.url)
    id_mensaje = escenario.consultar(escenario.bd, SQL_UN_MENSAJE)[0][0]
    zona = escenario.consultar(escenario.bd, SQL_ZONA_DE_MENSAJE.format(id=id_mensaje))[0][0]
    escenario.ejecutar(escenario.bd, SQL_SIMULAR_CAIDA.format(id=id_mensaje))
    proceso = escenario.correr("revisar", OPEN_METEO_URL=clima.url)
    assert proceso.stdout.count(f"Zona: {zona}") == 1
    assert escenario.consultar(escenario.bd, SQL_ENVIADO_EN.format(id=id_mensaje))[0][0]
    assert _cuenta(escenario, SQL_PENDIENTES) == 0


def test_reinicio_a_mitad_de_tormenta_conserva_alertas_y_despacha_el_pendiente_una_vez(
    escenario, clima
):
    escenario.correr("revisar", OPEN_METEO_URL=clima.url)
    abiertas = escenario.consultar(escenario.bd, SQL_ABIERTAS)
    escenario.ejecutar(escenario.bd, SQL_PENDIENTE_NUEVO.format(zona=ZONA_DEL_PENDIENTE))
    reinicio = escenario.correr("revisar", OPEN_METEO_URL=clima.url)
    tercera = escenario.correr("revisar", OPEN_METEO_URL=clima.url)
    assert reinicio.stdout.count(f"Zona: {ZONA_DEL_PENDIENTE}") == 1
    assert ZONA_DEL_PENDIENTE not in tercera.stdout
    assert escenario.consultar(escenario.bd, SQL_ABIERTAS) == abiertas
    assert _cuenta(escenario, SQL_PENDIENTES) == 0


def _proximas_horas() -> list[datetime]:
    """La hora objetivo y las siguientes: cubren el cambio de hora entre dos corridas."""
    actual = datetime.now(ZONA_HORARIA).replace(minute=0, second=0, microsecond=0, tzinfo=None)
    return [actual + timedelta(hours=h) for h in range(1, HORAS_CON_LLUVIA + 1)]


def _lluvia_en(zonas, elegida: str, mm_por_hora) -> list[dict]:
    """Respuesta con lluvia `mm_por_hora(hora)` solo en la zona `elegida`; las demás secas."""
    horas = _proximas_horas()
    return [
        celda_open_meteo(z.lat, z.lon, {h: mm_por_hora(h) if z.nombre == elegida else MM_SECO for h in horas})
        for z in zonas
    ]


def _base_tranquila(datos: dict) -> None:
    funcion = datos["zonas"][ZONA_QUE_ESCALA]["funcion_ratio"]
    funcion["base_por_hora"] = {str(hora): BASE_TRANQUILA for hora in range(HORAS_DEL_DIA)}


def test_revisar_en_repeticion_con_llovizna_avisa_bajo(escenario):
    proceso = escenario.correr("revisar", MODO="repeticion", FECHA_REPETICION=HORA_CON_LLOVIZNA)
    assert proceso.returncode == 0, proceso.stderr
    assert RIESGO_BAJO in proceso.stdout


def test_revisar_con_lluvia_fuerte_avisa_critico(escenario, clima, zonas_excel):
    zona = zonas_excel[0].nombre
    clima.programar(respuesta_json(_lluvia_en(zonas_excel, zona, lambda _: MM_EXTREMO)))
    proceso = escenario.correr("revisar", OPEN_METEO_URL=clima.url)
    assert proceso.returncode == 0, proceso.stderr
    assert f"Zona: {zona}" in proceso.stdout
    assert RIESGO_CRITICO in proceso.stdout
    assert MARCA_TOPE in proceso.stdout


def test_misma_zona_escala_de_bajo_a_alto(escenario, clima, zonas_excel):
    parametros = escenario.copiar_json(_base_tranquila)
    escenario.apuntar_a(RUTA_PARAMETROS_MODULO1=parametros)
    funcion = JsonModulo1(parametros, RUTA_ESQUEMA_MODULO1).leer().funciones[ZONA_QUE_ESCALA]
    zona = ZONA_QUE_ESCALA
    clima.programar(respuesta_json(_lluvia_en(zonas_excel, zona, lambda _: MM_LLOVIZNA)))
    primera = escenario.correr("revisar", OPEN_METEO_URL=clima.url)
    clima.programar(
        respuesta_json(_lluvia_en(zonas_excel, zona, lambda h: mm_para_ratio(funcion, h, RATIO_ALTO)))
    )
    segunda = escenario.correr("revisar", OPEN_METEO_URL=clima.url)
    assert primera.returncode == segunda.returncode == 0, primera.stderr + segunda.stderr
    assert f"Zona: {zona}" in primera.stdout and RIESGO_BAJO in primera.stdout
    assert f"Zona: {zona}" in segunda.stdout and RIESGO_ALTO_ANTES_BAJO in segunda.stdout
    assert len(escenario.consultar(escenario.bd, SQL_ABIERTA_DE_LA_ZONA.format(zona=zona))) == 1


def _base_en_version_2_con_alerta_abierta(escenario) -> None:
    conexion = abrir(escenario.bd)
    for archivo in sorted(CARPETA_MIGRACIONES.glob(MIGRACIONES_HASTA_V2)):
        conexion.executescript(archivo.read_text(encoding="utf-8"))
    conexion.execute(f"PRAGMA user_version = {VERSION_PREVIA}")
    with conexion:
        conexion.execute(SQL_ZONA_VIEJA, (ZONA_CON_ALERTA_VIEJA,))
        conexion.execute(SQL_ALERTA_VIEJA)
    conexion.close()


def test_base_en_version_2_migra_al_arrancar(escenario, clima):
    _base_en_version_2_con_alerta_abierta(escenario)
    antes = escenario.consultar(escenario.bd, SQL_ABIERTA_DE_LA_ZONA.format(zona=ZONA_CON_ALERTA_VIEJA))
    proceso = escenario.correr("revisar", OPEN_METEO_URL=clima.url)
    assert proceso.returncode == 0, proceso.stderr
    assert _cuenta(escenario, SQL_VERSION) == VERSION_ESQUEMA
    assert escenario.consultar(escenario.bd, SQL_ABIERTA_DE_LA_ZONA.format(zona=ZONA_CON_ALERTA_VIEJA)) == antes
