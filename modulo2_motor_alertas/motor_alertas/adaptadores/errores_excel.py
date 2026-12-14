"""Errores que puede lanzar la lectura de un Excel ausente, ilegible o corrupto."""

from zipfile import BadZipFile

from openpyxl.utils.exceptions import InvalidFileException

ERRORES_DE_LECTURA = (OSError, ValueError, BadZipFile, InvalidFileException)
