"""Constructor de reglas: una fila por condición («RSI 14 · es menor que · 30») y el grupo con «Todas / Alguna».

Vistas pasivas: solo leen y muestran lo escrito. Qué significa y si es válido lo decide BacktestingService.
El lado derecho de una condición es una caja editable: se elige un indicador de la lista («SMA 50») o se escribe un
número («30»).
"""
import tkinter as tk
from typing import Callable, List, Optional, Sequence, Tuple

import ttkbootstrap as ttk

from simultradia.domain.reglas.estrategia import MODOS, OPERADORES, SERIES
from simultradia.iu.components import ActionButton, SelectField
from simultradia.iu.styles import ButtonStyle, Fonts, Spacing, texto_normal
from simultradia.services.backtesting_service import SolicitudCondicion

_NUEVA = SolicitudCondicion("rsi_14", "menor_que", "30")      # lo que trae una fila recién agregada


class CondicionRow(ttk.Frame):
    def __init__(self, parent, al_quitar: Callable[["CondicionRow"], None], al_cambiar: Callable[[], None]):
        super().__init__(parent)
        for columna in range(3):
            self.columnconfigure(columna, weight=1, uniform="condicion")
        self._izquierda = SelectField(self, None, [(clave, s.texto) for clave, s in SERIES.items()], ancho=10)
        self._izquierda.grid(row=0, column=0, sticky="ew", padx=(0, Spacing.XS))
        self._operador = SelectField(self, None, list(OPERADORES.items()), ancho=10)
        self._operador.grid(row=0, column=1, sticky="ew", padx=(0, Spacing.XS))
        self._derecha = tk.StringVar(master=self)
        ttk.Combobox(self, textvariable=self._derecha, values=[s.texto for s in SERIES.values()], width=9,
                     font=Fonts.BODY).grid(row=0, column=2, sticky="ew")
        ActionButton(self, "✕", lambda: al_quitar(self), estilo=ButtonStyle.LINK).grid(
            row=0, column=3, padx=(Spacing.XS, 0))
        self.establecer(_NUEVA)
        self._izquierda.al_cambiar(al_cambiar)
        self._operador.al_cambiar(al_cambiar)
        self._derecha.trace_add("write", lambda *_argumentos: al_cambiar())

    def establecer(self, condicion: SolicitudCondicion) -> None:
        self._izquierda.establecer(condicion.izquierda)
        self._operador.establecer(condicion.operador)
        self._derecha.set(condicion.derecha)

    def valor(self) -> SolicitudCondicion:
        return SolicitudCondicion(self._izquierda.obtener() or "", self._operador.obtener() or "",
                                  self._derecha.get())


class GrupoCondicionesView(ttk.Frame):
    """«Todas / Alguna de estas condiciones» y sus filas, con «+ Agregar condición»."""

    def __init__(self, parent, modo: str = "todas"):
        super().__init__(parent)
        self._al_cambiar: Optional[Callable[[], None]] = None
        self._filas: List[CondicionRow] = []

        encabezado = ttk.Frame(self)
        encabezado.pack(fill="x")
        self._modo = tk.StringVar(master=self, value=modo)
        for clave, texto in MODOS.items():
            boton = ttk.Radiobutton(encabezado, text=texto, value=clave, variable=self._modo,
                                    command=self._cambio, bootstyle=ButtonStyle.TOGGLE)
            boton.pack(side="left", padx=(0, Spacing.XS))
            texto_normal(boton)
        ttk.Label(encabezado, text="de estas condiciones", font=Fonts.SMALL).pack(side="left", padx=(Spacing.SM, 0))

        self._cuerpo = ttk.Frame(self)
        self._cuerpo.pack(fill="x", pady=(Spacing.SM, 0))
        self._vacio = ttk.Label(self._cuerpo, text="Todavía no hay condiciones.", font=Fonts.SMALL)
        self._vacio.pack(anchor="w")
        ActionButton(self, "+ Agregar condición", self.agregar, estilo=ButtonStyle.LIGHT_OUTLINE).pack(
            anchor="w", pady=(Spacing.SM, 0))

    def al_cambiar(self, accion: Callable[[], None]) -> None:
        self._al_cambiar = accion

    def agregar(self, condicion: Optional[SolicitudCondicion] = None) -> None:
        fila = CondicionRow(self._cuerpo, self._quitar, self._cambio)
        if condicion is not None:
            fila.establecer(condicion)
        fila.pack(fill="x", pady=(0, Spacing.XS))
        self._filas.append(fila)
        self._vacio.pack_forget()
        self._cambio()

    def establecer(self, modo: str, condiciones: Sequence[SolicitudCondicion]) -> None:
        for fila in self._filas:
            fila.destroy()
        self._filas = []
        self._modo.set(modo if modo in MODOS else "todas")
        for condicion in condiciones:
            self.agregar(condicion)
        if not self._filas:
            self._vacio.pack(anchor="w")
        self._cambio()

    def valores(self) -> Tuple[str, Tuple[SolicitudCondicion, ...]]:
        return self._modo.get(), tuple(fila.valor() for fila in self._filas)

    def _quitar(self, fila: CondicionRow) -> None:
        self._filas.remove(fila)
        fila.destroy()
        if not self._filas:
            self._vacio.pack(anchor="w")
        self._cambio()

    def _cambio(self) -> None:
        if self._al_cambiar:
            self._al_cambiar()
