// ParkFinder - Comunicación WiFi + MQTT del ESP32

#include "comunicacion.h"
#include <WiFi.h>
#include <WiFiMulti.h>
#include <ESPmDNS.h>
#include <MQTT.h>

static WiFiMulti redes;               // Redes conocidas: se conecta a la mejor disponible
static WiFiClient red;
static MQTTClient cliente(256);       // Buffer de 256 bytes, sobra para estos mensajes

// Último estado conocido de cada plaza (índice = plaza - 1)
struct EstadoPlaza {
  bool ocupada;
  float distanciaCm;
  unsigned long inicioDeteccion;      // millis() de la primera lectura del cambio
  bool pendiente;                    // true = todavía no confirmado por el broker
};
static EstadoPlaza estados[MAX_PLAZAS] = {};

static unsigned long ultimoIntento = 0;
static bool primerIntento = true;
static unsigned long ultimoIntentoWifi = 0;
static bool primerIntentoWifi = true;
static bool wifiAnterior = false;
static bool mdnsIniciado = false;

// Envía el estado guardado de una plaza. Devuelve true si el broker lo confirmó.
static bool enviar(int plaza) {
  EstadoPlaza &p = estados[plaza - 1];
  String tema = String(TEMA_BASE) + plaza;
  // Estado y milisegundos desde la primera lectura del cambio hasta ahora
  char contenido[32];
  snprintf(contenido, sizeof(contenido), "%s %lu",
           p.ocupada ? "ocupada" : "libre", millis() - p.inicioDeteccion);

  // publish(tema, contenido, retain, qos). Con QoS 1 espera la
  // confirmación del broker: su duración es la ida y vuelta por la red.
  unsigned long inicioPublicacion = millis();
  bool ok = cliente.publish(tema, contenido, true, 1);
  unsigned long publicacionMs = millis() - inicioPublicacion;

  if (ok) {
    p.pendiente = false;
    if (p.ocupada) {
      Serial.printf("[MQTT] %s -> %s (%.1f cm, confirmado por el broker en %lu ms)\n",
                    tema.c_str(), contenido, p.distanciaCm, publicacionMs);
    } else {
      Serial.printf("[MQTT] %s -> %s (confirmado por el broker en %lu ms)\n",
                    tema.c_str(), contenido, publicacionMs);
    }
  } else {
    Serial.printf("[MQTT] %s -> %s (FALLÓ, queda pendiente)\n", tema.c_str(), contenido);
  }
  return ok;
}

// Reenvía todo lo pendiente. Si algo falla, corta y reintenta en la próxima vuelta.
static void enviarPendientes() {
  for (int plaza = 1; plaza <= MAX_PLAZAS; plaza++) {
    if (estados[plaza - 1].pendiente && !enviar(plaza)) return;
  }
}

// true si MQTT_BROKER es un nombre ".local" (se busca por mDNS)
static bool brokerEsMdns() {
  const char *sufijo = ".local";
  size_t largo = strlen(MQTT_BROKER), largoSufijo = strlen(sufijo);
  return largo > largoSufijo && strcmp(MQTT_BROKER + largo - largoSufijo, sufijo) == 0;
}

// Carga en el cliente la dirección del broker. Si es un nombre ".local",
// lo busca por mDNS en cada intento: la IP puede haber cambiado si el
// ESP32 o la Pi cambiaron de red. La búsqueda bloquea hasta 2 s si la Pi
// no responde; entre intentos (cada REINTENTO_MS) las mediciones siguen.
static bool resolverBroker() {
  if (!brokerEsMdns()) {
    cliente.setHost(MQTT_BROKER, MQTT_PUERTO);  // IP escrita a mano
    return true;
  }
  if (!mdnsIniciado) {
    mdnsIniciado = MDNS.begin(MDNS_NOMBRE);
    if (!mdnsIniciado) {
      Serial.println("[mDNS] No se pudo iniciar");
      return false;
    }
  }
  String nombre = MQTT_BROKER;
  nombre.remove(nombre.length() - strlen(".local"));  // queryHost va sin ".local"
  IPAddress ip = MDNS.queryHost(nombre, 2000);
  if (ip == IPAddress()) {
    Serial.printf("[mDNS] No se encontró %s en la red\n", MQTT_BROKER);
    return false;
  }
  Serial.printf("[mDNS] %s -> %s\n", MQTT_BROKER, ip.toString().c_str());
  cliente.setHost(ip, MQTT_PUERTO);
  return true;
}

static bool intentarConectar() {
  if (!resolverBroker()) {
    return false;
  }
  Serial.printf("[MQTT] Conectando a %s:%d... ", MQTT_BROKER, MQTT_PUERTO);

  if (cliente.connect(MQTT_ID)) {
    Serial.println("conectado");
    // Reemplaza el "desconectado" retenido que haya dejado la última voluntad.
    cliente.publish(TEMA_CONEXION, "conectado", true, 1);
    return true;
  }
  // lastError: error de red/biblioteca; returnCode: respuesta del broker
  Serial.printf("falló (error %d, código %d)\n",
                cliente.lastError(), cliente.returnCode());
  return false;
}

void comunicacionConectar() {
  WiFi.mode(WIFI_STA);
  redes.addAP(WIFI_SSID, WIFI_CLAVE);
#ifdef WIFI_SSID_2
  redes.addAP(WIFI_SSID_2, WIFI_CLAVE_2);
#endif
  Serial.println("[WiFi] Buscando redes conocidas...");

  // La dirección del broker se carga en cada intento (resolverBroker)
  cliente.begin(red);
  // keepalive 10 s, sesión limpia, timeout 1000 ms (acota el bloqueo al reconectar)
  cliente.setOptions(10, true, 1000);
  // Última voluntad: el broker la publica si el ESP32 deja de responder.
  // Se registra en cada connect(), por eso va antes del primer intento.
  cliente.setWill(TEMA_CONEXION, "desconectado", true, 1);
}

void publicarEstado(int plaza, bool ocupada, float distanciaCm,
                    unsigned long inicioDeteccion) {
  if (plaza < 1 || plaza > MAX_PLAZAS) {
    Serial.printf("[MQTT] Plaza %d fuera de rango (1..%d)\n", plaza, MAX_PLAZAS);
    return;
  }

  EstadoPlaza &p = estados[plaza - 1];
  p.ocupada = ocupada;
  p.distanciaCm = distanciaCm;
  p.inicioDeteccion = inicioDeteccion;
  p.pendiente = true;

  if (cliente.connected()) {
    enviar(plaza);
  } else {
    Serial.printf("[MQTT] Sin conexión, plaza %d queda pendiente\n", plaza);
  }
}

void comunicacionAtender() {
  cliente.loop();  // Procesa el tráfico MQTT y detecta desconexiones

  // Estado del WiFi (se informa solo cuando cambia)
  bool wifiOk = (WiFi.status() == WL_CONNECTED);

  // Sin WiFi: busca entre las redes conocidas cada REINTENTO_MS. El escaneo
  // bloquea unos segundos, pero sin red no hay nada que publicar y los
  // cambios de plaza quedan pendientes.
  if (!wifiOk && (primerIntentoWifi || millis() - ultimoIntentoWifi >= REINTENTO_MS)) {
    primerIntentoWifi = false;
    wifiOk = (redes.run(4000) == WL_CONNECTED);
    ultimoIntentoWifi = millis();
  }

  if (wifiOk != wifiAnterior) {
    if (wifiOk) {
      Serial.printf("[WiFi] Conectado a %s, IP: ", WiFi.SSID().c_str());
      Serial.println(WiFi.localIP());
    } else {
      Serial.println("[WiFi] Desconectado");
    }
    wifiAnterior = wifiOk;
  }
  if (!wifiOk) return;

  // Reconexión al broker sin bloquear el loop
  if (!cliente.connected()) {
    if (!primerIntento && millis() - ultimoIntento < REINTENTO_MS) return;
    primerIntento = false;
    ultimoIntento = millis();
    if (!intentarConectar()) return;
  }

  enviarPendientes();
}
