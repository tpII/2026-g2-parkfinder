"""Banco de capturas de la maqueta: toma N capturas de una escena fija y guarda,
por cada una, la imagen completa, el recorte de la patente de cada plaza, la
lectura y medidas de brillo del recorte. Sirve para comparar condiciones de la
maqueta (fondo, posición de la caja, iluminación) y para evaluar después, sin
cámara, variantes del recorte y del OCR sobre las mismas imágenes.

Una escena por ejecución: se acomodan las cajas, se corre el script y se pasa a
la siguiente. Cada escena queda en su propia carpeta:

  imagenes/maqueta_final/{fondo}_{posicion}_{P1}_{P2}_{AAAAMMDD-HHMMSS}/
      c01.jpg          imagen completa (JPEG calidad 95)
      c01_p1.png       recorte de la plaza 1 (sin pérdida), si se encontró
      ...
y una fila por captura y plaza en imagenes/maqueta_final/capturas.csv.

P1 y P2 son las patentes colocadas en cada plaza, o VACIA si la plaza está
libre (ahí lo correcto es no encontrar patente).

Columnas de brillo del recorte (escala de grises, 0-255):
  brillo_medio      promedio del recorte;
  saturados_pct     porcentaje de píxeles >= 250 (patente "quemada" por la
                    exposición automática);
  contraste         percentil 95 menos percentil 5 (tinta contra fondo).
brillo_imagen es el promedio de toda la imagen: indica cómo ajustó la cámara
la exposición con el fondo de la maqueta.

Uso (en la Pi, desde ~/parkfinder/banco_pruebas):
  ../venv/bin/python capturar_banco.py --fondo negro --posicion centrada \\
      --p1 BJ741CY --p2 RE483UK
  ../venv/bin/python capturar_banco.py --fondo negro --posicion izquierda \\
      --p1 BJ741CY --p2 VACIA -n 10
Sin cámara, con fotos de una carpeta (para probar el script):
  python capturar_banco.py --imagenes imagenes/maqueta \\
      --plazas imagenes/maqueta/plazas.json --fondo prueba --posicion centrada \\
      --p1 MPT236 --p2 XSO059 -n 3
"""

import argparse
import csv
import time
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from banco import BASE_DIR
from captura import ErrorCaptura, FuenteCamara, FuenteCarpeta
from motores.motor_tesseract import MotorTesseract
from postproceso import corregir
from recorte import cargar_plazas, escalar_zona, localizar_patente
from validacion import validar

RAIZ = BASE_DIR.parent
DIR_SALIDA = BASE_DIR / "imagenes" / "maqueta_final"
VACIA = "VACIA"

COLUMNAS = [
    "escena", "captura", "fondo", "posicion", "plaza", "esperada",
    "encontrada", "x0", "y0", "x1", "y1", "texto_ocr", "corregido", "formato",
    "resultado", "brillo_imagen", "brillo_medio", "saturados_pct", "contraste",
    "ocr_ms", "nota",
]


def medir_brillo(recorte_bgr):
    """(brillo medio, % de píxeles saturados, contraste p95-p5) del recorte."""
    gris = cv2.cvtColor(recorte_bgr, cv2.COLOR_BGR2GRAY)
    p5, p95 = np.percentile(gris, (5, 95))
    return (round(float(gris.mean()), 1),
            round(100.0 * float((gris >= 250).mean()), 2),
            round(float(p95 - p5), 1))


def clasificar(esperada, encontrada, corregido, formato):
    """Resultado de una plaza en una captura, comparado con lo colocado:
      correcta      leyó la patente esperada;
      incorrecta    leyó otra patente válida (sería un error silencioso);
      sin_leer      encontró la patente pero la lectura no es válida;
      no_encontrada no encontró la fila de caracteres en una plaza ocupada;
      vacia_ok      plaza libre y no encontró patente;
      falso_positivo plaza libre pero encontró algo que parece una patente."""
    if esperada == VACIA:
        return "vacia_ok" if not encontrada else "falso_positivo"
    if not encontrada:
        return "no_encontrada"
    if formato is None:
        return "sin_leer"
    return "correcta" if corregido == esperada else "incorrecta"


def procesar_plaza(imagen, zona, motor):
    """Busca y lee la patente de una zona. Devuelve un diccionario con la caja
    (coordenadas de la imagen), el recorte, el texto y las medidas de brillo."""
    x, y, w, h = zona
    caja = localizar_patente(imagen[y:y + h, x:x + w])
    if caja is None:
        return {"encontrada": False, "recorte": None}
    x0, y0, x1, y1 = caja
    recorte = imagen[y + y0:y + y1, x + x0:x + x1]
    inicio = time.perf_counter()
    texto, _ = motor.leer(recorte)
    ocr_ms = round(1000 * (time.perf_counter() - inicio))
    corregido = corregir(texto)
    brillo, saturados, contraste = medir_brillo(recorte)
    return {
        "encontrada": True, "recorte": recorte,
        "x0": x + x0, "y0": y + y0, "x1": x + x1, "y1": y + y1,
        "texto_ocr": texto, "corregido": corregido, "formato": validar(corregido),
        "brillo_medio": brillo, "saturados_pct": saturados, "contraste": contraste,
        "ocr_ms": ocr_ms,
    }


def abrir_fuente(args, resolucion):
    """Cámara a la resolución de calibración, o una carpeta de fotos."""
    if args.imagenes:
        return FuenteCarpeta(args.imagenes, repetir=True)
    try:
        fuente = FuenteCamara(args.camara, ancho=resolucion[0], alto=resolucion[1])
    except ErrorCaptura as e:
        raise SystemExit(f"{e}: ¿la cámara está conectada?")
    if fuente.resolucion != tuple(resolucion):
        print(f"Aviso: la cámara entrega {fuente.resolucion} y las zonas son de "
              f"{tuple(resolucion)}; se escalan.")
    return fuente


def main():
    """Punto de entrada: lee las opciones de la línea de comandos y ejecuta el script."""
    parser = argparse.ArgumentParser(description="Banco de capturas de una escena de la maqueta.")
    parser.add_argument("--fondo", required=True, help="p. ej. negro, blanco, gris")
    parser.add_argument("--posicion", required=True,
                        help="ubicación de las cajas: centrada, izquierda, derecha...")
    parser.add_argument("--p1", required=True, help="patente en la plaza 1, o VACIA")
    parser.add_argument("--p2", required=True, help="patente en la plaza 2, o VACIA")
    parser.add_argument("-n", type=int, default=10, help="capturas de la escena")
    parser.add_argument("--cada", type=float, default=0.5, help="segundos entre capturas")
    parser.add_argument("--nota", default="", help="comentario libre, va al CSV")
    parser.add_argument("--camara", type=int, default=0)
    parser.add_argument("--plazas", default=str(RAIZ / "config" / "plazas.json"))
    parser.add_argument("--imagenes", help="usar fotos de una carpeta en vez de la cámara")
    parser.add_argument("--salida", default=str(DIR_SALIDA))
    args = parser.parse_args()

    esperadas = {"1": args.p1.upper(), "2": args.p2.upper()}
    resolucion, plazas = cargar_plazas(args.plazas)
    escena = (f"{args.fondo}_{args.posicion}_{esperadas['1']}_{esperadas['2']}_"
              f"{time.strftime('%Y%m%d-%H%M%S')}")
    salida = Path(args.salida)
    carpeta = salida / escena
    carpeta.mkdir(parents=True)
    ruta_csv = salida / "capturas.csv"
    nuevo_csv = not ruta_csv.exists()

    motor = MotorTesseract()
    resultados = {nombre: Counter() for nombre in plazas}
    lecturas = {nombre: Counter() for nombre in plazas}
    ultima = {}
    fuente = abrir_fuente(args, resolucion)
    try:
        with open(ruta_csv, "a", newline="", encoding="utf-8") as f:
            escritor = csv.DictWriter(f, fieldnames=COLUMNAS)
            if nuevo_csv:
                escritor.writeheader()
            for i in range(1, args.n + 1):
                imagen = fuente.capturar()
                cv2.imwrite(str(carpeta / f"c{i:02d}.jpg"), imagen,
                            [cv2.IMWRITE_JPEG_QUALITY, 95])
                brillo_imagen = round(float(cv2.cvtColor(imagen, cv2.COLOR_BGR2GRAY).mean()), 1)
                for nombre, zona in sorted(plazas.items()):
                    zona = escalar_zona(zona, resolucion, imagen)
                    datos = procesar_plaza(imagen, zona, motor)
                    esperada = esperadas.get(nombre, VACIA)
                    resultado = clasificar(esperada, datos["encontrada"],
                                           datos.get("corregido"), datos.get("formato"))
                    if datos["recorte"] is not None:
                        cv2.imwrite(str(carpeta / f"c{i:02d}_p{nombre}.png"), datos["recorte"])
                    resultados[nombre][resultado] += 1
                    lecturas[nombre][datos.get("corregido") or "-"] += 1
                    ultima[nombre] = f"{datos.get('corregido') or '-'} ({resultado})"
                    fila = {k: v for k, v in datos.items() if k in COLUMNAS}
                    fila.update(escena=escena, captura=i, fondo=args.fondo,
                                posicion=args.posicion, plaza=nombre, esperada=esperada,
                                resultado=resultado, brillo_imagen=brillo_imagen,
                                nota=args.nota)
                    escritor.writerow(fila)
                print(f"  captura {i}/{args.n}: " + ", ".join(
                    f"plaza {n} {ultima[n]}" for n in sorted(plazas)))
                if i < args.n:
                    time.sleep(args.cada)
    except ErrorCaptura as e:
        raise SystemExit(f"captura interrumpida: {e}")
    finally:
        fuente.cerrar()

    print(f"\nEscena {escena} ({args.n} capturas)")
    for nombre in sorted(plazas):
        res = ", ".join(f"{k} {v}" for k, v in resultados[nombre].most_common())
        lec = ", ".join(f"{k} x{v}" for k, v in lecturas[nombre].most_common())
        print(f"  plaza {nombre} (esperada {esperadas.get(nombre, VACIA)}): {res}")
        print(f"    lecturas: {lec}")
    print(f"Imágenes en {carpeta}\nFilas agregadas a {ruta_csv}")


if __name__ == "__main__":
    main()
