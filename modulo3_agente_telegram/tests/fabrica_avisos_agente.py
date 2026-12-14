"""Fábrica de avisos, grupos e impactos para las pruebas del dominio del agente."""

from datetime import date, datetime

from agente_telegram.dominio.tipos import (
    AlertaDelDia,
    ContextoGrupo,
    EventosSimilares,
    ImpactoAlerta,
    ImpactoDia,
    RealDeHora,
)
from motor_alertas.dominio.tipos import (
    Aviso,
    AvisoPendiente,
    GrupoAvisos,
    MmPorHora,
    Mxn,
    NivelRiesgo,
    NombreZona,
    Ratio,
    TipoAviso,
)

REVISION = datetime(2026, 3, 12, 17, 0)
SANTIAGO = NombreZona("Santiago")
SECUNDARIAS = (NombreZona("Carretera Nacional"), NombreZona("Santa Catarina"))


def aviso(
    zona: str = "Santiago",
    tipo: TipoAviso = TipoAviso.ABRE,
    nivel: NivelRiesgo = NivelRiesgo.ALTO,
    nivel_anterior: NivelRiesgo | None = None,
    mm: float = 7.2,
    ratio: float = 1.9,
    pago_de: float = 55,
    pago_a: float | None = 78,
    secundarias: tuple[NombreZona, ...] = SECUNDARIAS,
    horizonte_h: int = 2,
    minutos_para_actuar: int = 150,
) -> Aviso:
    return Aviso(
        zona=NombreZona(zona),
        tipo=tipo,
        nivel=nivel,
        nivel_anterior=nivel_anterior,
        mm=MmPorHora(mm),
        ratio=Ratio(ratio),
        pago_de=Mxn(pago_de),
        pago_a=None if pago_a is None else Mxn(pago_a),
        secundarias=secundarias,
        horizonte_h=horizonte_h,
        minutos_para_actuar=minutos_para_actuar,
    )


def grupo(*avisos: Aviso) -> GrupoAvisos:
    return GrupoAvisos(
        revision_en=REVISION,
        avisos=tuple(
            AvisoPendiente(id_mensaje=i, revision_en=REVISION, aviso=a)
            for i, a in enumerate(avisos, start=1)
        ),
    )


def contexto_santiago() -> ContextoGrupo:
    return ContextoGrupo(
        eventos={SANTIAGO: EventosSimilares(8, 6, Ratio(2.0))}
    )


SIN_CONTEXTO = ContextoGrupo(eventos={})


def impacto(
    zona: str = "Santiago",
    hora_h: int = 19,
    nivel: NivelRiesgo = NivelRiesgo.ALTO,
    mm: float = 7.2,
    ratio: float = 1.9,
    real_mm: float = 6.8,
    real_ratio: float | None = 2.1,
    saturo: bool | None = True,
    falso_positivo: bool | None = False,
) -> ImpactoAlerta:
    return ImpactoAlerta(
        alerta=AlertaDelDia(
            NombreZona(zona),
            datetime(2026, 3, 12, hora_h, 0),
            nivel,
            MmPorHora(mm),
            Ratio(ratio),
        ),
        real=RealDeHora(MmPorHora(real_mm), None if real_ratio is None else Ratio(real_ratio)),
        saturo=saturo,
        falso_positivo=falso_positivo,
    )


def impacto_dia(*impactos: ImpactoAlerta, con_ratio_real: bool = True) -> ImpactoDia:
    return ImpactoDia(date(2026, 3, 12), tuple(impactos), con_ratio_real)
