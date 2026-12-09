"""Resultados de una prueba (el panel de la derecha de «Nueva prueba»): cómo le habría ido a la estrategia en el pasado.

De arriba abajo: la cabecera (activo, periodo y reglas usadas), un veredicto corto frente a comprar y mantener (la
«referencia») con dos barras de ganancia, una franja de cifras con la referencia debajo de cada una, el gráfico
(capital contra comprar y mantener, o precio con las señales) con la caída debajo, la lista de operaciones simuladas
(va junto al gráfico porque el doble clic marca la operación en él) y, al final, las tablas «Riesgo» y «Operaciones».
Vista pasiva: BacktestingView le entrega el ResultadoBacktest. Todo va en un marco que se desplaza.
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
from simultradia.iu.styles import ButtonStyle, Colors, Fonts, Palette, Spacing, texto_normal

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
_ANCHO_ROTULO_REGLAS = 150     # lo que ocupa «PROTECCIÓN» + su separación, para calcular el ancho del texto
_ANCHO_BARRA = 260             # las barras de ganancia tienen ancho fijo: no hay que recorrer la pantalla para leerlas
_ALTO_BARRA = 8
_LINEA_VACIA = "\u00a0"           # un espacio que no se pierde: la línea de referencia en blanco igual ocupa su alto
_COLUMNAS_FRANJA = 3           # tres cifras arriba (las que se comparan) y dos abajo (solo de la estrategia)
# (clave, rótulo, ¿lleva la referencia debajo?): operaciones y aciertos solo existen en la estrategia
_CIFRAS = (("capital", "Capital final", True), ("rentabilidad", "Rentabilidad", True),
           ("caida", "Caída máxima", True), ("operaciones", "Operaciones", False),
           ("aciertos", "Tasa de aciertos", False))


def _decimales(valor: float, cantidad: int = 2) -> str:
    return ("%.*f" % (cantidad, valor)).replace(".", ",")


class ResultadosView(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, padding=(Spacing.SM, 0, 0, 0))      # un respiro junto al borde que se arrastra
        self._al_guardar: Optional[Callable[[], None]] = None
        self._cifras: Dict[str, ttk.Label] = {}
        self._referencias: Dict[str, ttk.Label] = {}
        self._reglas: Dict[str, ttk.Label] = {}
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

        # --- cabecera: activo a la izquierda, periodo a la derecha
        cabecera = ttk.Frame(c)
        cabecera.pack(fill="x")
        izquierda = ttk.Frame(cabecera)
        izquierda.pack(side="left")
        self._ticker = ttk.Label(izquierda, text="", font=Fonts.HEADING)
        self._ticker.pack(anchor="w")
        self._nombre = ttk.Label(izquierda, text="", font=Fonts.SUBTITLE)
        self._nombre.pack(anchor="w")
        derecha = ttk.Frame(cabecera)
        derecha.pack(side="right")
        self._fechas = ttk.Label(derecha, text="", font=Fonts.VALUE)
        self._fechas.pack(anchor="e")
        self._periodo = ttk.Label(derecha, text="", font=Fonts.SMALL)
        self._periodo.pack(anchor="e")

        # --- reglas que se usaron
        reglas = Card(c)
        reglas.pack(fill="x", pady=(Spacing.SM, Spacing.MD))
        reglas.cuerpo.columnconfigure(1, weight=1)
        for fila, (clave, rotulo) in enumerate((("compra", "Compra"), ("venta", "Venta"),
                                                ("proteccion", "Protección"))):
            ttk.Label(reglas.cuerpo, text=rotulo.upper(), font=Fonts.SMALL).grid(
                row=fila, column=0, sticky="nw", padx=(0, Spacing.LG), pady=2)
            linea = ttk.Label(reglas.cuerpo, text="", font=Fonts.BODY, justify="left", wraplength=700)
            linea.grid(row=fila, column=1, sticky="w", pady=2)
            self._reglas[clave] = linea
        reglas.cuerpo.bind("<Configure>", self._ajustar_reglas, add="+")

        # --- veredicto: título corto, una frase de contexto y las barras
        veredicto = Card(c)
        veredicto.pack(fill="x", pady=(0, Spacing.MD))
        self._titulo = ttk.Label(veredicto.cuerpo, text="", font=Fonts.HEADING)
        self._titulo.pack(anchor="w")
        self._detalle = ttk.Label(veredicto.cuerpo, text="", font=Fonts.BODY, justify="left", wraplength=900)
        self._detalle.pack(anchor="w", pady=(Spacing.XS, 0))
        ajustar_texto(veredicto.cuerpo, self._detalle)
        self._barras = ttk.Frame(veredicto.cuerpo)
        self._lienzos: Dict[str, tk.Canvas] = {}
        self._valores_barra: Dict[str, ttk.Label] = {}
        for fila, (clave, rotulo) in enumerate((("estrategia", "Tu estrategia"), ("referencia", "Comprar y mantener"))):
            ttk.Label(self._barras, text=rotulo, font=Fonts.BODY, width=20).grid(row=fila, column=0, sticky="w", pady=3)
            lienzo = tk.Canvas(self._barras, width=_ANCHO_BARRA, height=_ALTO_BARRA, background=Palette.FONDO,
                               highlightthickness=0)
            lienzo.grid(row=fila, column=1, padx=(Spacing.MD, 0), pady=3)
            self._lienzos[clave] = lienzo
            valor_barra = ttk.Label(self._barras, text="", font=Fonts.BODY)
            valor_barra.grid(row=fila, column=2, sticky="w", padx=(Spacing.SM, 0))
            self._valores_barra[clave] = valor_barra
        self._aviso = ttk.Label(veredicto.cuerpo, text="", font=Fonts.SMALL, bootstyle=Colors.WARNING)

        # --- franja de cifras: lo tuyo en grande y, debajo, lo que dio comprar y mantener
        self._crear_franja(c)

        # --- gráfico
        selector = ttk.Frame(c)
        selector.pack(fill="x")
        self._modo = tk.StringVar(master=self, value="capital")
        for clave, texto in _MODOS:
            boton = ttk.Radiobutton(selector, text=texto, value=clave, variable=self._modo,
                                    command=self._pulsar_modo, bootstyle=ButtonStyle.TOGGLE)
            boton.pack(side="left", padx=(0, Spacing.XS))
            texto_normal(boton)
        self._grafico = BacktestChart(c, alto=360)
        self._grafico.pack(fill="x", pady=(Spacing.SM, 0))

        # --- operaciones simuladas: junto al gráfico, porque el doble clic marca la operación en él
        ttk.Label(c, text="Operaciones simuladas", font=Fonts.VALUE).pack(anchor="w", pady=(Spacing.MD, Spacing.XS))
        self._tabla_operaciones = DataTable(c, _COLUMNAS_OPERACIONES, alto=6)
        self._tabla_operaciones.pack(fill="x")
        self._tabla_operaciones.al_doble_clic(self._pulsar_operacion)
        ttk.Label(c, text="Doble clic en una operación para marcarla en el gráfico (otra vez, para quitar la marca).",
                  font=Fonts.SMALL).pack(anchor="w", pady=(Spacing.XS, 0))

        # --- tablas de resumen, al final
        tablas = ttk.Frame(c)
        tablas.pack(fill="x", pady=(Spacing.MD, 0))
        tablas.columnconfigure(0, weight=1, uniform="tabla")
        tablas.columnconfigure(1, weight=1, uniform="tabla")
        izquierda_tablas = ttk.Frame(tablas)
        izquierda_tablas.grid(row=0, column=0, sticky="nsew", padx=(0, Spacing.SM))
        ttk.Label(izquierda_tablas, text="Riesgo", font=Fonts.VALUE).pack(anchor="w", pady=(0, Spacing.XS))
        self._tabla_riesgo = DataTable(izquierda_tablas, _COLUMNAS_METRICAS, alto=4)
        self._tabla_riesgo.pack(fill="x")
        nota = ttk.Label(izquierda_tablas, font=Fonts.SMALL, justify="left", wraplength=240,
                         text="La volatilidad y el Sharpe necesitan 20 días con datos; antes salen «—».")
        nota.pack(anchor="w", pady=(Spacing.XS, 0))
        ajustar_texto(izquierda_tablas, nota, margen=8)
        derecha_tablas = ttk.Frame(tablas)
        derecha_tablas.grid(row=0, column=1, sticky="nsew")
        ttk.Label(derecha_tablas, text="Operaciones", font=Fonts.VALUE).pack(anchor="w", pady=(0, Spacing.XS))
        self._tabla_estadisticas = DataTable(derecha_tablas, _COLUMNAS_METRICAS, alto=6)
        self._tabla_estadisticas.pack(fill="x")
        self._boton_guardar.configure(state="disabled")

    def _crear_franja(self, padre) -> None:
        """Cinco tarjetitas de resumen en dos filas: 3 arriba (rótulo, número y la referencia en letra chica) y 2 abajo.
        Cada cifra es su propia tarjeta; el contenedor no lleva borde."""
        marco = ttk.Frame(padre)
        marco.pack(fill="x", pady=(0, Spacing.MD))
        for columna in range(_COLUMNAS_FRANJA):
            marco.columnconfigure(columna, weight=1, uniform="cifra")
        for posicion, (clave, rotulo, con_referencia) in enumerate(_CIFRAS):
            fila, columna = divmod(posicion, _COLUMNAS_FRANJA)
            tarjeta = Card(marco)
            tarjeta.grid(row=fila, column=columna, sticky="nsew",
                         padx=(0 if columna == 0 else Spacing.SM, 0), pady=(Spacing.SM if fila else 0, 0))
            ttk.Label(tarjeta.cuerpo, text=rotulo.upper(), font=Fonts.SMALL).pack(anchor="w")
            valor = ttk.Label(tarjeta.cuerpo, text="—", font=Fonts.VALUE)
            valor.pack(anchor="w")
            self._cifras[clave] = valor
            # Todas las tarjetas llevan la línea de abajo; las que no tienen referencia la dejan en blanco para que
            # midan lo mismo que las demás.
            referencia = ttk.Label(tarjeta.cuerpo, text=_LINEA_VACIA, font=Fonts.SMALL, justify="left")
            referencia.pack(anchor="w", pady=(Spacing.XS, 0))
            if con_referencia:
                self._referencias[clave] = referencia
        marco.bind("<Configure>", self._ajustar_referencias, add="+")

    def _ajustar_referencias(self, evento) -> None:
        """Con la ventana angosta, «Comprar y mantener: …» pasa a dos líneas en vez de cortarse."""
        ancho = max(evento.width // _COLUMNAS_FRANJA - 2 * Spacing.MD - Spacing.SM, 80)
        for referencia in self._referencias.values():
            referencia.configure(wraplength=ancho)

    @staticmethod
    def _dibujar_barra(lienzo: tk.Canvas, fraccion: float, color: str) -> None:
        lienzo.delete("all")
        lienzo.create_rectangle(0, 0, _ANCHO_BARRA, _ALTO_BARRA, fill=Palette.GRILLA, outline="")
        if fraccion > 0:
            lienzo.create_rectangle(0, 0, _ANCHO_BARRA * fraccion, _ALTO_BARRA, fill=color, outline="")

    def _mostrar_veredicto(self, r: ResultadoBacktest) -> None:
        titulo, tono, detalle = textos.veredicto(r)
        self._titulo.configure(text=titulo, bootstyle=_TONO[tono])
        self._detalle.configure(text=detalle)
        for bloque in (self._barras, self._aviso):          # se vuelven a poner en orden: barras y luego aviso
            bloque.pack_forget()
        if r.operaciones:
            ganancia = r.capital_final - r.capital_inicial
            ganancia_bh = r.buy_hold_final - r.capital_inicial
            mayor = max(abs(ganancia), abs(ganancia_bh))
            color = Palette.ALZA if ganancia > 0 else Palette.BAJA if ganancia < 0 else Palette.TEXTO
            self._dibujar_barra(self._lienzos["estrategia"], float(abs(ganancia) / mayor) if mayor else 0.0, color)
            self._dibujar_barra(self._lienzos["referencia"], float(abs(ganancia_bh) / mayor) if mayor else 0.0,
                                Palette.TEXTO)
            estilo = ({"bootstyle": Colors.SUCCESS} if ganancia > 0 else
                      {"bootstyle": Colors.DANGER} if ganancia < 0 else {"style": "TLabel"})
            self._valores_barra["estrategia"].configure(text=dinero(ganancia, r.moneda, con_signo=True), **estilo)
            self._valores_barra["referencia"].configure(text=dinero(ganancia_bh, r.moneda, con_signo=True),
                                                        style="TLabel")
            self._barras.pack(anchor="w", pady=(Spacing.SM, 0))
        aviso = textos.aviso_pocas_operaciones(r)
        if aviso:
            self._aviso.configure(text=aviso)
            self._aviso.pack(anchor="w", pady=(Spacing.XS, 0))

    def _ajustar_reglas(self, evento) -> None:
        ancho = max(evento.width - _ANCHO_ROTULO_REGLAS, 200)
        for linea in self._reglas.values():
            linea.configure(wraplength=ancho)

    def vincular_acciones(self, al_guardar: Callable[[], None]) -> None:
        self._al_guardar = al_guardar

    # ------------------------------------------- lo que la vista principal ordena
    def mostrar(self, r: ResultadoBacktest) -> None:
        self._vacio.pack_forget()
        self._marco.pack(fill="both", expand=True)
        self._boton_guardar.configure(state="normal")
        self._ticker.configure(text=r.ticker)
        self._nombre.configure(text=textos.nombre_y_tipo(r))
        self._fechas.configure(text=textos.rango_periodo(r))
        self._periodo.configure(text=textos.detalle_periodo(r))
        compra, venta, proteccion = textos.lineas_reglas(r.reglas)
        self._reglas["compra"].configure(text=compra)
        self._reglas["venta"].configure(text=venta)
        self._reglas["proteccion"].configure(text=proteccion)
        self._mostrar_veredicto(r)

        e = r.estadisticas
        self._pintar("capital", dinero(r.capital_final, r.moneda), None)
        self._pintar("rentabilidad", porcentaje(r.rentabilidad_pct, con_signo=True), r.rentabilidad_pct)
        self._pintar("caida", porcentaje(Decimal(str(round(r.caida_maxima, 2)))), Decimal(str(r.caida_maxima)))
        self._pintar("operaciones", str(e.total), None)
        self._pintar("aciertos", "—" if e.tasa_aciertos is None else porcentaje(e.tasa_aciertos), None)
        self._referencias["capital"].configure(text="Comprar y mantener: %s" % dinero(r.buy_hold_final, r.moneda))
        self._referencias["rentabilidad"].configure(
            text="Comprar y mantener: %s" % porcentaje(r.buy_hold_pct, con_signo=True))
        self._referencias["caida"].configure(
            text="Comprar y mantener: %s" % porcentaje(Decimal(str(round(r.caida_maxima_buy_hold, 2)))))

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

    def _pulsar_operacion(self, iid: str) -> None:
        numero = int(iid)
        self._resaltada = None if numero == self._resaltada else numero
        self._grafico.resaltar(self._resaltada)

    def _pulsar_guardar(self) -> None:
        if self._al_guardar:
            self._al_guardar()
