"""Backtesting: probar una estrategia con datos del pasado. Dos pestañas: Nueva prueba · Mis pruebas.

«Nueva prueba» es un panel dividido: a la izquierda el formulario (NuevaPruebaView) y a la derecha los resultados
(ResultadosView), para ajustar una regla, ejecutar y ver el efecto sin cambiar de pestaña. El borde entre ambos se
arrastra con el mouse (con un ancho mínimo para cada lado).

Se eligió `ttk.Notebook` SOLO para las pestañas internas de esta pantalla (como en Operar y Portafolio). Esta vista
solo organiza el espacio, abre las ventanas emergentes y reenvía: lo que hay dentro lo dibujan las vistas hijas.
Vista pasiva: BacktestingController decide qué pedir y cuándo.
"""
from tkinter import messagebox
from typing import Callable, Dict, List, Optional, Sequence

import ttkbootstrap as ttk

from simultradia.domain.entities.backtest_entity import BacktestGuardado, ResultadoBacktest
from simultradia.domain.entities.cotizacion_entity import ActivoCotizado
from simultradia.domain.entities.estrategia_entity import Estrategia
from simultradia.domain.reglas.estrategia import ReglasEstrategia
from simultradia.iu.backtesting import textos
from simultradia.iu.backtesting.condicion_dialog import CondicionDialog
from simultradia.iu.backtesting.mis_pruebas_view import MisPruebasView
from simultradia.iu.backtesting.nombre_dialog import NombreDialog
from simultradia.iu.backtesting.nueva_prueba_view import NuevaPruebaView
from simultradia.iu.backtesting.resultados_view import ResultadosView
from simultradia.iu.base.panel_view import PanelView
from simultradia.iu.styles import Fonts, Spacing
from simultradia.services.backtesting_service import SolicitudBacktest, SolicitudCondicion

_ANCHO_FORMULARIO = 400        # ancho inicial del formulario
_ANCHO_MINIMO_FORMULARIO = 360
_ANCHO_MINIMO_RESULTADOS = 380
_PARA = {"entrada": "comprar", "salida": "vender"}


class BacktestingView(PanelView):
    def __init__(self, parent):
        super().__init__(parent, padding=Spacing.MD)
        self._al_guardar_estrategia: Optional[Callable[[str], None]] = None
        self._al_guardar_resultado: Optional[Callable[[str], None]] = None
        self._al_agregar_condicion: Optional[Callable[[str, SolicitudCondicion], None]] = None
        self._resultado: Optional[ResultadoBacktest] = None
        self._dialogo = None
        ttk.Label(self, text="Backtesting", font=Fonts.HEADING).pack(anchor="w", pady=(0, Spacing.SM))

        self._cuaderno = ttk.Notebook(self)
        self._cuaderno.pack(fill="both", expand=True)
        self._panel = ttk.Panedwindow(self._cuaderno, orient="horizontal")
        self._nueva = NuevaPruebaView(self._panel)
        self._resultados = ResultadosView(self._panel)
        self._panel.add(self._nueva, weight=1)
        self._panel.add(self._resultados, weight=3)
        self._mis_pruebas = MisPruebasView(self._cuaderno)
        self._paginas = {"nueva": self._panel, "mis_pruebas": self._mis_pruebas}
        for clave, texto in (("nueva", "Nueva prueba"), ("mis_pruebas", "Mis pruebas")):
            self._cuaderno.add(self._paginas[clave], text=texto, padding=Spacing.SM)
        self._panel.bind("<ButtonRelease-1>", lambda _evento: self._corregir_ancho())
        self.programar(150, self._fijar_ancho_inicial)

    def vincular_acciones(self, al_elegir_plantilla: Callable[[str], None], al_ejecutar: Callable[[], None],
                          al_guardar_estrategia: Callable[[str], None], al_guardar_resultado: Callable[[str], None],
                          al_agregar_condicion: Callable[[str, SolicitudCondicion], None],
                          al_ver_prueba: Callable[[], None], al_borrar_prueba: Callable[[], None],
                          al_usar_estrategia: Callable[[], None], al_borrar_estrategia: Callable[[], None]) -> None:
        self._al_guardar_estrategia = al_guardar_estrategia
        self._al_guardar_resultado = al_guardar_resultado
        self._al_agregar_condicion = al_agregar_condicion
        self._nueva.vincular_acciones(al_elegir_plantilla, al_ejecutar, self._abrir_guardar_estrategia,
                                      self._abrir_condicion)
        self._resultados.vincular_acciones(self._abrir_guardar_resultado)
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

    def agregar_condicion(self, grupo: str, condicion: SolicitudCondicion) -> None:
        self._nueva.agregar_condicion(grupo, condicion)

    def cargar_prueba(self, resultado: ResultadoBacktest) -> None:
        """Deja el formulario como estaba al hacer esa prueba (para ajustarla y repetirla)."""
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

    # ----------------------- ventanas emergentes (y sobre cuál se abren los avisos)
    def _padre_aviso(self):
        return self._dialogo if self._dialogo is not None and self._dialogo.esta_viva() else self

    def mostrar_errores_dialogo(self, errores: Dict[str, str]) -> None:
        if self._dialogo is not None and self._dialogo.esta_viva():
            self._dialogo.mostrar_errores(errores)
        else:
            for texto in errores.values():
                self.mostrar_error(texto)

    def limpiar_errores_dialogo(self) -> None:
        if self._dialogo is not None and self._dialogo.esta_viva():
            self._dialogo.limpiar_errores()

    def cerrar_dialogo(self) -> None:
        if self._dialogo is not None and self._dialogo.esta_viva():
            self._dialogo.destroy()
        self._dialogo = None

    def _abrir_condicion(self, grupo: str) -> None:
        self.cerrar_dialogo()
        self._dialogo = CondicionDialog(
            self, "Agregar condición para %s" % _PARA[grupo],
            al_agregar=lambda condicion: self._pulsar_agregar_condicion(grupo, condicion))

    def _abrir_guardar_estrategia(self) -> None:
        self.cerrar_dialogo()
        self._dialogo = NombreDialog(self, "Guardar estrategia", "Mi estrategia", self._pulsar_guardar_estrategia)

    def _abrir_guardar_resultado(self) -> None:
        if self._resultado is None:
            return
        self.cerrar_dialogo()
        self._dialogo = NombreDialog(self, "Guardar resultado", textos.nombre_sugerido(self._resultado),
                                     self._pulsar_guardar_resultado)

    # ------------------------------------------------------ reparto del ancho
    def _fijar_ancho_inicial(self) -> None:
        try:
            self._panel.sashpos(0, _ANCHO_FORMULARIO)
        except Exception:   # la ventana aún no tiene tamaño; el reparto por pesos queda igual
            pass

    def _corregir_ancho(self) -> None:
        """Al soltar el borde, evita que el formulario o los resultados queden tan chicos que no sirvan."""
        total = self._panel.winfo_width()
        posicion = self._panel.sashpos(0)
        corregida = max(_ANCHO_MINIMO_FORMULARIO, min(posicion, total - _ANCHO_MINIMO_RESULTADOS))
        if corregida != posicion:
            self._panel.sashpos(0, corregida)

    # --------------------------------------------------------- eventos de la UI
    def _pulsar_agregar_condicion(self, grupo: str, condicion: SolicitudCondicion) -> None:
        if self._al_agregar_condicion:
            self._al_agregar_condicion(grupo, condicion)

    def _pulsar_guardar_estrategia(self, nombre: str) -> None:
        if self._al_guardar_estrategia:
            self._al_guardar_estrategia(nombre)

    def _pulsar_guardar_resultado(self, nombre: str) -> None:
        if self._al_guardar_resultado:
            self._al_guardar_resultado(nombre)
