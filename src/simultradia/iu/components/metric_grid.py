"""Cifras en cuadrícula: el rótulo pequeño arriba y el número debajo, varias por fila.

    grilla = MetricGrid(padre, columnas=4)
    grilla.establecer([("ACIERTO", "54 %"), ("AUC", "0,58"), ("VENTAJA", "+3,1 pp", Colors.SUCCESS)])

Sin recuadros: es la forma de poner varias métricas sin que se solapen (cada una ocupa su columna).
`establecer` se puede llamar cada pocos segundos: reutiliza las celdas y solo cambia sus textos y colores (solo crea o
quita celdas si cambia la cantidad de métricas), así lo que se ve no parpadea.
"""
from typing import List, Optional, Sequence, Tuple, Union

import ttkbootstrap as ttk

from simultradia.iu.styles import Fonts, Spacing

Metrica = Union[Tuple[str, str], Tuple[str, str, Optional[str]]]     # (rótulo, valor[, color])


class MetricGrid(ttk.Frame):
    def __init__(self, parent, columnas: int = 4):
        super().__init__(parent)
        self._columnas = columnas
        self._celdas: List[Tuple[ttk.Frame, ttk.Label, ttk.Label]] = []     # (celda, rótulo, valor)
        for columna in range(columnas):
            self.columnconfigure(columna, weight=1, uniform="metrica")

    def establecer(self, metricas: Sequence[Metrica]) -> None:
        while len(self._celdas) > len(metricas):
            self._celdas.pop()[0].destroy()
        for posicion, metrica in enumerate(metricas):
            if posicion >= len(self._celdas):
                self._celdas.append(self._crear_celda(posicion))
            _celda, rotulo, valor = self._celdas[posicion]
            color = metrica[2] if len(metrica) > 2 else None
            rotulo.configure(text=metrica[0].upper())
            valor.configure(text=metrica[1], **({"bootstyle": color} if color else {"style": "TLabel"}))

    def _crear_celda(self, posicion: int) -> Tuple[ttk.Frame, ttk.Label, ttk.Label]:
        fila, columna = divmod(posicion, self._columnas)
        celda = ttk.Frame(self)
        celda.grid(row=fila, column=columna, sticky="w", padx=(0, Spacing.MD), pady=(0, Spacing.SM))
        rotulo = ttk.Label(celda, text="", font=Fonts.SMALL)
        rotulo.pack(anchor="w")
        valor = ttk.Label(celda, text="", font=Fonts.VALUE)
        valor.pack(anchor="w")
        return celda, rotulo, valor
