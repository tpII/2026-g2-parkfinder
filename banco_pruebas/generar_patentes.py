"""Genera la hoja de patentes de prueba de la maqueta (tamaño Media, A4).

Cada patente es un recuadro de 64 x 21,33 mm con borde de 0,768 pt y esquinas
de 1,49 mm de radio, con el texto en FE-Schrift, igual que patentes-banco.pdf.

Altura de los caracteres (--altura):
  igual     un solo tamaño de letra para las 12 patentes: el mayor con el que
            la patente Mercosur más ancha entra en 55,04 mm. Las del formato
            anterior quedan con el texto más corto y centrado, y los caracteres
            miden lo mismo en los dos formatos (como en las patentes reales,
            donde el tamaño de letra es fijo).
  ajustada  cada texto se estira hasta 55,04 mm de ancho, como en
            patentes-banco.pdf: las del formato anterior (6 caracteres) quedan
            con letras más grandes que las Mercosur (7 caracteres). Es la
            opción por defecto.
El texto se centra en vertical por la altura de las mayúsculas
(línea de base = centro + 0,34 x tamaño).

Uso: python generar_patentes.py FE-FONT.TTF salida.pdf [--altura igual|ajustada]
Requiere PyMuPDF (pip install pymupdf).
"""
import argparse

import pymupdf

MM = 72 / 25.4
ANCHO, ALTO, RADIO, ANCHO_TEXTO = 64, 21.33, 1.49, 55.04
COLUMNAS_X = (15, 89)      # mm, borde izquierdo de cada columna
PRIMERA_FILA_Y = 30        # mm
PASO_FILA = 30.19          # mm entre filas

# (texto, formato, qué caracteres prueba)
PATENTES = [
    # Usadas desde octubre/noviembre
    ("BJ 741 CY", "mercosur", "actual; J e Y fallaron el 07/11"),
    ("RE 483 UK", "mercosur", "actual"),
    ("MPT 236", "anterior", "actual"),
    ("XSO 059", "anterior", "actual"),
    # Nuevas: todas con 6 (corrección G->0) y letras que confunde el OCR
    ("AJ 606 JC", "mercosur", "J, C; 6 y 0"),
    ("JU 160 OC", "mercosur", "J, U, O, C; 1, 6 y 0"),
    ("CY 696 VJ", "mercosur", "C, Y, V, J; 6 y 9"),
    ("OD 806 UY", "mercosur", "O, D, U, Y; 8, 0 y 6"),
    ("JUC 606", "anterior", "J, U, C; 6 y 0"),
    ("OVY 360", "anterior", "O, V, Y; 3, 6 y 0"),
    ("ICJ 068", "anterior", "I, C, J; 0, 6 y 8"),
    ("GUO 660", "anterior", "G y O como letras; 6 y 0"),
]


def tamanos(fuente, altura):
    """Tamaño de letra (pt) de cada patente según el criterio de altura."""
    ajustado = {t: ANCHO_TEXTO * MM / fuente.text_length(t, 1) for t, _, _ in PATENTES}
    if altura == "ajustada":
        return ajustado
    fijo = min(ajustado[t] for t, formato, _ in PATENTES if formato == "mercosur")
    return {t: fijo for t, _, _ in PATENTES}


def dibujar_patente(pag, fuente, x, y, texto, tam, rotulo):
    """Recuadro de la patente con su esquina superior izquierda en (x, y) mm,
    el texto centrado y un rótulo chico debajo."""
    rect = pymupdf.Rect(x * MM, y * MM, (x + ANCHO) * MM, (y + ALTO) * MM)
    pag.draw_rect(rect, color=(0, 0, 0), fill=(1, 1, 1), width=0.768,
                  radius=RADIO / min(ANCHO, ALTO))
    ancho = fuente.text_length(texto, tam)
    base_y = (y + ALTO / 2) * MM + 0.34 * tam
    pag.insert_text(((x + ANCHO / 2) * MM - ancho / 2, base_y), texto, fontname="FE", fontsize=tam)
    pag.insert_text((x * MM, (y + ALTO + 2.6) * MM), rotulo, fontname="helv", fontsize=6)


def main():
    """Punto de entrada: lee las opciones de la línea de comandos y ejecuta el script."""
    parser = argparse.ArgumentParser(description="Hoja de patentes de prueba de la maqueta.")
    parser.add_argument("fuente", help="archivo TTF de FE-Schrift")
    parser.add_argument("salida", help="PDF a generar")
    parser.add_argument("--altura", choices=("igual", "ajustada"), default="ajustada")
    args = parser.parse_args()

    fuente = pymupdf.Font(fontfile=args.fuente)
    doc = pymupdf.open()
    pag = doc.new_page(width=210 * MM, height=297 * MM)
    pag.insert_font(fontname="FE", fontfile=args.fuente)
    pag.insert_text((15 * MM, 15 * MM), "ParkFinder - Patentes de prueba (tamano Media)",
                    fontname="hebo", fontsize=11)
    pag.insert_text((15 * MM, 20 * MM),
                    "IMPRIMIR A TAMANO REAL (sin 'ajustar a pagina'): cada recuadro mide 64 x 21 mm. "
                    f"Altura de caracteres: {args.altura}.", fontname="helv", fontsize=7)

    tam = tamanos(fuente, args.altura)
    for i, (texto, formato, nota) in enumerate(PATENTES):
        x = COLUMNAS_X[i % 2]
        y = PRIMERA_FILA_Y + (i // 2) * PASO_FILA
        rotulo = f"{texto.replace(' ', '')}  ({formato}; {nota})"
        dibujar_patente(pag, fuente, x, y, texto, tam[texto], rotulo)
        print(f"{texto:10s} {tam[texto]:5.2f} pt  texto {fuente.text_length(texto, tam[texto]) / MM:5.2f} mm")

    doc.save(args.salida)
    print(f"{len(PATENTES)} patentes en {args.salida}")


if __name__ == "__main__":
    main()
