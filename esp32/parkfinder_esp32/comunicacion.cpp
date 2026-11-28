// ParkFinder - Comunicación WiFi + MQTT del ESP32

#include "comunicacion.h"
#include <WiFi.h>
#include <WiFiMulti.h>
#include <ESPmDNS.h>
#include <MQTT.h>
#include <esp_system.h>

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
static bool conectadoAntes = false;   // para detectar la pérdida de la conexión
static int ultimoErrorMqtt = 0;       // lastError() al perder la conexión anterior

// Motivo del último reinicio, en palabras (esp_reset_reason()).
static const char *motivoReinicio() {
  switch (esp_reset_reason()) {
    case ESP_RST_POWERON:   return "encendido";
    case ESP_RST_BROWNOUT:  return "brownout";
    case ESP_RST_SW:        return "software";
    case ESP_RST_PANIC:     return "panico";
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT:       return "watchdog";
    case ESP_RST_EXT:       return "externo";
    case ESP_RST_DEEPSLEEP: return "deepsleep";
    default:                return "otro";
  }
}

// Publica el motivo del último reinicio, el tiempo encendido y el último
// error de conexión (diagnóstico de reconexiones).
static void publicarArranque() {
  char contenido[48];
  snprintf(contenido, sizeof(contenido), "%s %lu %d",
           motivoReinicio(), millis(), ultimoErrorMqtt);
  cliente.publish(TEMA_ARRANQUE, contenido, true, 1);
  Serial.printf("[MQTT] %s -> %s\n", TEMA_ARRANQUE, contenido);
}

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

// Un intento de conexión al broker (con usuario si MQTT_USUARIO está definido).
// Al conectar publica "conectado" (reemplaza la última voluntad retenida) y el
// diagnóstico del arranque. Devuelve true si se conectó.
static bool intentarConectar() {
  if (!resolverBroker()) {
    return false;
  }
  Serial.printf("[MQTT] Conectando a %s:%d... ", MQTT_BROKER, MQTT_PUERTO);

#ifdef MQTT_USUARIO
  bool conectado = cliente.connect(MQTT_ID, MQTT_USUARIO, MQTT_CLAVE);
#else
  bool conectado = cliente.connect(MQTT_ID);  // broker sin usuario
#endif
  if (conectado) {
    Serial.println("conectado");
    // Reemplaza el "desconectado" retenido que haya dejado la última voluntad.
    cliente.publish(TEMA_CONEXION, "conectado", true, 1);
    publicarArranque();
    return true;
  }
  // lastError: error de red/biblioteca; returnCode: respuesta del broker
  Serial.printf("falló (error %d, código %d)\n",
                cliente.lastError(), cliente.returnCode());
  return false;
}

// Ver comunicacion.h.
void comunicacionConectar() {
  WiFi.mode(WIFI_STA);
  // Sin ahorro de energía del WiFi: con el modo por defecto (modem sleep) el
  // ESP32 atiende la red cada ~100 ms, y con dos avisos seguidos el acuse del
  // broker puede superar la espera de la biblioteca, que cierra la conexión.
  WiFi.setSleep(false);
  // Potencia de transmisión reducida desde el arranque: también durante la
  // búsqueda de redes, que al encender todo junto dura hasta que la Raspberry
  // Pi levanta su red. Se vuelve a fijar al conectarse.
  WiFi.setTxPower(POTENCIA_WIFI);
  redes.addAP(WIFI_SSID, WIFI_CLAVE);
#ifdef WIFI_SSID_2
  redes.addAP(WIFI_SSID_2, WIFI_CLAVE_2);
#endif
  Serial.println("[WiFi] Buscando redes conocidas...");

  // La dirección del broker se carga en cada intento (resolverBroker)
  cliente.begin(red);
  // keepalive 10 s, sesión limpia, timeout 3000 ms: espera del acuse de cada
  // publicación QoS 1 y del intento de conexión. Da margen a dos avisos
  // seguidos y sigue acotando el bloqueo al reconectar.
  cliente.setOptions(10, true, 3000);
  // Última voluntad: el broker la publica si el ESP32 deja de responder.
  // Se registra en cada connect(), por eso va antes del primer intento.
  cliente.setWill(TEMA_CONEXION, "desconectado", true, 1);
}

// Ver comunicacion.h.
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

// Ver comunicacion.h.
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
      // Potencia de transmisión reducida: baja el pico de corriente de la
      // radio, que con algunos cargadores o cables reiniciaba el ESP32 al
      // conectarse. Alcanza de sobra para la red de la maqueta, a pocos metros.
      WiFi.setTxPower(POTENCIA_WIFI);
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
    if (conectadoAntes) {          // se acaba de perder la conexión
      conectadoAntes = false;
      ultimoErrorMqtt = cliente.lastError();
      Serial.printf("[MQTT] Conexión perdida (error %d)\n", ultimoErrorMqtt);
    }
    if (!primerIntento && millis() - ultimoIntento < REINTENTO_MS) return;
    primerIntento = false;
    ultimoIntento = millis();
    if (!intentarConectar()) return;
    conectadoAntes = true;
  }

  enviarPendientes();
}
