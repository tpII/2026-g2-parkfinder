# Red propia y _broker_ protegido

ParkFinder funciona sin internet: la Raspberry Pi genera su propia red WiFi (punto de acceso), a la que se conectan el ESP32 de las plazas y el tótem. La red y el _broker_ MQTT se protegen en dos niveles:

- **Red:** WPA2 con clave; solo se conectan los dispositivos que la conocen.
- **_Broker_:** Mosquitto sin acceso anónimo, con un usuario por cliente y permisos por tópico (`despliegue/mosquitto/parkfinder.acl`):

  | Usuario | Permiso |
  |---|---|
  | `esp32` | Publica en `parkfinder/plaza/+`, `parkfinder/esp32/estado` y `parkfinder/esp32/arranque` |
  | `parkfinder-pi` | Lee `parkfinder/#` (servicio de reconocimiento) |

Todo se configura con `despliegue/red_propia.sh`, que se ejecuta en la Pi con `sudo` desde `~/parkfinder`.

| Comando | Qué hace |
|---|---|
| `sudo despliegue/red_propia.sh broker` | Instala la configuración de Mosquitto, crea los dos usuarios (pide sus claves, que no se muestran) y escribe `config/mqtt.env` para el servicio. |
| `sudo despliegue/red_propia.sh ap` | Crea (la primera vez, pidiendo la clave de la red) y levanta la red `ParkFinder`, con prioridad para que se levante sola al encender. |
| `sudo despliegue/red_propia.sh volver` | Baja la red propia y vuelve a la red WiFi que la Pi usaba antes. |
| `sudo despliegue/red_propia.sh estado` | Muestra la red activa y si el _broker_ pide usuario. |

## Datos de la red

| | |
|---|---|
| Nombre (SSID) | `ParkFinder` |
| Banda y canal | 2,4 GHz (el ESP32 no admite 5 GHz), canal 6 |
| Dirección de la Pi | `10.42.0.1`; reparte direcciones a los demás dispositivos |
| Tótem | `http://10.42.0.1` |

## Pasos

La Pi tiene una sola placa WiFi: al levantar la red propia deja la red a la que estaba conectada, y con ella cualquier sesión SSH por esa red. Por eso el orden es:

1. **_Broker_** (con la Pi todavía en la red habitual, por SSH):

   ```bash
   ssh -t g2@parkfinder.local "cd ~/parkfinder && sudo despliegue/red_propia.sh broker"
   ```

2. **ESP32:** en `esp32/parkfinder_esp32/credenciales.h` (copia de `credenciales_ejemplo.h`, no se versiona), dejar solo la red propia y el usuario del _broker_, y cargar el _firmware_:

   ```c
   #define WIFI_SSID      "ParkFinder"
   #define WIFI_CLAVE     "<clave de la red>"
   #define MQTT_USUARIO   "esp32"
   #define MQTT_CLAVE     "<clave del usuario esp32>"
   ```

   Con una segunda red definida (`WIFI_SSID_2`), el ESP32 podría quedar conectado a ella aunque la Pi ya no esté ahí.

3. **Red propia:**

   ```bash
   ssh -t g2@parkfinder.local "cd ~/parkfinder && sudo despliegue/red_propia.sh ap"
   ```

   La conexión SSH se corta al levantarse la red.

## Verificación

- En un celular o una PC, conectarse a la red `ParkFinder` y abrir `http://10.42.0.1`: el tótem muestra las plazas y los sensores conectados.
- Para administrar la Pi, conectarse a la red `ParkFinder` y usar `ssh g2@10.42.0.1`.
- Un cliente sin usuario es rechazado:

  ```bash
  mosquitto_sub -h localhost -t 'parkfinder/#'    # "not authorised"
  ```

- Para ver los mensajes, con el usuario del servicio:

  ```bash
  set -a; . ~/parkfinder/config/mqtt.env; set +a
  mosquitto_sub -h localhost -u "$MQTT_USUARIO" -P "$MQTT_CLAVE" -t 'parkfinder/#' -v
  ```

## Problemas frecuentes

| Síntoma | Causa probable |
|---|---|
| El tótem no abre | El dispositivo no está en la red `ParkFinder` (por ejemplo, un celular que usa datos móviles) |
| El ESP32 no se conecta | Nombre de la red o claves de `credenciales.h`; por USB, el monitor serie (115200 baudios) muestra si falla el WiFi o el _broker_ |
| El servicio no se conecta al _broker_ | `config/mqtt.env` no coincide con la clave de `parkfinder-pi`; se regenera con `red_propia.sh broker` |
| Hace falta internet en la Pi | `red_propia.sh volver`, o un cable Ethernet, que no interfiere con la red propia |
