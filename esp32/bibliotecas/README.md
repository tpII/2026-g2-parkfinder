# Bibliotecas del firmware

Copia de las bibliotecas que el _firmware_ necesita y que no vienen con el núcleo del ESP32, para poder compilarlo sin buscarlas.

| Biblioteca | Versión | Autor | Licencia | Uso |
|---|---|---|---|---|
| `MQTT/` (arduino-mqtt) | 2.5.3 | Joël Gähwiler, https://github.com/256dpi/arduino-mqtt | MIT (`MQTT/LICENSE.md`) | Cliente MQTT del módulo `comunicacion`: QoS 1, mensajes retenidos y última voluntad. |

Se usa sin modificaciones. Se instaló desde el gestor de bibliotecas del IDE de Arduino (buscar "MQTT" de Joël Gähwiler). Para usar esta copia en su lugar, copiar la carpeta `MQTT/` a la carpeta de bibliotecas del IDE (`Documentos/Arduino/libraries/`) o, con `arduino-cli`:

```
arduino-cli compile --fqbn esp32:esp32:esp32 --libraries esp32/bibliotecas esp32/parkfinder_esp32
```

`WiFi`, `WiFiMulti` y `ESPmDNS` forman parte del núcleo _esp32_ de Espressif (3.3.12) y no requieren instalación.
