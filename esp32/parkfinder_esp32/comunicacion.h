// ParkFinder - Comunicación WiFi + MQTT del ESP32
// Biblioteca: MQTT de Joël Gähwiler (256dpi/arduino-mqtt)
//
// Temas:     parkfinder/plaza/1  (izquierda, vista desde la cámara)
//            parkfinder/plaza/2  (derecha)
// Contenido: "ocupada" o "libre", seguido de un espacio y los milisegundos
//            desde la primera lectura que indicó el cambio hasta la
//            publicación (por ejemplo "ocupada 1532"). Incluye la
//            confirmación de 1,5 s y, si no había conexión, el tiempo sin
//            conexión. La Raspberry Pi lo usa para medir la latencia.
// Publicación con QoS 1 y retain = true.
//
// Conexión:  parkfinder/esp32/estado -> "conectado" | "desconectado"
// "conectado" se publica al conectarse al broker. "desconectado" es el
// mensaje de última voluntad (Last Will Testament): lo publica el broker si
// el ESP32 deja de responder (keepalive de 10 s: lo detecta en unos 15 s).
// Los dos son retenidos, así la Pi y el tótem saben si el estado de las
// plazas está al día.
//
// Diagnóstico: parkfinder/esp32/arranque -> "<motivo> <ms encendido> <error>"
// Se publica (retenido) en cada conexión al broker: el motivo del último
// reinicio del ESP32 (por ejemplo "encendido", "brownout" o "software"), los
// milisegundos desde que arrancó y el último error de la biblioteca MQTT al
// perder la conexión anterior (0 si es la primera). Si una reconexión trae
// pocos ms encendido, el ESP32 se reinició; el motivo dice por qué.
//
// Este módulo no depende de sensores: recibe datos simples
// (plaza, ocupada, distancia) y se encarga solo de publicarlos.

#pragma once
#include <Arduino.h>

// ---------- Configuración ----------
// Redes WiFi (el ESP32 solo funciona en 2,4 GHz): WIFI_SSID y WIFI_CLAVE, y
// opcionalmente una segunda red con WIFI_SSID_2 y WIFI_CLAVE_2, se definen en
// credenciales.h, que no se sube al repositorio. Para crearlo, copiar
// credenciales_ejemplo.h como credenciales.h y completar los datos. Si hay
// dos redes al alcance, se conecta a la de mejor señal. El usuario y la clave
// del broker (MQTT_USUARIO, MQTT_CLAVE) también van en credenciales.h; si no
// están definidos, se conecta sin usuario.
#include "credenciales.h"

// Broker: la Raspberry Pi, buscada por nombre (mDNS) y no por IP, porque
// la IP cambia según la red. Con la red propia de la Raspberry Pi también se
// puede poner su IP directamente ("10.42.0.1").
#define MQTT_BROKER    "parkfinder.local"
#define MQTT_PUERTO    1883
#define MDNS_NOMBRE    "parkfinder-esp32"   // Nombre del ESP32 en la red
#define MQTT_ID        "parkfinder-esp32"   // Debe ser único en el broker

#define TEMA_BASE      "parkfinder/plaza/"  // Se le agrega el número de plaza
#define TEMA_CONEXION  "parkfinder/esp32/estado"
#define TEMA_ARRANQUE  "parkfinder/esp32/arranque"
#define REINTENTO_MS   5000                 // Espera entre intentos de reconexión
#define MAX_PLAZAS     8                    // Plazas numeradas de 1 a MAX_PLAZAS
#define POTENCIA_WIFI  WIFI_POWER_8_5dBm    // Transmisión WiFi (máximo: WIFI_POWER_19_5dBm)
// -----------------------------------

// Inicia el WiFi y configura el cliente MQTT. Llamar una vez en setup().
// No bloquea: la conexión se completa dentro de comunicacionAtender().
void comunicacionConectar();

// Publica el estado de una plaza (numerada desde 1). Si no hay conexión
// o la publicación falla, queda pendiente y se reenvía al reconectar.
// Si se acumulan cambios, solo se envía el último (es el estado real).
// inicioDeteccion: millis() de la primera lectura que indicó el cambio.
void publicarEstado(int plaza, bool ocupada, float distanciaCm,
                    unsigned long inicioDeteccion);

// Mantiene la conexión, reconecta si se cae y reenvía los pendientes.
// Llamar en cada loop().
void comunicacionAtender();
