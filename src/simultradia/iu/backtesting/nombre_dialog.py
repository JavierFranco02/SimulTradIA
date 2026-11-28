"""Ventana emergente de Backtesting: pide el nombre con el que se guarda una estrategia o una prueba.

Vista pasiva: BacktestingView la abre y le reenvía los errores que ordena el controlador.
"""
from typing import Callable

from simultradia.iu.components import ActionButton, Dialogo, FormField


class NombreDialog(Dialogo):
    def __init__(self, padre, titulo: str, nombre_inicial: str, al_guardar: Callable[[str], None]):
        super().__init__(padre, titulo)
        self._nombre = FormField(self.formulario, "Nombre", ancho=40)
        self._nombre.pack(fill="x")
        self._nombre.establecer(nombre_inicial)
        self._campos = {"nombre": self._nombre}

        def guardar() -> None:
            al_guardar(self._nombre.obtener())

        ActionButton(self.botones, "Guardar", guardar).pack(side="right")
        self._nombre.al_presionar_enter(guardar)
        self._nombre.enfocar()
        self._presentar()
