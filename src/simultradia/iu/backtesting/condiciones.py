"""Constructor de reglas: «Todas / Alguna» y una tabla con las condiciones armadas, escritas como frases.

    4 · Cuándo comprar
    [Todas] [Alguna]  se cumplen
    ┌ Condición ────────────────────┐
    │ SMA 20 cruza arriba SMA 50    │   «+ Agregar condición» abre la ventana (CondicionDialog)
    └───────────────────────────────┘   «Quitar» borra la fila elegida

Vista pasiva: solo guarda y muestra las condiciones. Armarlas y comprobar que sean válidas se hace en la ventana
y en BacktestingService.
"""
import tkinter as tk
from typing import Callable, List, Optional, Sequence, Tuple

import ttkbootstrap as ttk

from simultradia.domain.reglas.estrategia import MODOS
from simultradia.iu.backtesting import textos
from simultradia.iu.components import ActionButton, DataTable
from simultradia.iu.styles import ButtonStyle, Fonts, Spacing, texto_normal
from simultradia.services.backtesting_service import SolicitudCondicion

_COLUMNAS = (("condicion", "Condición", 330, "w"),)


class GrupoCondicionesView(ttk.Frame):
    def __init__(self, parent, modo: str = "todas"):
        super().__init__(parent)
        self._al_cambiar: Optional[Callable[[], None]] = None
        self._al_pedir_agregar: Optional[Callable[[], None]] = None
        self._condiciones: List[SolicitudCondicion] = []

        encabezado = ttk.Frame(self)
        encabezado.pack(fill="x")
        self._modo = tk.StringVar(master=self, value=modo)
        for clave, texto in MODOS.items():
            boton = ttk.Radiobutton(encabezado, text=texto, value=clave, variable=self._modo,
                                    command=self._cambio, bootstyle=ButtonStyle.TOGGLE)
            boton.pack(side="left", padx=(0, Spacing.XS))
            texto_normal(boton)
        ttk.Label(encabezado, text="de estas condiciones", font=Fonts.SMALL).pack(side="left", padx=(Spacing.SM, 0))

        self._tabla = DataTable(self, _COLUMNAS, alto=3)
        self._tabla.pack(fill="x", pady=(Spacing.SM, 0))
        self._tabla.al_seleccionar(lambda _iid: self._actualizar_boton())
        barra = ttk.Frame(self)
        barra.pack(fill="x", pady=(Spacing.SM, 0))
        ActionButton(barra, "+ Agregar condición", self._pulsar_agregar, estilo=ButtonStyle.LIGHT_OUTLINE).pack(
            side="left")
        self._boton_quitar = ActionButton(barra, "Quitar", self._quitar, estilo=ButtonStyle.DANGER_OUTLINE)
        self._boton_quitar.pack(side="left", padx=(Spacing.SM, 0))
        self._pintar()

    def al_cambiar(self, accion: Callable[[], None]) -> None:
        self._al_cambiar = accion

    def al_pedir_agregar(self, accion: Callable[[], None]) -> None:
        """`accion()` abre la ventana para armar una condición; cuando está lista, llega a `agregar`."""
        self._al_pedir_agregar = accion

    def agregar(self, condicion: SolicitudCondicion) -> None:
        self._condiciones.append(condicion)
        self._pintar()
        self._cambio()

    def establecer(self, modo: str, condiciones: Sequence[SolicitudCondicion]) -> None:
        self._modo.set(modo if modo in MODOS else "todas")
        self._condiciones = list(condiciones)
        self._pintar()
        self._cambio()

    def valores(self) -> Tuple[str, Tuple[SolicitudCondicion, ...]]:
        return self._modo.get(), tuple(self._condiciones)

    # --------------------------------------------------------------- interno
    def _pintar(self) -> None:
        self._tabla.establecer_filas([(str(i), (textos.texto_condicion(c),), "")
                                      for i, c in enumerate(self._condiciones)])
        self._actualizar_boton()

    def _actualizar_boton(self) -> None:
        elegida = self._tabla.seleccionado()
        hay = elegida is not None and elegida.isdigit() and int(elegida) < len(self._condiciones)
        self._boton_quitar.configure(state="normal" if hay else "disabled")

    def _quitar(self) -> None:
        elegida = self._tabla.seleccionado()
        if elegida is None or not elegida.isdigit() or int(elegida) >= len(self._condiciones):
            return
        del self._condiciones[int(elegida)]
        self._pintar()
        self._cambio()

    def _pulsar_agregar(self) -> None:
        if self._al_pedir_agregar:
            self._al_pedir_agregar()

    def _cambio(self) -> None:
        if self._al_cambiar:
            self._al_cambiar()
