"""Composición: qué adaptadores se arman según `MODO` y cómo arranca el servicio."""

import logging
import dataclasses
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from insumos import ENTORNO_BASE, preparar_raiz
from motor_alertas.adaptadores.configuracion import (
    Configuracion,
    ConfiguracionInvalida,
    cargar_configuracion,
)
from motor_alertas.adaptadores.open_meteo import OpenMeteo
from motor_alertas.adaptadores.repeticion_excel import RepeticionExcel
from motor_alertas.adaptadores.respaldo import ConRespaldo
from motor_alertas.composicion import (
    NOMBRE_NOTIFICADOR,
    Servicio,
    _politica,
    configurar_logging,
    construir_fuente,
    construir_servicio,
    exigir_modo_vivo,
    reiniciar_bd_repeticion,
)
from motor_alertas.dominio.tipos import NivelRiesgo, ResultadoDespacho, ResultadoRevision

FECHA_REPETICION = "2024-03-12T19"
FRECUENCIA_DE_PRUEBA = 15
ZONA = ZoneInfo("America/Monterrey")


@pytest.fixture
def raiz_con_insumos(tmp_path: Path) -> Path:
    return preparar_raiz(tmp_path)


def _config(raiz: Path, **cambios: str) -> Configuracion:
    return cargar_configuracion({**ENTORNO_BASE, **cambios}, raiz)


def _config_repeticion(raiz: Path) -> Configuracion:
    return _config(raiz, MODO="repeticion", FECHA_REPETICION=FECHA_REPETICION)


def test_modo_vivo_usa_open_meteo_con_respaldo_y_bd_principal(raiz_con_insumos):
    config = _config(raiz_con_insumos, MODO="vivo")
    fuente = construir_fuente(config)
    assert isinstance(fuente, ConRespaldo)
    assert isinstance(fuente._fuente, OpenMeteo)

    construir_servicio(config).arrancar()
    assert config.ruta_bd.exists()
    assert not config.ruta_bd_repeticion.exists()


def test_modo_repeticion_usa_excel_y_bd_de_repeticion(raiz_con_insumos):
    config = _config_repeticion(raiz_con_insumos)
    assert isinstance(construir_fuente(config), RepeticionExcel)

    construir_servicio(config).arrancar()
    assert config.ruta_bd_repeticion.exists()
    assert not config.ruta_bd.exists()


def test_arrancar_despacha_pendientes(raiz_con_insumos):
    config = _config_repeticion(raiz_con_insumos)
    pendientes_enviados = []

    class DespachoFalso:
        def ejecutar(self) -> ResultadoDespacho:
            pendientes_enviados.append(True)
            return ResultadoDespacho(0, 0)

    servicio = construir_servicio(config)
    servicio = Servicio(
        servicio.preparar,
        servicio.revisar,
        DespachoFalso(),
        servicio.pausa,
        servicio.reloj,
        servicio.frecuencia_min,
    )
    resumen = servicio.arrancar()
    assert pendientes_enviados == [True]
    assert resumen.zonas == 14


def test_ciclo_revisa_y_luego_despacha():
    llamadas = []

    class Revision:
        def ejecutar(self) -> ResultadoRevision:
            llamadas.append("revisar")
            return ResultadoRevision(datetime(2024, 3, 12, 20, tzinfo=ZONA), (), sin_dato=False)

    class Despacho:
        def ejecutar(self) -> ResultadoDespacho:
            llamadas.append("despachar")
            return ResultadoDespacho(0, 0)

    servicio = Servicio(None, Revision(), Despacho(), None, None, FRECUENCIA_DE_PRUEBA)
    assert not servicio.ciclo().sin_dato
    assert llamadas == ["revisar", "despachar"]


def test_servir_hace_los_ciclos_pedidos_con_pausa_entre_ellos():
    eventos = []

    class Revision:
        def ejecutar(self) -> ResultadoRevision:
            eventos.append("ciclo")
            return ResultadoRevision(datetime(2024, 3, 12, 20, tzinfo=ZONA), (), sin_dato=False)

    class Despacho:
        def ejecutar(self) -> ResultadoDespacho:
            return ResultadoDespacho(0, 0)

    class Pausa:
        def esperar(self, minutos: float) -> None:
            eventos.append(("pausa", minutos))

    Servicio(None, Revision(), Despacho(), Pausa(), RelojManual(), FRECUENCIA_DE_PRUEBA).servir(ciclos=2)
    assert eventos == ["ciclo", ("pausa", FRECUENCIA_DE_PRUEBA), "ciclo"]


class RelojManual:
    """Reloj que solo avanza cuando la prueba lo mueve."""

    def __init__(self) -> None:
        self.instante = datetime(2024, 3, 12, 19, tzinfo=ZONA)

    def ahora(self) -> datetime:
        return self.instante

    def avanzar(self, minutos: float) -> None:
        self.instante += timedelta(minutes=minutos)


def test_servir_descuenta_lo_que_tardo_el_ciclo_de_la_pausa():
    reloj = RelojManual()
    pausas = []
    duraciones = iter([4, 20])  # el segundo ciclo tarda más que la frecuencia

    class Revision:
        def ejecutar(self) -> ResultadoRevision:
            reloj.avanzar(next(duraciones))
            return ResultadoRevision(reloj.ahora(), (), sin_dato=False)

    class Despacho:
        def ejecutar(self) -> ResultadoDespacho:
            return ResultadoDespacho(0, 0)

    class Pausa:
        def esperar(self, minutos: float) -> None:
            pausas.append(minutos)
            reloj.avanzar(minutos)

    Servicio(None, Revision(), Despacho(), Pausa(), reloj, FRECUENCIA_DE_PRUEBA).servir(ciclos=3)
    assert pausas == [FRECUENCIA_DE_PRUEBA - 4, 0]


def test_servir_registra_un_ciclo_fallido_y_sigue_con_el_siguiente(caplog):
    ciclos = []

    class Revision:
        def ejecutar(self) -> ResultadoRevision:
            ciclos.append(len(ciclos) + 1)
            if len(ciclos) == 1:
                raise RuntimeError("disco lleno")
            return ResultadoRevision(datetime(2024, 3, 12, 20, tzinfo=ZONA), (), sin_dato=False)

    class Despacho:
        def ejecutar(self) -> ResultadoDespacho:
            return ResultadoDespacho(0, 0)

    class Pausa:
        def esperar(self, minutos: float) -> None:
            pass

    servicio = Servicio(None, Revision(), Despacho(), Pausa(), RelojManual(), FRECUENCIA_DE_PRUEBA)
    with caplog.at_level(logging.ERROR):
        servicio.servir(ciclos=2)
    assert ciclos == [1, 2]
    assert "RuntimeError" in caplog.text and "disco lleno" in caplog.text


def test_servir_no_traga_la_interrupcion_del_teclado():
    class Revision:
        def ejecutar(self) -> ResultadoRevision:
            raise KeyboardInterrupt

    servicio = Servicio(None, Revision(), None, None, RelojManual(), FRECUENCIA_DE_PRUEBA)
    with pytest.raises(KeyboardInterrupt):
        servicio.servir(ciclos=2)


def test_servir_rechaza_modo_repeticion(raiz_con_insumos):
    with pytest.raises(ConfiguracionInvalida, match="MODO"):
        exigir_modo_vivo(_config_repeticion(raiz_con_insumos))


def test_servir_acepta_modo_vivo(raiz_con_insumos):
    exigir_modo_vivo(_config(raiz_con_insumos, MODO="vivo"))


def test_reiniciar_borra_solo_la_bd_de_repeticion(raiz_con_insumos):
    config = _config_repeticion(raiz_con_insumos)
    for ruta in (config.ruta_bd, config.ruta_bd_repeticion):
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text("x")
    reiniciar_bd_repeticion(config)
    assert not config.ruta_bd_repeticion.exists()
    assert config.ruta_bd.exists()


def test_reiniciar_rechaza_que_repeticion_y_vivo_compartan_base(raiz_con_insumos):
    config = _config_repeticion(raiz_con_insumos)
    compartida = replace(config, ruta_bd_repeticion=config.ruta_bd)
    with pytest.raises(ConfiguracionInvalida, match="RUTA_BD_REPETICION"):
        reiniciar_bd_repeticion(compartida)


def test_logging_separa_formato_del_notificador_y_del_resto(raiz_con_insumos, capsys):
    configurar_logging(_config(raiz_con_insumos, NIVEL_LOG="INFO"))
    logging.getLogger(NOMBRE_NOTIFICADOR).info("Zona: Centro")
    logging.getLogger("otro").warning("algo")
    salida = capsys.readouterr().out.splitlines()
    assert salida == ["Zona: Centro", "WARNING otro: algo"]


def _repeticion_en(raiz: Path, **rutas: str) -> Configuracion:
    return _config(raiz, MODO="repeticion", FECHA_REPETICION=FECHA_REPETICION, **rutas)


@pytest.mark.parametrize(
    ("variable", "ruta_protegida"),
    [
        ("RAPPI_EXCEL", "rappi_delivery_case_data.xlsx"),
        ("RUTA_PARAMETROS_MODULO1", "modulo1_diagnostico/salidas/parametros_modulo2.json"),
        ("RUTA_LOG", "modulo2_motor_alertas/datos/motor.log"),
        ("RUTA_LOG_REPETICION", "modulo2_motor_alertas/datos/repeticion.log"),
        ("RUTA_BD", "modulo2_motor_alertas/datos/motor_alertas.db"),
    ],
)
def test_reiniciar_rechaza_borrar_otra_ruta_configurada(raiz_con_insumos, variable, ruta_protegida):
    config = _repeticion_en(raiz_con_insumos, RUTA_BD_REPETICION=ruta_protegida, **{variable: ruta_protegida})
    config.ruta_bd_repeticion.parent.mkdir(parents=True, exist_ok=True)
    config.ruta_bd_repeticion.write_text("x")
    with pytest.raises(ConfiguracionInvalida, match="RUTA_BD_REPETICION"):
        reiniciar_bd_repeticion(config)
    assert config.ruta_bd_repeticion.exists()


def test_reiniciar_rechaza_la_bd_viva_escrita_con_otras_mayusculas(raiz_con_insumos):
    """En macOS y Windows `MOTOR_ALERTAS.db` y `motor_alertas.db` son el mismo archivo."""
    config = _repeticion_en(
        raiz_con_insumos, RUTA_BD_REPETICION="modulo2_motor_alertas/datos/MOTOR_ALERTAS.db"
    )
    config.ruta_bd.parent.mkdir(parents=True, exist_ok=True)
    config.ruta_bd.write_text("x")
    with pytest.raises(ConfiguracionInvalida, match="RUTA_BD_REPETICION"):
        reiniciar_bd_repeticion(config)
    assert config.ruta_bd.exists()


@pytest.mark.parametrize("sufijo", ["-wal", "-shm", "-journal"])
def test_reiniciar_rechaza_archivos_auxiliares_de_la_bd_viva(raiz_con_insumos, sufijo):
    config = _repeticion_en(
        raiz_con_insumos, RUTA_BD_REPETICION=f"modulo2_motor_alertas/datos/motor_alertas.db{sufijo}"
    )
    with pytest.raises(ConfiguracionInvalida, match="RUTA_BD_REPETICION"):
        reiniciar_bd_repeticion(config)


def test_reiniciar_rechaza_extension_que_no_es_de_base(raiz_con_insumos):
    config = _repeticion_en(raiz_con_insumos, RUTA_BD_REPETICION="modulo2_motor_alertas/alertas.py")
    with pytest.raises(ConfiguracionInvalida, match="RUTA_BD_REPETICION"):
        reiniciar_bd_repeticion(config)


def test_la_politica_lleva_los_riesgos_de_la_configuracion(raiz_con_insumos):
    config = _config(
        raiz_con_insumos,
        NIVELES_RIESGO='{"BAJO": false, "MEDIO": true, "ALTO": true, "CRITICO": true}',
    )
    assert _politica(config).riesgos == config.riesgos
    assert not _politica(config).esta_activo(NivelRiesgo.BAJO)


def test_construir_servicio_usa_el_notificador_recibido(raiz_con_insumos):
    recibidos = []

    class NotificadorFalso:
        def enviar(self, grupo) -> None:
            recibidos.append(grupo)

    config = _config_repeticion(raiz_con_insumos)
    servicio = construir_servicio(config, notificador=NotificadorFalso())
    servicio.arrancar()
    servicio.ciclo()
    assert recibidos


def test_ciclo_llama_al_terminar_ciclo_despues_de_despachar(raiz_con_insumos):
    eventos = []

    class NotificadorFalso:
        def enviar(self, grupo) -> None:
            eventos.append("notificador")

    config = _config_repeticion(raiz_con_insumos)
    servicio = construir_servicio(config, notificador=NotificadorFalso())
    servicio.arrancar()
    eventos.clear()
    servicio = dataclasses.replace(servicio, al_terminar_ciclo=lambda: eventos.append("gancho"))
    servicio.ciclo()
    assert eventos[-1] == "gancho"
    assert eventos.count("gancho") == 1
    assert "notificador" in eventos
