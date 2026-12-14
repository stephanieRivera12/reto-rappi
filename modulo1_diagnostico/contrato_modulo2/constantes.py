"""Constantes del contrato con el Módulo 2."""

from pathlib import Path

MENSAJE_VALOR_NO_FINITO = "El valor de la estimación debe ser finito: {valor}"
MENSAJE_IC_A_MEDIAS = "El IC debe tener los dos extremos o ninguno: [{inferior}, {superior}]"
MENSAJE_IC_NO_FINITO = "Los extremos del IC deben ser finitos: [{inferior}, {superior}]"
MENSAJE_IC_INVERTIDO = "El IC inferior supera al superior: [{inferior}, {superior}]"
MENSAJE_N_NEGATIVO = "n debe ser ≥ 0: {n}"
MENSAJE_DIAS_FUERA_DE_RANGO = "dias debe estar entre 0 y n ({n}): {dias}"

# --- Archivos y versión ---
VERSION_ESQUEMA = "2.1.0"
DIRECTORIO_SALIDA = Path(__file__).resolve().parent.parent / "salidas"
NOMBRE_ARCHIVO = "parametros_modulo2.json"
RUTA_ESQUEMA = Path(__file__).resolve().parent / "esquema_parametros_modulo2.json"

# --- Claves de hallazgos (plantillas con {zona}, {tramo}, {nivel}) ---
CLAVE_CORTES_RATIO = "cfg.cortes_ratio"
CLAVE_CORTES_LLUVIA = "cfg.cortes_lluvia_mm_h"
CLAVE_RANGO_NORMAL_MINIMO = "E0.rango_normal.minimo"
CLAVE_RANGO_NORMAL_MEDIANA = "E0.rango_normal.mediana"
CLAVE_RANGO_NORMAL_MAXIMO = "E0.rango_normal.maximo"
CLAVE_RANGO_NORMAL_N = "E0.rango_normal.n"
CLAVE_HORAS_PICO = "E0.horas_pico"
CLAVE_NIVEL_DESDE = "E0.nivel.{nivel}.desde"
CLAVE_NIVEL_HASTA = "E0.nivel.{nivel}.hasta"
CLAVE_NIVEL_TIPICO = "E0.nivel.{nivel}.tipico"
CLAVE_NIVEL_N = "E0.nivel.{nivel}.n"
CLAVE_EFECTO_LLUVIA = "P2.efecto_lluvia.{tramo}"
CLAVE_DESFASE_RECOMENDADO = "P2.desfase_recomendado_h"
CLAVE_ZONAS = "P3.zonas"
CLAVE_TIPO_UMBRAL = "P3.tipo_umbral"
CLAVE_UMBRAL_UNICO = "P3.umbral_unico_mm_h"
CLAVE_GRUPO = "P3.grupo.{zona}"
CLAVE_DIFERENCIA_VS_RESTO = "P3.diferencia_vs_resto.{zona}"
CLAVE_VULNERABLE = "P3.vulnerable.{zona}"
CLAVE_UMBRAL_ZONA = "P3.umbral_mm_h.{zona}"
CLAVE_BASE_POR_HORA = "P3.base_por_hora.{zona}"
CLAVE_HORAS_PICO_ZONA = "P3.horas_pico.{zona}"
CLAVE_PENDIENTE_PICO = "P3.pendiente_pico_mm_h.{zona}"
CLAVE_PENDIENTE_FUERA_PICO = "P3.pendiente_fuera_pico_mm_h.{zona}"
CLAVE_RATIO_ESPERADO = "P3.ratio_esperado.{zona}"
CLAVE_ZONAS_SECUNDARIAS = "P3.zonas_secundarias.{zona}"
CLAVE_EFECTO_PAGO = "P5.efecto_rt_pct.{nivel}.{tramo}"
CLAVE_EFECTO_PAGO_AGRUPADO = "P5.efecto_rt_pct_agrupado.{nivel}"
CLAVE_VARIACION_PROYECCION = "P3.variacion_proyeccion_pct.{percentil}"

# --- Construcción ---
LIMITE_INFERIOR = 0.0
CANTIDAD_CORTES_RATIO = 4
CANTIDAD_CORTES_LLUVIA = 2
DTYPE_KIND_BOOLEANO = "b"

MENSAJE_HALLAZGO_FALTANTE = "Falta el hallazgo '{clave}'"
MENSAJE_HALLAZGO_INVALIDO = "El hallazgo '{clave}' debe ser {esperado}: {recibido!r}"
ESPERADO_REAL = "un número real finito"
ESPERADO_ENTERO = "un entero"
ESPERADO_BOOLEANO = "un booleano"
ESPERADO_ESTIMACION = "una Estimacion"
ESPERADO_ESTIMACION_O_NONE = "una Estimacion o None"
ESPERADO_SECUENCIA_ENTEROS = "una secuencia de enteros"
ESPERADO_TEXTO = "un texto"
ESPERADO_VALOR_DE = "uno de {valores}"
ESPERADO_SECUENCIA = "una secuencia de {cantidad}"
ESPERADO_MAPA_HORA_REAL = "un dict {{hora: ratio}} o None"
ESPERADO_MAPA_HORA_TRAMO = "un dict {{(hora, tramo): Estimacion}}"
ESPERADO_FUNCION_COMPLETA = "base_por_hora, horas_pico y las dos pendientes presentes juntas o ausentes juntas"

# --- Validación ---
CODIFICACION_ESQUEMA = "utf-8"
SEPARADOR_RUTA = "/"
RUTA_RAIZ = "(raíz)"
MENSAJE_PARAMETROS_INVALIDOS = "Parámetros inválidos en '{ruta}': {mensaje}"

# --- Escritura ---
CODIFICACION_SALIDA = "utf-8"
INDENTACION_JSON = 2
PREFIJO_TEMPORAL = ".parametros_"
SUFIJO_TEMPORAL = ".tmp"
MENSAJE_RUTA_NO_PERMITIDA = "La ruta '{ruta}' queda fuera del directorio permitido '{permitido}'"
