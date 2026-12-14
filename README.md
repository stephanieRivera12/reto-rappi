# Reto Rappi · Módulo 1: Diagnóstico operacional

Diagnóstico del balance entre pedidos y repartidores en 14 zonas de Monterrey durante un mes,
a partir del Excel del caso (`rappi_delivery_case_data.xlsx`). Responde por qué y cuándo se
saturan las zonas, cuánto pesa la lluvia y si el pago a repartidores (earnings) está bien calibrado.
Sus resultados alimentan el Módulo 2 (sistema de alertas).

## Qué responde

| Pregunta | Qué se analiza |
|---|---|
| **P1** · Horas y zonas críticas | Dónde y cuándo se concentra la saturación (ratio pedidos / repartidor alto) |
| **H-A** · Ratio alto estructural | Si las zonas lejanas, de montaña o de nivel socioeconómico bajo están más saturadas sin lluvia |
| **P2** · Lluvia y mecanismo | Cuánto sube el ratio con cada intensidad de lluvia, si es por más pedidos o menos repartidores, y si el efecto dura después |
| **P3** · Zonas vulnerables | Qué zonas reaccionan más a la lluvia y a partir de qué intensidad se saturan |
| **P4** · Calibración del earnings | Cuánto pago extra fue ineficiente y cuántas horas saturadas no tuvieron incentivo |
| **P5** · Earnings y repartidores | Cuántos repartidores suma cada nivel de pago y si el efecto cambia con la lluvia |

Cada pregunta tiene su hipótesis, su veredicto (se confirma, se descarta o tendencia), una gráfica
y su conclusión. Las definiciones y criterios están en [`plan_analisis.md`](plan_analisis.md).

## Resultados

Al ejecutarse, el script genera:

- **`modulo1_diagnostico/reporte.html`**: reporte tipo dashboard que funciona sin internet. La primera
  página es el resumen; después, una tarjeta por hallazgo con su gráfica, las limitaciones y los
  valores para el Módulo 2. Se puede imprimir a PDF.
- **`modulo1_diagnostico/resumen_hallazgos.md`**: resumen de una página.
- **`modulo1_diagnostico/figuras/`**: las 14 gráficas en PNG.
- **`modulo1_diagnostico/salidas/parametros_modulo2.json`**: parámetros para el Módulo 2, validados
  contra un esquema JSON antes de escribirse.

Ningún número del texto se escribe a mano: todos se calculan desde el Excel. Si cambia el Excel,
cambian las cifras, las gráficas y el reporte.

## Cómo ejecutarlo

Requisito: [uv](https://docs.astral.sh/uv/). uv descarga Python 3.15 si no lo tienes.

```bash
git clone https://github.com/stephanieRivera12/reto-rappi.git
cd reto-rappi
uv sync                                               # crea el entorno e instala las dependencias
uv run python modulo1_diagnostico/diagnostico.py      # análisis completo (~1 min)
```

Al terminar, la consola muestra las conclusiones de cada etapa y las rutas de los archivos escritos.
Abre `modulo1_diagnostico/reporte.html` en el navegador.

### Opciones

```bash
# Solo algunas etapas (se añaden solas las que necesitan antes); no escribe el JSON ni el reporte
uv run python modulo1_diagnostico/diagnostico.py --etapas p1,p2

# Usar otro Excel con la misma estructura
RAPPI_EXCEL=/ruta/a/otro.xlsx uv run python modulo1_diagnostico/diagnostico.py
```

Etapas disponibles: `etapa0` (revisión de datos), `p1`, `ha`, `p2`, `p3`, `p4`, `p5`.
Si el Excel tiene problemas (zonas faltantes, nulos, lluvia distinta entre zonas…), el script se
detiene con un mensaje que dice qué falla.

## Pruebas

```bash
uv run pytest            # pruebas rápidas (contrato del Módulo 2 y utilidades), ~1 s
uv run pytest -m e2e     # ejecuta el análisis completo y compara cada afirmación y cada gráfica
                         # con un recálculo independiente sobre el Excel, ~1 min
uv run pip-audit         # vulnerabilidades en las dependencias
```

Las pruebas e2e comprueban, entre otras cosas, que lo que dibuja cada gráfica coincide con los datos,
que el JSON es reproducible byte a byte y que el reporte no carga nada de internet.

## Estructura

```
├── rappi_delivery_case_data.xlsx      # datos del caso
├── rappi_ai_engineer_case.docx.pdf    # enunciado del reto
├── plan_analisis.md                   # qué se analiza y con qué criterios (fuente de verdad)
├── docs/superpowers/                  # diseño (spec) y plan de implementación
└── modulo1_diagnostico/
    ├── diagnostico.py                 # análisis completo + generación del reporte
    ├── reporte_plantilla.html         # maqueta del reporte
    ├── resumen_plantilla.md           # maqueta del resumen
    ├── contrato_modulo2/              # construcción y validación del JSON para el Módulo 2
    └── tests/                         # pruebas del contrato y de las afirmaciones
```

## Módulo 2: alertas de lluvia

Servicio de línea de comandos que revisa el pronóstico de lluvia y emite avisos de earnings con las
reglas del Módulo 1. Comandos `servir`, `revisar` y `repetir` (demo con lluvia de marzo de 2024):

```bash
uv run python modulo2_motor_alertas/alertas.py repetir --desde 2024-03-12T17 --hasta 2024-03-12T22
```

Configuración, comandos y limitaciones en [`modulo2_motor_alertas/README.md`](modulo2_motor_alertas/README.md).

## Limitaciones

- Es un solo mes, y la lluvia es la misma en toda la ciudad: la muestra efectiva para la lluvia
  son días, no zona-horas. Con menos de 5 días no se reporta intervalo de confianza; se lee como
  tendencia.
- Son 14 zonas: que un patrón coincida con los atributos de las zonas no lo prueba.
- El pago se fija mirando la demanda, así que su efecto sobre los repartidores no se puede leer
  como causal.
