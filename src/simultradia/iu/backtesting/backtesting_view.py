"""Backtesting: probar una estrategia con datos del pasado. Tres pestañas: Nueva prueba · Resultados · Mis pruebas.

Se eligió `ttk.Notebook` SOLO para las pestañas internas de esta pantalla (como en Operar y Portafolio). Esta vista
solo organiza el espacio y reenvía: lo que hay en cada pestaña lo dibujan NuevaPruebaView, ResultadosView y
MisPruebasView. Vista pasiva: BacktestingController decide qué pedir y cuándo.
"""
from typing import Callable, Dict, List, Optional, Sequence

import ttkbootstrap as ttk

from simultradia.domain.entities.backtest_entity import BacktestGuardado, ResultadoBacktest
from simultradia.domain.entities.cotizacion_entity import ActivoCotizado
from simultradia.domain.entities.estrategia_entity import Estrategia
from simultradia.domain.reglas.estrategia import ReglasEstrategia
from simultradia.iu.backtesting import textos
from simultradia.iu.backtesting.mis_pruebas_view import MisPruebasView
from simultradia.iu.backtesting.nombre_dialog import NombreDialog
from simultradia.iu.backtesting.nueva_prueba_view import NuevaPruebaView
from simultradia.iu.backtesting.resultados_view import ResultadosView
from simultradia.iu.base.panel_view import PanelView
from simultradia.iu.styles import Fonts, Spacing
from simultradia.services.backtesting_service import SolicitudBacktest
from tkinter import messagebox

_PESTANAS = ("nueva", "resultados", "mis_pruebas")


class BacktestingView(PanelView):
    def __init__(self, parent):
        super().__init__(parent, padding=Spacing.MD)
        self._al_guardar_estrategia: Optional[Callable[[str], None]] = None
        self._al_guardar_resultado: Optional[Callable[[str], None]] = None
        self._resultado: Optional[ResultadoBacktest] = None
        self._dialogo: Optional[NombreDialog] = None
        ttk.Label(self, text="Backtesting", font=Fonts.HEADING).pack(anchor="w", pady=(0, Spacing.SM))

        self._cuaderno = ttk.Notebook(self)
        self._cuaderno.pack(fill="both", expand=True)
        self._nueva = NuevaPruebaView(self._cuaderno)
        self._resultados = ResultadosView(self._cuaderno)
        self._mis_pruebas = MisPruebasView(self._cuaderno)
        self._paginas = {"nueva": self._nueva, "resultados": self._resultados, "mis_pruebas": self._mis_pruebas}
        for clave, texto in (("nueva", "Nueva prueba"), ("resultados", "Resultados"),
                             ("mis_pruebas", "Mis pruebas")):
            self._cuaderno.add(self._paginas[clave], text=texto, padding=Spacing.SM)

    def vincular_acciones(self, al_elegir_plantilla: Callable[[str], None], al_ejecutar: Callable[[], None],
                          al_guardar_estrategia: Callable[[str], None], al_guardar_resultado: Callable[[str], None],
                          al_ver_prueba: Callable[[], None], al_borrar_prueba: Callable[[], None],
                          al_usar_estrategia: Callable[[], None], al_borrar_estrategia: Callable[[], None]) -> None:
        self._al_guardar_estrategia = al_guardar_estrategia
        self._al_guardar_resultado = al_guardar_resultado
        self._nueva.vincular_acciones(al_elegir_plantilla, al_ejecutar, self._abrir_guardar_estrategia)
        self._resultados.vincular_acciones(lambda: self.ir_a("nueva"), self._abrir_guardar_resultado)
        self._mis_pruebas.vincular_acciones(al_ver_prueba, al_borrar_prueba, al_usar_estrategia,
                                            al_borrar_estrategia)

    def confirmar(self, mensaje: str) -> bool:
        return messagebox.askyesno("Confirmar", mensaje, parent=self._padre_aviso())

    # --------------------------------------------- lo que el controlador lee
    def solicitud(self) -> SolicitudBacktest:
        return self._nueva.solicitud()

    @property
    def ocupado(self) -> bool:
        return self._nueva.ocupado

    def prueba_elegida(self) -> Optional[int]:
        return self._mis_pruebas.prueba_elegida()

    def estrategia_elegida(self) -> Optional[int]:
        return self._mis_pruebas.estrategia_elegida()

    # ------------------------------------------- lo que el controlador ordena
    def establecer_ocupado(self, ocupado: bool) -> None:
        self._nueva.establecer_ocupado(ocupado)

    def establecer_activos(self, items: Sequence[ActivoCotizado]) -> None:
        self._nueva.establecer_activos(items)

    def establecer_plantillas(self, estrategias: Sequence[Estrategia]) -> None:
        self._nueva.establecer_plantillas(estrategias)

    def establecer_plantilla(self, clave: str) -> None:
        self._nueva.establecer_plantilla(clave)

    def establecer_reglas(self, reglas: ReglasEstrategia) -> None:
        self._nueva.establecer_reglas(reglas)

    def cargar_prueba(self, resultado: ResultadoBacktest) -> None:
        """Deja el formulario de «Nueva prueba» como estaba al hacer esa prueba."""
        self._nueva.establecer_prueba(resultado)

    def mostrar_resultado(self, resultado: ResultadoBacktest) -> None:
        self._resultado = resultado
        self._resultados.mostrar(resultado)

    def mostrar_pruebas(self, pruebas: List[BacktestGuardado]) -> None:
        self._mis_pruebas.mostrar_pruebas(pruebas)
        self._cuaderno.tab(self._mis_pruebas, text="Mis pruebas (%d)" % len(pruebas))

    def mostrar_estrategias(self, estrategias: List[Estrategia]) -> None:
        self._mis_pruebas.mostrar_estrategias(estrategias)

    def ir_a(self, pestana: str) -> None:
        self._cuaderno.select(self._paginas[pestana])

    # ----------------------- ventana para poner el nombre (y sobre cuál se abren los avisos)
    def _padre_aviso(self):
        return self._dialogo if self._dialogo is not None and self._dialogo.esta_viva() else self

    def mostrar_errores_nombre(self, errores: Dict[str, str]) -> None:
        if self._dialogo is not None and self._dialogo.esta_viva():
            self._dialogo.mostrar_errores(errores)
        else:
            for texto in errores.values():
                self.mostrar_error(texto)

    def limpiar_errores_nombre(self) -> None:
        if self._dialogo is not None and self._dialogo.esta_viva():
            self._dialogo.limpiar_errores()

    def cerrar_dialogo(self) -> None:
        if self._dialogo is not None and self._dialogo.esta_viva():
            self._dialogo.destroy()
        self._dialogo = None

    def _abrir_guardar_estrategia(self) -> None:
        self.cerrar_dialogo()
        self._dialogo = NombreDialog(self, "Guardar estrategia", "Mi estrategia", self._pulsar_guardar_estrategia)

    def _abrir_guardar_resultado(self) -> None:
        if self._resultado is None:
            return
        self.cerrar_dialogo()
        self._dialogo = NombreDialog(self, "Guardar resultado", textos.nombre_sugerido(self._resultado),
                                     self._pulsar_guardar_resultado)

    # --------------------------------------------------------- eventos de la UI
    def _pulsar_guardar_estrategia(self, nombre: str) -> None:
        if self._al_guardar_estrategia:
            self._al_guardar_estrategia(nombre)

    def _pulsar_guardar_resultado(self, nombre: str) -> None:
        if self._al_guardar_resultado:
            self._al_guardar_resultado(nombre)
