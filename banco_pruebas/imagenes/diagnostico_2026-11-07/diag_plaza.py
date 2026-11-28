"""Diagnóstico de una plaza: N capturas, guarda la zona, el recorte y la lectura.
Uso (en la Pi, desde ~/parkfinder/ocr, con el servicio detenido):
  ../venv/bin/python ~/diag_plaza.py --plaza 1 --capturas 10 --salida ~/diag
"""
import argparse
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_THREAD_LIMIT", "1")
sys.path.insert(0, str(Path.cwd()))

import cv2
from captura import FuenteCamara
from motores.motor_tesseract import MotorTesseract
from postproceso import corregir
from recorte import cargar_plazas, escalar_zona, recortar_plaza
from validacion import validar

p = argparse.ArgumentParser()
p.add_argument("--plaza", default="1")
p.add_argument("--capturas", type=int, default=10)
p.add_argument("--plazas", default="../config/plazas.json")
p.add_argument("--salida", default=str(Path.home() / "diag"))
a = p.parse_args()

salida = Path(a.salida)
salida.mkdir(parents=True, exist_ok=True)
resolucion, plazas = cargar_plazas(a.plazas)
motor = MotorTesseract()
with FuenteCamara(0, ancho=resolucion[0], alto=resolucion[1]) as fuente:
    for n in range(a.capturas):
        imagen = fuente.capturar()
        zona = escalar_zona(plazas[a.plaza], resolucion, imagen)
        x, y, w, h = zona
        cv2.imwrite(str(salida / f"{n:02d}_zona.png"), imagen[y:y + h, x:x + w])
        recorte = recortar_plaza(imagen, zona)
        if recorte is None:
            print(n, "sin patente")
            continue
        cv2.imwrite(str(salida / f"{n:02d}_recorte.png"), recorte)
        texto, _ = motor.leer(recorte)
        patente = corregir(texto)
        print(n, repr(texto), patente, validar(patente) or "inválida", recorte.shape)
        time.sleep(0.3)
