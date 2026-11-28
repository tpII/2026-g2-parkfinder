"""Motor Tesseract: preprocesamiento.py + --psm 8 (una palabra) y lista
blanca A-Z0-9. --psm 7 (una línea) devolvía vacío en recortes ajustados."""

import os

import pytesseract
from pytesseract import Output

from motores.base import MotorOCR
from preprocesamiento import VARIANTES, preprocesar

CONFIG = "--psm 8 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"

# En Linux (Pi) tesseract está en el PATH; en Windows hay que indicar el binario.
if "TESSERACT_CMD" in os.environ:
    pytesseract.pytesseract.tesseract_cmd = os.environ["TESSERACT_CMD"]
elif os.name == "nt":
    pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


class MotorTesseract(MotorOCR):
    """Motor del sistema: Tesseract sobre el recorte preprocesado, como una
    sola palabra y con la lista de caracteres A-Z y 0-9 (CONFIG)."""
    nombre = "tesseract"

    def __init__(self, variante="base"):
        """variante: nombre de preprocesamiento.VARIANTES (por defecto, "base")."""
        if variante not in VARIANTES:
            raise ValueError(f"variante de preprocesamiento desconocida: {variante!r}")
        self.variante = variante
        self.parametros = VARIANTES[variante]

    def leer(self, imagen_bgr):
        # Una sola llamada: image_to_data trae texto y confianza por palabra. El
        # texto unido da lo mismo que image_to_string en las 144 imágenes del banco.
        """Devuelve (texto, confianza) del recorte, en una sola llamada a Tesseract."""
        preprocesada, _ = preprocesar(imagen_bgr, self.parametros)
        datos = pytesseract.image_to_data(preprocesada, config=CONFIG, output_type=Output.DICT)
        texto = " ".join(p.strip() for p in datos["text"] if p.strip())

        confs = [float(c) for c in datos["conf"] if float(c) >= 0]
        confianza = (sum(confs) / len(confs) / 100) if confs else 0.0

        return texto, confianza
