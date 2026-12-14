"""E2E de `revisar`: repetición, vivo contra el servidor local, paso 0 y bandeja de salida."""

import pytest
from conftest import MM_SECO, cuerpo_de_lluvia
from servidor_clima import respuesta_json

pytestmark = pytest.mark.e2e

HORA_CON_LLUVIA = "2024-03-12T19"
MODO_REPETICION = {"MODO": "repeticion", "FECHA_REPETICION": HORA_CON_LLUVIA}
LINEAS_DEL_AVISO = ("Zona:", "Riesgo:", "Acción recomendada:")
TEXTO_SIN_AVISOS = "Sin avisos para las"
TEXTO_SIN_DATO = "la revisión queda sin dato"
EVENTO_SIN_DATO = "sin_dato"
ZONAS = 14
FILAS_BASE_RATIO = 336
VERSION_ESQUEMA = 1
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
