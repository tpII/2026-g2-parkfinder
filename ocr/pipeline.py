"""Orquestador: ante un evento de plaza ocupada captura, recorta la plaza,
lee con el motor OCR y registra la estadía en SQLite; ante plaza libre la
cierra.

Se leen hasta `capturas` imágenes por evento y gana la lectura válida más
repetida (la confianza de Tesseract no sirve: con --psm 8 + lista blanca da
0), solo si la repiten al menos `votos_minimos` capturas. Con una sola
lectura válida no se registra: una "U" en lugar de un 0 o una C puede dar
una patente con formato válido pero incorrecta (error silencioso).
Sin consenso, la plaza queda ocupada con la patente sin leer. Se corta
antes si una lectura ya alcanzó el mínimo o si ninguna puede alcanzarlo con
las capturas que faltan.

Con `verificar=True`, cada lectura pasa además por verificar_forma.py, que
corrige por la forma del carácter las confusiones 0/6 y J/I-O-U que dan otra
patente válida. Con `dir_capturas`, se guarda el recorte de cada captura
(AAAAMMDD-HHMMSS_p{plaza}_c{n}.png), para revisar después las lecturas.

Prueba manual (sin cámara, con una foto y un JSON de plazas de recorte.py):
  python pipeline.py --carpeta FOTOS --plazas plazas.json --plaza 1
  python pipeline.py --carpeta FOTOS --plazas plazas.json --plaza 1 --libre
"""

import os

# Antes de que pytesseract lance Tesseract: con un hilo tarda lo mismo que con
# cuatro (0.962 vs 0.969 s/img en la Pi) y deja tres núcleos para MQTT y la web.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")

import argparse
import subprocess
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import cv2

from base_datos import BaseDatos
from captura import ErrorCaptura, FuenteCamara, FuenteCarpeta
from motores.motor_tesseract import MotorTesseract
from postproceso import corregir
from recorte import cargar_plazas, escalar_zona, recortar_plaza
from validacion import validar
from verificar_forma import verificar_forma

RAIZ = Path(__file__).resolve().parent.parent
BASE_POR_DEFECTO = RAIZ / "datos" / "parkfinder.db"


@dataclass
class Lectura:
    """Resultado de leer una plaza: patente registrada (o None), votos, capturas
    y tiempos de cada etapa, que se guardan en la tabla lecturas."""
    plaza: str
    patente: str = None       # None: ninguna captura dio una lectura válida
    formato: str = None
    votos: int = 0
    candidata: str = None     # lectura válida más votada, aunque no alcance el mínimo (diagnóstico)
    capturas: int = 0
    crudas: list = field(default_factory=list)   # lectura corregida de cada captura (None = sin patente)
    textos_ocr: list = field(default_factory=list)  # lo que devolvió el motor, antes de corregir
    tiempos_ms: dict = field(default_factory=dict)
    # Latencia (solo en el ingreso disparado por un aviso del ESP32):
    deteccion_ms: int = None   # ESP32: primera lectura del sensor -> publicación del aviso
    aviso_ms: float = None     # Raspberry Pi: recepción del aviso -> registro en la base


def ahora():
    """Hora actual en ISO 8601, al segundo (formato de la base)."""
    return datetime.now().isoformat(timespec="seconds")


def hora_deteccion(recibido, deteccion_ms):
    """Hora en que el ESP32 detectó el cambio: ahora, menos lo que pasó desde
    que llegó el aviso (recibido: time.perf_counter()) y lo que informó el
    ESP32 desde la detección hasta la publicación."""
    return datetime.now() - timedelta(
        milliseconds=deteccion_ms + 1000 * (time.perf_counter() - recibido))


# Hora del RTC (DS3231) que lee el kernel; no existe si el módulo no está.
RTC_SEGUNDOS = Path("/sys/class/rtc/rtc0/since_epoch")
HORA_MINIMA = 1767225600   # 01/01/2026: un RTC sin pila o sin configurar vuelve a 2000
TOLERANCIA_RTC_SEG = 60    # solo detecta errores groseros (horas), no la deriva normal


def ntp_sincronizado():
    """True si systemd informa que el reloj está sincronizado por NTP."""
    try:
        salida = subprocess.run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"],
                                capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    return salida.strip() == "yes"


def rtc_coherente():
    """La hora del sistema la cargó el RTC al arrancar: el RTC tiene una hora
    plausible y el reloj del sistema coincide con él."""
    try:
        rtc = int(RTC_SEGUNDOS.read_text())
    except (OSError, ValueError):
        return False  # sin RTC, o el RTC perdió la hora (el driver devuelve error)
    return rtc >= HORA_MINIMA and abs(time.time() - rtc) <= TOLERANCIA_RTC_SEG


def reloj_confiable():
    """Sin reloj con pila, tras un corte la Pi arranca con la última hora
    guardada. La hora vale si la corrigió NTP o si la cargó el RTC.
    En Windows se asume confiable."""
    if os.name == "nt":
        return True
    return ntp_sincronizado() or rtc_coherente()


def esperar_reloj(maximo_seg=120):
    """Espera hasta maximo_seg a que el reloj sea confiable; True si lo es."""
    for _ in range(maximo_seg):
        if reloj_confiable():
            return True
        time.sleep(1)
    return False


class Pipeline:
    """Lectura de una plaza (capturas, recorte, OCR, corrección, verificación por
    forma, validación y votación) y registro del resultado en la base."""
    def __init__(self, fuente, motor, plazas, resolucion, base, capturas=3, votos_minimos=2,
                 verificar=False, dir_capturas=None):
        """fuente: FuenteImagen; motor: MotorOCR; plazas y resolucion: zonas de
        config/plazas.json; base: BaseDatos. Registra la patente si al menos
        votos_minimos de hasta `capturas` lecturas coinciden. verificar activa
        verificar_forma; dir_capturas guarda el recorte de cada captura."""
        if not 1 <= votos_minimos <= capturas:
            raise ValueError(f"votos_minimos debe estar entre 1 y {capturas}")
        self.votos_minimos = votos_minimos
        self.fuente = fuente
        self.motor = motor
        self.plazas = plazas
        self.resolucion = resolucion
        self.base = base
        self.capturas = capturas
        self.verificar = verificar
        self.dir_capturas = Path(dir_capturas) if dir_capturas else None
        if self.dir_capturas:
            self.dir_capturas.mkdir(parents=True, exist_ok=True)

    def leer_plaza(self, plaza):
        """Captura, recorta y lee la plaza hasta `capturas` veces."""
        tiempos = {"captura": 0.0, "recorte": 0.0, "ocr": 0.0}
        votos = Counter()
        formatos = {}
        lectura = Lectura(plaza=plaza)
        inicio_total = time.perf_counter()

        for _ in range(self.capturas):
            # Con las capturas que faltan ninguna lectura llega al mínimo
            # (por ejemplo, las dos primeras sin patente): no vale la pena seguir.
            mejor = max(votos.values(), default=0)
            if mejor + (self.capturas - lectura.capturas) < self.votos_minimos:
                break
            inicio = time.perf_counter()
            try:
                imagen = self.fuente.capturar()
            except ErrorCaptura:
                # Una captura fallida cuenta como "sin patente": la plaza igual
                # quedó ocupada según el sensor y hay que registrarla.
                tiempos["captura"] += time.perf_counter() - inicio
                lectura.capturas += 1
                lectura.crudas.append(None)
                lectura.textos_ocr.append(None)
                continue
            tiempos["captura"] += time.perf_counter() - inicio

            inicio = time.perf_counter()
            zona = escalar_zona(self.plazas[plaza], self.resolucion, imagen)
            recorte = recortar_plaza(imagen, zona)
            tiempos["recorte"] += time.perf_counter() - inicio
            lectura.capturas += 1
            if recorte is None:
                lectura.crudas.append(None)
                lectura.textos_ocr.append(None)
                continue

            inicio = time.perf_counter()
            texto, _ = self.motor.leer(recorte)
            tiempos["ocr"] += time.perf_counter() - inicio
            patente = corregir(texto)
            if self.verificar:
                patente = verificar_forma(recorte, patente)
            if self.dir_capturas:
                nombre = f"{datetime.now():%Y%m%d-%H%M%S}_p{plaza}_c{lectura.capturas}.png"
                cv2.imwrite(str(self.dir_capturas / nombre), recorte)
            lectura.crudas.append(patente)
            lectura.textos_ocr.append(texto)
            formato = validar(patente)
            if formato:
                votos[patente] += 1
                formatos[patente] = formato
                if votos[patente] >= self.votos_minimos:
                    break  # ya tiene el mínimo: las capturas que faltan no la cambian

        if votos:
            # En empate gana la que apareció primero (Counter conserva el orden).
            candidata, cantidad = votos.most_common(1)[0]
            lectura.candidata = candidata
            if cantidad >= self.votos_minimos:
                lectura.patente, lectura.votos = candidata, cantidad
                lectura.formato = formatos[candidata]
        tiempos["total"] = time.perf_counter() - inicio_total
        lectura.tiempos_ms = {etapa: round(1000 * t, 1) for etapa, t in tiempos.items()}
        return lectura

    def procesar_ocupada(self, plaza, recibido=None, deteccion_ms=None, lectura=None):
        """recibido: time.perf_counter() al recibir el aviso; deteccion_ms: lo
        que informó el ESP32. Se guardan para medir la latencia (RNF01).
        lectura: si ya se leyó la plaza, se registra esa lectura."""
        if lectura is None:
            lectura = self.leer_plaza(plaza)
        lectura.deteccion_ms = deteccion_ms
        momento = ahora()
        if recibido is not None:
            lectura.aviso_ms = round(1000 * (time.perf_counter() - recibido), 1)
            if deteccion_ms is not None:
                # Hora de llegada del vehículo: si el ESP32 estuvo
                # desconectado, su aviso llega tarde pero informa cuánto
                # pasó, y el ingreso queda con la hora real.
                momento = hora_deteccion(recibido, deteccion_ms).isoformat(timespec="seconds")
        self.base.registrar_ingreso(lectura, momento)
        return lectura

    def releer_plaza(self, plaza):
        """Vuelve a leer una plaza ocupada que quedó con la patente sin leer.
        Devuelve (lectura, completada): completada es True si se registró la
        patente en la estadía abierta."""
        lectura = self.leer_plaza(plaza)
        completada = bool(lectura.patente) and self.base.completar_patente(lectura, ahora())
        return lectura, completada

    def procesar_libre(self, plaza):
        """Registra el egreso de la estadía abierta de la plaza."""
        return self.base.registrar_egreso(plaza, ahora())


def main():
    """Procesa un evento de plaza sin MQTT, con la cámara o una carpeta (pruebas)."""
    parser = argparse.ArgumentParser(description="Procesa un evento de plaza.")
    origen = parser.add_mutually_exclusive_group(required=True)
    origen.add_argument("--camara", type=int, help="índice de la cámara")
    origen.add_argument("--carpeta", help="carpeta con fotos (prueba sin cámara)")
    parser.add_argument("--plazas", required=True, help="JSON de plazas (formato de recorte.py)")
    parser.add_argument("--plaza", required=True, help="plaza del evento")
    parser.add_argument("--libre", action="store_true", help="evento de plaza libre (por defecto, ocupada)")
    parser.add_argument("--base", default=str(BASE_POR_DEFECTO), help="archivo SQLite")
    parser.add_argument("--capturas", type=int, default=3)
    parser.add_argument("--votos-minimos", type=int, default=2,
                        help="capturas que deben coincidir para registrar la patente")
    parser.add_argument("--sin-esperar-reloj", action="store_true",
                        help="no verificar la hora por NTP o RTC (solo para pruebas)")
    args = parser.parse_args()

    if not args.sin_esperar_reloj and not esperar_reloj():
        raise SystemExit("La hora no es confiable (ni NTP ni RTC): no se registra con hora falsa.")

    resolucion, plazas = cargar_plazas(args.plazas)
    if args.plaza not in plazas:
        raise SystemExit(f"Plaza desconocida: {args.plaza} (hay: {', '.join(plazas)})")
    base = BaseDatos(args.base)
    if args.camara is not None:
        fuente = FuenteCamara(args.camara, ancho=resolucion[0], alto=resolucion[1])
    else:
        fuente = FuenteCarpeta(args.carpeta, repetir=True)

    with fuente:
        pipeline = Pipeline(fuente, MotorTesseract(), plazas, resolucion, base,
                            args.capturas, args.votos_minimos)
        if args.libre:
            cerrada = pipeline.procesar_libre(args.plaza)
            print(f"plaza {args.plaza} libre" + ("" if cerrada else " (no tenía estadía abierta)"))
        else:
            lectura = pipeline.procesar_ocupada(args.plaza)
            print(f"plaza {args.plaza} ocupada: {lectura.patente or 'patente sin leer'} "
                  f"({lectura.votos}/{lectura.capturas} votos, lecturas {lectura.crudas}) "
                  f"tiempos {lectura.tiempos_ms} ms")
    base.cerrar()


if __name__ == "__main__":
    main()
