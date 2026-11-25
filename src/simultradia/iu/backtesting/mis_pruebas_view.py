"""Pestaña «Mis pruebas»: las pruebas guardadas (para volver a ver sus resultados) y las estrategias guardadas
(para usarlas en una prueba nueva).

Vista pasiva: BacktestingController le entrega las listas y recibe lo que el usuario pulsa.
"""
from decimal import Decimal
from typing import Callable, Dict, List, Optional

import ttkbootstrap as ttk

from simultradia.domain.entities.backtest_entity import BacktestGuardado
from simultradia.domain.entities.estrategia_entity import Estrategia
from simultradia.iu.backtesting import textos
from simultradia.iu.components import ActionButton, DataTable, ScrollFrame
from simultradia.iu.formato import fecha_hora, porcentaje
from simultradia.iu.styles import ButtonStyle, Fonts, Spacing

_COLUMNAS_PRUEBAS = (
    ("nombre", "Nombre", 230, "w"),
    ("activo", "Activo", 100, "w"),
    ("periodo", "Periodo", 180, "center"),
    ("rentabilidad", "Estrategia", 90, "e"),
    ("buy_hold", "Comprar y mant.", 110, "e"),
    ("caida", "Caída máx.", 90, "e"),
    ("operaciones", "Operaciones", 90, "center"),
    ("guardada", "Guardada", 130, "center"),
)
_COLUMNAS_ESTRATEGIAS = (
    ("nombre", "Nombre", 200, "w"),
    ("compra", "Compra cuando", 330, "w"),
    ("venta", "Vende cuando", 330, "w"),
)


class MisPruebasView(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self._al_ver: Optional[Callable[[], None]] = None
        self._al_borrar_prueba: Optional[Callable[[], None]] = None
        self._al_usar: Optional[Callable[[], None]] = None
        self._al_borrar_estrategia: Optional[Callable[[], None]] = None
        self._pruebas: Dict[str, BacktestGuardado] = {}
        self._estrategias: Dict[str, Estrategia] = {}

        c = ScrollFrame(self, ancho=900, padding=Spacing.SM)
        c.pack(fill="both", expand=True)
        cuerpo = c.cuerpo

        ttk.Label(cuerpo, text="Pruebas guardadas", font=Fonts.VALUE).pack(anchor="w", pady=(0, Spacing.XS))
        self._tabla_pruebas = DataTable(cuerpo, _COLUMNAS_PRUEBAS, alto=6)
        self._tabla_pruebas.pack(fill="x")
        self._tabla_pruebas.al_seleccionar(lambda _iid: self._actualizar_botones())
        self._tabla_pruebas.al_doble_clic(lambda _iid: self._pulsar_ver())
        barra = ttk.Frame(cuerpo)
        barra.pack(fill="x", pady=(Spacing.SM, Spacing.LG))
        self._boton_ver = ActionButton(barra, "Ver resultados", self._pulsar_ver)
        self._boton_ver.pack(side="left")
        self._boton_borrar_prueba = ActionButton(barra, "Borrar prueba", self._pulsar_borrar_prueba,
                                                 estilo=ButtonStyle.DANGER_OUTLINE)
        self._boton_borrar_prueba.pack(side="left", padx=(Spacing.SM, 0))
        ttk.Label(barra, text="Se conservan las últimas 50.", font=Fonts.SMALL).pack(side="right")

        ttk.Label(cuerpo, text="Estrategias guardadas", font=Fonts.VALUE).pack(anchor="w", pady=(0, Spacing.XS))
        self._tabla_estrategias = DataTable(cuerpo, _COLUMNAS_ESTRATEGIAS, alto=5)
        self._tabla_estrategias.pack(fill="x")
        self._tabla_estrategias.al_seleccionar(lambda _iid: self._actualizar_botones())
        self._tabla_estrategias.al_doble_clic(lambda _iid: self._pulsar_usar())
        barra = ttk.Frame(cuerpo)
        barra.pack(fill="x", pady=(Spacing.SM, 0))
        self._boton_usar = ActionButton(barra, "Usar en una prueba nueva", self._pulsar_usar)
        self._boton_usar.pack(side="left")
        self._boton_borrar_estrategia = ActionButton(barra, "Borrar estrategia", self._pulsar_borrar_estrategia,
                                                     estilo=ButtonStyle.DANGER_OUTLINE)
        self._boton_borrar_estrategia.pack(side="left", padx=(Spacing.SM, 0))
        self._actualizar_botones()

    def vincular_acciones(self, al_ver: Callable[[], None], al_borrar_prueba: Callable[[], None],
                          al_usar: Callable[[], None], al_borrar_estrategia: Callable[[], None]) -> None:
        self._al_ver, self._al_borrar_prueba = al_ver, al_borrar_prueba
        self._al_usar, self._al_borrar_estrategia = al_usar, al_borrar_estrategia

    # --------------------------------------------- lo que el controlador lee
    def prueba_elegida(self) -> Optional[int]:
        iid = self._tabla_pruebas.seleccionado()
        return int(iid) if iid in self._pruebas else None

    def estrategia_elegida(self) -> Optional[int]:
        iid = self._tabla_estrategias.seleccionado()
        return int(iid) if iid in self._estrategias else None

    # ------------------------------------------- lo que el controlador ordena
    def mostrar_pruebas(self, pruebas: List[BacktestGuardado]) -> None:
        self._pruebas = {str(p.id_backtest): p for p in pruebas}
        self._tabla_pruebas.establecer_filas([
            (str(p.id_backtest),
             (p.nombre, p.ticker, "%s – %s" % (textos.fecha(p.fecha_inicio), textos.fecha(p.fecha_fin)),
              porcentaje(p.rentabilidad_pct, con_signo=True), porcentaje(p.rentabilidad_bh_pct, con_signo=True),
              porcentaje(Decimal(str(round(p.caida_maxima_pct, 2)))), str(p.num_operaciones),
              fecha_hora(p.creado_en)),
             "alza" if p.rentabilidad_pct > p.rentabilidad_bh_pct else "baja")
            for p in pruebas])
        self._actualizar_botones()

    def mostrar_estrategias(self, estrategias: List[Estrategia]) -> None:
        self._estrategias = {str(e.id_estrategia): e for e in estrategias}
        self._tabla_estrategias.establecer_filas([
            (str(e.id_estrategia), (e.nombre, textos.texto_compra(e.reglas), textos.texto_venta(e.reglas)), "")
            for e in estrategias])
        self._actualizar_botones()

    # --------------------------------------------------------------- interno
    def _actualizar_botones(self) -> None:
        for boton, hay in ((self._boton_ver, self.prueba_elegida() is not None),
                           (self._boton_borrar_prueba, self.prueba_elegida() is not None),
                           (self._boton_usar, self.estrategia_elegida() is not None),
                           (self._boton_borrar_estrategia, self.estrategia_elegida() is not None)):
            boton.configure(state="normal" if hay else "disabled")

    def _pulsar_ver(self) -> None:
        if self._al_ver:
            self._al_ver()

    def _pulsar_borrar_prueba(self) -> None:
        if self._al_borrar_prueba:
            self._al_borrar_prueba()

    def _pulsar_usar(self) -> None:
        if self._al_usar:
            self._al_usar()

    def _pulsar_borrar_estrategia(self) -> None:
        if self._al_borrar_estrategia:
            self._al_borrar_estrategia()
