from datetime import date, datetime
from zoneinfo import ZoneInfo

from agente_telegram.adaptadores.historico_excel import HistoricoExcel
from agente_telegram.adaptadores.impacto_excel import ImpactoExcel
from agente_telegram.dominio.tipos import RealDeHora
from motor_alertas.dominio.tipos import MmPorHora, NombreZona, Ratio

from ayudas_excel_historico import escribir_excel

MONTERREY = ZoneInfo("America/Monterrey")
ZONA = NombreZona("Centro")
OTRA_ZONA = NombreZona("Apodaca")
FECHA = date(2024, 3, 1)


def _impacto(tmp_path, filas) -> ImpactoExcel:
    historico = HistoricoExcel(escribir_excel(tmp_path / "h.xlsx", filas))
    return ImpactoExcel(historico, MONTERREY)


def test_impacto_excel_ratio_real_es_ordenes_entre_repartidores(tmp_path):
    impacto = _impacto(tmp_path, [("2024-03-01", 19, "Centro", 2.5, 9, 4)])

    reales = impacto.reales(FECHA, (ZONA,))

    hora = datetime(2024, 3, 1, 19, tzinfo=MONTERREY)
    assert reales == {(ZONA, hora): RealDeHora(MmPorHora(2.5), Ratio(2.25))}


def test_impacto_excel_filtra_por_fecha_y_zonas_pedidas(tmp_path):
    impacto = _impacto(
        tmp_path,
        [
            ("2024-03-01", 19, "Centro", 2.5, 9, 4),
            ("2024-03-02", 19, "Centro", 1.0, 3, 3),
            ("2024-03-01", 19, "Apodaca", 1.0, 3, 3),
        ],
    )

    assert list(impacto.reales(FECHA, (ZONA,))) == [(ZONA, datetime(2024, 3, 1, 19, tzinfo=MONTERREY))]


def test_impacto_excel_sin_repartidores_no_da_ratio(tmp_path):
    impacto = _impacto(tmp_path, [("2024-03-01", 3, "Centro", 0.0, 2, 0)])

    (real,) = impacto.reales(FECHA, (ZONA,)).values()

    assert real.ratio is None
