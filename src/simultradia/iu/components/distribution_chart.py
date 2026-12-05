"""Distribución: un anillo con el total al centro y, al lado, una fila por tramo (color, texto, barra, importe, %).

    grafico = DistribucionChart(padre)
    grafico.establecer([("Saldo disponible", "25 852,34 USD", "40,29 %", 0.4029, Palette.TEXTO)],
                       "Patrimonio", "64 168,83 USD")

Cada tramo es (texto, importe escrito, porcentaje escrito, fracción de 0 a 1, color). Quien la usa decide qué
tramos hay (por ejemplo, agrupar lo pequeño en «Otros») para que la lista no crezca sin límite. La barra de cada
fila se mide contra el tramo más grande, así los pequeños también se ven. Si los tramos no cambian entre un
refresco y otro, no se redibuja nada. Anillo y barras son `tk.Canvas`.
"""
import tkinter as tk
from typing import List, Sequence, Tuple

import ttkbootstrap as ttk

from simultradia.iu.styles import Fonts, Palette, Spacing

Tramo = Tuple[str, str, str, float, str]
_LADO = 180            # tamaño del lienzo del anillo, en píxeles
_GROSOR = 24           # grosor del anillo
_HUECO = 1.5           # grados que separan un tramo del siguiente
_ALTO_BARRA = 6


class DistribucionChart(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self._tramos: List[Tramo] = []
        self._centro: Tuple[str, str] = ("", "")
        self._anillo = tk.Canvas(self, width=_LADO, height=_LADO, background=Palette.FONDO, highlightthickness=0)
        self._anillo.pack(side="left", padx=(0, Spacing.LG))
        self._filas = ttk.Frame(self)
        self._filas.pack(side="left", fill="both", expand=True)
        self._filas.columnconfigure(2, weight=1)

    def establecer(self, tramos: Sequence[Tramo], titulo_centro: str = "", valor_centro: str = "") -> None:
        tramos, centro = list(tramos), (titulo_centro, valor_centro)
        if tramos == self._tramos and centro == self._centro:
            return
        self._tramos, self._centro = tramos, centro
        for hijo in self._filas.winfo_children():
            hijo.destroy()
        mayor = max((t[3] for t in tramos), default=0.0) or 1.0
        for fila, (texto, importe, porcentaje, fraccion, color) in enumerate(tramos):
            tk.Frame(self._filas, width=10, height=10, background=color).grid(
                row=fila, column=0, padx=(0, Spacing.SM), pady=5)
            ttk.Label(self._filas, text=texto, font=Fonts.BODY).grid(row=fila, column=1, sticky="w")
            barra = tk.Canvas(self._filas, height=_ALTO_BARRA, background=Palette.GRILLA, highlightthickness=0)
            barra.grid(row=fila, column=2, sticky="ew", padx=Spacing.MD)
            barra.bind("<Configure>", lambda e, b=barra, f=fraccion / mayor, c=color: self._dibujar_barra(b, f, c))
            ttk.Label(self._filas, text=importe, font=Fonts.BODY).grid(row=fila, column=3, sticky="e")
            ttk.Label(self._filas, text=porcentaje, font=Fonts.BODY, width=9, anchor="e").grid(
                row=fila, column=4, sticky="e")
        self._dibujar_anillo()

    @staticmethod
    def _dibujar_barra(barra: tk.Canvas, relativa: float, color: str) -> None:
        barra.delete("all")
        ancho = max(barra.winfo_width(), 2)
        barra.create_rectangle(0, 0, ancho * max(0.0, min(1.0, relativa)), _ALTO_BARRA, fill=color, outline="")

    def _dibujar_anillo(self) -> None:
        lienzo = self._anillo
        lienzo.delete("all")
        margen = _GROSOR / 2 + 4
        caja = (margen, margen, _LADO - margen, _LADO - margen)
        lienzo.create_oval(*caja, outline=Palette.GRILLA, width=_GROSOR)      # la pista, por si los tramos no suman 100 %
        inicio = 90.0                                                          # arriba, y se avanza en sentido horario
        hueco = _HUECO if len(self._tramos) > 1 else 0.0
        for _texto, _importe, _porcentaje, fraccion, color in self._tramos:
            grados = 360.0 * max(0.0, fraccion)
            if grados - hueco >= 0.3:
                lienzo.create_arc(*caja, start=inicio, extent=-min(grados - hueco, 359.9), style="arc",
                                  outline=color, width=_GROSOR)
            inicio -= grados
        titulo, valor = self._centro
        lienzo.create_text(_LADO / 2, _LADO / 2 - 10, text=titulo, fill=Palette.TEXTO, font=Fonts.SMALL)
        lienzo.create_text(_LADO / 2, _LADO / 2 + 8, text=valor, fill=ttk.Style().colors.fg, font=Fonts.VALUE)
