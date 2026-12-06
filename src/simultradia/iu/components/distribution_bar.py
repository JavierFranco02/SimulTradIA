"""Distribución: una barra partida en tramos de colores y, debajo, una fila por tramo (color, texto, importe, %).

    barra = DistribucionBar(padre)
    barra.establecer([("Saldo disponible", "25 852,34 USD", "40,29 %", 0.4029, Palette.TEXTO)])

Cada tramo es (texto, importe escrito, porcentaje escrito, fracción de 0 a 1, color). Quien la usa decide qué
tramos hay (por ejemplo, agrupar lo pequeño en «Otros») para que la lista no crezca sin límite. Si los tramos no
cambian entre un refresco y otro, no se redibuja nada. La barra es un `tk.Canvas` que se redibuja al cambiar de ancho.
"""
import tkinter as tk
from typing import List, Sequence, Tuple

import ttkbootstrap as ttk

from simultradia.iu.styles import Fonts, Palette, Spacing

Tramo = Tuple[str, str, str, float, str]
_ALTO = 10


class DistribucionBar(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self._tramos: List[Tramo] = []
        self._barra = tk.Canvas(self, height=_ALTO, background=Palette.GRILLA, highlightthickness=0)
        self._barra.pack(fill="x")
        self._filas = ttk.Frame(self)
        self._filas.pack(fill="x", pady=(Spacing.SM, 0))
        self._filas.columnconfigure(1, weight=1)
        self._barra.bind("<Configure>", lambda _evento: self._dibujar())

    def establecer(self, tramos: Sequence[Tramo]) -> None:
        tramos = list(tramos)
        if tramos == self._tramos:
            return
        self._tramos = tramos
        for hijo in self._filas.winfo_children():
            hijo.destroy()
        for fila, (texto, importe, porcentaje, _fraccion, color) in enumerate(tramos):
            tk.Frame(self._filas, width=10, height=10, background=color).grid(
                row=fila, column=0, padx=(0, Spacing.SM), pady=3)
            ttk.Label(self._filas, text=texto, font=Fonts.BODY).grid(row=fila, column=1, sticky="w")
            ttk.Label(self._filas, text=importe, font=Fonts.BODY).grid(
                row=fila, column=2, sticky="e", padx=(Spacing.MD, 0))
            ttk.Label(self._filas, text=porcentaje, font=Fonts.BODY, width=9, anchor="e").grid(
                row=fila, column=3, sticky="e")
        self._dibujar()

    def _dibujar(self) -> None:
        self._barra.delete("all")
        ancho = max(self._barra.winfo_width(), 2)
        x = 0.0
        for _texto, _importe, _porcentaje, fraccion, color in self._tramos:
            fin = x + ancho * max(0.0, fraccion)
            if fin - x >= 1:
                self._barra.create_rectangle(x, 0, fin, _ALTO, fill=color, outline="")
            x = fin
