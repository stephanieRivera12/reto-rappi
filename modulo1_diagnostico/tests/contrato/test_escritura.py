import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from contrato_modulo2 import constantes, escritura
from contrato_modulo2.construccion import a_diccionario, construir_parametros
from contrato_modulo2.escritura import EscritorJson, EscritorParametros, RutaNoPermitida
from contrato_modulo2.tipos import ParametrosModulo2
from contrato_modulo2.validacion import ParametrosInvalidos, validar


class EscritorEnMemoria:
    def __init__(self) -> None:
        self.datos: dict[str, Any] = {}

    def escribir(self, parametros: ParametrosModulo2) -> Path:
        self.datos = a_diccionario(parametros)
        return Path(constantes.NOMBRE_ARCHIVO)


def lanzar(excepcion: Exception) -> Callable[..., None]:
    def _lanza(*_: object, **__: object) -> None:
        raise excepcion

    return _lanza


def test_escribe_json_valido(hallazgos_ejemplo, salida_tmp):
    ruta = EscritorJson(salida_tmp).escribir(construir_parametros(hallazgos_ejemplo))
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    validar(datos)
    assert ruta.name == "parametros_modulo2.json"


def test_ida_y_vuelta_conserva_acentos(hallazgos_ejemplo, salida_tmp):
    ruta = EscritorJson(salida_tmp).escribir(construir_parametros(hallazgos_ejemplo))
    texto = ruta.read_text(encoding="utf-8")
    assert "San Nicolás" in texto and "\\u00e1" not in texto
    assert json.loads(texto) == a_diccionario(construir_parametros(hallazgos_ejemplo))


def test_no_escribe_si_no_valida(hallazgos_ejemplo, salida_tmp, monkeypatch):
    monkeypatch.setattr(escritura, "validar", lanzar(ParametrosInvalidos("x")))
    with pytest.raises(ParametrosInvalidos):
        EscritorJson(salida_tmp).escribir(construir_parametros(hallazgos_ejemplo))
    assert list(salida_tmp.iterdir()) == []


@pytest.mark.parametrize("no_finito", [float("nan"), float("inf"), float("-inf")])
def test_no_escribe_un_numero_no_finito_aunque_llegue_al_escritor(hallazgos_ejemplo, salida_tmp, monkeypatch, no_finito):
    datos = a_diccionario(construir_parametros(hallazgos_ejemplo))
    datos["efecto_lluvia_ratio"]["fuerte"]["valor"] = no_finito
    monkeypatch.setattr(escritura, "a_diccionario", lambda _: datos)
    with pytest.raises(ValueError):
        EscritorJson(salida_tmp).escribir(construir_parametros(hallazgos_ejemplo))
    assert list(salida_tmp.iterdir()) == []


def test_no_deja_temporales_si_falla_la_escritura(hallazgos_ejemplo, salida_tmp, monkeypatch):
    monkeypatch.setattr(escritura.os, "replace", lanzar(OSError("disco")))
    with pytest.raises(OSError):
        EscritorJson(salida_tmp).escribir(construir_parametros(hallazgos_ejemplo))
    assert list(salida_tmp.iterdir()) == []


class _ArchivoQueFallaAlCerrar:
    def __init__(self, real):
        self._real = real

    def __enter__(self):
        return self._real.__enter__()

    def __exit__(self, *args):
        self._real.__exit__(*args)
        raise OSError("fallo al cerrar")


def test_no_deja_temporales_si_falla_el_cierre(hallazgos_ejemplo, salida_tmp, monkeypatch):
    original = escritura.tempfile.NamedTemporaryFile
    monkeypatch.setattr(
        escritura.tempfile, "NamedTemporaryFile", lambda *a, **k: _ArchivoQueFallaAlCerrar(original(*a, **k))
    )
    with pytest.raises(OSError):
        EscritorJson(salida_tmp).escribir(construir_parametros(hallazgos_ejemplo))
    assert list(salida_tmp.iterdir()) == []


def test_reemplaza_el_archivo_anterior(hallazgos_ejemplo, salida_tmp):
    escritor = EscritorJson(salida_tmp)
    escritor.escribir(construir_parametros(hallazgos_ejemplo))
    ruta = escritor.escribir(construir_parametros(hallazgos_ejemplo))
    assert list(salida_tmp.iterdir()) == [ruta]


def test_acepta_subcarpetas_de_salidas(salida_tmp):
    EscritorJson(salida_tmp)
    EscritorJson(constantes.DIRECTORIO_SALIDA)


@pytest.mark.parametrize("ruta", [constantes.DIRECTORIO_SALIDA / ".." / "fuera", constantes.DIRECTORIO_SALIDA.parent])
def test_ruta_fuera_de_salidas_se_rechaza(ruta):
    with pytest.raises(RutaNoPermitida):
        EscritorJson(ruta)


def test_enlace_simbolico_que_sale_de_salidas_se_rechaza(tmp_path):
    enlace = constantes.DIRECTORIO_SALIDA / "enlace_prueba"
    enlace.symlink_to(tmp_path)
    try:
        with pytest.raises(RutaNoPermitida):
            EscritorJson(enlace)
    finally:
        enlace.unlink()


def test_escritor_en_memoria_cumple_el_protocolo(hallazgos_ejemplo):
    escritor: EscritorParametros = EscritorEnMemoria()
    escritor.escribir(construir_parametros(hallazgos_ejemplo))
    assert escritor.datos["version_esquema"] == "1.0.0"
