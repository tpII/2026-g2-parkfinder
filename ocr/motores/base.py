"""Interfaz común de motor OCR: cada motor recibe la imagen BGR original y
aplica su propio preprocesamiento si lo necesita."""

from abc import ABC, abstractmethod


class MotorOCR(ABC):
    """Interfaz común de los motores de OCR (RNF04): el resto del sistema solo
    usa leer(), por lo que el motor se puede cambiar sin tocar nada más."""
    nombre = "motor"

    @abstractmethod
    def leer(self, imagen_bgr):
        """Devuelve (texto: str, confianza: float entre 0 y 1)."""
        raise NotImplementedError
