"""Barra delgada dividida en tramos de colores: cómo se reparte un total (el dinero entre saldo y posiciones...).

    barra = BarraApilada(padre)
    barra.establecer([(0.58, Palette.TEXTO), (0.18, Palette.EMA), (0.24, Palette.SMA)])

Cada tramo es (fracción de 0 a 1, color). Es un `tk.Canvas` que se redibuja al cambiar de tamaño.
"""
import tkinter as tk
from typing import Sequence, Tuple

from simultradia.iu.styles import Palette

_ALTO = 12


class BarraApilada(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, height=_ALTO, background=Palette.GRILLA, highlightthickness=0)
        self._tramos: Sequence[Tuple[float, str]] = ()
        self.bind("<Configure>", lambda _e: self._dibujar())

    def establecer(self, tramos: Sequence[Tuple[float, str]]) -> None:
        self._tramos = list(tramos)
        self._dibujar()

    def _dibujar(self) -> None:
        self.delete("all")
        ancho = max(self.winfo_width(), 2)
        x = 0.0
        for fraccion, color in self._tramos:
            siguiente = x + ancho * max(0.0, min(1.0, fraccion))
            self.create_rectangle(x, 0, siguiente, _ALTO, fill=color, outline="")
            x = siguiente
