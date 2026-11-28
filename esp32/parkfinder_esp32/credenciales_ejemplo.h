// credenciales_ejemplo.h - Plantilla de los datos privados de la red WiFi.
// Copiar este archivo como credenciales.h y completar. credenciales.h NO se sube
// al repositorio (está en .gitignore); esta plantilla sí.

#pragma once

#define WIFI_SSID      "nombre_red_wifi"      // Red de 2,4 GHz
#define WIFI_CLAVE     "clave_red_wifi"

// Segunda red (opcional, por ejemplo una red de mantenimiento). Borrar estas
// dos líneas si se usa una sola red.
#define WIFI_SSID_2    "nombre_otra_red"
#define WIFI_CLAVE_2   "clave_otra_red"

// Usuario y clave del broker MQTT (despliegue/mosquitto). Borrar estas dos
// líneas si el broker no pide usuario.
#define MQTT_USUARIO   "esp32"
#define MQTT_CLAVE     "clave_del_broker"
