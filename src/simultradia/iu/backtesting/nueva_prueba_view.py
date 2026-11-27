"""Formulario de «Nueva prueba» (el panel de la izquierda): se arma la estrategia (plantilla, activo y periodo,
costos, cuándo comprar y vender, protección y tamaño) y se ejecuta. Los resultados salen al lado (ResultadosView).

Las condiciones se arman en una ventana emergente (CondicionDialog) y quedan en una tabla de frases.
Vista pasiva: BacktestingController decide qué hacer con lo que el usuario pulsa. Abajo, siempre visible, un resumen
en lenguaje simple de lo que hará la estrategia con lo que está escrito ahora.
"""
import tkinter as tk
from datetime import date, timedelta
from typing import Callable, Dict, Optional, Sequence

import ttkbootstrap as ttk

from simultradia.domain.entities.backtest_entity import ResultadoBacktest
from simultradia.domain.entities.cotizacion_entity import ActivoCotizado
from simultradia.domain.entities.estrategia_entity import Estrategia
from simultradia.domain.reglas.estrategia import PLANTILLAS, ReglasEstrategia
from simultradia.iu.backtesting import textos
from simultradia.iu.backtesting.ajuste import ajustar_texto
from simultradia.iu.backtesting.condiciones import GrupoCondicionesView
from simultradia.iu.components import ActionButton, Card, ScrollFrame, SelectField
from simultradia.iu.styles import ButtonStyle, Fonts, Spacing
from simultradia.services.backtesting_service import SolicitudBacktest, SolicitudCondicion, SolicitudReglas

_RANGOS = (("1 año", 365), ("3 años", 3 * 365), ("5 años", 5 * 365), ("Todo", 3650))
_RANGO_INICIAL = 3 * 365
_DIA_MES_ANO = "%d/%m/%Y"


class NuevaPruebaView(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, padding=(0, 0, Spacing.SM, 0))      # un respiro junto al borde que se arrastra
        self._al_elegir_plantilla: Optional[Callable[[str], None]] = None
        self._al_ejecutar: Optional[Callable[[], None]] = None
        self._al_guardar_estrategia: Optional[Callable[[], None]] = None
        self._al_pedir_condicion: Optional[Callable[[str], None]] = None
        self._tickers: Dict[str, str] = {}              # id del activo -> ticker

        # --- barra de abajo (se crea primero para que quede abajo del todo): resumen y botones
        barra = ttk.Frame(self)
        barra.pack(side="bottom", fill="x", pady=(Spacing.SM, 0), padx=Spacing.SM)
        marco_resumen = Card(barra)
        marco_resumen.pack(fill="x")
        ttk.Label(marco_resumen.cuerpo, text="Qué hará esta estrategia", font=Fonts.VALUE).pack(anchor="w")
        self._resumen = ttk.Label(marco_resumen.cuerpo, text="", font=Fonts.BODY, justify="left", wraplength=900)
        self._resumen.pack(anchor="w", pady=(Spacing.XS, 0))
        ajustar_texto(marco_resumen.cuerpo, self._resumen)
        botones = ttk.Frame(barra)
        botones.pack(fill="x", pady=(Spacing.SM, 0))
        self._boton_ejecutar = ActionButton(botones, "Ejecutar backtest", self._pulsar_ejecutar, "Simulando...")
        self._boton_ejecutar.pack(side="right")
        ActionButton(botones, "Guardar estrategia", self._pulsar_guardar_estrategia,
                     estilo=ButtonStyle.LIGHT_OUTLINE).pack(side="left")

        # --- el formulario: una columna dentro de un marco que se desplaza si no cabe
        marco = ScrollFrame(self, ancho=380, padding=Spacing.SM)
        marco.pack(fill="both", expand=True)
        izquierda = derecha = marco.cuerpo

        # 1 · plantilla
        tarjeta = self._tarjeta(izquierda, "1 · Empieza desde una plantilla")
        self._plantilla = SelectField(tarjeta, None, ancho=34)
        self._plantilla.pack(fill="x")
        self._plantilla.al_cambiar(self._pulsar_plantilla)
        self._descripcion = ttk.Label(tarjeta, text="", font=Fonts.SMALL, justify="left", wraplength=360)
        self._descripcion.pack(anchor="w", pady=(Spacing.XS, 0))
        ajustar_texto(tarjeta, self._descripcion)

        # 2 · activo y periodo
        tarjeta = self._tarjeta(izquierda, "2 · Activo y periodo")
        self._activo = SelectField(tarjeta, "Activo", ancho=30)
        self._activo.pack(fill="x")
        fechas = ttk.Frame(tarjeta)
        fechas.pack(fill="x", pady=(Spacing.SM, 0))
        fechas.columnconfigure(0, weight=1, uniform="fecha")
        fechas.columnconfigure(1, weight=1, uniform="fecha")
        marco_desde, self._desde, _entrada = self._campo(fechas, "Desde")
        marco_desde.grid(row=0, column=0, sticky="ew", padx=(0, Spacing.XS))
        marco_hasta, self._hasta, _entrada = self._campo(fechas, "Hasta")
        marco_hasta.grid(row=0, column=1, sticky="ew", padx=(Spacing.XS, 0))
        atajos = ttk.Frame(tarjeta)
        atajos.pack(fill="x", pady=(Spacing.SM, 0))
        for texto, dias in _RANGOS:
            ActionButton(atajos, texto, lambda d=dias: self._pulsar_rango(d), estilo=ButtonStyle.LIGHT_OUTLINE
                         ).pack(side="left", padx=(0, Spacing.XS))
        ttk.Label(tarjeta, text="Velas de 1 día (hay hasta 10 años de historia). Fechas: día/mes/año.",
                  font=Fonts.SMALL, wraplength=340, justify="left").pack(anchor="w", pady=(Spacing.SM, 0))

        # 3 · dinero y costos
        tarjeta = self._tarjeta(izquierda, "3 · Dinero y costos")
        costos = ttk.Frame(tarjeta)
        costos.pack(fill="x")
        for columna in range(3):
            costos.columnconfigure(columna, weight=1, uniform="costo")
        marco_capital, self._capital, _entrada = self._campo(costos, "Capital")
        marco_capital.grid(row=0, column=0, sticky="ew", padx=(0, Spacing.XS))
        marco_comision, self._comision, _entrada = self._campo(costos, "Comisión %")
        marco_comision.grid(row=0, column=1, sticky="ew", padx=Spacing.XS)
        marco_desliz, self._deslizamiento, _entrada = self._campo(costos, "Desliz. %")
        marco_desliz.grid(row=0, column=2, sticky="ew", padx=(Spacing.XS, 0))

        # 4 · cuándo comprar, 5 · cuándo vender
        tarjeta = self._tarjeta(derecha, "4 · Cuándo comprar")
        self._entrada = GrupoCondicionesView(tarjeta, "todas")
        self._entrada.pack(fill="x")
        tarjeta = self._tarjeta(derecha, "5 · Cuándo vender")
        self._salida = GrupoCondicionesView(tarjeta, "todas")
        self._salida.pack(fill="x")

        # 6 · protección y tamaño
        tarjeta = self._tarjeta(derecha, "6 · Protección y tamaño")
        self._stop_loss = self._fila(tarjeta, "Stop-loss (% bajo la entrada)")
        self._take_profit = self._fila(tarjeta, "Take-profit (% sobre la entrada)")
        self._tamano = self._fila(tarjeta, "Invertir (% del capital)")
        nota = ttk.Label(tarjeta, text="Déjalos vacíos para no usar stop-loss ni take-profit. Una posición a la vez; "
                                       "sin apalancamiento ni cortos. La señal se mira al cierre de la vela y la "
                                       "orden se ejecuta en la apertura de la siguiente.", font=Fonts.SMALL, justify="left",
                         wraplength=340)
        nota.pack(anchor="w", pady=(Spacing.SM, 0))
        ajustar_texto(tarjeta, nota)

        # valores iniciales y, al final (cuando todo existe), el resumen que se actualiza solo
        hasta = date.today()
        self._desde.set((hasta - timedelta(days=_RANGO_INICIAL)).strftime(_DIA_MES_ANO))
        self._hasta.set(hasta.strftime(_DIA_MES_ANO))
        self._capital.set("10000")
        self._comision.set("0,1")
        self._deslizamiento.set("0")
        self._tamano.set("100")
        for variable in (self._stop_loss, self._take_profit, self._tamano):
            variable.trace_add("write", lambda *_argumentos: self._actualizar_resumen())
        self._entrada.al_cambiar(self._actualizar_resumen)
        self._salida.al_cambiar(self._actualizar_resumen)
        self._entrada.al_pedir_agregar(lambda: self._pedir_condicion("entrada"))
        self._salida.al_pedir_agregar(lambda: self._pedir_condicion("salida"))
        self._activo.al_cambiar(self._actualizar_resumen)
        self._actualizar_resumen()

    # ------------------------------------------------------------- armado
    @staticmethod
    def _tarjeta(padre, titulo: str):
        tarjeta = Card(padre)
        tarjeta.pack(fill="x", pady=(0, Spacing.SM))
        ttk.Label(tarjeta.cuerpo, text=titulo, font=Fonts.VALUE).pack(anchor="w", pady=(0, Spacing.XS))
        return tarjeta.cuerpo

    def _campo(self, padre, rotulo: str):
        """Un rótulo con una caja de texto debajo. Devuelve (marco, variable, entrada)."""
        marco = ttk.Frame(padre)
        ttk.Label(marco, text=rotulo.upper(), font=Fonts.SMALL).pack(anchor="w", pady=(0, 2))
        variable = tk.StringVar(master=self)
        entrada = ttk.Entry(marco, textvariable=variable, font=Fonts.BODY)
        entrada.pack(fill="x")
        return marco, variable, entrada

    def _fila(self, padre, texto: str) -> tk.StringVar:
        fila = ttk.Frame(padre)
        fila.pack(fill="x", pady=(Spacing.SM, 0))
        ttk.Label(fila, text=texto, font=Fonts.BODY).pack(side="left")
        variable = tk.StringVar(master=self)
        ttk.Entry(fila, textvariable=variable, width=8, font=Fonts.BODY).pack(side="right")
        return variable

    def vincular_acciones(self, al_elegir_plantilla: Callable[[str], None], al_ejecutar: Callable[[], None],
                          al_guardar_estrategia: Callable[[], None],
                          al_pedir_condicion: Callable[[str], None]) -> None:
        """`al_pedir_condicion("entrada" | "salida")`: el usuario pulsó «+ Agregar condición» de ese grupo."""
        self._al_elegir_plantilla = al_elegir_plantilla
        self._al_ejecutar = al_ejecutar
        self._al_guardar_estrategia = al_guardar_estrategia
        self._al_pedir_condicion = al_pedir_condicion

    # --------------------------------------------- lo que el controlador lee
    def reglas(self) -> SolicitudReglas:
        modo_entrada, entrada = self._entrada.valores()
        modo_salida, salida = self._salida.valores()
        return SolicitudReglas(modo_entrada, entrada, modo_salida, salida, self._stop_loss.get(),
                               self._take_profit.get(), self._tamano.get())

    def solicitud(self) -> SolicitudBacktest:
        clave = self._activo.obtener()
        return SolicitudBacktest(int(clave) if clave else None, self._desde.get(), self._hasta.get(),
                                 self._capital.get(), self._comision.get(), self._deslizamiento.get(), self.reglas())

    @property
    def ocupado(self) -> bool:
        return self._boton_ejecutar.ocupado

    # ------------------------------------------- lo que el controlador ordena
    def establecer_ocupado(self, ocupado: bool) -> None:
        self._boton_ejecutar.establecer_ocupado(ocupado)

    def establecer_activos(self, items: Sequence[ActivoCotizado]) -> None:
        self._tickers = {str(i.activo.id_activo): i.activo.ticker for i in items}
        self._activo.establecer_opciones(
            [(str(i.activo.id_activo), "%s · %s" % (i.activo.ticker, i.activo.nombre)) for i in items])
        self._actualizar_resumen()

    def establecer_plantillas(self, estrategias: Sequence[Estrategia]) -> None:
        """Las plantillas de siempre y, debajo, las estrategias que guardó el usuario."""
        self._plantilla.establecer_opciones(
            [("plantilla:%s" % clave, p.nombre) for clave, p in PLANTILLAS.items()]
            + [("estrategia:%d" % e.id_estrategia, "Mía · %s" % e.nombre) for e in estrategias])
        self._mostrar_descripcion()

    def establecer_plantilla(self, clave: str) -> None:
        self._plantilla.establecer(clave)
        self._mostrar_descripcion()

    def agregar_condicion(self, grupo: str, condicion: SolicitudCondicion) -> None:
        """Pone una condición ya comprobada en la tabla de compra («entrada») o de venta («salida»)."""
        (self._entrada if grupo == "entrada" else self._salida).agregar(condicion)

    def establecer_reglas(self, reglas: ReglasEstrategia) -> None:
        r = textos.reglas_a_texto(reglas)
        self._entrada.establecer(r.modo_entrada, r.entrada)
        self._salida.establecer(r.modo_salida, r.salida)
        self._stop_loss.set(r.stop_loss)
        self._take_profit.set(r.take_profit)
        self._tamano.set(r.tamano)

    def establecer_prueba(self, r: ResultadoBacktest) -> None:
        """Deja el formulario como estaba cuando se hizo esa prueba (para ajustarla y repetirla)."""
        try:
            self._activo.establecer(str(r.id_activo))
        except ValueError:      # el activo ya no está en la lista (deshabilitado): se deja el que estaba
            pass
        self._desde.set(r.desde.strftime(_DIA_MES_ANO))
        self._hasta.set(r.hasta.strftime(_DIA_MES_ANO))
        self._capital.set(textos.numero(r.capital_inicial))
        self._comision.set(textos.numero(r.comision_pct))
        self._deslizamiento.set(textos.numero(r.deslizamiento_pct))
        self.establecer_reglas(r.reglas)

    # --------------------------------------------------------------- interno
    def _mostrar_descripcion(self) -> None:
        clave = self._plantilla.obtener() or ""
        tipo, _, nombre = clave.partition(":")
        self._descripcion.configure(
            text=PLANTILLAS[nombre].descripcion if tipo == "plantilla" and nombre in PLANTILLAS
            else "Una estrategia que guardaste: se cargan sus reglas, puedes cambiarlas antes de ejecutar.")

    def _actualizar_resumen(self) -> None:
        ticker = self._tickers.get(self._activo.obtener() or "", "")
        self._resumen.configure(text=textos.describir_estrategia(ticker, self.reglas()))

    # --------------------------------------------------------- eventos de la UI
    def _pulsar_plantilla(self) -> None:
        self._mostrar_descripcion()
        if self._al_elegir_plantilla and self._plantilla.obtener():
            self._al_elegir_plantilla(self._plantilla.obtener())

    def _pulsar_rango(self, dias: int) -> None:
        hasta = date.today()
        self._desde.set((hasta - timedelta(days=dias)).strftime(_DIA_MES_ANO))
        self._hasta.set(hasta.strftime(_DIA_MES_ANO))

    def _pedir_condicion(self, grupo: str) -> None:
        if self._al_pedir_condicion:
            self._al_pedir_condicion(grupo)

    def _pulsar_ejecutar(self) -> None:
        if self._al_ejecutar:
            self._al_ejecutar()

    def _pulsar_guardar_estrategia(self) -> None:
        if self._al_guardar_estrategia:
            self._al_guardar_estrategia()
