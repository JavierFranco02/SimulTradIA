"""Ventana emergente de Backtesting: armar UNA condición («RSI 14 · es menor que · 30»), con una ayuda corta en cada paso.

Vista pasiva: BacktestingView la abre y le reenvía los errores que ordena el controlador. La comprobación de lo
escrito (por ejemplo, que el número sea un número) la hace BacktestingService, no la ventana.
"""
import tkinter as tk
from typing import Callable

import ttkbootstrap as ttk

from simultradia.domain.reglas.estrategia import OPERADORES, SERIES
from simultradia.iu.backtesting import textos
from simultradia.iu.components import ActionButton, Dialogo, FormField, SelectField
from simultradia.iu.styles import ButtonStyle, Fonts, Spacing, texto_normal
from simultradia.services.backtesting_service import SolicitudCondicion

_ANCHO_TEXTO = 400
_OPCIONES_SERIES = [(clave, s.texto) for clave, s in SERIES.items()]


class CondicionDialog(Dialogo):
    def __init__(self, padre, titulo: str, al_agregar: Callable[[SolicitudCondicion], None]):
        super().__init__(padre, titulo)
        f = self.formulario
        self._izquierda = SelectField(f, "1 · ¿Qué indicador miras?", _OPCIONES_SERIES, ancho=40)
        self._izquierda.pack(fill="x")
        self._ayuda_izquierda = ttk.Label(f, text="", font=Fonts.SMALL, justify="left", wraplength=_ANCHO_TEXTO)
        self._ayuda_izquierda.pack(anchor="w", pady=(2, 0))

        self._operador = SelectField(f, "2 · ¿Qué debe pasar?", list(OPERADORES.items()), ancho=40)
        self._operador.pack(fill="x")
        self._ayuda_operador = ttk.Label(f, text="", font=Fonts.SMALL, justify="left", wraplength=_ANCHO_TEXTO)
        self._ayuda_operador.pack(anchor="w", pady=(2, 0))

        ttk.Label(f, text="3 · ¿Contra qué se compara?", font=Fonts.BODY).pack(anchor="w", pady=(Spacing.SM, 2))
        selector = ttk.Frame(f)
        selector.pack(fill="x")
        self._contra = tk.StringVar(master=self, value="numero")
        for clave, texto in (("indicador", "Otro indicador"), ("numero", "Un número")):
            boton = ttk.Radiobutton(selector, text=texto, value=clave, variable=self._contra,
                                    command=self._mostrar_contra, bootstyle=ButtonStyle.TOGGLE)
            boton.pack(side="left", padx=(0, Spacing.XS))
            texto_normal(boton)
        self._marco_contra = ttk.Frame(f)
        self._marco_contra.pack(fill="x", pady=(Spacing.SM, 0))
        self._derecha = SelectField(self._marco_contra, None, _OPCIONES_SERIES, ancho=40)
        self._numero = FormField(self._marco_contra, "Número (por ejemplo: 30)", ancho=40)
        self._campos = {"derecha": self._numero}

        self._al_agregar = al_agregar
        ActionButton(self.botones, "Agregar", self._pulsar_agregar).pack(side="right")
        self._numero.al_presionar_enter(self._pulsar_agregar)
        self._izquierda.al_cambiar(self._mostrar_ayudas)
        self._operador.al_cambiar(self._mostrar_ayudas)
        self._izquierda.establecer("rsi_14")
        self._operador.establecer("menor_que")
        self._derecha.establecer("sma_50")
        self._numero.establecer("30")
        self._mostrar_ayudas()
        self._mostrar_contra()
        self._presentar()

    def _mostrar_ayudas(self) -> None:
        self._ayuda_izquierda.configure(text=textos.DESCRIPCION_SERIE.get(self._izquierda.obtener() or "", ""))
        self._ayuda_operador.configure(text=textos.DESCRIPCION_OPERADOR.get(self._operador.obtener() or "", ""))

    def _mostrar_contra(self) -> None:
        """Con «Otro indicador» sale una lista; con «Un número», una caja de texto."""
        self._derecha.pack_forget()
        self._numero.pack_forget()
        if self._contra.get() == "indicador":
            self._derecha.pack(fill="x")
        else:
            self._numero.pack(fill="x")
            self._numero.enfocar()

    def _pulsar_agregar(self) -> None:
        if self._contra.get() == "indicador":
            derecha = SERIES[self._derecha.obtener() or "sma_50"].texto
        else:
            derecha = self._numero.obtener()
        self._al_agregar(SolicitudCondicion(self._izquierda.obtener() or "", self._operador.obtener() or "", derecha))
