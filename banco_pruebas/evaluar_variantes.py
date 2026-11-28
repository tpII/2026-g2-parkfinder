"""Compara variantes del preprocesamiento del OCR sobre los recortes guardados
por capturar_banco.py, sin cámara: cada recorte (cNN_pN.png) se vuelve a leer
con cada variante de preprocesamiento.VARIANTES y se compara con la patente
que estaba colocada.

Informa, por variante:
  - por recorte: correcta / incorrecta (otra patente válida: error silencioso)
    / sin_leer (lectura no válida);
  - por patente: lo mismo, para ver qué patentes mejoran o empeoran;
  - con voto: el servicio toma 3 capturas y registra la patente si al menos
    2 coinciden. Se simula con las capturas 1-3, 4-6 y 7-9 de cada escena;
    las capturas de una escena son de la misma imagen fija, así que el voto
    no es independiente (lo mismo pasa en el servicio);
  - confusiones por carácter (esperado -> leído), en las lecturas del mismo
    largo que la patente.

Uso (en la PC o en la Pi):
  python evaluar_variantes.py                                  (imagenes/maqueta_final)
  python evaluar_variantes.py --carpeta imagenes/maqueta_final --variantes base,arreglo_j
  python evaluar_variantes.py --fondo final --csv variantes.csv
"""

import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

import cv2

from banco import BASE_DIR
from motores.motor_tesseract import MotorTesseract
from postproceso import corregir
from preprocesamiento import VARIANTES
from validacion import validar

CAPTURAS_POR_VOTO = 3
VOTOS_MINIMOS = 2


def clasificar(esperada, corregido):
    """correcta / incorrecta / sin_leer de una lectura frente a la patente colocada."""
    if validar(corregido) is None:
        return "sin_leer"
    return "correcta" if corregido == esperada else "incorrecta"


def votar(lecturas):
    """Patente registrada por el voto (la válida más repetida con al menos
    VOTOS_MINIMOS votos), o None."""
    validas = Counter(l for l in lecturas if validar(l) is not None)
    if not validas:
        return None
    patente, votos = validas.most_common(1)[0]
    return patente if votos >= VOTOS_MINIMOS else None


def cargar_recortes(carpeta, fondo=None):
    """Filas de capturas.csv con recorte guardado (plaza ocupada y patente encontrada)."""
    filas = []
    with open(carpeta / "capturas.csv", newline="", encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            if fila["esperada"] == "VACIA" or fila["encontrada"] != "True":
                continue
            if fondo and fila["fondo"] != fondo:
                continue
            ruta = carpeta / fila["escena"] / f"c{int(fila['captura']):02d}_p{fila['plaza']}.png"
            if ruta.exists():
                fila["ruta"] = ruta
                filas.append(fila)
    return filas


def confusiones(esperada, leida):
    """Pares (esperado, leído) de los caracteres distintos, si tienen el mismo largo."""
    if len(esperada) != len(leida):
        return []
    return [(a, b) for a, b in zip(esperada, leida) if a != b]


def main():
    """Punto de entrada: lee las opciones de la línea de comandos y ejecuta el script."""
    parser = argparse.ArgumentParser(description="Compara variantes del preprocesamiento del OCR.")
    parser.add_argument("--carpeta", default=str(BASE_DIR / "imagenes" / "maqueta_final"))
    parser.add_argument("--variantes", default=",".join(VARIANTES))
    parser.add_argument("--fondo", help="solo las escenas con este fondo")
    parser.add_argument("--patentes", help="solo estas patentes (separadas por coma)")
    parser.add_argument("--csv", help="guardar la lectura de cada recorte con cada variante")
    args = parser.parse_args()

    carpeta = Path(args.carpeta)
    filas = cargar_recortes(carpeta, args.fondo)
    if args.patentes:
        filas = [f for f in filas if f["esperada"] in args.patentes.split(",")]
    if not filas:
        raise SystemExit(f"No hay recortes en {carpeta}.")
    variantes = args.variantes.split(",")
    print(f"{len(filas)} recortes de {len({f['escena'] for f in filas})} escenas\n")

    detalle = []
    for variante in variantes:
        motor = MotorTesseract(variante)
        por_resultado, por_patente = Counter(), defaultdict(Counter)
        confusion = Counter()
        grupos = defaultdict(list)          # (escena, plaza) -> [(captura, lectura)]
        for i, fila in enumerate(filas, 1):
            texto, _ = motor.leer(cv2.imread(str(fila["ruta"])))
            corregido = corregir(texto)
            resultado = clasificar(fila["esperada"], corregido)
            por_resultado[resultado] += 1
            por_patente[fila["esperada"]][resultado] += 1
            confusion.update(confusiones(fila["esperada"], corregido))
            grupos[(fila["escena"], fila["plaza"], fila["esperada"])].append(
                (int(fila["captura"]), corregido))
            detalle.append({"variante": variante, "escena": fila["escena"],
                            "captura": fila["captura"], "plaza": fila["plaza"],
                            "esperada": fila["esperada"], "texto_ocr": texto,
                            "corregido": corregido, "resultado": resultado})
            print(f"\r  {variante}: {i}/{len(filas)}", end="", file=sys.stderr)
        print(file=sys.stderr)

        votos = Counter()
        for (_, _, esperada), lecturas in grupos.items():
            lecturas = [l for _, l in sorted(lecturas)]
            for inicio in range(0, len(lecturas) - CAPTURAS_POR_VOTO + 1, CAPTURAS_POR_VOTO):
                registrada = votar(lecturas[inicio:inicio + CAPTURAS_POR_VOTO])
                votos["sin_leer" if registrada is None else
                      "correcta" if registrada == esperada else "incorrecta"] += 1

        total = sum(por_resultado.values())
        print(f"== {variante}")
        print("  por recorte: " + ", ".join(
            f"{k} {por_resultado[k]} ({100 * por_resultado[k] / total:.1f} %)"
            for k in ("correcta", "incorrecta", "sin_leer")))
        print("  con voto 2 de 3: " + ", ".join(f"{k} {votos[k]}" for k in ("correcta", "incorrecta", "sin_leer")))
        for patente in sorted(por_patente):
            c = por_patente[patente]
            print(f"    {patente:8s} correcta {c['correcta']:3d}  incorrecta {c['incorrecta']:3d}  "
                  f"sin_leer {c['sin_leer']:3d}")
        if confusion:
            print("  confusiones: " + ", ".join(f"{a}->{b} x{n}" for (a, b), n in confusion.most_common(12)))
        print()

    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as f:
            escritor = csv.DictWriter(f, fieldnames=list(detalle[0]))
            escritor.writeheader()
            escritor.writerows(detalle)
        print(f"Detalle en {args.csv}")


if __name__ == "__main__":
    main()
