# Resultados de las pruebas

Datos de las pruebas sobre la maqueta. Cada corrida se resume con `banco_pruebas/resumen_corrida.py`, que lee la base del servicio y genera los CSV de esta carpeta; las secuencias de cada corrida están en `banco_pruebas/planillas/secuencias_corridas.csv`.

## `2026-11-07_avance_noviembre/`

Maqueta provisoria.

| Archivo | Contenido |
|---|---|
| `corrida_2026-11-07.csv` | Corrida de precisión y latencia: 36 entradas en las dos plazas. |
| `latencia_2026-11-07.csv` | Las mismas entradas, usadas para la medición de latencia. |
| `corrida_2026-11-07.log` | Registro del servicio durante la corrida. |

Las capturas de diagnóstico de esa fecha están en `banco_pruebas/imagenes/diagnostico_2026-11-07/`.

## `2026-11-27_maqueta_final/`

Maqueta final, con la verificación por forma activada (`--verificar-forma`) y la base vacía al empezar.

| Archivo | Contenido |
|---|---|
| `corrida_A1_2026-11-27.csv`, `corrida_A2_2026-11-27.csv` | Un vehículo por vez: cada patente entra una vez en cada plaza. |
| `corrida_B_2026-11-27.csv` | Dos vehículos a la vez: pares de patentes colocados en las dos plazas al mismo tiempo. |
| `servicio_A1_A2_2026-11-27.log`, `servicio_B_2026-11-27.log` | Registro del servicio durante cada corrida. |
| `recortes_A1_A2/`, `recortes_B/` | Recorte de la zona de cada captura (`fecha-hora_pPLAZA_cCAPTURA.png`). |
| `verificacion_forma_banco.csv` | Efecto de la verificación por forma en los 520 recortes con patente del banco de capturas: lectura del servicio sin verificación y con ella, y resultado de cada una. Se genera con `banco_pruebas/evaluar_verificacion.py`, a partir de las lecturas guardadas en `capturas.csv`. |
| `verificacion_forma_diagnostico_BJ741CY.csv` | Lo mismo sobre las 12 capturas de diagnóstico de BJ741CY de `banco_pruebas/imagenes/diagnostico_2026-11-07/`, que no se usaron para fijar los umbrales. Esas capturas no tenían lecturas guardadas: se leyeron con `evaluar_verificacion.py --recortes` (Tesseract 5.4 en Windows). |
| `zonas_soporte_anterior.jpg`, `zonas_soporte_definitivo.jpg` | Verificación de las zonas (`ocr/verificar_zonas.py`) con el soporte de la cámara de A1 y A2, y con el definitivo, usado desde la corrida B. |

El banco de capturas de la misma maqueta (28 escenas, 520 recortes) está en `banco_pruebas/imagenes/maqueta_final/`: `capturas.csv` con cada lectura, `variantes.csv` con las variantes de preprocesamiento y los recortes `cNN_pN.png` de cada escena. Las capturas completas (`cNN.jpg`) no se versionan.

## `2026-11-28_red_propia/`

Maqueta final con la red propia de la Raspberry Pi, el _broker_ con usuario y sin internet.

| Archivo | Contenido |
|---|---|
| `corrida_C_2026-11-28.csv` | Las 12 patentes de a una, alternando las plazas, consultando cada una en el tótem. |
| `recortes_C/` | Recorte de la zona de cada captura. |
| `esp32_monitor_serie_red_propia.txt` | Monitor serie del ESP32 al colocar y retirar cajas: tiempo de confirmación de cada aviso por el _broker_ (ida y vuelta por la red). |

## Columnas de los CSV de las corridas

| Columna | Significado |
|---|---|
| `ingreso`, `egreso` | Horas de la estadía registrada. |
| `plaza` | 1 (izquierda vista desde la cámara) o 2. |
| `esperada` | Patente colocada, según la secuencia de la corrida. |
| `inicial` | Patente registrada en la primera lectura (vacía si quedó sin leer). |
| `final` | Patente al terminar, después de la relectura si la hubo. |
| `releida` | Hora de la relectura que completó la patente. |
| `votos`, `capturas` | Lecturas coincidentes y capturas hechas en la primera lectura. |
| `lecturas_crudas` | Lectura de cada captura, después de la corrección por posición. |
| `t_deteccion_ms` | Tramo del ESP32: primera lectura del sensor hasta la publicación del aviso (incluye la confirmación de 1,5 s). |
| `t_aviso_ms` | Tramo de la Raspberry Pi: recepción del aviso hasta el registro (incluye 1 s de espera). |
| `t_total_ms` | Dentro del tramo de la Raspberry Pi: capturas, recorte, OCR y verificación. |
| `total_ms` | `t_deteccion_ms` + `t_aviso_ms`, sin el tránsito por la red. |
| `resultado` | Correcta en la primera lectura, correcta tras la relectura, sin leer o incorrecta (error silencioso). |
