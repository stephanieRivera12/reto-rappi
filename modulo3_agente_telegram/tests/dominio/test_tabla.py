from agente_telegram.dominio.formato import nombre_visible
from agente_telegram.dominio.tabla import MARCA_MONOESPACIO, tabla, tabla_con_pie


def test_tabla_alinea_columnas_dentro_de_un_bloque_monoespaciado():
    texto = tabla(
        ("Zona", "Earnings", "Ratio"),
        (("Centro", "64 → 72", "2.1"), ("Carretera Nacional", "71 → 88", "2.3")),
    )

    assert texto == (
        "```\n"
        "Zona                Earnings  Ratio\n"
        "Centro              64 → 72   2.1\n"
        "Carretera Nacional  71 → 88   2.3\n"
        "```"
    )


def test_la_marca_abre_y_cierra_el_bloque():
    lineas = tabla(("Zona",), (("Centro",),)).split("\n")

    assert lineas[0] == lineas[-1] == MARCA_MONOESPACIO


def test_nombre_visible_quita_el_prefijo_y_los_guiones_bajos():
    assert nombre_visible("MTY_Apodaca_Huinalá") == "Apodaca Huinalá"
    assert nombre_visible("MTY_Guadalupe") == "Guadalupe"
    assert nombre_visible("Mitras Centro") == "Mitras Centro"


def test_tabla_con_pie_separa_el_total_con_una_linea_del_ancho_de_la_tabla():
    texto = tabla_con_pie(("Hora", "Ratio proy."), (("19:00", "2.02"), ("20:00", "2.65")), ("Prom.", "2.34"))

    assert texto == (
        "```\n"
        "Hora   Ratio proy.\n"
        "19:00  2.02\n"
        "20:00  2.65\n"
        "------------------\n"
        "Prom.  2.34\n"
        "```"
    )
