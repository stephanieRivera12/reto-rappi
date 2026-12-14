"""Serialización del `Aviso` congelado en `mensajes.aviso_json` (claves en español)."""

import json

from motor_alertas.dominio.tipos import (
    Aviso,
    Mxn,
    MmPorHora,
    NivelRiesgo,
    NombreZona,
    Ratio,
    TipoAviso,
)


def a_json(aviso: Aviso) -> str:
    return json.dumps(
        {
            "zona": aviso.zona,
            "tipo": aviso.tipo.value,
            "nivel": aviso.nivel.value,
            "nivel_anterior": aviso.nivel_anterior.value if aviso.nivel_anterior else None,
            "mm": aviso.mm,
            "ratio": aviso.ratio,
            "pago_de_mxn": aviso.pago_de,
            "pago_a_mxn": aviso.pago_a,
            "secundarias": list(aviso.secundarias),
            "horizonte_h": aviso.horizonte_h,
            "minutos_para_actuar": aviso.minutos_para_actuar,
        },
        ensure_ascii=False,
    )


def desde_json(texto: str) -> Aviso:
    datos = json.loads(texto)
    anterior = datos["nivel_anterior"]
    pago_a = datos["pago_a_mxn"]
    return Aviso(
        zona=NombreZona(datos["zona"]),
        tipo=TipoAviso(datos["tipo"]),
        nivel=NivelRiesgo(datos["nivel"]),
        nivel_anterior=NivelRiesgo(anterior) if anterior is not None else None,
        mm=MmPorHora(datos["mm"]),
        ratio=Ratio(datos["ratio"]),
        pago_de=Mxn(datos["pago_de_mxn"]),
        pago_a=Mxn(pago_a) if pago_a is not None else None,
        secundarias=tuple(NombreZona(s) for s in datos["secundarias"]),
        horizonte_h=datos["horizonte_h"],
        minutos_para_actuar=datos["minutos_para_actuar"],
    )
