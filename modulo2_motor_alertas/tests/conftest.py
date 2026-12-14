"""Configuración compartida de las pruebas del Módulo 2."""

from pathlib import Path

import pytest


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    """Raíz de repositorio simulada para resolver rutas relativas."""
    return tmp_path
