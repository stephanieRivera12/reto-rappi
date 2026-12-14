"""Fixtures E2E del agente: escenario propio y Gemini y Telegram falsos en 127.0.0.1."""

from collections.abc import Iterator

import pytest

from adaptadores.servidor_http import ServidorHttp, servidor_http_local
from escenario_agente import EscenarioAgente, escenario_agente_nuevo
from servicios_falsos_agente import que_publique, que_se_comporte, redacta_bien


@pytest.fixture
def gemini() -> Iterator[ServidorHttp]:
    """Gemini falso que redacta bien; `que_se_comporte(gemini, ...)` lo cambia."""
    with servidor_http_local() as servidor:
        que_se_comporte(servidor, redacta_bien)
        yield servidor


@pytest.fixture
def telegram() -> Iterator[ServidorHttp]:
    """Telegram falso que acepta cada mensaje."""
    with servidor_http_local() as servidor:
        que_publique(servidor)
        yield servidor


@pytest.fixture
def escenario(gemini: ServidorHttp, telegram: ServidorHttp) -> Iterator[EscenarioAgente]:
    """Carpeta propia con el agente apuntando a los servicios falsos."""
    with escenario_agente_nuevo() as escenario:
        escenario.cambios.update({"GEMINI_URL": gemini.url, "TELEGRAM_URL": telegram.url})
        yield escenario
