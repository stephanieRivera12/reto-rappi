"""Migraciones SQL versionadas (`NNN_*.sql`), cada una en su transacción."""

from pathlib import Path

from motor_alertas.adaptadores.sqlite.conexion import abrir

CARPETA_MIGRACIONES = Path(__file__).parent / "migraciones"
PATRON_MIGRACION = "[0-9][0-9][0-9]_*.sql"
SEPARADOR_NOMBRE = "_"


def _version_de(archivo: Path) -> int:
    return int(archivo.name.split(SEPARADOR_NOMBRE, 1)[0])


class SqliteEsquema:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def migrar(self) -> int:
        """Aplica las migraciones que falten y devuelve `user_version`."""
        conexion = abrir(self._ruta)
        try:
            actual = conexion.execute("PRAGMA user_version").fetchone()[0]
            for archivo in sorted(CARPETA_MIGRACIONES.glob(PATRON_MIGRACION)):
                version = _version_de(archivo)
                if version > actual:
                    self._aplicar(conexion, archivo, version)
                    actual = version
            return actual
        finally:
            conexion.close()

    @staticmethod
    def _aplicar(conexion, archivo: Path, version: int) -> None:
        script = (
            "BEGIN IMMEDIATE;\n"
            f"{archivo.read_text(encoding='utf-8')}\n"
            f"PRAGMA user_version = {version};\n"
            "COMMIT;"
        )
        try:
            conexion.executescript(script)
        except BaseException:
            if conexion.in_transaction:
                conexion.execute("ROLLBACK")
            raise
