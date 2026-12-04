"""Mide el efecto de la verificación por la forma del carácter
(ocr/verificar_forma.py) sobre recortes guardados, sin cámara.

Dos modos:
  - banco (por defecto): toma la lectura de cada recorte del banco de capturas
    (columna `corregido` de capturas.csv, hecha por el servicio en la Raspberry Pi)
    y le aplica la verificación por forma sobre el mismo recorte. No vuelve a
    ejecutar el OCR, por lo que el resultado no depende de la versión de Tesseract.
  - recortes: lee con Tesseract cada archivo NN_recorte.png de una carpeta, corrige
    por posición y aplica la verificación. Sirve para carpetas sin lecturas
    guardadas, como las capturas de diagnóstico de una plaza.

En los dos casos guarda un CSV con la lectura sin y con verificación de cada
recorte, y el resultado de cada una (correcta, incorrecta o sin_leer).

Uso:
  python evaluar_verificacion.py --csv ../resultados/2026-11-27_maqueta_final/verificacion_forma_banco.csv
  python evaluar_verificacion.py --recortes imagenes/diagnostico_2026-11-07 --esperada BJ741CY --csv salida.csv
"""

import argparse
import csv
from collections import Counter
from pathlib import Path

import cv2

from banco import BASE_DIR
from postproceso import corregir
from validacion import validar
from verificar_forma import verificar_forma


def clasificar(esperada, lectura):
    """correcta / incorrecta (otra patente válida: error silencioso) / sin_leer."""
    if validar(lectura) is None:
        return "sin_leer"
    return "correcta" if lectura == esperada else "incorrecta"


def filas_banco(carpeta):
    """Una fila por recorte con patente del banco: lectura guardada y lectura verificada."""
    filas = []
    with open(carpeta / "capturas.csv", newline="", encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            if fila["esperada"] == "VACIA":
                continue
            lectura = fila["corregido"]
            ruta = carpeta / fila["escena"] / f"c{int(fila['captura']):02d}_p{fila['plaza']}.png"
            verificada = lectura
            if fila["encontrada"] == "True" and ruta.exists():
                verificada = verificar_forma(cv2.imread(str(ruta)), lectura)
            filas.append({"escena": fila["escena"], "captura": fila["captura"],
                          "plaza": fila["plaza"], "esperada": fila["esperada"],
                          "sin_verificacion": lectura, "con_verificacion": verificada})
    return filas


def filas_recortes(carpeta, esperada):
    """Una fila por NN_recorte.png de la carpeta, leído con Tesseract en esta máquina."""
    from motores.motor_tesseract import MotorTesseract
    motor = MotorTesseract()
    filas = []
    for ruta in sorted(carpeta.glob("*_recorte.png")):
        recorte = cv2.imread(str(ruta))
        texto, _ = motor.leer(recorte)
        lectura = corregir(texto)
        filas.append({"archivo": ruta.name, "esperada": esperada, "texto_ocr": texto,
                      "sin_verificacion": lectura,
                      "con_verificacion": verificar_forma(recorte, lectura)})
    return filas


def main():
    """Punto de entrada: evalúa el banco o una carpeta de recortes e informa el resumen."""
    parser = argparse.ArgumentParser(description="Efecto de la verificación por forma.")
    parser.add_argument("--carpeta", default=str(BASE_DIR / "imagenes" / "maqueta_final"),
                        help="carpeta del banco, con capturas.csv")
    parser.add_argument("--recortes", help="carpeta con archivos NN_recorte.png (modo recortes)")
    parser.add_argument("--esperada", help="patente de los recortes (modo recortes)")
    parser.add_argument("--csv", help="guardar la lectura de cada recorte")
    args = parser.parse_args()

    if args.recortes:
        if not args.esperada:
            raise SystemExit("--recortes requiere --esperada")
        filas = filas_recortes(Path(args.recortes), args.esperada)
    else:
        filas = filas_banco(Path(args.carpeta))
    if not filas:
        raise SystemExit("No hay recortes.")

    for fila in filas:
        fila["resultado_sin"] = clasificar(fila["esperada"], fila["sin_verificacion"])
        fila["resultado_con"] = clasificar(fila["esperada"], fila["con_verificacion"])

    print(f"{len(filas)} recortes")
    for columna, titulo in (("resultado_sin", "sin verificación"), ("resultado_con", "con verificación")):
        conteo = Counter(f[columna] for f in filas)
        print(f"  {titulo}: " + ", ".join(f"{k} {conteo[k]}" for k in ("correcta", "incorrecta", "sin_leer")))
    for fila in filas:
        if fila["resultado_con"] == "incorrecta":
            print(f"  error con verificación: {fila['esperada']} leída {fila['con_verificacion']}")

    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as f:
            escritor = csv.DictWriter(f, fieldnames=list(filas[0]))
            escritor.writeheader()
            escritor.writerows(filas)
        print(f"Detalle en {args.csv}")


if __name__ == "__main__":
    main()
