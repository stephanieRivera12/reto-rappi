# Contrato de Open-Meteo (forecast) para el Módulo 2

Se armó con la documentación oficial y con llamadas reales del 13-dic-2026, hechas a las 19:58,
hora de Monterrey. Por qué se eligió Open-Meteo: [`investigacion_apis.md`](investigacion_apis.md).

## Lo que enviamos

Es un `GET https://api.open-meteo.com/v1/forecast` sin API key.

| Parámetro | Valor | Por qué |
|---|---|---|
| `latitude` | Las 14 latitudes de `ZONE_INFO`, separadas por comas | Una sola llamada para las 14 zonas |
| `longitude` | Las 14 longitudes, en el mismo orden | Tiene que haber tantas longitudes como latitudes, o responde 400 |
| `hourly` | `precipitation,precipitation_probability` | mm/h, igual que el dataset, más la probabilidad |
| `timezone` | `America/Monterrey` | Horas locales en UTC-6, como la columna `HOUR` (Monterrey no tiene horario de verano) |
| `past_hours` | `1` | Trae también la hora que acaba de pasar, para comparar el pronóstico con lo que realmente llovió |
| `forecast_hours` | `4` | Alcanza para el horizonte de 3 h (ver la trampa 1) |

Los demás parámetros quedan con su valor por defecto: `precipitation_unit=mm`, `timeformat=iso8601` y
`models=best_match`.

Ejemplo:

```
/v1/forecast?latitude=25.6823,25.4246,...&longitude=-100.3185,-100.1522,...
  &hourly=precipitation,precipitation_probability
  &timezone=America/Monterrey&past_hours=1&forecast_hours=4
```

## Lo que responde

Devuelve una **lista con un objeto por zona, en el mismo orden en que se pidieron**:

```json
[
  {
    "latitude": 25.692347, "longitude": -100.31243,
    "elevation": 546.0,
    "utc_offset_seconds": -21600, "timezone": "America/Monterrey",
    "timezone_abbreviation": "GMT-6", "generationtime_ms": 0.09,
    "hourly_units": {"time": "iso8601", "precipitation": "mm", "precipitation_probability": "%"},
    "hourly": {
      "time": ["2026-12-13T18:00", "2026-12-13T19:00", "2026-12-13T20:00", "2026-12-13T21:00", "2026-12-13T22:00"],
      "precipitation": [0.00, 0.00, 0.00, 0.00, 0.00],
      "precipitation_probability": [1, 1, 1, 1, 2]
    }
  },
  { "...": "...", "location_id": 1, "...": "..." }
]
```

## Qué usamos de la respuesta

| Campo | Uso |
|---|---|
| Posición en la lista | **Identifica la zona.** El índice i corresponde a la zona i que pedimos |
| `hourly.time` | La hora a la que corresponde cada valor |
| `hourly.precipitation` | **El dato principal.** Es lo que se compara con los umbrales del Módulo 1 |
| `hourly.precipitation_probability` | Confianza de la alerta, para manejar falsos positivos. No sirve para calibrar umbrales: el dataset no la tiene |
| `utc_offset_seconds` | Comprobar que sea `-21600`; si no, la respuesta no es válida |
| `hourly_units.precipitation` | Comprobar que sea `"mm"` |
| `latitude`, `longitude`, `elevation` | Solo para el log y para verificar con point-in-polygon; no cambian a qué zona se asigna el dato |

No usamos `generationtime_ms`, `timezone_abbreviation` ni `location_id`.

## Errores

- **400**: devuelve `{"error": true, "reason": "..."}`. Se comprobó con una variable mal escrita y con
  listas de latitud y longitud de distinto tamaño.
- **429**: se pasó del cupo (600 por minuto o 10,000 por día).
- **Timeout o sin conexión**: lo maneja nuestro código, con reintento y, si sigue fallando, el último
  pronóstico válido.

## Trampas que se vieron en las respuestas reales

1. **Cada valor es lo que llovió en la hora anterior.** El valor marcado `20:00` es la lluvia de 19:00
   a 20:00. Con la consulta a las 19:58, `forecast_hours` empezó en `19:00`, que es lluvia que ya
   cayó. Para las 19:58:
   - "Próxima hora" es el valor `20:00`.
   - "Próximas 3 horas" son los valores `20:00`, `21:00` y `22:00`.

   Por eso se piden 4 horas. **Pendiente:** decidir si `HOUR=h` del dataset significa lo mismo, es
   decir, la lluvia de h-1 a h. El caso dice "mismo formato que Open-Meteo", lo que sugiere que sí,
   pero no lo dice explícitamente.
2. **`location_id` falta en el primer elemento.** Solo aparece desde el segundo (`1`, `2`…). No sirve
   para identificar zonas; hay que usar la posición en la lista.
3. **Viene con 2 decimales (`0.70`); el dataset tiene 1.** No afecta los umbrales.
4. **La celda que devuelve no es la coordenada pedida.** Es el centro de la celda del modelo. En
   Independencia ese centro cae dentro del polígono de Centro; por eso la zona se asigna por la
   posición en la lista y no por la coordenada devuelta.
