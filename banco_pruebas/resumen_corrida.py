"""Resume una corrida de prueba sobre la maqueta a partir de la base del
suscriptor: precisión del reconocimiento (RF03, RNF02) y latencia (RNF01).

Cada estadía abierta desde --desde es una entrada. Para cada una se toma la
lectura del ingreso (la que disparó el aviso del ESP32) y, si la patente se
completó después, la relectura.

Precisión, por entrada:
  - correcta en la primera lectura
  - correcta tras la relectura
  - sin leer (la plaza quedó sin patente)
  - incorrecta: se registró una patente que no es la esperada (error silencioso)
La patente esperada sale de --corrida (la secuencia de esa corrida en
planillas/secuencias_corridas.csv, por plaza: la k-ésima entrada de una plaza
espera la k-ésima patente de esa plaza, así sirve también cuando entran dos
autos a la vez), de --secuencia (en el orden de las entradas) o, si no se
indica ninguna, de --conocidas: una patente fuera de esa lista es incorrecta
(no detecta un cambio entre dos patentes conocidas).

Latencia del ingreso, por etapa:
  - detección (ESP32): primera lectura del sensor -> publicación del aviso.
    Incluye la confirmación de 1,5 s; el LED cambia al final de esta etapa.
  - Raspberry Pi: recepción del aviso -> registro (espera, capturas y OCR).
  - total = detección + Raspberry Pi. No incluye el tránsito del aviso por la
    red (el ESP32 lo muestra por el monitor serie: "confirmado por el broker
    en N ms", ida y vuelta).

Uso (en la Raspberry Pi, con el servicio corriendo o detenido):
  ../venv/bin/python resumen_corrida.py --desde 2026-11-07T10:00
  ../venv/bin/python resumen_corrida.py --desde 2026-11-07T10:00 \\
      --secuencia BJ741CY,XSO059,RE483UK,MPT236 --csv corrida.csv
  ../venv/bin/python resumen_corrida.py --desde 2026-11-26T10:00 --corrida A1 \
      --csv corrida_A1.csv
"""

import argparse
import csv
import sqlite3
import statistics
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BASE_POR_DEFECTO = RAIZ / "datos" / "parkfinder.db"
PLANILLA_SECUENCIAS = Path(__file__).resolve().parent / "planillas" / "secuencias_corridas.csv"
CONOCIDAS = ("BJ741CY,XSO059,RE483UK,MPT236,AJ606JC,JU160OC,CY696VJ,OD806UY,"
             "JUC606,OVY360,ICJ068,GUO660")


def secuencia_por_plaza(corrida, ruta=PLANILLA_SECUENCIAS):
    """{plaza: [patentes en orden]} de una corrida de la planilla de secuencias."""
    por_plaza = {}
    with open(ruta, newline="", encoding="utf-8") as f:
        for fila in sorted((r for r in csv.DictReader(f) if r["corrida"] == corrida),
                           key=lambda r: int(r["entrada"])):
            por_plaza.setdefault(fila["plaza"], []).append(fila["patente"])
    if not por_plaza:
        raise SystemExit(f"La corrida {corrida} no está en {ruta}.")
    return por_plaza


def entradas(con, desde, hasta):
    """Estadías del período con su lectura de ingreso y su patente final."""
    filas = con.execute(
        """SELECT e.id, e.plaza, e.patente AS final, e.ingreso, e.egreso,
                  l.patente AS inicial, l.votos, l.capturas, l.lecturas_crudas,
                  l.t_total_ms, l.t_deteccion_ms, l.t_aviso_ms,
                  r.momento AS releida
           FROM estadias e
           LEFT JOIN lecturas l ON l.id = e.lectura_id
           LEFT JOIN lecturas r ON r.id = e.relectura_id
           WHERE e.ingreso >= ? AND e.ingreso <= ?
           ORDER BY e.ingreso, e.id""", (desde, hasta)).fetchall()
    return [dict(f) for f in filas]


def clasificar(entrada, esperada, conocidas):
    """Resultado de una entrada: correcta en la primera lectura, correcta tras la relectura, sin leer o incorrecta."""
    final, inicial = entrada["final"], entrada["inicial"]
    if final is None:
        return "sin leer"
    correcta = final == esperada if esperada else final in conocidas
    if not correcta:
        return "incorrecta"
    return "correcta en la primera lectura" if inicial == final else "correcta tras la relectura"


def resumen(valores):
    """Mediana, mínimo y peor caso de una lista de tiempos en ms, en segundos."""
    valores = [v for v in valores if v is not None]
    if not valores:
        return "sin datos"
    return (f"mediana {statistics.median(valores) / 1000:.2f} s, "
            f"mínimo {min(valores) / 1000:.2f} s, peor caso {max(valores) / 1000:.2f} s "
            f"({len(valores)} entradas)")


def main():
    """Punto de entrada: lee las opciones de la línea de comandos y ejecuta el script."""
    parser = argparse.ArgumentParser(description="Resumen de una corrida de prueba.")
    parser.add_argument("--base", default=str(BASE_POR_DEFECTO))
    parser.add_argument("--desde", required=True, help="inicio de la corrida, ISO (2026-11-07T10:00)")
    parser.add_argument("--hasta", default="9999", help="fin de la corrida, ISO")
    parser.add_argument("--corrida", help="corrida de planillas/secuencias_corridas.csv (A1, A2, B, C)")
    parser.add_argument("--secuencia", help="patentes esperadas, en el orden de las entradas")
    parser.add_argument("--conocidas", default=CONOCIDAS, help="patentes de prueba")
    parser.add_argument("--csv", help="guardar el detalle por entrada en un CSV")
    args = parser.parse_args()

    con = sqlite3.connect(Path(args.base).resolve().as_uri() + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    lista = entradas(con, args.desde, args.hasta)
    con.close()
    if not lista:
        raise SystemExit("No hay entradas en ese período.")

    secuencia = args.secuencia.split(",") if args.secuencia else []
    if secuencia and len(secuencia) != len(lista):
        print(f"AVISO: la secuencia tiene {len(secuencia)} patentes y hay {len(lista)} entradas")
    por_plaza = secuencia_por_plaza(args.corrida) if args.corrida else None
    if por_plaza:
        for plaza, patentes in sorted(por_plaza.items()):
            hubo = sum(1 for e in lista if e["plaza"] == plaza)
            if hubo != len(patentes):
                print(f"AVISO: la corrida {args.corrida} tiene {len(patentes)} entradas en la "
                      f"plaza {plaza} y la base tiene {hubo}")
    vistas = {}
    conocidas = set(args.conocidas.split(","))

    print(f"{'N.º':>3}  {'ingreso':19}  plaza  {'esperada':8}  {'1.ª lectura':11}  "
          f"{'final':8}  {'detección':>9}  {'Pi':>6}  {'total':>6}  resultado")
    categorias = {}
    for n, e in enumerate(lista, 1):
        if por_plaza:
            k = vistas[e["plaza"]] = vistas.get(e["plaza"], 0) + 1
            patentes = por_plaza.get(e["plaza"], [])
            esperada = patentes[k - 1] if k <= len(patentes) else None
        else:
            esperada = secuencia[n - 1] if n <= len(secuencia) else None
        e["esperada"] = esperada
        e["resultado"] = clasificar(e, esperada, conocidas)
        e["total_ms"] = (e["t_deteccion_ms"] + e["t_aviso_ms"]
                         if e["t_deteccion_ms"] is not None and e["t_aviso_ms"] is not None else None)
        categorias[e["resultado"]] = categorias.get(e["resultado"], 0) + 1

        def seg(ms):
            """Milisegundos a segundos con dos decimales, o '-' si no hay dato."""
            return "-" if ms is None else f"{ms / 1000:.2f}"
        print(f"{n:>3}  {e['ingreso']:19}  {e['plaza']:^5}  {esperada or '-':8}  "
              f"{e['inicial'] or 'sin leer':11}  {e['final'] or 'sin leer':8}  "
              f"{seg(e['t_deteccion_ms']):>9}  {seg(e['t_aviso_ms']):>6}  {seg(e['total_ms']):>6}  "
              f"{e['resultado']}")

    total = len(lista)
    print("\nPrecisión")
    for nombre in ("correcta en la primera lectura", "correcta tras la relectura",
                   "sin leer", "incorrecta"):
        cantidad = categorias.get(nombre, 0)
        print(f"  {nombre:32} {cantidad:3}  ({100 * cantidad / total:.1f} %)")
    print(f"  {'total de entradas':32} {total:3}")

    print("\nLatencia del ingreso")
    print("  detección (ESP32):    ", resumen([e["t_deteccion_ms"] for e in lista]))
    print("  Raspberry Pi:         ", resumen([e["t_aviso_ms"] for e in lista]))
    print("  OCR (dentro de la Pi):", resumen([e["t_total_ms"] for e in lista]))
    print("  total:                ", resumen([e["total_ms"] for e in lista]))
    print("  (sin el tránsito por la red; ver el monitor serie del ESP32)")

    if args.csv:
        campos = ["ingreso", "egreso", "plaza", "esperada", "inicial", "final", "releida",
                  "votos", "capturas", "lecturas_crudas", "t_deteccion_ms", "t_aviso_ms",
                  "t_total_ms", "total_ms", "resultado"]
        with open(args.csv, "w", newline="", encoding="utf-8") as archivo:
            escritor = csv.DictWriter(archivo, fieldnames=campos, extrasaction="ignore")
            escritor.writeheader()
            escritor.writerows(lista)
        print(f"\nDetalle guardado en {args.csv}")


if __name__ == "__main__":
    main()
