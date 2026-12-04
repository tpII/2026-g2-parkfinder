<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/banner_oscuro.svg">
    <img src="docs/img/banner.svg" alt="ParkFinder" width="520">
  </picture>
</p>

<p align="center">
  Sistema de localización de vehículos en estacionamiento<br>
  Taller de Proyecto II, Facultad de Informática, UNLP, 2026, Grupo G2
</p>

<p align="center">
  <a href="#funcionamiento">Funcionamiento</a> ·
  <a href="#arquitectura">Arquitectura</a> ·
  <a href="#materiales">Materiales</a> ·
  <a href="#estructura-del-repositorio">Estructura</a> ·
  <a href="#puesta-en-marcha">Puesta en marcha</a> ·
  <a href="#instalación-desde-cero">Instalación</a> ·
  <a href="#pruebas">Pruebas</a> ·
  <a href="#capturas">Capturas</a> ·
  <a href="#documentación">Documentación</a>
</p>

---

En un estacionamiento grande es común no recordar dónde quedó el auto. **ParkFinder registra automáticamente qué vehículo ocupa cada plaza** en el momento en que estaciona, leyendo su patente con una cámara, y permite que el conductor lo encuentre después en un **tótem**, ingresando solo la patente: el tótem muestra la plaza, su ubicación respecto de la entrada y la hora de ingreso. Cada plaza indica con un LED si está libre (verde) u ocupada (rojo).

El prototipo es una maqueta de dos plazas que funciona **sin internet**: la Raspberry Pi genera su propia red WiFi, a la que se conectan el ESP32 de las plazas y el tótem.

## Funcionamiento

<p align="center">
  <img src="docs/img/secuencia_ingreso.svg" alt="Diagrama de secuencia del ingreso y la consulta" width="900">
</p>

<details>
<summary><b>Ingreso, registro y consulta, paso a paso</b></summary>

1. **Detección.** El sensor ultrasónico HC-SR04 de la plaza indica ocupada durante 1,5 s sin interrupción. El ESP32 enciende el LED en rojo y publica `ocupada` en el tópico MQTT `parkfinder/plaza/N`, con QoS 1, retenido, junto con el tiempo que tardó en confirmarlo.
2. **Captura.** El suscriptor de la Raspberry Pi recibe el aviso, espera 1 s y captura imágenes con la cámara fija.
3. **Lectura.** En cada captura recorta la zona calibrada de la plaza, localiza la patente y la lee con Tesseract; corrige los caracteres confundibles según su posición, verifica por su forma los 0/6 e I/J (confusiones propias de la tipografía de las patentes) y valida el formato (anterior AAA000 o Mercosur AA000AA).
4. **Registro.** Si dos capturas coinciden, registra la patente, la plaza y la hora de ingreso en SQLite. Si no, la plaza queda ocupada sin patente y se vuelve a leer cada 10 s, hasta 6 veces.
5. **Egreso.** Al liberarse la plaza, el LED pasa a verde, el ESP32 publica `libre` y se registra la hora de egreso.
6. **Consulta.** El conductor escribe su patente en el tótem, que responde con la plaza, su ubicación y la hora de ingreso.
7. **Desconexiones.** Si el ESP32 deja de responder, el _broker_ publica su última voluntad, el tótem avisa que el estado puede no estar al día y, al volver, se recupera el estado de cada plaza (incluido un cambio de vehículo).

</details>

<details>
<summary><b>Características</b></summary>

- **Sin intervención:** ni el conductor ni el personal registran nada; la plaza dispara la lectura.
- **Sin errores silenciosos:** una patente solo se registra si dos capturas coinciden; ante la duda, la plaza queda sin patente y se relee.
- **LED local:** cada LED lo maneja el ESP32 según su sensor, así responde aunque falle la red.
- **Sin internet:** red WiFi propia, reloj de tiempo real (RTC) y tótem sin bibliotecas externas.
- **Tótem de uso público:** el estado de las plazas no expone patentes, y la patente escrita se borra sola.
- **Modular:** el motor de OCR y la fuente de imagen son intercambiables por interfaz.

</details>

<details>
<summary><b>Tecnologías</b></summary>

- **_Hardware_:** Raspberry Pi 3 B+, cámara Logitech C270, ESP32, sensores HC-SR04, LED bicolores, RTC DS3231.
- **Firmware:** Arduino (núcleo _esp32_ de Espressif 3.3.12) y la biblioteca _arduino-mqtt_.
- **Mensajería:** MQTT con Mosquitto, usuario y permisos por tópico.
- **Visión:** Python, OpenCV y Tesseract (_pytesseract_).
- **Datos:** SQLite en modo WAL.
- **Web:** Flask y _waitress_; HTML, CSS y JavaScript sin dependencias externas.
- **Despliegue:** servicios de _systemd_ y punto de acceso con _NetworkManager_ en Raspberry Pi OS Lite de 64 bits.

</details>

## Arquitectura

<p align="center">
  <img src="docs/img/esquema.svg" alt="Esquema del sistema" width="900">
</p>

| Parte | Dónde corre | Qué hace |
|---|---|---|
| **Plazas** | ESP32 | Mide cada plaza, filtra el ruido (histéresis y confirmación de 1,5 s), maneja el LED y publica los cambios por MQTT. |
| **_Broker_** | Raspberry Pi | Mosquitto: recibe los avisos y guarda el último estado de cada plaza. |
| **Reconocimiento** | Raspberry Pi | `parkfinder.service`: atiende los avisos, captura, lee la patente y registra en SQLite. |
| **Tótem** | Raspberry Pi | `parkfinder-web.service`: página y API de consulta, en un proceso aparte y con la base en solo lectura. |
| **Red** | Raspberry Pi | Punto de acceso WiFi `ParkFinder` (10.42.0.1), sin internet. |

## Materiales

| Componente | Cant. | Uso |
|---|---|---|
| Raspberry Pi 3 B+ | 1 | Unidad central: _broker_, OCR, base de datos, servicio web y punto de acceso. |
| _Pendrive_ USB 32 GB | 1 | Sistema operativo, código y datos. |
| Tarjeta microSD | 1 | Solo `bootcode.bin`: permite arrancar con la cámara conectada. |
| Módulo RTC DS3231 con pila | 1 | Hora del sistema sin internet. |
| Cámara web Logitech C270 | 1 | Captura de las patentes (1280 × 960). |
| ESP32 | 1 | Sensado de las plazas y LED. |
| Sensor ultrasónico HC-SR04 | 2 | Ocupación de cada plaza. |
| LED bicolor rojo/verde | 2 | Estado de cada plaza. |
| Resistencias de 220 Ω, 1 kΩ y 2 kΩ | 2 c/u | LED y divisor de tensión del _Echo_ (5 V a 3,3 V). |
| Cargador 5 V | 2 | Uno para la Raspberry Pi (3 A) y otro para el ESP32. |

<p align="center">
  <img src="docs/img/esquematico.svg" alt="Esquemático de conexiones" width="1000">
</p>

| Plaza | _Trigger_ | _Echo_ (con divisor) | LED rojo | LED verde |
|---|---|---|---|---|
| 1 (izquierda vista desde la cámara) | GPIO 13 | GPIO 35 | GPIO 25 | GPIO 26 |
| 2 (derecha) | GPIO 27 | GPIO 34 | GPIO 32 | GPIO 33 |

Los _Echo_ van a pines solo de entrada (34 y 35) que no intervienen en el arranque del ESP32; no usar los pines de arranque (0, 2, 5, 12 y 15). El RTC va en la Raspberry Pi: VCC al pin 1 (3,3 V), SDA al pin 3, SCL al pin 5 y GND al pin 6.

## Estructura del repositorio

```
2026-g2-parkfinder/
├── ocr/                    Servicio de la Raspberry Pi: MQTT, captura, OCR y registro
│   ├── suscriptor.py       Programa principal (parkfinder.service)
│   ├── pipeline.py         Lectura de una plaza: capturas, votación y registro
│   ├── captura.py          Cámara (V4L2) o carpeta de fotos
│   ├── recorte.py          Zonas de las plazas y localización de la patente
│   ├── preprocesamiento.py Escala de grises y filtro de mediana
│   ├── postproceso.py      Corrección de caracteres por posición
│   ├── verificar_forma.py  Verificación de 0/6 e I/J por la forma
│   ├── validacion.py       Formatos anterior y Mercosur
│   ├── base_datos.py       SQLite: estadías, lecturas y conexión del ESP32
│   ├── motores/            Interfaz de los motores de OCR y Tesseract
│   ├── verificar_zonas.py  Calibración de las zonas
│   └── test_*.py           Pruebas automáticas
├── web/                    Tótem: app.py (Flask) y static/ (HTML, CSS, JS)
├── esp32/
│   ├── parkfinder_esp32/   Firmware: sensores, comunicacion y programa principal
│   └── bibliotecas/        Copia de arduino-mqtt 2.5.3
├── config/                 Zonas de las plazas y ejemplo de credenciales MQTT
├── despliegue/             Servicios de systemd, hora (RTC), Mosquitto y red propia
├── banco_pruebas/          Banco de capturas, comparación de motores, simuladores
│   └── planillas/          Escenas del banco y secuencias de las corridas
├── resultados/             Datos de las pruebas sobre la maqueta
├── docs/                   Guías de despliegue (arranque, RTC, red propia) e imágenes
└── informes/               Plan de Proyecto e informes entregados
```

`banco_pruebas/` no forma parte del sistema: son herramientas para evaluar el reconocimiento y medir la precisión y la latencia.

## Puesta en marcha

Con el sistema ya instalado (ver [Instalación desde cero](#instalación-desde-cero)):

1. **Encender** la Raspberry Pi y el ESP32, en cualquier orden. La Pi levanta la red `ParkFinder` y sus servicios (_broker_, reconocimiento y tótem) arrancan solos, en alrededor de un minuto. El ESP32 enciende cada LED según su plaza y se conecta en cuanto la red está disponible.
2. **Abrir el tótem:** desde un celular, una _tablet_ o una PC conectados a la red `ParkFinder`, entrar a `http://10.42.0.1`. El plano muestra las plazas libres en verde y las ocupadas en rojo.
3. **Usar:** al ocupar una plaza, su LED pasa a rojo y la patente se registra en unos 5 s; en el tótem se busca escribiendo la patente.
4. **Verificar la cámara** si se movió: con un vehículo (o una caja con patente) centrado en cada plaza,

   ```bash
   ssh g2@10.42.0.1
   sudo systemctl stop parkfinder
   cd ~/parkfinder/ocr && ../venv/bin/python verificar_zonas.py
   sudo systemctl start parkfinder
   ```

   Con las dos plazas en **OK**, está listo. Si no, se ajustan las zonas en `config/plazas.json` (x, y, ancho y alto de cada plaza, a 1280 × 960) mirando la imagen `verificacion_zonas.jpg`, y se repite.
5. **Ver lo que pasa:** `sudo journalctl -u parkfinder -f` muestra cada aviso y cada lectura; `sudo ~/parkfinder/despliegue/red_propia.sh estado`, la red y el _broker_.
6. **Apagar:** `sudo poweroff` en la Pi y desconectar la alimentación cuando el LED verde de la placa deje de parpadear.

## Instalación desde cero

### Raspberry Pi

Probado con Raspberry Pi OS (Legacy) Lite de 64 bits (Debian 12 _bookworm_), Python 3.11, Tesseract 5.3.0 y Mosquitto 2.0.11, con el usuario `g2` y el código en `~/parkfinder`. La versión actual de Raspberry Pi OS se basa en Debian 13 y trae otra versión de Python, con la que el sistema no se probó.

1. Grabar Raspberry Pi OS (Legacy) Lite de 64 bits en el _pendrive_ con Raspberry Pi Imager, configurando en sus opciones:
   - **nombre de equipo `parkfinder`:** el ESP32 busca el _broker_ como `parkfinder.local`;
   - **usuario `g2`:** los servicios corren con ese usuario desde `/home/g2/parkfinder`;
   - la red WiFi con internet, para la instalación, y el acceso por SSH.

   Después, preparar la **microSD de arranque**, que permite arrancar con la cámara conectada: [`docs/despliegue/SD_ARRANQUE.md`](docs/despliegue/SD_ARRANQUE.md).
2. Conectar e instalar el **RTC**: [`docs/despliegue/RTC_DS3231.md`](docs/despliegue/RTC_DS3231.md).
3. Instalar los paquetes y el código (con internet):

   ```bash
   sudo apt install tesseract-ocr mosquitto mosquitto-clients python3-venv
   git clone https://github.com/tpII/2026-g2-parkfinder.git ~/parkfinder
   cd ~/parkfinder
   python3 -m venv venv
   venv/bin/pip install -r ocr/requirements.txt -r web/requirements.txt
   ```

4. Instalar los servicios, que arrancan al encender:

   ```bash
   sudo cp despliegue/parkfinder.service despliegue/parkfinder-web.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now parkfinder parkfinder-web
   ```

5. Configurar el **_broker_ con usuario** y la **red propia**: [`docs/despliegue/RED_PROPIA.md`](docs/despliegue/RED_PROPIA.md).

### ESP32

1. IDE de Arduino 2.3.10. En **Preferencias > URL adicionales del gestor de placas**, agregar `https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json` e instalar **esp32** de Espressif Systems, versión **3.3.12**.
2. Instalar la biblioteca **MQTT** de Joël Gähwiler, versión **2.5.3**, desde el gestor de bibliotecas, o copiar [`esp32/bibliotecas/MQTT`](esp32/bibliotecas) a `Documentos/Arduino/libraries/`.
3. Copiar `esp32/parkfinder_esp32/credenciales_ejemplo.h` como `credenciales.h` y completar la red `ParkFinder` y el usuario `esp32` del _broker_. Borrar las líneas de `WIFI_SSID_2` y `WIFI_CLAVE_2`, para que el ESP32 solo se conecte a la red propia. Este archivo no se versiona.
4. Abrir `parkfinder_esp32.ino`, elegir la placa **ESP32 Dev Module** y el puerto, y cargarlo. Con `arduino-cli`:

   ```bash
   arduino-cli compile --upload -p <puerto> --fqbn esp32:esp32:esp32 --libraries esp32/bibliotecas esp32/parkfinder_esp32
   ```

5. Armar el circuito según el [esquemático](#materiales). El monitor serie (115200 baudios) muestra cada medición confirmada y el estado de la conexión.

### Cámara

Ubicar la cámara de frente a las patentes, a su altura, centrada entre las plazas y a unos 30 cm de ellas, fija a la maqueta, y calibrar las zonas como en el paso 4 de la [puesta en marcha](#puesta-en-marcha). La patente tiene que quedar con margen dentro de su zona para tolerar un vehículo algo corrido.

## Pruebas

**Pruebas automáticas** (sin cámara ni ESP32):

```bash
cd ocr && ../venv/bin/python -m unittest      # votación, relectura, conexión del ESP32
cd web && ../venv/bin/python -m unittest      # API del tótem
```

**Sin _hardware_:** `banco_pruebas/simular_esp32.py` publica los mismos avisos que el ESP32, y el servicio acepta `--carpeta` en lugar de `--camara` para leer fotos de una carpeta.

**Sobre la maqueta:** `banco_pruebas/capturar_banco.py` arma un banco de capturas por escena, `evaluar_variantes.py` lo vuelve a leer con distintos preprocesamientos y `resumen_corrida.py` resume la precisión y la latencia de una corrida a partir de la base del servicio. Las secuencias de prueba están en [`banco_pruebas/planillas/`](banco_pruebas/planillas) y los datos obtenidos, en [`resultados/`](resultados).

## Capturas

<p align="center">
  <img src="docs/img/totem_busqueda.jpg" alt="Tótem: búsqueda" height="420">
  <img src="docs/img/totem_resultado.jpg" alt="Tótem: resultado" height="420">
  <img src="docs/img/totem_no_encontrada.jpg" alt="Tótem: patente no encontrada" height="420">
</p>
<p align="center"><i>Tótem: búsqueda con el plano de plazas, resultado y patente no encontrada.</i></p>

<p align="center">
  <img src="docs/img/zonas.jpg" alt="Zonas de lectura" width="600">
</p>
<p align="center"><i>Cámara sobre la maqueta: zona de cada plaza (azul) y patente encontrada (verde).</i></p>

<p align="center">
  <img src="docs/img/montaje.jpg" alt="Montaje del ESP32 en la maqueta final" width="700">
</p>
<p align="center"><i>Montaje en la maqueta final: ESP32 y divisores de tensión en la protoboard, detrás de la pared de las plazas, junto a la Raspberry Pi. El conexionado está en el <a href="#materiales">esquemático</a>.</i></p>

## Documentación

- 📓 **Bitácora:** [wiki del repositorio](https://github.com/tpII/2026-g2-parkfinder/wiki)
- **Informes:** [`informes/`](informes)

## Autores
- **Maranzana Valentina**
- **Perez Del Llano Thiago Tomas**
- **Seijo Gerónimo**

Docente a cargo: **Marón Gastón**
