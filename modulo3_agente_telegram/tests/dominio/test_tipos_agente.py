from datetime import datetime

from agente_telegram.dominio.tipos import (
    Cifra,
    ResultadoVerificacion,
    TipoEnvio,
)
from motor_alertas.dominio.tipos import TipoAviso


def test_resultado_verificacion_valido_sin_faltantes_ni_inventadas():
    assert ResultadoVerificacion(faltantes=(), inventadas=()).valido


def test_resultado_verificacion_invalido_con_cifra_faltante():
    faltante = Cifra(etiqueta="pago", texto="$30", obligatoria=True)

    assert not ResultadoVerificacion(faltantes=(faltante,), inventadas=()).valido


def test_resultado_verificacion_invalido_con_cifra_inventada():
    assert not ResultadoVerificacion(faltantes=(), inventadas=("99",)).valido


def test_tipo_envio_contiene_los_tipos_de_aviso_y_el_resumen():
    esperados = {tipo.value for tipo in TipoAviso} | {"resumen"}

    assert {tipo.value for tipo in TipoEnvio} == esperados
    assert TipoEnvio("resumen") is TipoEnvio.RESUMEN


def test_los_miembros_de_tipo_envio_coinciden_con_los_de_tipo_aviso():
    for tipo in TipoAviso:
        assert TipoEnvio(tipo.value).name == tipo.name
