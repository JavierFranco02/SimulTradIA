"""Replay: repasar un tramo del pasado vela a vela y operar en él.

Misma estructura que Operar: arriba, el título con el saldo y el patrimonio; debajo, a la izquierda, el activo (ticker,
precio y cifras del día), los controles de reproducción (reproducir/pausar, avanzar 1 o 10 velas, velocidad, fecha del
replay y progreso), el gráfico (solo con las velas ya reveladas) y las tablas de posición, órdenes pendientes e
historial; a la derecha, el ticket de orden, que ocupa todo el alto. Es el mismo ticket de Operar, sin la
calculadora de riesgo (necesita velas diarias de HOY y aquí se vería el futuro).

Vista pasiva: ReplayController le dice qué mostrar y recibe lo que el usuario pulsa. Sin sesión en curso muestra
el historial: la lista de sesiones terminadas y, al lado, el resultado de la que esté elegida (también la que se
acaba de terminar). Sin ninguna, una guía para empezar.
"""
import tkinter as tk
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from tkinter import messagebox
from typing import Callable, Dict, List, Optional, Tuple

import ttkbootstrap as ttk

from simultradia.domain.entities.orden_entity import Ejecucion, Orden
from simultradia.domain.entities.sesion_replay_entity import SesionReplay
from simultradia.domain.enums import EstadoOrden, IntervaloVela, LadoOrden, TipoOrden
from simultradia.domain.reglas import indicadores as cfg
from simultradia.domain.reglas.operaciones import Estimacion
from simultradia.iu.base.panel_view import PanelView
from simultradia.iu.components import ActionButton, Card, CandleChart, DataTable, ScrollFrame, SelectField
from simultradia.iu.components.candle_render import OpcionesGrafico
from simultradia.iu.formato import TIPO_SINGULAR, compacto, dinero, fecha_hora, porcentaje, precio, unidades
from simultradia.iu.operar.proteccion_dialog import EditarProteccionDialog
from simultradia.iu.replay.nueva_sesion_dialog import NuevaSesionDialog
from simultradia.iu.replay.resultado_panel import ResultadoPanel
from simultradia.iu.styles import ButtonStyle, Colors, Fonts, Spacing
from simultradia.services.operar_service import PosicionValorada, ResumenOperar, SolicitudOrden
from simultradia.services.replay_service import EstadoReplay, OpcionActivo, ResultadoReplay

_TIPO = {TipoOrden.MERCADO: "Mercado", TipoOrden.LIMITE: "Límite", TipoOrden.STOP_LOSS: "Stop-loss",
         TipoOrden.TAKE_PROFIT: "Take-profit", TipoOrden.STOP_LIMITE: "Stop-límite"}
_ESTADO = {EstadoOrden.PENDIENTE: "Pendiente", EstadoOrden.PARCIAL: "Parcial", EstadoOrden.EJECUTADA: "Ejecutada",
           EstadoOrden.CANCELADA: "Cancelada", EstadoOrden.RECHAZADA: "Rechazada", EstadoOrden.EXPIRADA: "Expirada"}
_COLUMNAS_POSICION = (
    ("cantidad", "Cantidad", 110, "e"), ("promedio", "P. medio", 100, "e"), ("precio", "Precio", 100, "e"),
    ("valor", "Valor", 110, "e"), ("pnl", "P&L", 110, "e"), ("pnl_pct", "P&L %", 80, "e"),
    ("sl", "Stop-loss", 90, "e"), ("tp", "Take-profit", 90, "e"),
)
_COLUMNAS_PENDIENTES = (
    ("id", "N°", 50, "center"), ("lado", "Lado", 70, "center"), ("tipo", "Tipo", 80, "center"),
    ("cantidad", "Cantidad", 100, "e"), ("precio", "Precio límite", 100, "e"),
    ("sl", "Stop-loss", 90, "e"), ("tp", "Take-profit", 90, "e"),
)
_COLUMNAS_HISTORIAL = (
    ("fecha", "Fecha del replay", 140, "center"), ("lado", "Lado", 70, "center"), ("tipo", "Tipo", 90, "center"),
    ("cantidad", "Cantidad", 100, "e"), ("precio", "P. ejecución", 100, "e"), ("comision", "Comisión", 90, "e"),
    ("estado", "Estado", 90, "center"), ("nota", "Nota", 240, "w"),
)
_COLUMNAS_SESIONES = (
    ("fecha", "Terminada", 120, "center"), ("activo", "Activo", 110, "w"), ("rango", "Rango repasado", 190, "center"),
    ("rentabilidad", "Rentabilidad", 100, "e"), ("mantener", "Comprar y mantener", 140, "e"),
    ("caida", "Caída máx.", 100, "e"), ("operaciones", "Operaciones", 100, "e"), ("acierto", "Acierto", 90, "e"),
)
_FILAS_LISTA = 5          # sesiones visibles a la vez en la lista (las demás se recorren con la rueda)
_INTERVALO_TEXTO = {IntervaloVela.M15: "15 min", IntervaloVela.H1: "1 h", IntervaloVela.D1: "1 día"}
_ANCHO_TICKET = 340
_PROPORCION_GRAFICO = 0.66
_TIPOS_DE_ORDEN = ((TipoOrden.MERCADO.value, "Mercado"), (TipoOrden.LIMITE.value, "Límite"))
# (clave, texto, ms entre avances, velas por avance)
_VELOCIDADES: Tuple[Tuple[str, str, int, int], ...] = (
    ("1", "1 vela/s", 1000, 1), ("2", "2 velas/s", 500, 1), ("5", "5 velas/s", 200, 1),
    ("10", "10 velas/s", 200, 2), ("25", "25 velas/s", 200, 5))
_VELOCIDAD_POR_OMISION = "2"
_VELAS = (30, 60, 90, 120, 200, 300, 500)
_VELAS_INICIAL = 120
_INDICADORES = (
    ("sma", "SMA %d" % cfg.PERIODO_SMA, True), ("ema", "EMA %d" % cfg.PERIODO_EMA, True),
    ("bollinger", "Bollinger", False), ("volumen", "Volumen", True),
    ("rsi", "RSI %d" % cfg.PERIODO_RSI, False), ("macd", "MACD", False),
)


def _fila_sesion(s: SesionReplay):
    """Una fila de la lista de sesiones. Las muy antiguas (sin resumen guardado) muestran «—» en las cifras."""
    ultimo_dia = s.fecha_fin - timedelta(microseconds=1)
    rango = "%s – %s · %s" % (s.fecha_inicio.strftime("%d/%m"), ultimo_dia.strftime("%d/%m"),
                              _INTERVALO_TEXTO.get(s.intervalo, s.intervalo.value))
    terminada = fecha_hora(s.finalizada_en)                 # "26/11/2026 21:46" -> "26/11 21:46"
    r = s.resumen
    if r is None:
        cifras, etiqueta = ("—",) * 6, ""
    else:
        mantener = "—" if r.buscar_mantener_pct is None else porcentaje(r.buscar_mantener_pct, con_signo=True)
        acierto = "—"
        if r.total_operaciones:
            acierto = porcentaje((Decimal(r.operaciones_ganadoras) * 100 / r.total_operaciones).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP))
        cifras = (porcentaje(r.rentabilidad_pct, con_signo=True), mantener, porcentaje(r.caida_maxima_pct),
                  str(r.total_operaciones), acierto)
        etiqueta = "alza" if r.rentabilidad_pct > 0 else "baja" if r.rentabilidad_pct < 0 else ""
    return (str(s.id_sesion), ("%s %s" % (terminada[:5], terminada[-5:]), s.ticker, rango) + cifras, etiqueta)


def _niveles(valor: Optional[Decimal]) -> str:
    return "—" if valor is None else precio(valor)


class ReplayView(PanelView):
    def __init__(self, parent):
        super().__init__(parent, padding=Spacing.MD)
        self._acciones: Dict[str, Callable] = {}
        self._posicion: Optional[PosicionValorada] = None
        self._pendientes: Dict[str, Orden] = {}
        self._dialogo = None                    # ventana de SL/TP o de nueva sesión, la que esté abierta
        self._moneda = "USD"
        self._ticker = ""
        self._intervalo = None

        # --- sin sesión: el historial (lista de sesiones terminadas + resultado de la elegida)
        self._ids_sesiones: List[str] = []
        self._vacio = ScrollFrame(self, padding=Spacing.MD)      # si la ventana es baja, la pantalla se recorre
        self._crear_historial(self._vacio.cuerpo)
        self._vacio.pack(fill="both", expand=True)

        # --- con sesión
        self._sesion = ttk.Frame(self)
        self._crear_cabecera(self._sesion)
        panel = ttk.Panedwindow(self._sesion, orient="horizontal")
        panel.pack(fill="both", expand=True, pady=(Spacing.SM, 0))
        ticket = self._crear_ticket(panel)        # primero: las tablas y los botones lo consultan al crearse
        principal = ttk.Frame(panel, padding=(0, 0, Spacing.LG, 0))     # aire entre el precio/la barra y el ticket
        self._crear_encabezado_activo(principal)
        self._crear_controles(principal)
        self._centro = ttk.Panedwindow(principal, orient="vertical")
        self._centro.pack(fill="both", expand=True, pady=(Spacing.SM, 0))
        self._centro.add(self._crear_grafico(self._centro), weight=3)
        self._centro.add(self._crear_tablas(self._centro), weight=2)
        panel.add(principal, weight=1)
        panel.add(ticket, weight=0)
        for variable in (self._cantidad, self._limite, self._stop_loss, self._take_profit):
            variable.trace_add("write", lambda *_args: self._llamar("al_cambiar_orden"))
        self._actualizar_lado()
        self._actualizar_campos()
        self.mostrar_estimacion(None)
        self.programar(150, self._fijar_reparto)

    # ------------------------------------------------------------- armado
    @staticmethod
    def _rotulo(padre, texto: str) -> ttk.Label:
        return ttk.Label(padre, text=texto.upper(), font=Fonts.SMALL)

    def _campo(self, padre, rotulo: str):
        marco = ttk.Frame(padre)
        self._rotulo(marco, rotulo).pack(anchor="w", pady=(0, 2))
        variable = tk.StringVar(master=self)
        entrada = ttk.Entry(marco, textvariable=variable, font=Fonts.BODY)
        entrada.pack(fill="x")
        return marco, variable, entrada

    def _crear_historial(self, padre) -> None:
        """Arriba el título y «Nueva sesión»; debajo, la lista de sesiones terminadas y, bajo ella, el resultado de la
        elegida, los dos a todo el ancho. Sin ninguna sesión terminada se ve una guía de tres pasos."""
        franja = ttk.Frame(padre)
        franja.pack(fill="x")
        textos = ttk.Frame(franja)
        textos.pack(side="left")
        ttk.Label(textos, text="Replay", font=Fonts.HEADING).pack(anchor="w")
        ttk.Label(textos, font=Fonts.SUBTITLE, justify="left", wraplength=640,
                  text="Repasa un tramo del pasado vela a vela y opera como si fuera ahora, sin ver lo que viene."
                  ).pack(anchor="w")
        ActionButton(franja, "Nueva sesión", lambda: self._llamar("al_nueva_sesion"),
                     estilo=ButtonStyle.SUCCESS).pack(side="right", ipady=4, ipadx=10)

        self._cuerpo_historial = ttk.Frame(padre)
        encabezado = ttk.Frame(self._cuerpo_historial)
        encabezado.pack(fill="x", pady=(0, Spacing.SM))
        ttk.Label(encabezado, text="Sesiones anteriores", font=Fonts.VALUE).pack(side="left")
        self._cuenta_sesiones = ttk.Label(encabezado, text="", font=Fonts.SMALL)
        self._cuenta_sesiones.pack(side="right")
        self._tabla_sesiones = DataTable(self._cuerpo_historial, _COLUMNAS_SESIONES, alto=_FILAS_LISTA)
        self._tabla_sesiones.pack(fill="x")
        self._tabla_sesiones.al_seleccionar(lambda iid: self._llamar("al_elegir_sesion", iid))
        barra = ttk.Frame(self._cuerpo_historial)
        barra.pack(fill="x", pady=(Spacing.SM, 0))
        ActionButton(barra, "Eliminar", self._eliminar_elegida, estilo=ButtonStyle.DANGER_OUTLINE).pack(side="left")
        self._panel_resultado = ResultadoPanel(self._cuerpo_historial)
        self._panel_resultado.pack(fill="x", pady=(Spacing.LG, 0))

        self._estado_vacio = Card(padre, padding=Spacing.LG)
        c = self._estado_vacio.cuerpo
        ttk.Label(c, text="Aún no terminaste ninguna sesión", font=Fonts.VALUE).pack(anchor="w")
        ttk.Label(c, font=Fonts.SUBTITLE, text="Cuando termines una, aparecerá aquí con su resultado para que "
                                                "puedas compararlas.").pack(anchor="w", pady=(0, Spacing.LG))
        pasos = ttk.Frame(c)
        pasos.pack(fill="x")
        for columna, (titulo, texto) in enumerate((
                ("1  Elige un activo y un rango", "Un tramo ya cerrado, con el capital con el que quieres practicar."),
                ("2  Avanza vela a vela y opera", "Compra, vende y usa stop-loss sin ver lo que viene después."),
                ("3  Revisa tu resultado", "Rentabilidad, comparación con comprar y mantener y cada operación."))):
            pasos.columnconfigure(columna, weight=1, uniform="paso")
            marco = ttk.Frame(pasos)
            marco.grid(row=0, column=columna, sticky="nw", padx=(0, Spacing.LG))
            ttk.Label(marco, text=titulo, font=Fonts.BODY).pack(anchor="w")
            ttk.Label(marco, text=texto, font=Fonts.SMALL, wraplength=300, justify="left").pack(anchor="w")

    def _eliminar_elegida(self) -> None:
        iid = self._tabla_sesiones.seleccionado()
        if iid is not None:
            self._llamar("al_eliminar_sesion", iid)

    def mostrar_historial(self, sesiones: List[SesionReplay], elegir: Optional[str] = None) -> None:
        """Pinta la lista. Queda elegida `elegir` (la que se acaba de terminar); si no, la que ya estaba elegida; y si
        ya no existe (se eliminó), la que ocupa su lugar."""
        if not sesiones:
            self._cuerpo_historial.pack_forget()
            self._estado_vacio.pack(fill="x", pady=(Spacing.LG, 0))
            self._ids_sesiones = []
            self._panel_resultado.mostrar(None)
            return
        self._estado_vacio.pack_forget()
        self._cuerpo_historial.pack(fill="x", pady=(Spacing.LG, 0))
        anterior = self._tabla_sesiones.seleccionado()
        indice = self._ids_sesiones.index(anterior) if anterior in self._ids_sesiones else 0
        ids = [str(s.id_sesion) for s in sesiones]
        self._ids_sesiones = ids
        self._cuenta_sesiones.configure(text="%d sesion%s" % (len(ids), "" if len(ids) == 1 else "es"))
        self._tabla_sesiones.establecer_filas([_fila_sesion(s) for s in sesiones])
        destino = elegir if elegir in ids else anterior if anterior in ids else ids[min(indice, len(ids) - 1)]
        if destino == anterior:         # sigue elegida la misma fila: no habrá aviso de selección, se pide a mano
            self._llamar("al_elegir_sesion", destino)
        else:
            self._tabla_sesiones.seleccionar(destino)

    def mostrar_detalle(self, resultado: Optional[ResultadoReplay]) -> None:
        self._panel_resultado.mostrar(resultado)

    def _crear_cabecera(self, padre) -> None:
        franja = ttk.Frame(padre)
        franja.pack(fill="x")
        ttk.Label(franja, text="Replay", font=Fonts.HEADING).pack(side="left")
        ActionButton(franja, "Terminar sesión", lambda: self._llamar("al_terminar"),
                     estilo=ButtonStyle.DANGER_OUTLINE).pack(side="right", padx=(Spacing.LG, 0))
        self._patrimonio = ttk.Label(franja, text="—", font=Fonts.VALUE)
        self._patrimonio.pack(side="right")
        self._rotulo(franja, "Patrimonio").pack(side="right", padx=(Spacing.LG, Spacing.SM))
        self._saldo = ttk.Label(franja, text="—", font=Fonts.VALUE)
        self._saldo.pack(side="right")
        self._rotulo(franja, "Saldo disponible").pack(side="right", padx=(Spacing.LG, Spacing.SM))

    def _crear_encabezado_activo(self, padre) -> None:
        """Como en Operar: el activo a la izquierda; su precio y variación a la derecha; debajo, las cifras del día."""
        cabecera = ttk.Frame(padre)
        cabecera.pack(fill="x")
        nombres = ttk.Frame(cabecera)
        nombres.pack(side="left")
        self._cabecera_ticker = ttk.Label(nombres, text="", font=Fonts.HEADING)
        self._cabecera_ticker.pack(anchor="w")
        self._detalle = ttk.Label(nombres, text="", font=Fonts.SUBTITLE)
        self._detalle.pack(anchor="w")
        cifras = ttk.Frame(cabecera)
        cifras.pack(side="right")
        self._precio_actual = ttk.Label(cifras, text="—", font=Fonts.HEADING)
        self._precio_actual.pack(anchor="e")
        fila = ttk.Frame(cifras)
        fila.pack(anchor="e")
        self._variacion = ttk.Label(fila, text="", font=Fonts.SUBTITLE)
        self._variacion.pack(side="left")
        self._periodo = ttk.Label(fila, text="", font=Fonts.SMALL)
        self._periodo.pack(side="left", padx=(Spacing.XS, 0), pady=(2, 0))
        self._datos_dia = ttk.Label(padre, text="", font=Fonts.SMALL)
        self._datos_dia.pack(anchor="w", pady=(0, Spacing.SM))

    def _crear_controles(self, padre) -> None:
        barra = ttk.Frame(padre)
        barra.pack(fill="x", pady=(Spacing.SM, 0))
        self._boton_reproducir = ActionButton(barra, "▶ Reproducir", lambda: self._llamar("al_reproducir"),
                                              estilo=ButtonStyle.SUCCESS)
        self._boton_reproducir.pack(side="left")
        self._boton_uno = ActionButton(barra, "+1 vela", lambda: self._llamar("al_avanzar", 1),
                                       estilo=ButtonStyle.LIGHT_OUTLINE)
        self._boton_uno.pack(side="left", padx=(Spacing.SM, 0))
        self._boton_diez = ActionButton(barra, "+10 velas", lambda: self._llamar("al_avanzar", 10),
                                        estilo=ButtonStyle.LIGHT_OUTLINE)
        self._boton_diez.pack(side="left", padx=(Spacing.XS, 0))
        self._velocidad = SelectField(barra, None, [(k, t) for k, t, _ms, _p in _VELOCIDADES], ancho=10)
        self._velocidad.establecer(_VELOCIDAD_POR_OMISION)
        self._velocidad.pack(side="left", padx=(Spacing.SM, 0))
        self._velocidad.al_cambiar(lambda: self._llamar("al_cambiar_velocidad"))
        self._pausar_en_eventos = tk.BooleanVar(master=self, value=True)
        ttk.Checkbutton(barra, text="Pausar al ejecutarse una orden", variable=self._pausar_en_eventos
                        ).pack(side="left", padx=(Spacing.MD, 0))
        self._fecha = ttk.Label(barra, text="", font=Fonts.SUBTITLE)
        self._fecha.pack(side="right")

        avance = ttk.Frame(padre)
        avance.pack(fill="x", pady=(Spacing.SM, 0))
        self._porcentaje = ttk.Label(avance, text="0 %", font=Fonts.VALUE, width=6, anchor="e")
        self._porcentaje.pack(side="right")
        self._progreso = ttk.Label(avance, text="", font=Fonts.SMALL)
        self._progreso.pack(side="right", padx=(Spacing.SM, Spacing.MD))
        self._barra = ttk.Progressbar(avance, maximum=100, bootstyle=Colors.PRIMARY)
        self._barra.pack(side="left", fill="x", expand=True)
        self._evento = ttk.Label(padre, text="", font=Fonts.SMALL, bootstyle=Colors.WARNING)
        self._evento.pack(anchor="w", pady=(Spacing.XS, 0))

    def _crear_grafico(self, padre) -> ttk.Frame:
        marco = ttk.Frame(padre)
        barra = ttk.Frame(marco)
        barra.pack(fill="x")
        self._intervalo_etiqueta = ttk.Label(barra, text="", font=Fonts.SUBTITLE)
        self._intervalo_etiqueta.pack(side="left")
        self._indicadores = {}
        menu_boton = ttk.Menubutton(barra, text="Indicadores ▾", bootstyle=ButtonStyle.LIGHT_OUTLINE)
        menu = tk.Menu(menu_boton, tearoff=False)
        for clave, texto, encendido in _INDICADORES:
            self._indicadores[clave] = tk.BooleanVar(master=self, value=encendido)
            menu.add_checkbutton(label=texto, variable=self._indicadores[clave], command=self._pulsar_opciones)
        menu_boton.configure(menu=menu)
        menu_boton.pack(side="right")
        self._velas = SelectField(barra, None, [(str(n), "%d velas" % n) for n in _VELAS], ancho=10)
        self._velas.establecer(str(_VELAS_INICIAL))
        self._velas.al_cambiar(self._pulsar_opciones)
        self._velas.pack(side="right", padx=(0, Spacing.SM))
        self._grafico = CandleChart(marco)
        self._grafico.pack(fill="both", expand=True, pady=(Spacing.SM, 0))
        self._grafico.establecer_opciones(self._opciones())
        return marco

    def _crear_ticket(self, padre) -> ScrollFrame:
        desplazable = ScrollFrame(padre, ancho=_ANCHO_TICKET)
        t = desplazable.cuerpo
        tarjeta_tenencia = Card(t)
        tarjeta_tenencia.pack(fill="x")
        c = tarjeta_tenencia.cuerpo
        c.columnconfigure(0, weight=1)
        self._rotulo(c, "En cartera").grid(row=0, column=0, sticky="w")
        self._tenencia = ttk.Label(c, text="—", font=Fonts.HEADING)
        self._tenencia.grid(row=1, column=0, sticky="w", pady=(Spacing.XS, 0))
        self._pnl = ttk.Label(c, text="", font=Fonts.SMALL)      # debajo y más chico: así la cantidad respira
        self._pnl.grid(row=2, column=0, sticky="w")

        self._lado = tk.StringVar(master=self, value=LadoOrden.COMPRA.value)
        lados = ttk.Frame(t)
        lados.pack(fill="x", pady=(Spacing.LG, 0))
        for columna, (lado, texto, estilo) in enumerate(((LadoOrden.COMPRA, "Comprar", ButtonStyle.TOGGLE_COMPRA),
                                                         (LadoOrden.VENTA, "Vender", ButtonStyle.TOGGLE_VENTA))):
            lados.columnconfigure(columna, weight=1, uniform="lado")
            ttk.Radiobutton(lados, text=texto, value=lado.value, variable=self._lado,
                            command=self._pulsar_lado, bootstyle=estilo
                            ).grid(row=0, column=columna, sticky="ew", ipady=4,
                                   padx=(0 if columna == 0 else Spacing.XS, 0))

        tipo_y_limite = ttk.Frame(t)
        tipo_y_limite.pack(fill="x", pady=(Spacing.MD, 0))
        tipo_y_limite.columnconfigure(0, weight=1, uniform="tipo")
        tipo_y_limite.columnconfigure(1, weight=1, uniform="tipo")
        self._marco_tipo = ttk.Frame(tipo_y_limite)
        self._marco_tipo.grid(row=0, column=0, sticky="ew")
        self._rotulo(self._marco_tipo, "Tipo de orden").pack(anchor="w", pady=(0, 2))
        self._tipo = SelectField(self._marco_tipo, None, _TIPOS_DE_ORDEN, ancho=10)
        self._tipo.pack(fill="x")
        self._tipo.al_cambiar(self._pulsar_tipo)
        self._marco_limite, self._limite, _entrada = self._campo(tipo_y_limite, "Precio límite")
        self._marco_limite.grid(row=0, column=1, sticky="ew", padx=(Spacing.XS, 0))

        self._rotulo(t, "Cantidad").pack(anchor="w", pady=(Spacing.MD, 2))
        fila = ttk.Frame(t)
        fila.pack(fill="x")
        self._cantidad = tk.StringVar(master=self)
        ttk.Entry(fila, textvariable=self._cantidad, font=Fonts.BODY).pack(side="left", fill="x", expand=True)
        ActionButton(fila, "Máx.", lambda: self._llamar("al_porcentaje", 100),
                     estilo=ButtonStyle.LIGHT_OUTLINE).pack(side="left", padx=(Spacing.SM, 0))
        atajos = ttk.Frame(t)
        atajos.pack(fill="x", pady=(Spacing.SM, 0))
        for columna, porcentaje_atajo in enumerate((25, 50, 75)):
            atajos.columnconfigure(columna, weight=1, uniform="atajo")
            ActionButton(atajos, "%d %%" % porcentaje_atajo,
                         lambda p=porcentaje_atajo: self._llamar("al_porcentaje", p),
                         estilo=ButtonStyle.LIGHT_OUTLINE
                         ).grid(row=0, column=columna, sticky="ew", padx=(0 if columna == 0 else Spacing.XS, 0))

        self._marco_niveles = ttk.Frame(t)
        self._marco_niveles.pack(fill="x", pady=(Spacing.MD, 0))
        self._marco_niveles.columnconfigure(0, weight=1, uniform="nivel")
        self._marco_niveles.columnconfigure(1, weight=1, uniform="nivel")
        marco_sl, self._stop_loss, _e1 = self._campo(self._marco_niveles, "Stop-loss")
        marco_sl.grid(row=0, column=0, sticky="ew", padx=(0, Spacing.XS))
        marco_tp, self._take_profit, _e2 = self._campo(self._marco_niveles, "Take-profit")
        marco_tp.grid(row=0, column=1, sticky="ew", padx=(Spacing.XS, 0))
        self._nota_venta = ttk.Label(
            t, text="El stop-loss y el take-profit se ponen al comprar o con «Editar SL/TP» en la posición.",
            font=Fonts.SMALL, wraplength=_ANCHO_TICKET - 40, justify="left")

        self._tarjeta_resumen = Card(t)
        self._tarjeta_resumen.pack(fill="x", pady=(Spacing.MD, 0))
        r = self._tarjeta_resumen.cuerpo
        r.columnconfigure(1, weight=1)
        self._est_titulos, self._est = {}, {}
        fila_numero = 0
        for clave, titulo in (("precio", "Precio de ejecución"), ("monto", "Monto"), ("comision", "Comisión"),
                              ("separador", None), ("total", "Total"), ("saldo", "Saldo después"),
                              ("riesgo", "Riesgo hasta el stop"), ("ganancia", "Ganancia estimada")):
            if clave == "separador":
                ttk.Separator(r).grid(row=fila_numero, column=0, columnspan=2, sticky="ew", pady=Spacing.SM)
            else:
                destacado = clave == "total"
                self._est_titulos[clave] = ttk.Label(r, text=titulo, font=Fonts.VALUE if destacado else Fonts.BODY)
                self._est_titulos[clave].grid(row=fila_numero, column=0, sticky="w", pady=2)
                self._est[clave] = ttk.Label(r, text="—", font=Fonts.VALUE if destacado else Fonts.BODY)
                self._est[clave].grid(row=fila_numero, column=1, sticky="e", padx=(Spacing.MD, 0), pady=2)
            fila_numero += 1
        self._est_error = ttk.Label(t, text="", font=Fonts.SMALL, bootstyle=Colors.DANGER,
                                    wraplength=_ANCHO_TICKET - 40, justify="left")
        self._est_error.pack(anchor="w", pady=(Spacing.XS, 0))
        self._boton_enviar = ActionButton(t, "Enviar orden", lambda: self._llamar("al_enviar"), "Enviando...")
        self._boton_enviar.pack(fill="x", pady=(Spacing.SM, 0), ipady=6)
        return desplazable

    def _crear_tablas(self, padre) -> ttk.Notebook:
        self._cuaderno = ttk.Notebook(padre)
        self._tab_posicion = ttk.Frame(self._cuaderno, padding=Spacing.SM)
        barra = ttk.Frame(self._tab_posicion)
        barra.pack(side="bottom", fill="x", pady=(Spacing.SM, 0))
        self._boton_cerrar = ActionButton(barra, "Cerrar posición", lambda: self._llamar("al_cerrar_posicion"),
                                          estilo=ButtonStyle.DANGER_OUTLINE)
        self._boton_cerrar.pack(side="left")
        self._boton_proteccion = ActionButton(barra, "Editar SL/TP", self._abrir_proteccion,
                                              estilo=ButtonStyle.LIGHT_OUTLINE)
        self._boton_proteccion.pack(side="left", padx=(Spacing.SM, 0))
        self._tabla_posicion = DataTable(self._tab_posicion, _COLUMNAS_POSICION)
        self._tabla_posicion.pack(fill="both", expand=True)
        self._tabla_posicion.al_doble_clic(lambda _iid: self._abrir_proteccion())
        self._cuaderno.add(self._tab_posicion, text="Posición")

        self._tab_pendientes = ttk.Frame(self._cuaderno, padding=Spacing.SM)
        barra_pend = ttk.Frame(self._tab_pendientes)
        barra_pend.pack(side="bottom", fill="x", pady=(Spacing.SM, 0))
        self._boton_cancelar = ActionButton(barra_pend, "Cancelar orden", lambda: self._llamar("al_cancelar_orden"),
                                            estilo=ButtonStyle.DANGER_OUTLINE)
        self._boton_cancelar.pack(side="left")
        self._tabla_pendientes = DataTable(self._tab_pendientes, _COLUMNAS_PENDIENTES)
        self._tabla_pendientes.pack(fill="both", expand=True)
        self._tabla_pendientes.al_seleccionar(lambda _iid: self._actualizar_botones())
        self._cuaderno.add(self._tab_pendientes, text="Órdenes pendientes")

        tab_historial = ttk.Frame(self._cuaderno, padding=Spacing.SM)
        self._tabla_historial = DataTable(tab_historial, _COLUMNAS_HISTORIAL)
        self._tabla_historial.pack(fill="both", expand=True)
        self._cuaderno.add(tab_historial, text="Historial de órdenes")
        self._actualizar_botones()
        return self._cuaderno

    def vincular_acciones(self, **acciones: Callable) -> None:
        """al_nueva_sesion, al_comenzar, al_reproducir, al_avanzar, al_cambiar_velocidad, al_cambiar_orden,
        al_cambiar_lado, al_porcentaje, al_enviar, al_cerrar_posicion, al_cancelar_orden, al_guardar_proteccion,
        al_terminar, al_elegir_sesion, al_eliminar_sesion."""
        self._acciones = acciones

    def _llamar(self, nombre: str, *argumentos) -> None:
        accion = self._acciones.get(nombre)
        if accion:
            accion(*argumentos)

    # --------------------------------------------- lo que el controlador lee
    def lado(self) -> LadoOrden:
        return LadoOrden(self._lado.get())

    def solicitud(self) -> SolicitudOrden:
        """Lo escrito en el ticket. Lo que no aplica (el límite en una orden a mercado, SL/TP al vender) va vacío."""
        tipo = TipoOrden(self._tipo.obtener() or TipoOrden.MERCADO.value)
        compra = self.lado() == LadoOrden.COMPRA
        return SolicitudOrden(
            lado=self.lado(), tipo=tipo, cantidad=self._cantidad.get(),
            precio_limite=self._limite.get() if tipo == TipoOrden.LIMITE else "",
            stop_loss=self._stop_loss.get() if compra else "",
            take_profit=self._take_profit.get() if compra else "")

    def hay_posicion_elegida(self) -> bool:
        return self._posicion is not None

    def orden_pendiente_elegida(self) -> Optional[int]:
        iid = self._tabla_pendientes.seleccionado()
        return int(iid) if iid in self._pendientes else None

    def velocidad(self) -> Tuple[int, int]:
        """(milisegundos entre avances, velas por avance)."""
        clave = self._velocidad.obtener() or _VELOCIDAD_POR_OMISION
        _k, _t, ms, pasos = next(v for v in _VELOCIDADES if v[0] == clave)
        return ms, pasos

    def pausar_en_eventos(self) -> bool:
        return bool(self._pausar_en_eventos.get())

    @property
    def ocupado(self) -> bool:
        return self._boton_enviar.ocupado

    def confirmar(self, mensaje: str) -> bool:
        return messagebox.askyesno("Confirmar", mensaje, parent=self._padre_aviso())

    def confirmar_orden(self) -> bool:
        s = self.solicitud()
        accion = "la compra" if s.lado == LadoOrden.COMPRA else "la venta"
        como = ("con límite en %s" % s.precio_limite.strip()) if s.tipo == TipoOrden.LIMITE else "al precio de mercado"
        return self.confirmar("¿Confirmas %s de %s %s %s?" % (accion, s.cantidad.strip(), self._ticker, como))

    # ------------------------------------------- lo que el controlador ordena
    def establecer_ocupado(self, ocupado: bool) -> None:
        self._boton_enviar.establecer_ocupado(ocupado)
        self._actualizar_botones()

    def establecer_avanzando(self, avanzando: bool) -> None:
        """Mientras se piden velas, los botones de avanzar esperan (así no se pisan dos avances)."""
        for boton in (self._boton_uno, self._boton_diez):
            boton.configure(state="disabled" if avanzando else "normal")

    def establecer_reproduciendo(self, reproduciendo: bool) -> None:
        self._boton_reproducir.establecer_texto("Pausar" if reproduciendo else "▶ Reproducir")
        self._boton_reproducir.configure(bootstyle=ButtonStyle.PRIMARY if reproduciendo else ButtonStyle.SUCCESS)

    def mostrar_sin_sesion(self) -> None:
        self._sesion.pack_forget()
        self._vacio.pack(fill="both", expand=True)

    def mostrar_estado(self, e: EstadoReplay) -> None:
        if not self._sesion.winfo_ismapped():
            self._vacio.pack_forget()
            self._sesion.pack(fill="both", expand=True)
        s = e.sesion
        self._ticker, self._intervalo, self._moneda = s.ticker, s.intervalo, s.moneda
        self._mostrar_activo(e)
        self._fecha.configure(text="Fecha del replay: %s" % fecha_hora(s.momento_actual))
        self._intervalo_etiqueta.configure(text="Velas de %s" % _INTERVALO_TEXTO.get(s.intervalo, s.intervalo.value))
        self._grafico.establecer_datos(e.datos, s.intervalo)
        avance = (e.revelada / e.total * 100) if e.total else 0
        self._progreso.configure(text="Vela %s de %s" % (unidades(Decimal(e.revelada)), unidades(Decimal(e.total))))
        self._barra.configure(value=avance)
        self._porcentaje.configure(text="%d %%" % round(avance))
        self._mostrar_resumen(e.operar.resumen)
        self.mostrar_patrimonio(e.operar.patrimonio)
        self._mostrar_posiciones(e.operar.posiciones)
        self._mostrar_pendientes(e.operar.pendientes)
        self._mostrar_historial(e.operar.historial)
        self.establecer_avanzando(e.al_final)

    def _mostrar_activo(self, e: EstadoReplay) -> None:
        """Ticker, nombre, precio, variación y cifras del día, con los datos de ESE momento del replay."""
        s, p = e.sesion, e.periodo
        activo = e.operar.resumen.item.activo if e.operar.resumen is not None else None
        self._cabecera_ticker.configure(text=s.ticker)
        self._detalle.configure(text=s.nombre_activo if activo is None else "%s · %s · %s" % (
            s.nombre_activo, TIPO_SINGULAR[activo.tipo], activo.fuente))
        self._precio_actual.configure(text="%s %s" % (precio(e.precio), s.moneda))
        if p is None:
            self._variacion.configure(text="", style="TLabel")
            self._periodo.configure(text="")
            self._datos_dia.configure(text="")
            return
        v = p.cambio_pct
        color = Colors.SUCCESS if v and v > 0 else Colors.DANGER if v and v < 0 else None
        self._variacion.configure(text=porcentaje(v, con_signo=True) if v is not None else "—",
                                  **({"bootstyle": color} if color else {"style": "TLabel"}))
        self._periodo.configure(text="(%s)" % p.periodo)
        partes = ["Máx. %s %s" % (p.periodo, precio(p.maximo)), "Mín. %s %s" % (p.periodo, precio(p.minimo))]
        if p.volumen:        # las divisas y los índices no informan volumen
            partes.append("Vol. %s USD" % compacto(p.volumen))
        self._datos_dia.configure(text="   ·   ".join(partes))

    def mostrar_patrimonio(self, valor: Optional[Decimal]) -> None:
        self._patrimonio.configure(text="—" if valor is None else dinero(valor, self._moneda))

    def mostrar_eventos(self, eventos: List[str]) -> None:
        """La última cosa que pasó en la cuenta durante el avance (una orden ejecutada, un stop-loss...)."""
        self._evento.configure(text=" · ".join(eventos[-2:]))

    def limpiar_eventos(self) -> None:
        self._evento.configure(text="")

    def establecer_cantidad(self, cantidad: Decimal) -> None:
        self._cantidad.set(unidades(cantidad))

    def limpiar_cantidad(self) -> None:
        self._cantidad.set("")

    def mostrar_estimacion(self, e: Optional[Estimacion]) -> None:
        self._est_error.configure(text="")
        if e is None:
            for etiqueta in self._est.values():
                etiqueta.configure(text="—")
            return
        self._est["precio"].configure(text="%s %s" % (precio(e.precio), self._moneda))
        self._est["monto"].configure(text=dinero(e.monto, self._moneda))
        self._est["comision"].configure(text=dinero(e.comision, self._moneda))
        self._est["total"].configure(text=dinero(e.total, self._moneda))
        self._est["saldo"].configure(text=dinero(e.saldo_despues, self._moneda))
        self._est["riesgo"].configure(
            text="—" if e.riesgo is None else dinero(e.riesgo, self._moneda) + (
                "" if e.riesgo_pct is None else " (%s)" % porcentaje(e.riesgo_pct)))
        self._est["ganancia"].configure(
            text="—" if e.ganancia is None else dinero(e.ganancia, self._moneda, con_signo=True))

    def mostrar_error_estimacion(self, texto: str) -> None:
        self.mostrar_estimacion(None)
        self._est_error.configure(text=texto)

    def mostrar_ejecucion(self, e: Ejecucion) -> None:
        self._limpiar_orden()
        self.mostrar_exito("%s ejecutada: %s %s a %s (comisión %s)." % (
            "Compra" if e.lado == LadoOrden.COMPRA else "Venta", unidades(e.cantidad), e.ticker,
            precio(e.precio), dinero(e.comision, self._moneda)))

    def mostrar_pendiente(self, o: Orden) -> None:
        self._limpiar_orden()
        self.mostrar_exito("Orden límite enviada: %s de %s %s a %s. Se ejecutará cuando una vela llegue a ese precio." % (
            "compra" if o.lado == LadoOrden.COMPRA else "venta", unidades(o.cantidad), o.ticker,
            precio(o.precio_limite)))

    # ----------------------------------------------------- ventanas emergentes
    def _padre_aviso(self):
        return self._dialogo if self._dialogo is not None and self._dialogo.esta_viva() else self

    def abrir_nueva_sesion(self, opciones: List[OpcionActivo]) -> None:
        if self._dialogo is not None and self._dialogo.esta_viva():
            return
        self._dialogo = NuevaSesionDialog(self, opciones, al_comenzar=lambda *datos: self._llamar("al_comenzar", *datos))

    def establecer_ocupado_dialogo(self, ocupado: bool) -> None:
        if isinstance(self._dialogo, NuevaSesionDialog) and self._dialogo.esta_viva():
            self._dialogo.establecer_ocupado(ocupado)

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

    def _abrir_proteccion(self) -> None:
        v = self._posicion
        if v is None:
            return
        p = v.posicion
        self._dialogo = EditarProteccionDialog(
            self, p.id_activo, v.ticker,
            "" if p.stop_loss is None else unidades(p.stop_loss),
            "" if p.take_profit is None else unidades(p.take_profit),
            al_guardar=lambda _id, sl, tp: self._llamar("al_guardar_proteccion", sl, tp))

    # --------------------------------------------------------------- interno
    def _opciones(self) -> OpcionesGrafico:
        return OpcionesGrafico(visibles=int(self._velas.obtener()),
                               **{clave: var.get() for clave, var in self._indicadores.items()})

    def _pulsar_opciones(self) -> None:
        self._grafico.establecer_opciones(self._opciones())

    def _mostrar_resumen(self, r: Optional[ResumenOperar]) -> None:
        if r is None:
            return
        a, p = r.item.activo, r.posicion
        self._saldo.configure(text=dinero(r.saldo_disponible, r.moneda))
        if p is None:
            self._tenencia.configure(text="Sin posición")
            self._pnl.configure(text="No tienes %s" % a.ticker, bootstyle="default")
        else:
            self._tenencia.configure(text="%s %s" % (unidades(p.cantidad), a.ticker))
            if r.ganancia is None:
                self._pnl.configure(text="Resultado —", bootstyle="default")
            else:
                color = Colors.DANGER if r.ganancia < 0 else Colors.SUCCESS if r.ganancia > 0 else "default"
                self._pnl.configure(
                    text="Resultado %s (%s)" % (dinero(r.ganancia, r.moneda, con_signo=True),
                                                porcentaje(r.ganancia_pct, con_signo=True)),
                    bootstyle=color)
        texto = "Comisión (%s)" % porcentaje(r.comision_pct)
        if r.deslizamiento_pct > 0:
            texto += " + desliz. %s" % porcentaje(r.deslizamiento_pct)
        self._est_titulos["comision"].configure(text=texto)

    def _mostrar_posiciones(self, posiciones: List[PosicionValorada]) -> None:
        self._posicion = posiciones[0] if posiciones else None
        filas = []
        for v in posiciones:
            p = v.posicion
            niveles = (_niveles(p.stop_loss), _niveles(p.take_profit))
            if v.ganancia is None:
                valores, etiqueta = (unidades(p.cantidad), precio(p.precio_promedio_entrada), "—", "—", "—", "—") + niveles, ""
            else:
                valores = (unidades(p.cantidad), precio(p.precio_promedio_entrada), precio(v.precio_actual),
                           dinero(v.valor, v.moneda), dinero(v.ganancia, v.moneda, con_signo=True),
                           porcentaje(v.ganancia_pct, con_signo=True)) + niveles
                etiqueta = "alza" if v.ganancia > 0 else "baja" if v.ganancia < 0 else ""
            filas.append((str(p.id_activo), valores, etiqueta))
        self._tabla_posicion.establecer_filas(filas)
        self._cuaderno.tab(self._tab_posicion, text="Posición (%d)" % len(posiciones))
        self._actualizar_botones()

    def _mostrar_pendientes(self, ordenes: List[Orden]) -> None:
        self._pendientes = {str(o.id_orden): o for o in ordenes}
        self._tabla_pendientes.establecer_filas([
            (str(o.id_orden),
             (str(o.id_orden), "Compra" if o.lado == LadoOrden.COMPRA else "Venta", _TIPO[o.tipo],
              unidades(o.cantidad), precio(o.precio_limite), _niveles(o.stop_loss), _niveles(o.take_profit)),
             "alza" if o.lado == LadoOrden.COMPRA else "baja")
            for o in ordenes])
        self._cuaderno.tab(self._tab_pendientes, text="Órdenes pendientes (%d)" % len(ordenes))
        self._actualizar_botones()

    def _mostrar_historial(self, ordenes: List[Orden]) -> None:
        self._tabla_historial.establecer_filas([
            (str(o.id_orden),
             (fecha_hora(o.ejecutada_en or o.cancelada_en or o.creada_en),
              "Compra" if o.lado == LadoOrden.COMPRA else "Venta", _TIPO[o.tipo], unidades(o.cantidad),
              "—" if o.precio_promedio is None else precio(o.precio_promedio),
              dinero(o.comision_total, self._moneda), _ESTADO[o.estado], o.motivo_rechazo or ""),
             "alza" if o.lado == LadoOrden.COMPRA else "baja")
            for o in ordenes])

    def _limpiar_orden(self) -> None:
        for variable in (self._cantidad, self._limite, self._stop_loss, self._take_profit):
            variable.set("")

    def _actualizar_lado(self) -> None:
        compra = self.lado() == LadoOrden.COMPRA
        self._boton_enviar.establecer_texto("Enviar orden de compra" if compra else "Enviar orden de venta")
        self._boton_enviar.configure(bootstyle=ButtonStyle.SUCCESS_OUTLINE if compra else ButtonStyle.DANGER_OUTLINE)
        self._est_titulos["total"].configure(text="Total a pagar" if compra else "Recibirás")

    def _actualizar_campos(self) -> None:
        """Muestra solo lo que aplica: el precio límite en las órdenes límite; stop-loss y take-profit al comprar;
        la nota y la ganancia estimada al vender."""
        limite = self._tipo.obtener() == TipoOrden.LIMITE.value
        compra = self.lado() == LadoOrden.COMPRA
        if limite:
            self._marco_tipo.grid_configure(columnspan=1, padx=(0, Spacing.XS))
            self._marco_limite.grid()
        else:
            self._marco_limite.grid_remove()
            self._marco_tipo.grid_configure(columnspan=2, padx=0)
        for bloque in (self._marco_niveles, self._nota_venta):
            bloque.pack_forget()
        if compra:
            self._marco_niveles.pack(fill="x", pady=(Spacing.MD, 0), before=self._tarjeta_resumen)
        else:
            self._nota_venta.pack(anchor="w", pady=(Spacing.MD, 0), before=self._tarjeta_resumen)
        for clave, visible in (("riesgo", compra), ("ganancia", not compra)):
            if visible:
                self._est_titulos[clave].grid()
                self._est[clave].grid()
            else:
                self._est_titulos[clave].grid_remove()
                self._est[clave].grid_remove()
        self._est_titulos["precio"].configure(text="Precio límite" if limite else "Precio de ejecución")

    def _fijar_reparto(self) -> None:
        try:
            alto = self._centro.winfo_height()
            if alto > 1:
                self._centro.sashpos(0, int(alto * _PROPORCION_GRAFICO))
        except Exception:   # la ventana aún no tiene tamaño; el reparto por pesos queda igual
            pass

    def _actualizar_botones(self) -> None:
        libre = not self._boton_enviar.ocupado
        self._boton_cerrar.configure(state="normal" if libre and self._posicion is not None else "disabled")
        self._boton_proteccion.configure(state="normal" if libre and self._posicion is not None else "disabled")
        self._boton_cancelar.configure(
            state="normal" if libre and self._tabla_pendientes.seleccionado() in self._pendientes else "disabled")

    # --------------------------------------------------------- eventos de la UI
    def _pulsar_lado(self) -> None:
        self._actualizar_lado()
        self._actualizar_campos()
        self._llamar("al_cambiar_lado")
        self._llamar("al_cambiar_orden")

    def _pulsar_tipo(self) -> None:
        self._actualizar_campos()
        self._llamar("al_cambiar_orden")
