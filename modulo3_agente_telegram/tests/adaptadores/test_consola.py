import io

from agente_telegram.adaptadores.consola import CanalConsola
from agente_telegram.dominio.tipos import TextoMensaje


def test_consola_imprime_y_devuelve_id():
    salida = io.StringIO()
    canal = CanalConsola(salida)

    primero = canal.publicar(TextoMensaje("hola"))
    segundo = canal.publicar(TextoMensaje("adiós"))

    assert salida.getvalue() == "hola\nadiós\n"
    assert (primero, segundo) == ("consola-1", "consola-2")
