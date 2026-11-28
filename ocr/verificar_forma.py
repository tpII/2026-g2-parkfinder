"""Verificación por la forma del carácter de dos confusiones de Tesseract con
la tipografía de las patentes (FE-Schrift) que la validación no detecta,
porque la lectura equivocada también es una patente válida:

  - 0 leído como 6 (por ejemplo, JU160OC -> JU166OC);
  - J leída como I, O o U (por ejemplo, CY696VJ -> CY696VI o BJ741CY -> BO741CY).

Se segmentan los caracteres del recorte con las mismas manchas que usa
recorte.py; si la cantidad coincide con el largo de la lectura, cada 0 o 6 y
cada I o J se reemplaza por lo que indica su forma. Si no coincide (caracteres
pegados, una mancha de más), la lectura queda igual.

0 y 6: el 6 tiene una barra horizontal a media altura (la parte de arriba de
su lazo) y el 0 está hueco en el medio. Se recorren las columnas de la franja
central del carácter (FRANJA_CENTRAL) y se cuentan las que tienen un trazo
que empieza a media altura (FRANJA_ALTURA). El 0 de FE-Schrift tiene un corte
arriba a la derecha, que es lo que confunde a Tesseract; ese corte agrega un
trazo, pero en las columnas de la derecha, fuera de la franja. En el banco
(890 caracteres) los 550 seis tienen la barra en al menos la mitad de las
columnas y ninguno de los 340 ceros la tiene en ninguna; el umbral
(FRACCION_SEIS) queda en el medio.

I y J: la I de FE-Schrift es angosta y la J tiene un gancho abajo a la
izquierda que la ensancha. En el banco la caja de la I mide entre 0,46 y 0,50
de ancho por alto (40 caracteres) y la de la J entre 0,59 y 0,64 (290); se
corta en el medio (PROPORCION_J).

J, O y U: la J de FE-Schrift no tiene trazo arriba a la izquierda; la O y la
U, sí. La tinta en el cuarto superior izquierdo de la caja (mitad de arriba,
30 % izquierdo) es 0 % en las 290 J del banco y en las 12 del diagnóstico de
noviembre, y al menos 55 % en la O y 67 % en la U. Una O o U con menos de
TINTA_J en esa zona se toma como J.
"""

import cv2
import numpy as np

from recorte import _extender_con_pegados, _manchas, _mejor_fila

FRANJA_CENTRAL = (0.3, 0.7)    # columnas del carácter que se miran (fracción del ancho)
FRANJA_ALTURA = (0.25, 0.75)   # dónde puede empezar la barra del 6 (fracción del alto)
FRACCION_SEIS = 0.25           # fracción de columnas con barra a partir de la cual es un 6
PROPORCION_J = 0.545           # ancho / alto a partir del cual una I o J es una J
TINTA_J = 0.25                 # tinta arriba a la izquierda por debajo de la cual es una J


def segmentar(recorte_bgr):
    """(gris, cajas): el recorte en gris y las cajas (x, y, ancho, alto) de sus
    caracteres, de izquierda a derecha."""
    gris = cv2.cvtColor(recorte_bgr, cv2.COLOR_BGR2GRAY)
    caracteres, pegados = _manchas(gris)
    fila = _extender_con_pegados(_mejor_fila(caracteres), pegados)
    return gris, sorted(fila, key=lambda c: c[0])


def es_seis(gris, caja):
    """True si la forma es la de un 6 (al menos FRACCION_SEIS de las columnas de
    la franja central tienen un trazo que empieza a media altura), False si es un 0."""
    x, y, w, h = caja
    caracter = gris[y:y + h, x:x + w]
    _, tinta = cv2.threshold(caracter, 0, 1, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    desde, hasta = (round(w * f) for f in FRANJA_CENTRAL)
    arriba, abajo = (round(h * f) for f in FRANJA_ALTURA)
    columnas = range(desde, max(hasta, desde + 1))
    con_barra = 0
    for col in columnas:
        inicios = np.flatnonzero(np.diff(np.concatenate(([0], tinta[:, col]))) == 1)
        con_barra += bool(np.any((inicios >= arriba) & (inicios <= abajo)))
    return con_barra >= FRACCION_SEIS * len(columnas)


def es_j(caja):
    """True si la caja tiene la proporción de una J, False si la de una I."""
    _, _, w, h = caja
    return w / h >= PROPORCION_J


def sin_trazo_arriba_izquierda(gris, caja):
    """True si la mitad de arriba del 30 % izquierdo de la caja casi no tiene
    tinta (forma de J), False si tiene (O, U)."""
    x, y, w, h = caja
    caracter = gris[y:y + h, x:x + w]
    _, tinta = cv2.threshold(caracter, 0, 1, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return float(tinta[:max(1, round(h * 0.5)), :max(1, round(w * 0.3))].mean()) < TINTA_J


def verificar_forma(recorte_bgr, texto):
    """Devuelve el texto con cada 0/6, I/J y O/U-J corregido según su forma, o el texto
    sin cambios si la segmentación no da un carácter por posición."""
    if not any(c in texto for c in "06IJOU"):
        return texto
    gris, cajas = segmentar(recorte_bgr)
    if len(cajas) != len(texto):
        return texto
    corregido = list(texto)
    for i, (caracter, caja) in enumerate(zip(texto, cajas)):
        if caracter in "06":
            corregido[i] = "6" if es_seis(gris, caja) else "0"
        elif caracter in "IJ":
            corregido[i] = "J" if es_j(caja) else "I"
        elif caracter in "OU" and sin_trazo_arriba_izquierda(gris, caja):
            corregido[i] = "J"
    return "".join(corregido)
