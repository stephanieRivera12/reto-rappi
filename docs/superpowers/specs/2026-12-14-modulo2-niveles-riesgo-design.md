# Módulo 2 · Cuatro niveles de riesgo (BAJO / MEDIO / ALTO / CRÍTICO) — diseño corto

## Intención

El Módulo 3 pide que el mensaje de Telegram diga el nivel de riesgo en cuatro niveles
(bajo / medio / alto / crítico). El motor del Módulo 2 hoy solo clasifica MEDIO y ALTO.
Este cambio lleva los cuatro niveles al motor (clasificación, reglas de alertas, SQLite y la
salida de log actual), para que el Módulo 3 solo tenga que redactar el mensaje.

**No entra:** el texto en lenguaje natural, el LLM ni Telegram (Módulo 3).

## Enfoques considerados

| Enfoque | Qué hace | Por qué no / por qué sí |
|---|---|---|
| A. Solo clasificar | BAJO y CRÍTICO en la proyección; BAJO no abre alerta | El Módulo 3 nunca recibiría un aviso BAJO |
| **B. Cuatro niveles completos en las reglas (elegido)** | BAJO abre alerta y avisa; escala BAJO → MEDIO → ALTO → CRÍTICO | Es lo que pide el caso; cuesta más reglas y puede hacer ruido con lloviznas |
| C. BAJO abre sin aviso | Guarda la alerta BAJO pero no avisa | El Operations Manager nunca vería un BAJO |

Para controlar el ruido de B, cada nivel se puede **activar o desactivar** (decisión de la
persona). Para el reto, los cuatro quedan activos, aunque BAJO haga ruido.

## Niveles

Con lluvia en el horizonte (si no llueve no hay nivel, igual que hoy):

| Nivel | Condición | Acción |
|---|---|---|
| BAJO | ratio proyectado < objetivo (~1.51) | vigilar, sin subir pago |
| MEDIO | objetivo ≤ ratio < CORTE (1.8) | vigilar, sin subir pago (como hoy) |
| ALTO | ratio ≥ CORTE y el pago recomendado sin tope ≤ TOPE (97 MXN) | subir earnings (como hoy) |
| CRÍTICO | ratio ≥ CORTE y el pago recomendado sin tope > TOPE | subir earnings al tope; ni el máximo histórico cubre el hueco |

CRÍTICO equivale a un ratio de ~3.73 o más (tabla de §5 de `motor_decision.md`); se define por
el tope y no por un ratio nuevo para que salga de la evidencia del Módulo 1 sin umbral inventado.

## Tipo `Riesgo` (decisión de la persona)

El nivel deja de ser un enum suelto: hay un tipo de riesgo que tiene el **nivel** y si está
**activo** o **desactivado**. Un nivel desactivado se comporta como "sin alerta" en su rango:
no abre ni escala.

- Configuración en el `.env`, en la sección de política (se ajusta sin volver a correr el
  Módulo 1), con **una sola variable JSON** (decisión de la persona):
  `NIVELES_RIESGO={"BAJO": true, "MEDIO": true, "ALTO": true, "CRITICO": true}`.
  Si falta la variable, los cuatro quedan activos; va igual en el `.env.example`.
- La validación rechaza al arrancar un JSON mal formado, un nivel desconocido, un nivel
  faltante o un valor que no sea `true`/`false`, con un mensaje que diga qué está mal.

## Reglas de la alerta (generaliza la tabla de §4 de `motor_decision.md`)

Los niveles tienen orden BAJO < MEDIO < ALTO < CRÍTICO.

| Situación | Qué hace | ¿Avisa? |
|---|---|---|
| Sin alerta abierta y nivel activo | abre | sí, **abre** |
| Abierta y el nivel proyectado es mayor (cualquier salto, p. ej. BAJO → ALTO) | escala; en ALTO/CRÍTICO fija el pago | sí, **escala** |
| Abierta en ALTO y el pago sube 5 MXN o más | guarda el pago | sí, **sube** |
| Nivel igual o menor mientras siga lloviendo | nada: el nivel y el pago no bajan | no |
| Abierta en ALTO o CRÍTICO y viene seca | cierra y vuelve el pago normal | sí, **cierra** |
| Abierta en BAJO o MEDIO y viene seca | cierra | no (nunca se subió el pago) |

En CRÍTICO el pago ya está en el tope, así que no hay avisos de **sube**.

## Lo que toca

- Dominio: tipo de riesgo, clasificación en `proyeccion.py`, reglas en `decision.py`.
- Configuración: la variable `NIVELES_RIESGO` y su validación.
- SQLite: migración `003` que amplía el `CHECK` de `alertas.nivel` a los cuatro valores
  (SQLite exige reconstruir la tabla).
- Notificador de log: BAJO se redacta como MEDIO (vigilar); CRÍTICO como ALTO, marcando que el
  pago está en el tope.
- Documentación: `motor_decision.md` (§3, §5, §4 y la simulación de marzo con los números
  nuevos), los dos README y los diagramas si muestran los niveles.
- Pruebas: unitarias de clasificación y reglas, configuración, migración y e2e.

## Lo que queda al constructor

- Valor guardado del nivel CRÍTICO: **mi propuesta** es `CRITICO` (sin acento) en código, base y
  `.env`, y `CRÍTICO` solo en el texto para personas.
- Si un nivel intermedio está desactivado, el salto se hace al siguiente nivel activo
  (p. ej. con MEDIO desactivado, BAJO escala directo a ALTO).
