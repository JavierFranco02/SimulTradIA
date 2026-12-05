"""Inicio del usuario: «¿cómo voy y qué necesito saber ahora?».

De arriba abajo: el patrimonio con su línea de las últimas 24 h y cómo se reparte el dinero (anillo); «Mercado hoy»
(seis tarjetas: las que más suben y las que más bajan); «Mis posiciones» con sus totales siempre a la vista; y lo que
se espera mañana de SUS activos. Cada bloque lleva un enlace «▸» a la sección donde está el detalle (las posiciones y
las órdenes viven en Operar).

Vista pasiva: InicioUsuarioController le entrega el resumen. Todo va en un `ScrollFrame`.
"""
from datetime import datetime
from decimal import Decimal
from typing import Callable, Optional

import tkinter as tk
import ttkbootstrap as ttk

from simultradia.domain.entities.resumen_inicio_entity import ResumenInicioUsuario
from simultradia.domain.enums import NivelVolatilidad as N
from simultradia.iu.base.panel_view import PanelView
from simultradia.iu.components import (
    ActionButton, Card, DataTable, FigureView, Medidor, MetricGrid, ScrollFrame, Sparkline)
from simultradia.iu.formato import dinero, hace, porcentaje, precio
from simultradia.iu.ia import textos as textos_ia
from simultradia.iu.inicio import textos
from simultradia.iu.inicio.graficos import colores_reparto, dibujar_patrimonio_24h, dibujar_reparto
from simultradia.iu.styles import ButtonStyle, Colors, Fonts, Palette, Spacing

_ALTO_GRAFICO = 220
_LADO_ANILLO = 150
_FILAS_TABLA = 6                   # filas de posiciones que se ven (más de eso, se recorre; los totales no se mueven)
_ESTILO_NIVEL = {N.BAJA: Colors.INFO, N.NORMAL: Colors.PRIMARY, N.ALTA: Colors.WARNING}
_COLOR_NIVEL = {N.BAJA: Palette.CALMA, N.NORMAL: Palette.EMA, N.ALTA: Palette.ALERTA}
_COLUMNAS = (
    ("activo", "Activo", 280, "w"),
    ("valor", "Valor", 130, "e"),
    ("pnl", "P&L", 120, "e"),
    ("pnl_pct", "P&L %", 90, "e"),
    ("sl", "Stop-loss", 110, "e"),
)


def _estilo(signo) -> dict:
    """Verde si es positivo, rojo si es negativo, color normal del tema si es cero o no aplica."""
    if signo is not None and signo > 0:
        return {"bootstyle": Colors.SUCCESS}
    if signo is not None and signo < 0:
        return {"bootstyle": Colors.DANGER}
    return {"style": "TLabel"}


def _color(signo) -> Optional[str]:
    return Colors.SUCCESS if signo > 0 else Colors.DANGER if signo < 0 else None


class InicioUsuarioView(PanelView):
    def __init__(self, parent, nombre: str):
        super().__init__(parent, textos.saludo(datetime.now(), nombre), "Esperando los precios...",
                         padding=Spacing.MD)
        self._al_ir_a: Optional[Callable[[str], None]] = None
        self._tabla_visible: Optional[bool] = None       # None = todavía no se decidió qué mostrar
        # Cada bloque guarda una «clave» de su estructura (qué filas o tarjetas tiene). Con la misma clave solo se
        # cambian textos y colores; si cambia, se vuelve a armar. Así los refrescos no hacen parpadear la pantalla.
        self._clave_reparto: Optional[tuple] = None
        self._widgets_reparto: list = []              # por grupo: (punto de color, nombre, monto, porcentaje)
        self._clave_mercado: Optional[tuple] = None
        self._tarjetas_mercado: dict = {}             # id del activo -> (etiqueta de la variación, sparkline)
        self._clave_ia: Optional[tuple] = None
        self._bloques_ia: list = []                   # por predicción: (etiqueta del nivel, medidor, detalle)
        marco = ScrollFrame(self, ancho=900, padding=Spacing.SM)
        marco.pack(fill="both", expand=True)
        c = marco.cuerpo

        # --- patrimonio con su línea de 24 h (izquierda) y reparto del dinero (derecha)
        fila = ttk.Frame(c)
        fila.pack(fill="x")
        fila.columnconfigure(0, weight=3, uniform="arriba")
        fila.columnconfigure(1, weight=2, uniform="arriba")
        tarjeta_patrimonio = Card(fila, padding=Spacing.MD)
        tarjeta_patrimonio.grid(row=0, column=0, sticky="nsew", padx=(0, Spacing.SM))
        p = tarjeta_patrimonio.cuerpo
        ttk.Label(p, text="PATRIMONIO · ÚLTIMAS 24 H", font=Fonts.SMALL).pack(anchor="w")
        cifras = ttk.Frame(p)
        cifras.pack(fill="x")
        self._patrimonio = ttk.Label(cifras, text="—", font=Fonts.DISPLAY)
        self._patrimonio.pack(side="left")
        self._resultado = ttk.Label(cifras, text="", font=Fonts.BODY)
        self._resultado.pack(side="left", padx=(Spacing.MD, 0), pady=(10, 0))
        self._desde_inicio = ttk.Label(p, text="", font=Fonts.SMALL)
        self._desde_inicio.pack(anchor="w")
        self._grafico = FigureView(p, dibujar_patrimonio_24h)
        self._grafico.pack(fill="both", expand=True, pady=(Spacing.SM, 0))
        self._grafico.pack_propagate(False)             # el lienzo se ajusta a este tamaño, no al revés
        self._grafico.configure(height=_ALTO_GRAFICO)

        tarjeta_reparto = Card(fila, padding=Spacing.MD)
        tarjeta_reparto.grid(row=0, column=1, sticky="nsew")
        r = tarjeta_reparto.cuerpo
        ttk.Label(r, text="Cómo está repartido tu dinero", font=Fonts.VALUE).pack(anchor="w")
        cuerpo_reparto = ttk.Frame(r)
        cuerpo_reparto.pack(fill="x", pady=(Spacing.SM, 0))
        marco_anillo = ttk.Frame(cuerpo_reparto, width=_LADO_ANILLO, height=_LADO_ANILLO)
        marco_anillo.pack(side="left", anchor="n")
        marco_anillo.pack_propagate(False)
        self._anillo = FigureView(marco_anillo, dibujar_reparto)
        self._anillo.pack(fill="both", expand=True)
        self._filas_reparto = ttk.Frame(cuerpo_reparto)
        self._filas_reparto.pack(side="left", fill="x", expand=True, padx=(Spacing.MD, 0))
        self._metricas_reparto = MetricGrid(r, columnas=2)
        self._metricas_reparto.pack(fill="x", pady=(Spacing.SM, 0))

        # --- mercado hoy: tarjetas (arriba las que suben, abajo las que bajan)
        encabezado_mercado = ttk.Frame(c)
        encabezado_mercado.pack(fill="x", pady=(Spacing.MD, Spacing.XS))
        ttk.Label(encabezado_mercado, text="Mercado hoy", font=Fonts.VALUE).pack(side="left")
        ActionButton(encabezado_mercado, "Ver mercado ▸", lambda: self._ir("mercado"),
                     estilo=ButtonStyle.LINK).pack(side="right")
        self._cuerpo_mercado = ttk.Frame(c)
        self._cuerpo_mercado.pack(fill="x")
        for columna in range(3):
            self._cuerpo_mercado.columnconfigure(columna, weight=1, uniform="mercado")

        # --- mis posiciones, con los totales fijos debajo de la tabla
        tarjeta_posiciones = Card(c, padding=Spacing.MD)
        tarjeta_posiciones.pack(fill="x", pady=(Spacing.MD, 0))
        encabezado = ttk.Frame(tarjeta_posiciones.cuerpo)
        encabezado.pack(fill="x", pady=(0, Spacing.SM))
        ttk.Label(encabezado, text="Mis posiciones", font=Fonts.VALUE).pack(side="left")
        ActionButton(encabezado, "Ver en Operar ▸", lambda: self._ir("operar"),
                     estilo=ButtonStyle.LINK).pack(side="right")
        self._zona_posiciones = ttk.Frame(tarjeta_posiciones.cuerpo)
        self._zona_posiciones.pack(fill="x")
        self._tabla_posiciones = DataTable(self._zona_posiciones, _COLUMNAS, alto=_FILAS_TABLA)
        self._sin_posiciones = ttk.Frame(self._zona_posiciones)
        ttk.Label(self._sin_posiciones, font=Fonts.BODY, justify="left", wraplength=700,
                  text="Aún no tienes posiciones. Mira el mercado, elige un activo y haz tu primera compra: "
                       "aquí verás cómo va cada una.").pack(anchor="w")
        ActionButton(self._sin_posiciones, "Ir a Mercado ▸", lambda: self._ir("mercado"),
                     estilo=ButtonStyle.PRIMARY).pack(anchor="w", pady=(Spacing.SM, 0))
        self._totales = ttk.Frame(tarjeta_posiciones.cuerpo)     # siempre visible: no es una fila de la tabla
        ttk.Separator(self._totales).pack(fill="x", pady=(Spacing.SM, Spacing.SM))
        self._metricas_totales = MetricGrid(self._totales, columnas=4)
        self._metricas_totales.pack(fill="x")

        # --- mañana en tus activos
        tarjeta_ia = Card(c, padding=Spacing.MD)
        tarjeta_ia.pack(fill="x", pady=(Spacing.MD, 0))
        encabezado_ia = ttk.Frame(tarjeta_ia.cuerpo)
        encabezado_ia.pack(fill="x")
        ttk.Label(encabezado_ia, text="Mañana en tus activos", font=Fonts.VALUE).pack(side="left")
        ActionButton(encabezado_ia, "Ver IA ▸", lambda: self._ir("ia"), estilo=ButtonStyle.LINK).pack(side="right")
        ttk.Label(tarjeta_ia.cuerpo, text="Movimiento esperado frente a un día normal (la marca es 1×)",
                  font=Fonts.SMALL).pack(anchor="w")
        self._cuerpo_ia = ttk.Frame(tarjeta_ia.cuerpo)
        self._cuerpo_ia.pack(fill="x")
        for columna in range(3):
            self._cuerpo_ia.columnconfigure(columna, weight=1, uniform="ia")

        ttk.Label(c, text=textos_ia.AVISO, font=Fonts.SMALL).pack(anchor="w", pady=(Spacing.MD, 0))

    def vincular_acciones(self, al_ir_a: Callable[[str], None]) -> None:
        """`al_ir_a(nombre de la sección)`: los enlaces «Ver en Operar ▸», «Ver IA ▸», «Ver mercado ▸»."""
        self._al_ir_a = al_ir_a

    # ------------------------------------------- lo que el controlador ordena
    def mostrar_resumen(self, r: ResumenInicioUsuario) -> None:
        self.establecer_subtitulo("Precios actualizados %s" % hace(r.actualizado_en) if r.actualizado_en
                                  else "Sin precios todavía: ejecuta python worker.py")
        self._patrimonio.configure(text=dinero(r.patrimonio, r.moneda))
        self._resultado.configure(
            text="%s en 24 h (%s)" % (dinero(r.resultado_24h, r.moneda, con_signo=True),
                                      porcentaje(r.resultado_24h_pct, con_signo=True)),
            **_estilo(r.resultado_24h))
        self._desde_inicio.configure(text="%s desde el inicio · capital inicial %s" % (
            porcentaje(r.rentabilidad_pct, con_signo=True), dinero(r.capital_inicial, r.moneda)))
        self._grafico.mostrar(r.puntos, float(r.patrimonio - r.resultado_24h))
        self._mostrar_reparto(r)
        self._mostrar_mercado(r)
        self._mostrar_posiciones(r)
        self._mostrar_predicciones(r)

    # --------------------------------------------------------------- interno
    def _mostrar_reparto(self, r: ResumenInicioUsuario) -> None:
        invertido = sum((g.porcentaje for g in r.reparto if g.tipo is not None), Decimal(0))
        self._anillo.mostrar(r.reparto, "%d %%" % round(invertido), "invertido")
        clave = tuple(g.tipo for g in r.reparto)
        if clave != self._clave_reparto:
            for hijo in self._filas_reparto.winfo_children():
                hijo.destroy()
            self._widgets_reparto = [self._crear_fila_reparto() for _ in r.reparto]
            self._clave_reparto = clave
        for (punto, nombre, monto, porcentaje_), grupo, color in zip(self._widgets_reparto, r.reparto,
                                                                      colores_reparto(r.reparto)):
            punto.configure(background=color)
            nombre.configure(text=textos.etiqueta_reparto(grupo.tipo, grupo.posiciones))
            monto.configure(text=dinero(grupo.valor, r.moneda))
            porcentaje_.configure(text=porcentaje(grupo.porcentaje))
        self._metricas_reparto.establecer([
            ("Resultado sin vender", dinero(r.pnl_no_realizado, r.moneda, con_signo=True), _color(r.pnl_no_realizado)),
            ("Resultado ya vendido", dinero(r.pnl_realizado, r.moneda, con_signo=True), _color(r.pnl_realizado))])

    def _crear_fila_reparto(self):
        fila = ttk.Frame(self._filas_reparto)
        fila.pack(fill="x", pady=2)
        fila.columnconfigure(1, weight=1)
        punto = tk.Frame(fila, width=10, height=10)
        punto.grid(row=0, column=0, rowspan=2, padx=(0, Spacing.SM))
        nombre = ttk.Label(fila, text="", font=Fonts.BODY)
        nombre.grid(row=0, column=1, sticky="w")
        monto = ttk.Label(fila, text="", font=Fonts.SMALL)
        monto.grid(row=1, column=1, sticky="w")
        porcentaje_ = ttk.Label(fila, text="", font=Fonts.VALUE)
        porcentaje_.grid(row=0, column=2, rowspan=2, sticky="e", padx=(Spacing.SM, 0))
        return punto, nombre, monto, porcentaje_

    def _mostrar_mercado(self, r: ResumenInicioUsuario) -> None:
        grupos = ([m for m in r.mercado if m.variacion_pct >= 0][:3], [m for m in r.mercado if m.variacion_pct < 0][:3])
        clave = tuple(tuple(m.id_activo for m in g) for g in grupos) if r.mercado else ("vacio",)
        if clave != self._clave_mercado:
            for hijo in self._cuerpo_mercado.winfo_children():
                hijo.destroy()
            self._tarjetas_mercado = {}
            if not r.mercado:
                ttk.Label(self._cuerpo_mercado, text="Sin movimientos todavía: hacen falta precios.",
                          font=Fonts.BODY).grid(row=0, column=0, columnspan=3, sticky="w")
            for numero_fila, movimientos in enumerate(grupos):
                for columna, m in enumerate(movimientos):
                    self._tarjetas_mercado[m.id_activo] = self._crear_tarjeta_mercado(m, numero_fila, columna)
            self._clave_mercado = clave
        for m in grupos[0] + grupos[1]:
            variacion, mini = self._tarjetas_mercado[m.id_activo]
            variacion.configure(text=porcentaje(m.variacion_pct, con_signo=True), **_estilo(m.variacion_pct))
            mini.establecer(m.cierres, Palette.ALZA if m.variacion_pct >= 0 else Palette.BAJA)

    def _crear_tarjeta_mercado(self, m, numero_fila: int, columna: int):
        tarjeta = Card(self._cuerpo_mercado, padding=Spacing.SM)
        tarjeta.grid(row=numero_fila, column=columna, sticky="nsew",
                     padx=(0 if columna == 0 else Spacing.SM, 0), pady=(0 if numero_fila == 0 else Spacing.SM, 0))
        arriba = ttk.Frame(tarjeta.cuerpo)
        arriba.pack(fill="x")
        nombres = ttk.Frame(arriba)
        nombres.pack(side="left")
        ttk.Label(nombres, text=m.ticker, font=Fonts.VALUE).pack(anchor="w")
        ttk.Label(nombres, text=m.nombre, font=Fonts.SMALL).pack(anchor="w")
        variacion = ttk.Label(arriba, text="", font=Fonts.HEADING)
        variacion.pack(side="right")
        mini = Sparkline(tarjeta.cuerpo, alto=36)
        mini.pack(fill="x", pady=(Spacing.SM, 0))
        return variacion, mini

    def _mostrar_posiciones(self, r: ResumenInicioUsuario) -> None:
        hay = bool(r.posiciones)
        if hay != self._tabla_visible:
            self._cambiar_posiciones(hay)
        if not hay:
            return
        filas = []
        for p in r.posiciones:
            ganancia = p.ganancia
            filas.append((str(p.id_activo),
                          ("%s · %s" % (p.ticker, p.nombre),
                           "—" if p.valor is None else dinero(p.valor, r.moneda),
                           "—" if ganancia is None else dinero(ganancia, r.moneda, con_signo=True),
                           "—" if p.ganancia_pct is None else porcentaje(p.ganancia_pct, con_signo=True),
                           "—" if p.stop_loss is None else precio(p.stop_loss)),
                          "" if ganancia is None else "alza" if ganancia > 0 else "baja" if ganancia < 0 else ""))
        self._tabla_posiciones.establecer_filas(filas)
        t = r.total
        n = len(r.posiciones)
        self._metricas_totales.establecer([
            ("Total", textos.plural(n, "posición", "posiciones")),
            ("Valor", dinero(t.valor, r.moneda)),
            ("P&L", "%s (%s)" % (dinero(t.ganancia, r.moneda, con_signo=True),
                                 porcentaje(t.ganancia_pct, con_signo=True)), _color(t.ganancia)),
            ("Sin stop-loss", "%d de %d" % (t.sin_stop_loss, n), Colors.WARNING if t.sin_stop_loss else None)])

    def _cambiar_posiciones(self, hay: bool) -> None:
        """Muestra la tabla con sus totales o el aviso de «sin posiciones» (solo cuando cambia, para no reordenar)."""
        self._tabla_visible = hay
        for pieza in (self._tabla_posiciones, self._sin_posiciones, self._totales):
            pieza.pack_forget()
        if hay:
            self._tabla_posiciones.pack(fill="x")
            self._totales.pack(fill="x")
        else:
            self._sin_posiciones.pack(fill="x")

    def _mostrar_predicciones(self, r: ResumenInicioUsuario) -> None:
        if not r.posiciones:
            mensaje = "Cuando tengas posiciones, aquí verás cuánto se espera que se muevan mañana."
        elif not r.hay_modelo:
            mensaje = "Todavía no hay un modelo de IA activo."
        elif not r.predicciones:
            mensaje = "Tus activos aún no tienen una predicción para mañana."
        else:
            mensaje = ""
        clave = ("mensaje", mensaje) if mensaje else tuple(s.prediccion.id_activo for s in r.predicciones)
        if clave != self._clave_ia:
            for hijo in self._cuerpo_ia.winfo_children():
                hijo.destroy()
            self._bloques_ia = []
            if mensaje:
                ttk.Label(self._cuerpo_ia, text=mensaje, font=Fonts.BODY, wraplength=700, justify="left").grid(
                    row=0, column=0, columnspan=3, sticky="w", pady=(Spacing.SM, 0))
            else:
                self._bloques_ia = [self._crear_bloque_prediccion(s.ticker, n) for n, s in enumerate(r.predicciones)]
            self._clave_ia = clave
        for (nivel, medidor, detalle), senal in zip(self._bloques_ia, r.predicciones):
            p = senal.prediccion
            nivel.configure(text=textos_ia.titulo_nivel(p.nivel), bootstyle=_ESTILO_NIVEL[p.nivel])
            medidor.establecer(min(p.veces_lo_normal / 2.0, 1.0), _COLOR_NIVEL[p.nivel])
            detalle.configure(text="Rango %s · %s" % (textos_ia.rango(p.rango_predicho),
                                                      textos_ia.veces(p.veces_lo_normal)))

    def _crear_bloque_prediccion(self, ticker: str, numero: int):
        bloque = ttk.Frame(self._cuerpo_ia)
        bloque.grid(row=numero // 3, column=numero % 3, sticky="ew", pady=(Spacing.SM, 0),
                    padx=(0 if numero % 3 == 0 else Spacing.MD, 0))
        cabecera = ttk.Frame(bloque)
        cabecera.pack(fill="x")
        ttk.Label(cabecera, text=ticker, font=Fonts.VALUE).pack(side="left")
        nivel = ttk.Label(cabecera, text="", font=Fonts.SMALL)
        nivel.pack(side="right")
        medidor = Medidor(bloque, marca=0.5)              # la marca es «un día normal»
        medidor.pack(fill="x", pady=(2, 0))
        detalle = ttk.Label(bloque, text="", font=Fonts.SMALL)
        detalle.pack(anchor="w")
        return nivel, medidor, detalle

    def _ir(self, seccion: str) -> None:
        if self._al_ir_a:
            self._al_ir_a(seccion)
