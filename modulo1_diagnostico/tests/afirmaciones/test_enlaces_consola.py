"""Las rutas escritas se abren con un clic en la terminal y salen como texto plano si se redirigen."""
import pytest

import diagnostico


@pytest.fixture
def consola(monkeypatch):
    def simular(es_terminal):
        monkeypatch.setattr("sys.stdout.isatty", lambda: es_terminal, raising=False)
    return simular


def test_en_una_terminal_la_ruta_enlaza_al_archivo(consola, monkeypatch, tmp_path):
    raiz = tmp_path / "carpeta con espacios"
    monkeypatch.setattr(diagnostico, "RAIZ", raiz)
    consola(es_terminal=True)
    destino = raiz.as_uri() + "/modulo/reporte.html"
    assert "%20" in destino
    assert diagnostico.ruta_para_consola(raiz / "modulo/reporte.html") == (
        f"\033]8;;{destino}\033\\modulo/reporte.html\033]8;;\033\\")


def test_redirigida_la_ruta_es_texto_plano(consola):
    consola(es_terminal=False)
    assert diagnostico.ruta_para_consola(diagnostico.RUTA_REPORTE) == "modulo1_diagnostico/reporte.html"
