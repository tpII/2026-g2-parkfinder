"""Recorre la planilla de escenas del banco de capturas (planillas/escenas_banco.csv)
y ejecuta capturar_banco.py para cada una. Antes de cada escena muestra qué
patente va en cada plaza y espera Enter, para que dé tiempo de acomodar las
cajas; con "s" se saltea la escena y con "q" se termina.

La planilla tiene una fila por escena: id, grupo (actuales = las 4 patentes
de octubre/noviembre; nuevas = las 8 de la hoja nueva), fondo, posicion, p1, p2,
n (capturas) y nota.

Uso (en la Pi, con el servicio parkfinder detenido porque usa la cámara):
  ../venv/bin/python correr_escenas.py --grupo actuales
  ../venv/bin/python correr_escenas.py --desde E12 --fondo maqueta_final
--fondo reemplaza el fondo de la planilla (p. ej. al pasar a la maqueta final).
Lo que no se reconoce como argumento propio se pasa a capturar_banco.py
(p. ej. --imagenes, --plazas o --salida).
"""

import argparse
import csv
import subprocess
import sys
from pathlib import Path

DIR = Path(__file__).resolve().parent
PLANILLA = DIR / "planillas" / "escenas_banco.csv"


def leer_escenas(ruta, grupo=None, desde=None):
    """Filas de la planilla, filtradas por grupo y desde un id."""
    with open(ruta, newline="", encoding="utf-8") as f:
        escenas = list(csv.DictReader(f))
    if grupo:
        escenas = [e for e in escenas if e["grupo"] == grupo]
    if desde:
        ids = [e["id"] for e in escenas]
        if desde not in ids:
            raise SystemExit(f"No está la escena {desde}.")
        escenas = escenas[ids.index(desde):]
    return escenas


def main():
    """Punto de entrada: lee las opciones de la línea de comandos y ejecuta el script."""
    parser = argparse.ArgumentParser(description="Ejecuta las escenas de la planilla del banco.")
    parser.add_argument("--planilla", default=str(PLANILLA))
    parser.add_argument("--grupo", help="solo las escenas de ese grupo (actuales, nuevas)")
    parser.add_argument("--desde", help="empezar por esta escena (p. ej. E05)")
    parser.add_argument("--fondo", help="reemplaza el fondo de la planilla")
    parser.add_argument("-n", type=int, help="reemplaza la cantidad de capturas")
    args, resto = parser.parse_known_args()

    escenas = leer_escenas(args.planilla, args.grupo, args.desde)
    print(f"{len(escenas)} escenas.")
    hechas = []
    for e in escenas:
        print(f"\n[{e['id']}] {e['posicion']}: plaza 1 = {e['p1']}, plaza 2 = {e['p2']}"
              + (f"  ({e['nota']})" if e["nota"] else ""))
        opcion = input("Acomodar las cajas y Enter (s = saltear, q = terminar): ").strip().lower()
        if opcion == "q":
            break
        if opcion == "s":
            continue
        comando = [sys.executable, str(DIR / "capturar_banco.py"),
                   "--fondo", args.fondo or e["fondo"], "--posicion", e["posicion"],
                   "--p1", e["p1"], "--p2", e["p2"], "-n", str(args.n or e["n"]),
                   "--nota", f"{e['id']} {e['nota']}".strip(), *resto]
        if subprocess.run(comando).returncode != 0:
            print(f"La escena {e['id']} falló; se puede repetir con --desde {e['id']}.")
            break
        hechas.append(e["id"])
    print(f"\nEscenas hechas: {', '.join(hechas) or 'ninguna'}")


if __name__ == "__main__":
    main()
