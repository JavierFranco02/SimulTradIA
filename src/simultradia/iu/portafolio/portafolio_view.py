"""Portafolio: cómo le va a la cuenta simulada. Tres pestañas:

  - Resumen: siete tarjetas, una por cifra (patrimonio, últimas 24 h, rentabilidad, saldo, en posiciones, P&L no
    realizado y realizado); debajo, a la izquierda, «Evolución del patrimonio» (curva y caída desde el máximo; selector
    1 día / 1 sem / 1 mes / Todo), todo dentro de una tarjeta, y, a la derecha, otra tarjeta con las tablas «Riesgo» y «Operaciones»; abajo, la distribución del
    patrimonio por activo (anillo + barras, los más grandes y «Otros») y el rendimiento por periodo. Todo en un marco que se desplaza.
  - Por activo: mejor y peor activo, cuántos se operaron y cuántos tienen posición abierta, y una fila por activo.
  - Operaciones cerradas: filtros (activo, resultado, fechas), cifras de lo filtrado y cada venta con su duración,
    motivo, comisiones y ganancia (de la más nueva a la más vieja).

Las posiciones abiertas y las órdenes viven en Operar; aquí solo se mide cómo va todo.
Vista pasiva: PortafolioController le entrega el resumen. El selector de rango y los filtros solo cambian cómo se dibuja.
"""
import tkinter as tk
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

import ttkbootstrap as ttk

from simultradia.analisis.metricas import DIAS_MINIMOS
from simultradia.iu.base.panel_view import PanelView
from simultradia.iu.components import (
    ActionButton, Card, DataTable, DateField, EquityChart, FigureView, ScrollFrame, SelectField)
from simultradia.iu.components.distribution_render import dibujar_distribucion
from simultradia.iu.formato import dinero, duracion, fecha_hora, porcentaje, precio, unidades
from simultradia.iu.portafolio import textos
from simultradia.iu.styles import ButtonStyle, Colors, Fonts, Palette, Spacing, texto_normal
from simultradia.services.portafolio_service import ResumenPortafolio

_RANGOS = (("1 día", 24), ("1 sem", 168), ("1 mes", 720), ("Todo", None))     # texto del botón -> horas a mostrar
_RANGO_INICIAL = "1 día"
_ALTO_GRAFICO = 330
_ALTO_DISTRIBUCION = 230
_MENSAJE_SIN_HISTORIAL = "Aún no hay historial del patrimonio.\nDeja correr el worker unos minutos."
_ACTIVOS_VISIBLES = 5       # activos que salen uno por uno en la distribución; el resto se junta en «Otros»
_COLORES_ACTIVOS = (Palette.EMA, Palette.SMA, Palette.BOLLINGER, Palette.RSI, Palette.CALMA)
_TODOS = "todos"
_CIFRAS = (("patrimonio", "Patrimonio"), ("dia", "Últimas 24 h"), ("rentabilidad", "Rentabilidad"),
           ("saldo", "Saldo disponible"), ("posiciones", "En posiciones"), ("no_realizado", "P&L no realizado"),
           ("realizado", "P&L realizado"))
_CIFRAS_ACTIVO = (("mejor", "Mejor activo"), ("peor", "Peor activo"), ("operados", "Activos operados"),
                  ("abiertos", "Con posición abierta"))
_CIFRAS_OPERACIONES = (("total", "Total realizado"), ("mejor", "Mejor"), ("peor", "Peor"),
                       ("duracion", "Duración media"), ("comisiones", "Comisiones"))
_COLUMNAS_METRICAS = (
    ("metrica", "Métrica", 190, "w"),
    ("valor", "Valor", 170, "e"),
)
_COLUMNAS_PERIODOS = (
    ("periodo", "Periodo", 130, "w"),
    ("ganancia", "Ganancia", 130, "e"),
    ("pct", "%", 90, "e"),
)
_COLUMNAS_ACTIVOS = (
    ("activo", "Activo", 120, "w"),
    ("operaciones", "Operaciones", 100, "center"),
    ("aciertos", "Aciertos", 100, "center"),
    ("realizado", "P&L realizado", 130, "e"),
    ("no_realizado", "P&L no realizado", 140, "e"),
    ("comisiones", "Comisiones", 110, "e"),
    ("peso", "Peso", 80, "e"),
)
_COLUMNAS_OPERACIONES = (
    ("cerrada", "Cerrada", 130, "center"),
    ("activo", "Activo", 110, "w"),
    ("duracion", "Duración", 80, "center"),
    ("cantidad", "Cantidad", 100, "e"),
    ("entrada", "Entrada", 100, "e"),
    ("salida", "Salida", 100, "e"),
    ("motivo", "Motivo", 90, "center"),
    ("comisiones", "Comisiones", 100, "e"),
    ("ganancia", "Ganancia", 120, "e"),
    ("pct", "Gan. %", 80, "e"),
)


def _decimales(valor: float, cantidad: int = 2) -> str:
    return ("%.*f" % (cantidad, valor)).replace(".", ",")


def _etiqueta(valor: Optional[Decimal]) -> str:
    """Color de la fila de una tabla según el signo de lo que se ganó."""
    return "alza" if valor is not None and valor > 0 else "baja" if valor is not None and valor < 0 else ""


class PortafolioView(PanelView):
    def __init__(self, parent):
        super().__init__(parent, padding=Spacing.MD)
        self._moneda = "USD"
        self._ultima_distribucion = None    # lo último que se dibujó: si no cambió, no se redibuja
        self._redibujo_pendiente = False
        self._operaciones: list = []        # todas las operaciones cerradas; los filtros deciden cuáles se ven
        ttk.Label(self, text="Portafolio", font=Fonts.HEADING).pack(anchor="w", pady=(0, Spacing.SM))

        self._cuaderno = ttk.Notebook(self)
        self._cuaderno.pack(fill="both", expand=True)
        self._pestana_resumen = ttk.Frame(self._cuaderno, padding=Spacing.SM)
        self._pestana_activos = ttk.Frame(self._cuaderno, padding=Spacing.SM)
        self._pestana_operaciones = ttk.Frame(self._cuaderno, padding=Spacing.SM)
        self._cuaderno.add(self._pestana_resumen, text="Resumen")
        self._cuaderno.add(self._pestana_activos, text="Por activo")
        self._cuaderno.add(self._pestana_operaciones, text="Operaciones cerradas")
        self._armar_resumen(self._pestana_resumen)
        self._armar_por_activo(self._pestana_activos)
        self._armar_operaciones(self._pestana_operaciones)

    # ------------------------------------------------------------- armado
    @staticmethod
    def _franja(padre, cifras) -> Tuple[Dict[str, ttk.Label], Dict[str, ttk.Label]]:
        """Una fila de tarjetas, una por cifra: rótulo pequeño, valor y una línea de apoyo. Devuelve (valores, apoyos)."""
        fila = ttk.Frame(padre)
        fila.pack(fill="x", pady=(0, Spacing.MD))
        valores: Dict[str, ttk.Label] = {}
        apoyos: Dict[str, ttk.Label] = {}
        for columna, (clave, titulo) in enumerate(cifras):
            fila.columnconfigure(columna, weight=1, uniform="cifra")
            tarjeta = Card(fila, padding=Spacing.SM)
            tarjeta.grid(row=0, column=columna, sticky="nsew", padx=(0 if columna == 0 else Spacing.SM, 0))
            ttk.Label(tarjeta.cuerpo, text=titulo.upper(), font=Fonts.SMALL).pack(anchor="w")
            valores[clave] = ttk.Label(tarjeta.cuerpo, text="—", font=Fonts.VALUE)
            valores[clave].pack(anchor="w")
            apoyos[clave] = ttk.Label(tarjeta.cuerpo, text="", font=Fonts.SMALL)
            apoyos[clave].pack(anchor="w")
        return valores, apoyos

    def _armar_resumen(self, padre) -> None:
        marco = ScrollFrame(padre, ancho=900, padding=0)
        marco.pack(fill="both", expand=True)
        c = marco.cuerpo
        self._cifras, self._apoyos = self._franja(c, _CIFRAS)

        cuerpo = ttk.Frame(c)
        cuerpo.pack(fill="x")
        # Derecha: una tarjeta con las dos tablas apiladas (cada una con su título), de tamaño fijo.
        tarjeta_tablas = Card(cuerpo)
        tarjeta_tablas.pack(side="right", fill="y", padx=(Spacing.MD, 0))
        derecha = tarjeta_tablas.cuerpo
        ttk.Label(derecha, text="Riesgo", font=Fonts.VALUE).pack(anchor="w", pady=(0, Spacing.XS))
        self._tabla_riesgo = DataTable(derecha, _COLUMNAS_METRICAS, alto=5)
        self._tabla_riesgo.pack(fill="x")
        ttk.Label(derecha, font=Fonts.SMALL, justify="left", wraplength=340,
                  text="La volatilidad y el Sharpe necesitan %d días de historial; antes salen «—»." % DIAS_MINIMOS
                  ).pack(anchor="w", pady=(Spacing.XS, 0))
        ttk.Label(derecha, text="Operaciones", font=Fonts.VALUE).pack(anchor="w", pady=(Spacing.MD, Spacing.XS))
        self._tabla_estadisticas = DataTable(derecha, _COLUMNAS_METRICAS, alto=9)
        self._tabla_estadisticas.pack(fill="x")

        tarjeta_grafico = Card(cuerpo)       # el título, el selector de rango y la curva van en la misma tarjeta
        tarjeta_grafico.pack(side="left", fill="both", expand=True)
        izquierda = tarjeta_grafico.cuerpo
        barra = ttk.Frame(izquierda)
        barra.pack(fill="x")
        ttk.Label(barra, text="Evolución del patrimonio", font=Fonts.VALUE).pack(side="left")
        self._rango = tk.StringVar(master=self, value=_RANGO_INICIAL)
        for texto, _horas in reversed(_RANGOS):
            boton = ttk.Radiobutton(barra, text=texto, value=texto, variable=self._rango,
                                    command=self._pulsar_rango, bootstyle=ButtonStyle.TOGGLE)
            boton.pack(side="right", padx=(Spacing.XS, 0))
            texto_normal(boton)
        self._grafico = EquityChart(izquierda, mensaje_vacio=_MENSAJE_SIN_HISTORIAL,
                                    horas=dict(_RANGOS)[_RANGO_INICIAL])
        self._grafico.pack(fill="both", expand=True, pady=(Spacing.SM, 0))
        self._grafico.pack_propagate(False)                  # el lienzo se ajusta a este tamaño, no al revés
        self._grafico.configure(height=_ALTO_GRAFICO)

        abajo = ttk.Frame(c)
        abajo.pack(fill="x", pady=(Spacing.MD, 0))
        abajo.columnconfigure(0, weight=3)      # la distribución necesita más ancho (anillo + lista)
        abajo.columnconfigure(1, weight=2)
        tarjeta = Card(abajo)
        tarjeta.grid(row=0, column=0, sticky="nsew", padx=(0, Spacing.SM))
        ttk.Label(tarjeta.cuerpo, text="Distribución del patrimonio", font=Fonts.VALUE).pack(
            anchor="w", pady=(0, Spacing.SM))
        self._distribucion = FigureView(tarjeta.cuerpo, dibujar_distribucion, alto=_ALTO_DISTRIBUCION)
        self._distribucion.pack(fill="x")
        self._distribucion.bind("<Configure>", self._al_redimensionar_distribucion)
        tarjeta = Card(abajo)
        tarjeta.grid(row=0, column=1, sticky="nsew", padx=(Spacing.SM, 0))
        ttk.Label(tarjeta.cuerpo, text="Rendimiento por periodo", font=Fonts.VALUE).pack(
            anchor="w", pady=(0, Spacing.SM))
        self._tabla_periodos = DataTable(tarjeta.cuerpo, _COLUMNAS_PERIODOS, alto=4)
        self._tabla_periodos.pack(fill="x")

    def _armar_por_activo(self, padre) -> None:
        self._cifras_activo, self._apoyos_activo = self._franja(padre, _CIFRAS_ACTIVO)
        self._tabla_activos = DataTable(padre, _COLUMNAS_ACTIVOS)
        self._tabla_activos.pack(fill="both", expand=True)

    def _armar_operaciones(self, padre) -> None:
        filtros = ttk.Frame(padre)
        filtros.pack(fill="x", pady=(0, Spacing.SM))
        self._filtro_activo = SelectField(filtros, "Activo", [(_TODOS, "Todos los activos")], ancho=18)
        self._filtro_activo.pack(side="left")
        self._filtro_resultado = SelectField(filtros, "Resultado", textos.RESULTADOS, ancho=14)
        self._filtro_resultado.pack(side="left", padx=(Spacing.MD, 0))
        self._filtro_desde = DateField(filtros, "Desde")
        self._filtro_desde.pack(side="left", padx=(Spacing.MD, 0))
        self._filtro_hasta = DateField(filtros, "Hasta")
        self._filtro_hasta.pack(side="left", padx=(Spacing.MD, 0))
        ActionButton(filtros, "Limpiar filtros", self._limpiar_filtros, estilo=ButtonStyle.LINK).pack(
            side="left", anchor="s", padx=(Spacing.MD, 0))
        self._conteo = ttk.Label(filtros, text="", font=Fonts.SMALL)
        self._conteo.pack(side="right", anchor="s")
        for campo in (self._filtro_activo, self._filtro_resultado):
            campo.al_cambiar(self._aplicar_filtros)
        for campo in (self._filtro_desde, self._filtro_hasta):
            campo.al_cambiar(self._aplicar_filtros)

        self._cifras_operaciones, _apoyos = self._franja(padre, _CIFRAS_OPERACIONES)
        self._tabla_operaciones = DataTable(padre, _COLUMNAS_OPERACIONES)
        self._tabla_operaciones.pack(fill="both", expand=True)

    # ------------------------------------------- lo que el controlador ordena
    def mostrar_portafolio(self, r: ResumenPortafolio) -> None:
        self._moneda = r.moneda
        self._operaciones = list(r.operaciones)
        self._mostrar_cifras(r)
        self._grafico.establecer_datos(r.puntos, r.caidas, r.capital_inicial)
        self._tabla_riesgo.establecer_filas([
            (clave, (nombre, valor), "") for clave, nombre, valor in self._metricas_riesgo(r)])
        self._tabla_estadisticas.establecer_filas([
            (clave, (nombre, valor), "") for clave, nombre, valor in self._metricas_operaciones(r)])
        distribucion = (self._tramos_distribucion(r), dinero(r.patrimonio, r.moneda))
        if distribucion != self._ultima_distribucion:
            self._ultima_distribucion = distribucion
            self._distribucion.mostrar(distribucion[0], "Patrimonio", distribucion[1])
        self._tabla_periodos.establecer_filas(self._filas_periodos(r))
        self._mostrar_por_activo(r)

        tickers = sorted({i.operacion.ticker for i in r.operaciones if i.operacion.ticker})
        self._filtro_activo.establecer_opciones([(_TODOS, "Todos los activos")] + [(t, t) for t in tickers])
        self._aplicar_filtros()
        self._cuaderno.tab(self._pestana_operaciones, text="Operaciones cerradas (%d)" % len(r.operaciones))

    # --------------------------------------------------------------- interno
    @staticmethod
    def _pintar(etiqueta: ttk.Label, texto: str, signo: Optional[Decimal]) -> None:
        """Pone el texto de una cifra: verde si es positivo, rojo si es negativo, normal si no aplica o es cero."""
        color = Colors.SUCCESS if signo is not None and signo > 0 else (
            Colors.DANGER if signo is not None and signo < 0 else None)
        etiqueta.configure(text=texto, **({"bootstyle": color} if color else {"style": "TLabel"}))

    def _mostrar_cifras(self, r: ResumenPortafolio) -> None:
        dia = r.rendimientos["24h"]
        self._pintar(self._cifras["patrimonio"], dinero(r.patrimonio, r.moneda), None)
        self._apoyos["patrimonio"].configure(text="Capital inicial %s" % dinero(r.capital_inicial, r.moneda))
        if dia is None:
            self._pintar(self._cifras["dia"], "—", None)
            self._apoyos["dia"].configure(text="Aún sin 24 h de historial")
        else:
            self._pintar(self._cifras["dia"], dinero(dia.ganancia, r.moneda, con_signo=True), dia.ganancia)
            self._apoyos["dia"].configure(text=porcentaje(dia.porcentaje, con_signo=True))
        self._pintar(self._cifras["rentabilidad"], porcentaje(r.rentabilidad_pct, con_signo=True), r.rentabilidad_pct)
        self._pintar(self._cifras["saldo"], dinero(r.saldo_disponible, r.moneda), None)
        self._apoyos["saldo"].configure(text="%s del patrimonio" % porcentaje(Decimal(100) - r.exposicion_pct))
        self._pintar(self._cifras["posiciones"], dinero(r.valor_posiciones, r.moneda), None)
        self._apoyos["posiciones"].configure(text="%s del patrimonio" % porcentaje(r.exposicion_pct))
        self._pintar(self._cifras["no_realizado"], dinero(r.pnl_no_realizado, r.moneda, con_signo=True),
                     r.pnl_no_realizado)
        self._pintar(self._cifras["realizado"], dinero(r.pnl_realizado, r.moneda, con_signo=True), r.pnl_realizado)

    @staticmethod
    def _tramos_distribucion(r: ResumenPortafolio) -> list:
        """Tramos para la barra: el saldo en gris, cada activo grande con su color y «Otros» en rosa (no en el gris de la pista de las barras)."""
        colores = iter(_COLORES_ACTIVOS)
        tramos = []
        for i, t in enumerate(textos.agrupar_distribucion(r.saldo_disponible, r.posiciones, r.patrimonio,
                                                          _ACTIVOS_VISIBLES)):
            color = Palette.TEXTO if i == 0 else Palette.OTROS if t.es_otros else next(colores)
            tramos.append((t.texto, dinero(t.valor, r.moneda), porcentaje(t.porcentaje),
                           float(t.porcentaje) / 100, color))
        return tramos

    @staticmethod
    def _filas_periodos(r: ResumenPortafolio) -> list:
        filas = []
        for clave, nombre in (("24h", "Últimas 24 horas"), ("7d", "7 días"), ("30d", "30 días"),
                              ("total", "Desde el inicio")):
            cambio = r.rendimientos[clave]
            if cambio is None:
                filas.append((clave, (nombre, "—", "—"), ""))
            else:
                filas.append((clave, (nombre, dinero(cambio.ganancia, r.moneda, con_signo=True),
                                      porcentaje(cambio.porcentaje, con_signo=True)), _etiqueta(cambio.ganancia)))
        return filas

    def _mostrar_por_activo(self, r: ResumenPortafolio) -> None:
        mejor, peor = textos.mejor_y_peor(r.por_activo)
        for clave, fila in (("mejor", mejor), ("peor", peor)):
            if fila is None:
                self._pintar(self._cifras_activo[clave], "—", None)
            else:
                self._pintar(self._cifras_activo[clave],
                             "%s  %s" % (fila.ticker, dinero(fila.pnl_total, r.moneda, con_signo=True)),
                             fila.pnl_total)
        self._pintar(self._cifras_activo["operados"], str(len(r.por_activo)), None)
        self._pintar(self._cifras_activo["abiertos"], str(len(r.posiciones)), None)
        self._tabla_activos.establecer_filas([
            (str(f.id_activo),
             (f.ticker, str(f.operaciones),
              "%d de %d" % (f.ganadoras, f.operaciones) if f.operaciones else "—",
              dinero(f.pnl_realizado, r.moneda, con_signo=True) if f.operaciones else "—",
              "—" if f.pnl_no_realizado is None else dinero(f.pnl_no_realizado, r.moneda, con_signo=True),
              dinero(f.comisiones, r.moneda), porcentaje(f.peso_pct) if f.peso_pct > 0 else "—"),
             _etiqueta(f.pnl_total))
            for f in r.por_activo])

    def _aplicar_filtros(self) -> None:
        activo = self._filtro_activo.obtener()
        filtradas = textos.filtrar_operaciones(
            self._operaciones, None if activo in (None, _TODOS) else activo,
            self._filtro_resultado.obtener() or "todas", self._filtro_desde.obtener(), self._filtro_hasta.obtener())
        t = textos.totales(filtradas)
        pintar, cifras = self._pintar, self._cifras_operaciones
        pintar(cifras["total"], dinero(t.ganancia, self._moneda, con_signo=True), t.ganancia)
        for clave, valor in (("mejor", t.mejor), ("peor", t.peor)):
            pintar(cifras[clave], "—" if valor is None else dinero(valor, self._moneda, con_signo=True), valor)
        pintar(cifras["duracion"], duracion(t.duracion_media), None)
        pintar(cifras["comisiones"], dinero(t.comisiones, self._moneda), None)
        self._conteo.configure(text="%d de %d operaciones" % (len(filtradas), len(self._operaciones)))
        self._tabla_operaciones.establecer_filas([
            (str(i.operacion.id_operacion_cerrada),
             (fecha_hora(i.operacion.cerrada_en), str(i.operacion.ticker),
              duracion(None if i.operacion.abierta_en is None
                       else (i.operacion.cerrada_en - i.operacion.abierta_en).total_seconds()),
              unidades(i.operacion.cantidad), precio(i.operacion.precio_entrada),
              precio(i.operacion.precio_salida), textos.motivo(i.operacion.motivo),
              dinero(i.operacion.comisiones, self._moneda),
              dinero(i.operacion.ganancia_realizada, self._moneda, con_signo=True),
              porcentaje(i.ganancia_pct, con_signo=True)),
             _etiqueta(i.operacion.ganancia_realizada))
            for i in filtradas])

    def _al_redimensionar_distribucion(self, _evento) -> None:
        """El gráfico reparte su espacio en píxeles: al cambiar el tamaño de la ventana se vuelve a dibujar (una vez,
        un instante después de que el usuario deje de arrastrar)."""
        if not self._redibujo_pendiente:
            self._redibujo_pendiente = True
            self.programar(150, self._redibujar_distribucion)

    def _redibujar_distribucion(self) -> None:
        self._redibujo_pendiente = False
        if self._ultima_distribucion is not None:
            tramos, centro = self._ultima_distribucion
            self._distribucion.mostrar(tramos, "Patrimonio", centro)

    def _limpiar_filtros(self) -> None:
        """Deja todos los filtros en «sin filtro» (limpiar las fechas ya vuelve a filtrar; el último llamado asienta la tabla)."""
        self._filtro_activo.establecer(_TODOS)
        self._filtro_resultado.establecer("todas")
        self._filtro_desde.limpiar()
        self._filtro_hasta.limpiar()
        self._aplicar_filtros()

    @staticmethod
    def _metricas_riesgo(r: ResumenPortafolio) -> List[Tuple[str, str, str]]:
        """Filas de «Riesgo»: (clave, nombre, valor ya escrito). Lo que no se puede calcular, «—»."""
        mayor = max(r.posiciones, key=lambda p: p.valor, default=None)
        return [
            ("caida", "Caída máxima", porcentaje(Decimal(str(round(r.caida_maxima, 2))))),
            ("volatilidad", "Volatilidad anual",
             "—" if r.volatilidad_anual is None else porcentaje(Decimal(str(round(r.volatilidad_anual, 2))))),
            ("sharpe", "Ratio de Sharpe", "—" if r.sharpe is None else _decimales(r.sharpe)),
            ("exposicion", "Exposición", porcentaje(r.exposicion_pct)),
            ("mayor", "Mayor posición", "—" if mayor is None else "%s · %s" % (mayor.ticker, porcentaje(mayor.peso_pct))),
        ]

    @staticmethod
    def _metricas_operaciones(r: ResumenPortafolio) -> List[Tuple[str, str, str]]:
        """Filas de «Operaciones» (las ventas ya hechas, y las comisiones). Lo que no se puede calcular, «—»."""
        e = r.estadisticas

        def dinero_o_guion(valor: Optional[Decimal]) -> str:
            return "—" if valor is None else dinero(valor, r.moneda, con_signo=True)

        mejor_peor = "—" if e.mejor is None else "%s / %s" % (
            dinero(e.mejor, "", con_signo=True).strip(), dinero(e.peor, "", con_signo=True).strip())
        return [
            ("operaciones", "Operaciones cerradas", str(e.total)),
            ("aciertos", "Tasa de aciertos", "—" if e.tasa_aciertos is None else porcentaje(e.tasa_aciertos)),
            ("factor", "Factor de beneficio",
             "—" if e.factor_beneficio is None else _decimales(float(e.factor_beneficio))),
            ("racha", "Racha actual", textos.racha(r.racha)),
            ("ganancia_media", "Ganancia media", dinero_o_guion(e.ganancia_media)),
            ("perdida_media", "Pérdida media", dinero_o_guion(e.perdida_media)),
            ("por_operacion", "Por operación (media)", dinero_o_guion(e.por_operacion)),
            ("mejor_peor", "Mejor / peor", mejor_peor),
            ("comisiones", "Comisiones pagadas", dinero(r.comisiones_pagadas, r.moneda)),
        ]

    # --------------------------------------------------------- eventos de la UI
    def _pulsar_rango(self) -> None:
        self._grafico.establecer_rango(dict(_RANGOS)[self._rango.get()])
