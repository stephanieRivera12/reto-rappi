# Módulo 2 · Motor de alertas de lluvia

Servicio de línea de comandos que revisa el pronóstico de lluvia de las 14 zonas, decide con las
reglas del Módulo 1 cuándo abrir, escalar, subir o cerrar una alerta de earnings y emite los
avisos como mensajes de texto. Sigue una arquitectura de puertos y adaptadores:
`motor_alertas/dominio` (reglas), `aplicacion` (casos de uso), `adaptadores` (SQLite, Open-Meteo,
Excel, JSON, relojes, log) y `composicion.py` (ensambla todo según el `.env`).

Los números del Módulo 1 (corte 1.8, variación de la proyección, pagos, base por hora, pendientes)
no están en el código ni en el `.env`: salen de `modulo1_diagnostico/salidas/parametros_modulo2.json`
y se cargan a SQLite en el paso 0 de cada arranque.

## Preparación

```bash
uv sync
cp modulo2_motor_alertas/.env.example modulo2_motor_alertas/.env   # ajusta lo que necesites
```

| Grupo | Variables |
|---|---|
| Rutas (dentro del repo) | `RUTA_BD`, `RUTA_BD_REPETICION`, `RUTA_LOG`, `RUTA_LOG_REPETICION`, `RUTA_PARAMETROS_MODULO1`, `RAPPI_EXCEL` |
| Open-Meteo | `OPEN_METEO_URL` (https; http solo a localhost), `ZONA_HORARIA` (solo `America/Monterrey`), `TIEMPO_ESPERA_S`, `REINTENTOS` |
| Operación | `MODO` (`vivo` o `repeticion`), `FECHA_REPETICION`, `FRECUENCIA_MIN`, `NIVEL_LOG` |
| Política | `PERCENTIL_COBERTURA` (p80 o p90), `HORIZONTE_H` (1 a 3), `PASO_SUBIDA_MXN`, `MINUTOS_PARA_ACTUAR`, `NIVELES_RIESGO` (opcional) |

Una variable ausente o fuera de rango detiene el arranque con un mensaje de una línea que la nombra.

## Cómo decide

### Dónde está el motor de decisión

El código está en [`motor_alertas/dominio/`](motor_alertas/dominio/):

| Archivo | Qué hace |
|---|---|
| [`motor.py`](motor_alertas/dominio/motor.py) | Punto de entrada: `MotorReglasModulo1` toma una decisión por zona y elige las zonas secundarias |
| [`proyeccion.py`](motor_alertas/dominio/proyeccion.py) | Fórmulas: ratio proyectado por la lluvia, nivel de riesgo y pago recomendado |
| [`decision.py`](motor_alertas/dominio/decision.py) | Reglas: cuándo abrir, escalar, subir o cerrar una alerta (`decidir_zona`) |

La explicación está en [`motor_decision.html`](docs/motor_decision.html) (una página, con un ejemplo)
y en [`motor_decision.md`](docs/motor_decision.md) (reglas y fórmulas en detalle).

### Niveles y avisos

Si llueve, el ratio proyectado de cada zona da un nivel: **BAJO** (por debajo de 1.51), **MEDIO**
(entre 1.51 y 1.8), **ALTO** (desde 1.8; sube el earnings) o **CRÍTICO** (el pago necesario pasa el
tope de 97 MXN; recomienda el tope). BAJO y MEDIO solo piden vigilar. Cada zona tiene a lo más una
alerta abierta, que avisa al abrir, al escalar a un nivel mayor, al subir el pago 5 MXN o más y al
cerrar si se había subido el pago.

`NIVELES_RIESGO` activa o desactiva cada nivel con un JSON:
`NIVELES_RIESGO='{"BAJO": true, "MEDIO": true, "ALTO": true, "CRITICO": true}'`. Si falta, los
cuatro quedan activos. Un nivel desactivado no abre ni escala; con un intermedio desactivado, el
salto va al siguiente activo. Un JSON mal formado, un nivel desconocido o faltante, o un valor que no
sea `true`/`false` sale con código 2.

## Comandos

Desde la raíz del repositorio:

```bash
uv run python modulo2_motor_alertas/alertas.py servir [--ciclos N]
uv run python modulo2_motor_alertas/alertas.py revisar
uv run python modulo2_motor_alertas/alertas.py repetir --desde 2024-03-12T17 --hasta 2024-03-12T22
```

- **`servir`**: paso 0 (migra la base, recarga la referencia y emite los avisos pendientes) y
  después una revisión cada `FRECUENCIA_MIN` minutos. Exige `MODO=vivo`. `--ciclos N` limita las
  revisiones; sin él corre hasta `Ctrl-C`.
- **`revisar`**: paso 0 y una sola revisión; imprime los avisos de la próxima hora.
- **`repetir`**: modo demo. Borra y recrea `RUTA_BD_REPETICION`, hace el paso 0 y revisa cada hora
  del rango (ambas incluidas, entre `2024-03-01T00` y `2024-03-30T23`) con la lluvia real de
  `RAW_DATA`, sin importar `MODO`. Cada revisión se hace 30 minutos antes de la hora objetivo. Al
  final imprime
  `Resumen: N bloques = A aperturas + E escalamientos + S subidas + C cierres; R de T revisiones con salida`.

Códigos de salida (siempre un solo renglón de error, sin traza):

| Código | Significado |
|---|---|
| `0` | correcto |
| `1` | la revisión de `revisar` quedó sin dato |
| `2` | configuración o paso 0 inválidos |
| `3` | falló la base de datos o el disco durante la operación (`sqlite3.Error` u `OSError`) |

En `servir`, un ciclo que falla por un error inesperado se registra y el servicio sigue con el
siguiente; la pausa entre ciclos descuenta lo que tardó el ciclo. Se recomienda **un solo proceso
por base de datos**: si otro proceso cambia las alertas durante una revisión, esa revisión no guarda
ni avisa (evento `conflicto_alertas` en el log) y la siguiente decide con el estado nuevo.

### Demo sin internet

```bash
MODO=repeticion FECHA_REPETICION=2024-03-12T19 \
  uv run python modulo2_motor_alertas/alertas.py revisar
```

Muestra los bloques con el formato del caso (zona, precipitación, riesgo, acción recomendada y
zonas secundarias). Con `FECHA_REPETICION=2024-03-12T15` se ven avisos BAJO por llovizna.
Si la base de repetición ya pasó por esa hora (por ejemplo, después de `repetir`), responde
`Sin avisos para las 19h`; bórrala antes con `rm -f modulo2_motor_alertas/datos/repeticion.db*`.

## Salidas

- Los avisos salen por la salida estándar; el resto de los mensajes lleva nivel y origen.
- `RUTA_LOG` guarda una línea JSON por revisión o envío (auditoría). El modo repetición
  escribe en `RUTA_LOG_REPETICION`, así la auditoría simulada no se mezcla con la viva.
- Las bases SQLite viven en `modulo2_motor_alertas/datos/` (ignorada por git). Nunca se registran
  secretos: el servicio no vuelca el entorno.

## Pruebas

```bash
uv run pytest                 # rápidas
uv run pytest -m e2e          # la CLI real de punta a punta (carpetas propias en datos/)
uv run pytest -m red          # Open-Meteo real
```

## Documentos y diagramas

En `docs/`:

- [`motor_decision.html`](docs/motor_decision.html): reglas y fórmulas en una página, con un ejemplo.
- [`motor_decision.md`](docs/motor_decision.md): reglas del motor y forma del mensaje, en detalle.
- [Arquitectura](docs/modelo-alertas-puertos-adaptadores-y-outbox-light.svg): puertos, adaptadores y outbox.
- [Secuencia](docs/modelo-secuencia.svg): arranque, revisión y despacho de avisos.
- [Modelo de datos](docs/modelo-de-datos-del-motor-de-alertas-sqlite-6-tablas-light.svg): las 6 tablas de SQLite (fuente: `modelo-datos.archify.json`). La migración 002 añade `reservas_envio`, con la que cada proceso reserva los avisos que va a enviar; la 003 amplía `alertas.nivel` a BAJO, MEDIO, ALTO y CRITICO (una base vieja se migra sola al arrancar).

## Limitaciones

- **Polígonos cortados.** Excel limita cada celda a 32,767 caracteres y dos polígonos de
  `ZONE_POLYGONS` (Santiago y Carretera Nacional) llegan truncados. El adaptador los cierra; el de
  Santiago, además, necesita `make_valid` porque la cuerda de cierre se cruza consigo misma, y se
  conserva solo su polígono más grande. Pasa en cada arranque y no se avisa en la consola. El punto de
  consulta de la lluvia es el centro de `ZONE_INFO` si cae dentro del polígono; si no, un
  `representative_point` del polígono. No es el polígono completo.
- **Lluvia sintética.** `RAW_DATA` es un conjunto simulado del caso y en el modo repetición el
  pronóstico es la lluvia ya ocurrida (pronóstico perfecto): sirve para demostrar el flujo, no
  para medir la calidad del pronóstico real.
- **Entrega "al menos una vez".** Un aviso se guarda en una bandeja antes de enviarse y se marca
  como enviado después. Si el proceso cae entre ambos pasos, al reiniciar se reenvía.
- **Sin dato no es cero.** Si falta algún dato de lluvia de una zona, esa revisión se declara sin
  dato: no se cierran alertas ni se supone 0 mm. Con Open-Meteo se reutiliza el último pronóstico
  válido si cubre las horas pedidas.
