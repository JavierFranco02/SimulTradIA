"""Resultados de una prueba (el panel de la derecha de «Nueva prueba»): cómo le habría ido a la estrategia en el pasado.

De arriba abajo: un veredicto en una frase, seis cifras, el gráfico (capital contra comprar y mantener, o precio con
las señales) con la caída debajo, las tablas «Riesgo» y «Operaciones» y la lista de operaciones simuladas.
Vista pasiva: BacktestingView le entrega el ResultadoBacktest. El selector del gráfico y el doble clic en una operación
solo cambian cómo se dibuja. Todo va en un marco que se desplaza: el gráfico conserva su alto en cualquier ventana.
"""
import tkinter as tk
from decimal import Decimal
from typing import Callable, Dict, List, Optional, Tuple

import ttkbootstrap as ttk

from simultradia.domain.entities.backtest_entity import ResultadoBacktest
from simultradia.domain.reglas.portafolio import ganancia_pct
from simultradia.iu.backtesting import textos
from simultradia.iu.backtesting.ajuste import ajustar_texto
from simultradia.iu.components import ActionButton, BacktestChart, Card, DataTable, ScrollFrame
from simultradia.iu.formato import dinero, porcentaje, precio
from simultradia.iu.styles import ButtonStyle, Colors, Fonts, Spacing, texto_normal

_CIFRAS = (("capital", "Capital final"), ("rentabilidad", "Rentabilidad"), ("buy_hold", "Comprar y mantener"),
           ("caida", "Caída máxima"), ("operaciones", "Operaciones"), ("aciertos", "Tasa de aciertos"))
_COLUMNAS_METRICAS = (
    ("metrica", "Métrica", 130, "w"),
    ("valor", "Valor", 100, "e"),
)
_COLUMNAS_OPERACIONES = (
    ("numero", "N°", 50, "center"),
    ("entrada", "Entrada", 100, "center"),
    ("salida", "Salida", 100, "center"),
    ("p_entrada", "P. entrada", 100, "e"),
    ("p_salida", "P. salida", 100, "e"),
    ("motivo", "Motivo", 120, "center"),
    ("ganancia", "Ganancia", 120, "e"),
    ("pct", "Gan. %", 80, "e"),
)
_TONO = {"bien": Colors.SUCCESS, "mal": Colors.DANGER, "aviso": Colors.WARNING}
_MODOS = (("capital", "Capital"), ("precio", "Precio y señales"))


def _decimales(valor: float, cantidad: int = 2) -> str:
    return ("%.*f" % (cantidad, valor)).replace(".", ",")


class ResultadosView(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, padding=(Spacing.SM, 0, 0, 0))      # un respiro junto al borde que se arrastra
        self._al_guardar: Optional[Callable[[], None]] = None
        self._cifras: Dict[str, ttk.Label] = {}
        self._resaltada: Optional[int] = None

        barra = ttk.Frame(self)
        barra.pack(side="bottom", fill="x", pady=(Spacing.SM, 0), padx=Spacing.SM)
        self._boton_guardar = ActionButton(barra, "Guardar resultado", self._pulsar_guardar)
        self._boton_guardar.pack(side="right")
        ttk.Label(barra, text="Simulación educativa: el pasado no garantiza el futuro.",
                  font=Fonts.SMALL).pack(side="left")

        self._vacio = ttk.Label(self, text="Aquí aparecerá el resultado.\nArma la estrategia a la izquierda y pulsa "
                                           "«Ejecutar backtest», o abre una prueba de «Mis pruebas».",
                                font=Fonts.SUBTITLE, justify="center", wraplength=420)
        self._vacio.pack(expand=True)
        self._marco = ScrollFrame(self, ancho=900, padding=Spacing.MD)       # se muestra cuando hay un resultado
        c = self._marco.cuerpo

        self._encabezado = ttk.Label(c, text="", font=Fonts.SUBTITLE)
        self._encabezado.pack(anchor="w")
        self._reglas = ttk.Label(c, text="", font=Fonts.SMALL, justify="left", wraplength=900)
        self._reglas.pack(anchor="w", pady=(Spacing.XS, Spacing.SM))
        ajustar_texto(c, self._reglas, margen=40)

        veredicto = Card(c)
        veredicto.pack(fill="x", pady=(0, Spacing.MD))
        self._titulo = ttk.Label(veredicto.cuerpo, text="", font=Fonts.HEADING)
        self._titulo.pack(anchor="w")
        self._detalle = ttk.Label(veredicto.cuerpo, text="", font=Fonts.BODY, justify="left", wraplength=900)
        self._detalle.pack(anchor="w", pady=(Spacing.XS, 0))
        ajustar_texto(veredicto.cuerpo, self._detalle)

        franja = ttk.Frame(c)
        franja.pack(fill="x", pady=(0, Spacing.MD))
        for posicion, (clave, titulo) in enumerate(_CIFRAS):
            fila, columna = divmod(posicion, 3)          # tres cifras por fila: el panel es angosto
            franja.columnconfigure(columna, weight=1, uniform="cifra")
            bloque = ttk.Frame(franja)
            bloque.grid(row=fila, column=columna, sticky="w", padx=(0, Spacing.MD), pady=(0, Spacing.SM))
            ttk.Label(bloque, text=titulo.upper(), font=Fonts.SMALL).pack(anchor="w")
            etiqueta = ttk.Label(bloque, text="—", font=Fonts.VALUE)
            etiqueta.pack(anchor="w")
            self._cifras[clave] = etiqueta

        selector = ttk.Frame(c)
        selector.pack(fill="x")
        self._modo = tk.StringVar(master=self, value="capital")
        for clave, texto in _MODOS:
            boton = ttk.Radiobutton(selector, text=texto, value=clave, variable=self._modo,
                                    command=self._pulsar_modo, bootstyle=ButtonStyle.TOGGLE)
            boton.pack(side="left", padx=(0, Spacing.XS))
            texto_normal(boton)
        self._leyenda = ttk.Label(selector, text="", font=Fonts.SMALL)
        self._leyenda.pack(side="left", padx=(Spacing.SM, 0))
        self._grafico = BacktestChart(c, alto=360)
        self._grafico.pack(fill="x", pady=(Spacing.SM, 0))

        tablas = ttk.Frame(c)
        tablas.pack(fill="x", pady=(Spacing.MD, 0))
        tablas.columnconfigure(0, weight=1, uniform="tabla")
        tablas.columnconfigure(1, weight=1, uniform="tabla")
        izquierda = ttk.Frame(tablas)
        izquierda.grid(row=0, column=0, sticky="nsew", padx=(0, Spacing.SM))
        ttk.Label(izquierda, text="Riesgo", font=Fonts.VALUE).pack(anchor="w", pady=(0, Spacing.XS))
        self._tabla_riesgo = DataTable(izquierda, _COLUMNAS_METRICAS, alto=4)
        self._tabla_riesgo.pack(fill="x")
        nota = ttk.Label(izquierda, font=Fonts.SMALL, justify="left", wraplength=240,
                         text="La volatilidad y el Sharpe necesitan 20 días con datos; antes salen «—».")
        nota.pack(anchor="w", pady=(Spacing.XS, 0))
        ajustar_texto(izquierda, nota, margen=8)
        derecha = ttk.Frame(tablas)
        derecha.grid(row=0, column=1, sticky="nsew")
        ttk.Label(derecha, text="Operaciones", font=Fonts.VALUE).pack(anchor="w", pady=(0, Spacing.XS))
        self._tabla_estadisticas = DataTable(derecha, _COLUMNAS_METRICAS, alto=6)
        self._tabla_estadisticas.pack(fill="x")

        ttk.Label(c, text="Operaciones simuladas", font=Fonts.VALUE).pack(anchor="w", pady=(Spacing.MD, Spacing.XS))
        self._tabla_operaciones = DataTable(c, _COLUMNAS_OPERACIONES, alto=6)
        self._tabla_operaciones.pack(fill="x")
        self._tabla_operaciones.al_doble_clic(self._pulsar_operacion)
        ttk.Label(c, text="Doble clic en una operación para marcarla en el gráfico (otra vez, para quitar la marca).",
                  font=Fonts.SMALL).pack(anchor="w", pady=(Spacing.XS, 0))
        self._boton_guardar.configure(state="disabled")

    def vincular_acciones(self, al_guardar: Callable[[], None]) -> None:
        self._al_guardar = al_guardar

    # ------------------------------------------- lo que la vista principal ordena
    def mostrar(self, r: ResultadoBacktest) -> None:
        self._vacio.pack_forget()
        self._marco.pack(fill="both", expand=True)
        self._boton_guardar.configure(state="normal")
        self._encabezado.configure(text=textos.encabezado(r))
        self._reglas.configure(text=textos.describir_reglas(r.reglas, r.ticker))
        titulo, tono, detalle = textos.veredicto(r)
        self._titulo.configure(text=titulo, bootstyle=_TONO[tono])
        self._detalle.configure(text=detalle)

        e = r.estadisticas
        self._pintar("capital", dinero(r.capital_final, r.moneda), None)
        self._pintar("rentabilidad", porcentaje(r.rentabilidad_pct, con_signo=True), r.rentabilidad_pct)
        self._pintar("buy_hold", porcentaje(r.buy_hold_pct, con_signo=True), r.buy_hold_pct)
        self._pintar("caida", porcentaje(Decimal(str(round(r.caida_maxima, 2)))), Decimal(str(r.caida_maxima)))
        self._pintar("operaciones", str(e.total), None)
        self._pintar("aciertos", "—" if e.tasa_aciertos is None else porcentaje(e.tasa_aciertos), None)

        self._tabla_riesgo.establecer_filas([(clave, (nombre, valor), "")
                                             for clave, nombre, valor in self._metricas_riesgo(r)])
        self._tabla_estadisticas.establecer_filas([(clave, (nombre, valor), "")
                                                   for clave, nombre, valor in self._metricas_operaciones(r)])
        self._tabla_operaciones.establecer_filas([
            (str(n),
             (str(n + 1), textos.fecha(o.operacion.abierta_en), textos.fecha(o.operacion.cerrada_en),
              precio(o.operacion.precio_entrada), precio(o.operacion.precio_salida), textos.motivo(o.motivo),
              dinero(o.operacion.ganancia_realizada, r.moneda, con_signo=True),
              porcentaje(ganancia_pct(o.operacion), con_signo=True)),
             "alza" if o.operacion.ganancia_realizada > 0 else "baja" if o.operacion.ganancia_realizada < 0 else "")
            for n, o in enumerate(r.operaciones)])
        self._resaltada = None
        self._modo.set("capital")
        self._pulsar_modo()
        self._grafico.establecer_resultado(r)

    # --------------------------------------------------------------- interno
    def _pintar(self, clave: str, texto: str, signo: Optional[Decimal]) -> None:
        """Verde si es positivo, rojo si es negativo, color normal si no aplica o es cero."""
        color = Colors.SUCCESS if signo is not None and signo > 0 else (
            Colors.DANGER if signo is not None and signo < 0 else None)
        self._cifras[clave].configure(text=texto, **({"bootstyle": color} if color else {"style": "TLabel"}))

    @staticmethod
    def _metricas_riesgo(r: ResultadoBacktest) -> List[Tuple[str, str, str]]:
        return [
            ("caida", "Caída máxima", porcentaje(Decimal(str(round(r.caida_maxima, 2))))),
            ("volatilidad", "Volatilidad anual",
             "—" if r.volatilidad_anual is None else porcentaje(Decimal(str(round(r.volatilidad_anual, 2))))),
            ("sharpe", "Ratio de Sharpe", "—" if r.sharpe is None else _decimales(r.sharpe)),
            ("invertido", "Tiempo invertido", porcentaje(Decimal(str(round(r.tiempo_invertido_pct, 1))))),
        ]

    @staticmethod
    def _metricas_operaciones(r: ResultadoBacktest) -> List[Tuple[str, str, str]]:
        e = r.estadisticas

        def con_signo(valor: Optional[Decimal]) -> str:
            return "—" if valor is None else dinero(valor, "", con_signo=True).strip()

        return [
            ("factor", "Factor de beneficio", "—" if e.factor_beneficio is None else _decimales(float(e.factor_beneficio))),
            ("media", "Ganancia / pérdida media", "%s / %s" % (con_signo(e.ganancia_media), con_signo(e.perdida_media))),
            ("extremos", "Mejor / peor", "—" if e.mejor is None else "%s / %s" % (con_signo(e.mejor), con_signo(e.peor))),
            ("duracion", "Duración media",
             "—" if r.duracion_media_dias is None else "%s días" % _decimales(r.duracion_media_dias, 0)),
            ("comisiones", "Comisiones pagadas", dinero(e.comisiones, r.moneda)),
            ("por_operacion", "Por operación (media)", con_signo(e.por_operacion)),
        ]

    # --------------------------------------------------------- eventos de la UI
    def _pulsar_modo(self) -> None:
        self._grafico.establecer_modo(self._modo.get())
        self._leyenda.configure(text="▲ compra · ▼ venta" if self._modo.get() == "precio"
                                else "Gris punteado: comprar y mantener")

    def _pulsar_operacion(self, iid: str) -> None:
        numero = int(iid)
        self._resaltada = None if numero == self._resaltada else numero
        self._grafico.resaltar(self._resaltada)

    def _pulsar_guardar(self) -> None:
        if self._al_guardar:
            self._al_guardar()
