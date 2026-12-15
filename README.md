# Reto Rappi · Diagnóstico operacional y alertas de lluvia

Balance entre pedidos y repartidores en 14 zonas de Monterrey, a partir del Excel del caso
(`rappi_delivery_case_data.xlsx`). El proyecto tiene tres módulos:

| Módulo | Qué hace | Entrada | Salida |
|---|---|---|---|
| **1 · Diagnóstico** | Explica por qué y cuándo se saturan las zonas, cuánto pesa la lluvia y si el pago a repartidores (earnings) está bien calibrado | Excel del caso | Reporte HTML, resumen y `parametros_modulo2.json` |
| **2 · Motor de alertas** | Revisa el pronóstico de lluvia y avisa cuándo subir el earnings de cada zona, y cuándo volver al pago normal | `parametros_modulo2.json` + Open-Meteo | Avisos de texto, base SQLite y log de auditoría |
| **3 · Agente de Telegram** | Redacta con Gemini Flash los avisos del Módulo 2, verifica cada número y los publica en un grupo de Telegram, con resumen diario | Avisos del Módulo 2 + Gemini + Telegram | Mensajes en Telegram, tabla de alucinaciones y registro |

## Instalación

Requisito: [uv](https://docs.astral.sh/uv/). uv descarga Python 3.15 si no lo tienes.

```bash
git clone https://github.com/stephanieRivera12/reto-rappi.git
cd reto-rappi
uv sync                                                            # entorno y dependencias
cp modulo2_motor_alertas/.env.example modulo2_motor_alertas/.env   # configuración del Módulo 2
```

Si ya habías clonado el repo, actualízalo con `git pull` y vuelve a correr `uv sync`: el Módulo 2
añade dependencias.

Todos los comandos se ejecutan desde la raíz del repositorio.

## Módulo 1: diagnóstico operacional

```bash
uv run python modulo1_diagnostico/diagnostico.py      # análisis completo (~1 min)
```

Al terminar, la consola muestra las conclusiones de cada etapa y las rutas de los archivos escritos.
Abre `modulo1_diagnostico/reporte.html` en el navegador.

### Qué responde

| Pregunta | Qué se analiza |
|---|---|
| **P1** · Horas y zonas críticas | Dónde y cuándo se concentra la saturación (ratio pedidos / repartidor alto) |
| **H-A** · Ratio alto estructural | Si las zonas lejanas, de montaña o de nivel socioeconómico bajo están más saturadas sin lluvia |
| **P2** · Lluvia y mecanismo | Cuánto sube el ratio con cada intensidad de lluvia, si es por más pedidos o menos repartidores, y si el efecto dura después |
| **P3** · Zonas vulnerables | Qué zonas reaccionan más a la lluvia y a partir de qué intensidad se saturan |
| **P4** · Calibración del earnings | Cuánto pago extra fue ineficiente y cuántas horas saturadas no tuvieron incentivo |
| **P5** · Earnings y repartidores | Cuántos repartidores suma cada nivel de pago y si el efecto cambia con la lluvia |

Cada etapa imprime en la consola su hipótesis, su veredicto (se confirma, se descarta o tendencia) y
su conclusión; el reporte reúne lo esencial. Las definiciones y criterios están en [`plan_analisis.md`](plan_analisis.md).

### Resultados

Al ejecutarse, el script genera:

- **`modulo1_diagnostico/reporte.html`**: reporte que funciona sin internet. La primera página es el
  resumen de hallazgos; después, cuándo y dónde se satura, el efecto de la lluvia, el pago extra y las
  limitaciones. El anexo técnico va plegado al final. Se puede imprimir a PDF.
- **`modulo1_diagnostico/figuras/`**: las 14 gráficas en PNG.
- **`modulo1_diagnostico/salidas/parametros_modulo2.json`**: parámetros para el Módulo 2, validados
  contra un esquema JSON antes de escribirse.

Ningún número del texto se escribe a mano: todos se calculan desde el Excel. Si cambia el Excel,
cambian las cifras, las gráficas y el reporte.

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

## Módulo 2: motor de alertas de lluvia

Servicio de línea de comandos que mira la lluvia de la próxima hora en las 14 zonas y aplica las
reglas del Módulo 1. No hace falta correr antes el Módulo 1: su `parametros_modulo2.json` ya está en
el repositorio.

### Cómo ejecutarlo

```bash
# Demo sin internet: repite la lluvia de una tarde de marzo de 2024, hora por hora
uv run python modulo2_motor_alertas/alertas.py repetir --desde 2024-03-12T17 --hasta 2024-03-12T22

# En vivo: una sola revisión con el pronóstico de Open-Meteo
uv run python modulo2_motor_alertas/alertas.py revisar

# En vivo: servicio que revisa cada FRECUENCIA_MIN minutos (Ctrl-C para detenerlo)
uv run python modulo2_motor_alertas/alertas.py servir
```

| Comando | Qué hace | Internet |
|---|---|---|
| `repetir --desde … --hasta …` | Borra la base de demo y revisa cada hora del rango (entre `2024-03-01T00` y `2024-03-30T23`, ambas incluidas) con la lluvia real del Excel. Termina con un resumen de aperturas, escalamientos, subidas y cierres | No |
| `revisar` | Una revisión y termina. Si no hay nada nuevo, dice `Sin avisos para las HHh` | Sí |
| `servir [--ciclos N]` | Revisa de forma continua; `--ciclos N` limita las revisiones. Exige `MODO=vivo` | Sí |

Sin lluvia en el pronóstico, `revisar` y `servir` no abren alertas: para ver avisos usa `repetir`.

Para ver los avisos de una sola hora, sin internet:

```bash
rm -f modulo2_motor_alertas/datos/repeticion.db*     # base de demo limpia
```

```bash
MODO=repeticion FECHA_REPETICION=2024-03-12T19 uv run python modulo2_motor_alertas/alertas.py revisar
```

El primer comando importa: el motor recuerda las alertas abiertas y no repite un aviso, así que
sobre una base que ya pasó por esa hora responde `Sin avisos para las 19h`.

### Cómo se ve un aviso

```
Zona: Santiago
Precipitación esperada: 7.2 mm/hr en la próxima hora
Riesgo: ALTO (ratio proyectado ~2.4 basado en histórico)
Acción recomendada: subir earnings de 55 a 74 MXN en los próximos 30 min
Zonas secundarias a monitorear: Carretera Nacional
```

### Cómo decide

Si llueve, el ratio proyectado de la zona da uno de cuatro niveles (BAJO < MEDIO < ALTO < CRÍTICO):

- **BAJO**: el ratio queda por debajo de 1.51; avisa para vigilar sin subir el pago.
- **MEDIO**: el ratio queda entre 1.51 y 1.8; avisa para vigilar sin subir el pago.
- **ALTO**: el ratio llega a 1.8; recomienda cuánto subir el earnings.
- **CRÍTICO**: el pago necesario pasa el tope de 97 MXN (ratio ~3.73 o más); recomienda el tope.
- **Sin repetir**: una alerta abierta por zona. Solo hay mensaje al abrir, escalar a un nivel mayor,
  subir el pago 5 MXN o más, o cerrar una alerta ALTO o CRÍTICO cuando deja de llover. El nivel y el
  pago no bajan mientras siga lloviendo.

Cada nivel se activa o desactiva en el `.env` con
`NIVELES_RIESGO={"BAJO": true, "MEDIO": true, "ALTO": true, "CRITICO": true}` (si falta, los cuatro
quedan activos). Por ejemplo, con BAJO en `false` las lloviznas no avisan.

Los números salen del Módulo 1; la política (percentil de cobertura, horas de anticipación, paso
mínimo de subida, frecuencia) se ajusta en el `.env`.

### Más detalle

- [`modulo2_motor_alertas/README.md`](modulo2_motor_alertas/README.md): variables del `.env`, códigos
  de salida, salidas y limitaciones.
- [`motor_decision.html`](modulo2_motor_alertas/docs/motor_decision.html): fórmulas y reglas del motor en
  una página, con un ejemplo. El detalle está en [`motor_decision.md`](modulo2_motor_alertas/docs/motor_decision.md).
- Diagramas: [arquitectura](modulo2_motor_alertas/docs/modelo-alertas-puertos-adaptadores-y-outbox-light.svg),
  [secuencia](modulo2_motor_alertas/docs/modelo-secuencia.svg) y
  [modelo de datos](modulo2_motor_alertas/docs/modelo-de-datos-del-motor-de-alertas-sqlite-6-tablas-light.svg).

## Módulo 3: agente de Telegram

Usa el Módulo 2 como librería: los mismos comandos, pero los avisos salen redactados por Gemini
Flash a un grupo de Telegram. Si Gemini falla o cambia un dato, se envía una plantilla fija.

### Cómo reproducirlo

1. Crea el bot con `@BotFather`, agrégalo al grupo y obtén el `chat_id`; crea una clave de Gemini
   en AI Studio. Los pasos están en el [README del Módulo 3](modulo3_agente_telegram/README.md).
2. Configura el `.env` del agente y llena `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` y `GEMINI_API_KEY`:

   ```bash
   cp modulo3_agente_telegram/.env.example modulo3_agente_telegram/.env
   ```

3. Comprueba que Telegram y Gemini responden:

   ```bash
   uv run python modulo3_agente_telegram/agente.py probar
   ```

4. Demo: repite la tarde de lluvia del 12 de marzo de 2024 y envía los avisos y el resumen del día:

   ```bash
   uv run python modulo3_agente_telegram/agente.py repetir --desde 2024-03-12T17 --hasta 2024-03-12T22
   ```

Sin Telegram, `CANAL=consola` imprime los mensajes en la terminal. También están `revisar`,
`servir [--ciclos N]` y `resumen --fecha AAAA-MM-DD`; códigos de salida, costo, decisiones técnicas
y limitaciones en el [README del Módulo 3](modulo3_agente_telegram/README.md).

## Pruebas

```bash
uv run pytest            # pruebas rápidas de los tres módulos
uv run pytest -m e2e     # análisis y CLI de punta a punta, ~3 min
uv run pytest -m red     # contra el Open-Meteo real (requiere internet)
uv run pip-audit         # vulnerabilidades en las dependencias
```

Las pruebas e2e del Módulo 1 comprueban, entre otras cosas, que lo que dibuja cada gráfica coincide
con los datos, que el JSON es reproducible byte a byte y que el reporte no carga nada de internet.
Las del Módulo 2 ejecutan la CLI real, incluidos casos frontera y de seguridad. Las del Módulo 3
simulan Gemini y Telegram con un servidor HTTP local.

## Estructura

```
├── rappi_delivery_case_data.xlsx      # datos del caso
├── rappi_ai_engineer_case.docx.pdf    # enunciado del reto
├── plan_analisis.md                   # qué se analiza y con qué criterios (fuente de verdad)
├── docs/superpowers/                  # diseños (spec) y planes de implementación
├── modulo1_diagnostico/
│   ├── diagnostico.py                 # análisis completo + generación del reporte
│   ├── graficas_reporte.py            # gráficas SVG del reporte
│   ├── reporte_plantilla.html         # maqueta del reporte
│   ├── contrato_modulo2/              # construcción y validación del JSON para el Módulo 2
│   └── tests/                         # pruebas del contrato y de las afirmaciones
├── modulo2_motor_alertas/
│   ├── alertas.py                     # CLI: servir, revisar, repetir
│   ├── .env.example                   # plantilla de configuración
│   ├── motor_alertas/
│   │   ├── dominio/                   # reglas del motor
│   │   ├── aplicacion/                # casos de uso
│   │   ├── adaptadores/               # SQLite, Open-Meteo, Excel, JSON, relojes, log
│   │   ├── puertos.py                 # interfaces entre aplicación y adaptadores
│   │   └── composicion.py             # ensambla todo según el .env
│   ├── docs/                          # reglas y diagramas
│   ├── spike/apis/                    # comparación de APIs de clima
│   └── tests/
└── modulo3_agente_telegram/
    ├── agente.py                      # CLI: servir, revisar, repetir, resumen, probar
    ├── .env.example                   # plantilla de configuración (secretos vacíos)
    ├── prompts/                       # reglas y prompts de alerta y resumen
    ├── agente_telegram/
    │   ├── dominio/                   # plantilla, verificación, memoria, impacto
    │   ├── aplicacion/                # notificador del agente, resumen diario, precálculo
    │   ├── adaptadores/               # Gemini (LangChain), Telegram, consola, SQLite, Excel
    │   ├── puertos.py
    │   └── composicion.py
    └── tests/
```

## Limitaciones

- Es un solo mes, y la lluvia es la misma en toda la ciudad: la muestra efectiva para la lluvia
  son días, no zona-horas. Con menos de 5 días no se reporta intervalo de confianza; se lee como
  tendencia.
- Son 14 zonas: que un patrón coincida con los atributos de las zonas no lo prueba.
- El pago se fija mirando la demanda, así que su efecto sobre los repartidores no se puede leer
  como causal.
- El modo repetición usa la lluvia ya ocurrida como pronóstico: sirve para demostrar el flujo, no
  para medir la calidad del pronóstico real.
