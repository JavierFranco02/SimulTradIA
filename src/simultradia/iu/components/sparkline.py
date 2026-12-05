"""Mini-gráfico de línea, sin ejes ni números: sirve para ver la tendencia de un vistazo (como en las listas de eToro).

    mini = Sparkline(padre)
    mini.establecer([64100.0, 64250.5, 64210.0], Palette.ALZA)

Es un `tk.Canvas` pequeño que se redibuja al cambiar de tamaño. Con menos de 2 valores queda vacío.
"""
import tkinter as tk
from typing import Sequence

from simultradia.iu.styles import Palette

_MARGEN = 3


class Sparkline(tk.Canvas):
    def __init__(self, parent, ancho: int = 110, alto: int = 28):
        super().__init__(parent, width=ancho, height=alto, background=Palette.FONDO, highlightthickness=0)
        self._valores: Sequence[float] = ()
        self._color = Palette.TEXTO
        self.bind("<Configure>", lambda _e: self._dibujar())

    def establecer(self, valores: Sequence[float], color: str) -> None:
        self._valores, self._color = list(valores), color
        self._dibujar()

    def _dibujar(self) -> None:
        self.delete("all")
        if len(self._valores) < 2:
            return
        ancho, alto = max(self.winfo_width(), 2), max(self.winfo_height(), 2)
        minimo, maximo = min(self._valores), max(self._valores)
        rango = (maximo - minimo) or 1.0
        paso = (ancho - 2 * _MARGEN) / (len(self._valores) - 1)
        puntos = []
        for i, valor in enumerate(self._valores):
            puntos += [_MARGEN + i * paso, alto - _MARGEN - (valor - minimo) / rango * (alto - 2 * _MARGEN)]
        self.create_line(*puntos, fill=self._color, width=2)
