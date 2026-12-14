"""Pruebas del adaptador que lee el JSON del Módulo 1 (archivos reales del repo)."""

import json
import unicodedata
from pathlib import Path

import pytest

from motor_alertas.adaptadores.json_modulo1 import JsonModulo1
from motor_alertas.puertos import ReferenciaInvalida

RAIZ_REPO = Path(__file__).resolve().parents[3]
RUTA_JSON = RAIZ_REPO / "modulo1_diagnostico" / "salidas" / "parametros_modulo2.json"
RUTA_ESQUEMA = (
    RAIZ_REPO
    / "modulo1_diagnostico"
    / "contrato_modulo2"
    / "esquema_parametros_modulo2.json"
)
ZONAS_ESPERADAS = 14
HORAS_DEL_DIA = 24
VERSION_NO_SOPORTADA = "3.0.0"
CLAVE_ZONAS = "zonas"
CLAVE_VERSION = "version_esquema"
CLAVE_FUNCION = "funcion_ratio"
ZONA_CON_ACENTO = "San Nicolás"
CODIFICACION = "utf-8"


def _copia_modificada(tmp_path: Path, cambio) -> Path:
    datos = json.loads(RUTA_JSON.read_text(encoding=CODIFICACION))
    cambio(datos)
    ruta = tmp_path / "parametros.json"
    ruta.write_text(json.dumps(datos), encoding=CODIFICACION)
    return ruta


def _leer(ruta: Path):
    return JsonModulo1(ruta, RUTA_ESQUEMA).leer()


def test_parametros_reales():
    datos = _leer(RUTA_JSON)
    p = datos.parametros
    assert p.corte_saturacion == 1.8
    assert p.variacion_p80_pct == pytest.approx(18.83, abs=0.01)
    assert p.pago_normal_mxn == 54.5
    assert p.pago_recargo_mxn == 72.6
    assert p.repartidores_recargo_pct == pytest.approx(55.09, abs=0.01)
    assert p.pago_alto_mxn == 85.7
    assert p.repartidores_alto_pct == pytest.approx(103.87, abs=0.01)
    assert p.pago_tope_mxn == 97.0
    assert len(datos.funciones) == ZONAS_ESPERADAS
    assert all(len(f.base_por_hora) == HORAS_DEL_DIA for f in datos.funciones.values())


def test_json_que_no_cumple_el_esquema(tmp_path):
    ruta = _copia_modificada(tmp_path, lambda d: d.pop(CLAVE_ZONAS))
    with pytest.raises(ReferenciaInvalida, match=CLAVE_ZONAS):
        _leer(ruta)


def test_version_esquema_3(tmp_path):
    ruta = _copia_modificada(tmp_path, lambda d: d.update({CLAVE_VERSION: VERSION_NO_SOPORTADA}))
    with pytest.raises(ReferenciaInvalida, match=VERSION_NO_SOPORTADA):
        _leer(ruta)


def test_funcion_ratio_nula_falla_nombrando_la_zona(tmp_path):
    def anular(datos):
        datos[CLAVE_ZONAS][ZONA_CON_ACENTO][CLAVE_FUNCION] = None

    with pytest.raises(ReferenciaInvalida, match=ZONA_CON_ACENTO):
        _leer(_copia_modificada(tmp_path, anular))


def test_nombres_nfd_se_normalizan_a_nfc(tmp_path):
    def a_nfd(datos):
        datos[CLAVE_ZONAS] = {
            unicodedata.normalize("NFD", n): z for n, z in datos[CLAVE_ZONAS].items()
        }

    datos = _leer(_copia_modificada(tmp_path, a_nfd))
    assert ZONA_CON_ACENTO in datos.funciones
    assert all(n == unicodedata.normalize("NFC", n) for n in datos.funciones)


def test_zonas_que_chocan_al_normalizar_fallan_nombrandola(tmp_path):
    def duplicar_en_nfd(datos):
        datos[CLAVE_ZONAS][unicodedata.normalize("NFD", ZONA_CON_ACENTO)] = datos[CLAVE_ZONAS][
            ZONA_CON_ACENTO
        ]

    with pytest.raises(ReferenciaInvalida, match=f"duplicadas.*{ZONA_CON_ACENTO}"):
        _leer(_copia_modificada(tmp_path, duplicar_en_nfd))


def test_sin_categoria_saturacion_falla_con_error_nombrado(tmp_path):
    def renombrar(datos):
        for categoria in datos["categorias_ratio"]:
            if categoria["categoria"] == "saturacion":
                categoria["categoria"] = "otra"

    with pytest.raises(ReferenciaInvalida, match="saturacion"):
        _leer(_copia_modificada(tmp_path, renombrar))
