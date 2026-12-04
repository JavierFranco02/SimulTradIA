"""Inicio del usuario: «¿cómo voy y qué necesito saber ahora?».

Arriba, el patrimonio con su curva (el selector 24 h / 7 d / Todo va dentro del gráfico) y cómo se reparte el dinero;
debajo, «Mis posiciones», y al final dos tarjetas: lo que se espera mañana de SUS activos y «Mercado hoy».
Cada bloque lleva un enlace a la sección donde está el detalle (las posiciones y las órdenes viven en Operar).

Vista pasiva: InicioUsuarioController le entrega el resumen. Todo va en un `ScrollFrame`, así que sobra altura.
"""
import tkinter as tk
from datetime import datetime
from typing import Callable, Optional

import ttkbootstrap as ttk

from simultradia.domain.entities.resumen_inicio_entity import ResumenInicioUsuario
from simultradia.domain.enums import NivelVolatilidad as N
from simultradia.iu.base.panel_view import PanelView
from simultradia.iu.components import (
    ActionButton, BarraApilada, Card, DataTable, EquityChart, Medidor, ScrollFrame, Sparkline)
from simultradia.iu.formato import dinero, hace, porcentaje, precio, unidades
from simultradia.iu.ia import textos as textos_ia
from simultradia.iu.inicio import textos
from simultradia.iu.styles import ButtonStyle, Colors, Fonts, Palette, Spacing, texto_normal

_RANGOS = (("24 h", 24), ("7 d", 168), ("Todo", None))
_RANGO_INICIAL = "24 h"
_ALTO_GRAFICO = 200
_FILAS_TABLA = 6                   # filas de la tabla de posiciones que se ven (más de eso, se recorre)
_COLORES_TIPO = (Palette.EMA, Palette.SMA, Palette.BOLLINGER, Palette.RSI, Palette.ALZA)
_ESTILO_NIVEL = {N.BAJA: Colors.INFO, N.NORMAL: Colors.PRIMARY, N.ALTA: Colors.WARNING}
_COLOR_NIVEL = {N.BAJA: Palette.CALMA, N.NORMAL: Palette.EMA, N.ALTA: Palette.ALERTA}
_COLUMNAS = (
    ("activo", "Activo", 190, "w"),
    ("cantidad", "Cantidad", 90, "e"),
    ("promedio", "P. medio", 90, "e"),
    ("precio", "Precio", 90, "e"),
    ("valor", "Valor", 100, "e"),
    ("pnl", "P&L", 90, "e"),
    ("pnl_pct", "P&L %", 80, "e"),
    ("sl", "Stop-loss", 90, "e"),
    ("tp", "Take-profit", 90, "e"),
)


def _niveles(valor) -> str:
    return "—" if valor is None else precio(valor)


def _estilo(signo) -> dict:
    """Verde si es positivo, rojo si es negativo, color normal del tema si es cero o no aplica."""
    if signo is not None and signo > 0:
        return {"bootstyle": Colors.SUCCESS}
    if signo is not None and signo < 0:
        return {"bootstyle": Colors.DANGER}
    return {"style": "TLabel"}


class InicioUsuarioView(PanelView):
    def __init__(self, parent, nombre: str):
        super().__init__(parent, textos.saludo(datetime.now(), nombre), "Esperando los precios...",
                         padding=Spacing.MD)
        self._al_ir_a: Optional[Callable[[str], None]] = None
        marco = ScrollFrame(self, ancho=900, padding=Spacing.SM)
        marco.pack(fill="both", expand=True)
        c = marco.cuerpo

        # --- patrimonio con su curva (izquierda) y reparto del dinero (derecha)
        fila = ttk.Frame(c)
        fila.pack(fill="x")
        fila.columnconfigure(0, weight=2, uniform="arriba")
        fila.columnconfigure(1, weight=1, uniform="arriba")
        tarjeta_patrimonio = Card(fila, padding=Spacing.MD)
        tarjeta_patrimonio.grid(row=0, column=0, sticky="nsew", padx=(0, Spacing.SM))
        p = tarjeta_patrimonio.cuerpo
        cabecera = ttk.Frame(p)
        cabecera.pack(fill="x")
        ttk.Label(cabecera, text="PATRIMONIO", font=Fonts.SMALL).pack(side="left")
        selector = ttk.Frame(cabecera)
        selector.pack(side="right")
        self._rango = tk.StringVar(master=self, value=_RANGO_INICIAL)
        for texto, _horas in _RANGOS:
            boton = ttk.Radiobutton(selector, text=texto, value=texto, variable=self._rango,
                                    command=self._pulsar_rango, bootstyle=ButtonStyle.TOGGLE)
            boton.pack(side="left", padx=(Spacing.XS, 0))
            texto_normal(boton)
        cifras = ttk.Frame(p)
        cifras.pack(fill="x")
        self._patrimonio = ttk.Label(cifras, text="—", font=Fonts.DISPLAY)
        self._patrimonio.pack(side="left")
        self._resultado = ttk.Label(cifras, text="", font=Fonts.BODY)
        self._resultado.pack(side="left", padx=(Spacing.MD, 0), pady=(10, 0))
        self._desde_inicio = ttk.Label(p, text="", font=Fonts.SMALL)
        self._desde_inicio.pack(anchor="w")
        self._grafico = EquityChart(p, horas=dict(_RANGOS)[_RANGO_INICIAL],
                                    mensaje_vacio="Tu curva aparecerá en unos minutos.\nDeja correr el worker.")
        self._grafico.pack(fill="both", expand=True, pady=(Spacing.SM, 0))
        self._grafico.pack_propagate(False)             # el lienzo se ajusta a este tamaño, no al revés
        self._grafico.configure(height=_ALTO_GRAFICO)

        tarjeta_reparto = Card(fila, padding=Spacing.MD)
        tarjeta_reparto.grid(row=0, column=1, sticky="nsew")
        ttk.Label(tarjeta_reparto.cuerpo, text="Cómo está repartido tu dinero", font=Fonts.VALUE,
                  wraplength=260, justify="left").pack(anchor="w")
        self._barra_reparto = BarraApilada(tarjeta_reparto.cuerpo)
        self._barra_reparto.pack(fill="x", pady=(Spacing.SM, Spacing.XS))
        self._filas_reparto = ttk.Frame(tarjeta_reparto.cuerpo)
        self._filas_reparto.pack(fill="x")

        # --- mis posiciones
        tarjeta_posiciones = Card(c, padding=Spacing.MD)
        tarjeta_posiciones.pack(fill="x", pady=(Spacing.MD, 0))
        encabezado = ttk.Frame(tarjeta_posiciones.cuerpo)
        encabezado.pack(fill="x", pady=(0, Spacing.SM))
        ttk.Label(encabezado, text="Mis posiciones", font=Fonts.VALUE).pack(side="left")
        ActionButton(encabezado, "Ver en Operar ▸", lambda: self._ir("operar"),
                     estilo=ButtonStyle.LINK).pack(side="right")
        self._tabla_posiciones = DataTable(tarjeta_posiciones.cuerpo, _COLUMNAS, alto=_FILAS_TABLA)
        self._sin_posiciones = ttk.Frame(tarjeta_posiciones.cuerpo)
        ttk.Label(self._sin_posiciones, font=Fonts.BODY, justify="left", wraplength=700,
                  text="Aún no tienes posiciones. Mira el mercado, elige un activo y haz tu primera compra: "
                       "aquí verás cómo va cada una.").pack(anchor="w")
        ActionButton(self._sin_posiciones, "Ir a Mercado ▸", lambda: self._ir("mercado"),
                     estilo=ButtonStyle.PRIMARY).pack(anchor="w", pady=(Spacing.SM, 0))

        # --- mañana en tus activos (izquierda) y mercado hoy (derecha)
        fila_inferior = ttk.Frame(c)
        fila_inferior.pack(fill="x", pady=(Spacing.MD, 0))
        fila_inferior.columnconfigure(0, weight=1, uniform="abajo")
        fila_inferior.columnconfigure(1, weight=1, uniform="abajo")
        tarjeta_ia = Card(fila_inferior, padding=Spacing.MD)
        tarjeta_ia.grid(row=0, column=0, sticky="nsew", padx=(0, Spacing.SM))
        encabezado_ia = ttk.Frame(tarjeta_ia.cuerpo)
        encabezado_ia.pack(fill="x")
        ttk.Label(encabezado_ia, text="Mañana en tus activos", font=Fonts.VALUE).pack(side="left")
        ActionButton(encabezado_ia, "Ver IA ▸", lambda: self._ir("ia"), estilo=ButtonStyle.LINK).pack(side="right")
        ttk.Label(tarjeta_ia.cuerpo, text="Movimiento esperado frente a un día normal (la marca es 1×)",
                  font=Fonts.SMALL).pack(anchor="w")
        self._cuerpo_ia = ttk.Frame(tarjeta_ia.cuerpo)
        self._cuerpo_ia.pack(fill="x")

        tarjeta_mercado = Card(fila_inferior, padding=Spacing.MD)
        tarjeta_mercado.grid(row=0, column=1, sticky="nsew")
        encabezado_mercado = ttk.Frame(tarjeta_mercado.cuerpo)
        encabezado_mercado.pack(fill="x", pady=(0, Spacing.XS))
        ttk.Label(encabezado_mercado, text="Mercado hoy", font=Fonts.VALUE).pack(side="left")
        ActionButton(encabezado_mercado, "Ver mercado ▸", lambda: self._ir("mercado"),
                     estilo=ButtonStyle.LINK).pack(side="right")
        self._cuerpo_mercado = ttk.Frame(tarjeta_mercado.cuerpo)
        self._cuerpo_mercado.pack(fill="x")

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
        self._grafico.establecer_datos(r.puntos, r.caidas, r.capital_inicial)
        self._mostrar_reparto(r)
        self._mostrar_posiciones(r)
        self._mostrar_predicciones(r)
        self._mostrar_mercado(r)

    # --------------------------------------------------------------- interno
    def _mostrar_reparto(self, r: ResumenInicioUsuario) -> None:
        for hijo in self._filas_reparto.winfo_children():
            hijo.destroy()
        tramos, colores = [], iter(_COLORES_TIPO)
        for grupo in r.reparto:
            color = Palette.TEXTO if grupo.tipo is None else next(colores, Palette.GRILLA)
            tramos.append((float(grupo.porcentaje) / 100.0, color))
            self._fila_reparto(textos.etiqueta_reparto(grupo.tipo, grupo.posiciones),
                               "%s · %s" % (dinero(grupo.valor, r.moneda), porcentaje(grupo.porcentaje)), color)
        self._barra_reparto.establecer(tramos)
        self._fila_reparto("Resultado sin vender", dinero(r.pnl_no_realizado, r.moneda, con_signo=True), None,
                           r.pnl_no_realizado)
        self._fila_reparto("Resultado ya vendido", dinero(r.pnl_realizado, r.moneda, con_signo=True), None,
                           r.pnl_realizado)

    def _fila_reparto(self, texto: str, valor: str, color: Optional[str], signo=None) -> None:
        ttk.Separator(self._filas_reparto).pack(fill="x")
        fila = ttk.Frame(self._filas_reparto)
        fila.pack(fill="x", pady=3)
        if color is not None:
            tk.Frame(fila, width=10, height=10, background=color).pack(side="left", padx=(0, Spacing.SM))
        ttk.Label(fila, text=texto, font=Fonts.BODY).pack(side="left")
        ttk.Label(fila, text=valor, font=Fonts.BODY, **_estilo(signo)).pack(side="right")

    def _mostrar_posiciones(self, r: ResumenInicioUsuario) -> None:
        if not r.posiciones:
            self._tabla_posiciones.pack_forget()
            self._sin_posiciones.pack(fill="x")
            return
        self._sin_posiciones.pack_forget()
        self._tabla_posiciones.pack(fill="x")
        filas = []
        for p in r.posiciones:
            base = ("%s · %s" % (p.ticker, p.nombre), unidades(p.cantidad), precio(p.precio_promedio))
            niveles = (_niveles(p.stop_loss), _niveles(p.take_profit))
            if p.ganancia is None:
                valores, etiqueta = base + ("—", "—", "—", "—") + niveles, ""
            else:
                valores = base + (precio(p.precio_actual), dinero(p.valor, r.moneda, con_signo=False),
                                  dinero(p.ganancia, r.moneda, con_signo=True),
                                  porcentaje(p.ganancia_pct, con_signo=True)) + niveles
                etiqueta = "alza" if p.ganancia > 0 else "baja" if p.ganancia < 0 else ""
            filas.append((str(p.id_activo), valores, etiqueta))
        t = r.total
        filas.append(("total", ("Total · %s" % textos.plural(len(r.posiciones), "posición", "posiciones"), "", "", "",
                                dinero(t.valor, r.moneda), dinero(t.ganancia, r.moneda, con_signo=True),
                                porcentaje(t.ganancia_pct, con_signo=True), "",
                                "%d sin stop-loss" % t.sin_stop_loss if t.sin_stop_loss else ""),
                      ""))
        self._tabla_posiciones.establecer_filas(filas)

    def _mostrar_predicciones(self, r: ResumenInicioUsuario) -> None:
        for hijo in self._cuerpo_ia.winfo_children():
            hijo.destroy()
        if not r.posiciones:
            mensaje = "Cuando tengas posiciones, aquí verás cuánto se espera que se muevan mañana."
        elif not r.hay_modelo:
            mensaje = "Todavía no hay un modelo de IA activo."
        elif not r.predicciones:
            mensaje = "Tus activos aún no tienen una predicción para mañana."
        else:
            for senal in r.predicciones:
                self._fila_prediccion(senal)
            return
        ttk.Label(self._cuerpo_ia, text=mensaje, font=Fonts.BODY, wraplength=380, justify="left").pack(
            anchor="w", pady=(Spacing.SM, 0))

    def _fila_prediccion(self, senal) -> None:
        p = senal.prediccion
        fila = ttk.Frame(self._cuerpo_ia)
        fila.pack(fill="x", pady=(Spacing.SM, 0))
        cabecera = ttk.Frame(fila)
        cabecera.pack(fill="x")
        ttk.Label(cabecera, text=senal.ticker, font=Fonts.VALUE).pack(side="left")
        ttk.Label(cabecera, text=textos_ia.titulo_nivel(p.nivel), font=Fonts.SMALL,
                  bootstyle=_ESTILO_NIVEL[p.nivel]).pack(side="right")
        medidor = Medidor(fila, marca=0.5)              # la marca es «un día normal»
        medidor.pack(fill="x", pady=(2, 0))
        medidor.establecer(min(p.veces_lo_normal / 2.0, 1.0), _COLOR_NIVEL[p.nivel])
        ttk.Label(fila, text="Rango %s · %s" % (textos_ia.rango(p.rango_predicho), textos_ia.veces(p.veces_lo_normal)),
                  font=Fonts.SMALL).pack(anchor="w")

    def _mostrar_mercado(self, r: ResumenInicioUsuario) -> None:
        for hijo in self._cuerpo_mercado.winfo_children():
            hijo.destroy()
        if not r.mercado:
            ttk.Label(self._cuerpo_mercado, text="Sin movimientos todavía: hacen falta precios.",
                      font=Fonts.BODY).pack(anchor="w")
            return
        for posicion, m in enumerate(r.mercado):
            if posicion:
                ttk.Separator(self._cuerpo_mercado).pack(fill="x")
            fila = ttk.Frame(self._cuerpo_mercado)
            fila.pack(fill="x", pady=Spacing.XS)
            fila.columnconfigure(1, weight=1)
            nombres = ttk.Frame(fila)
            nombres.grid(row=0, column=0, sticky="w")
            ttk.Label(nombres, text=m.ticker, font=Fonts.VALUE).pack(anchor="w")
            ttk.Label(nombres, text=m.nombre, font=Fonts.SMALL).pack(anchor="w")
            mini = Sparkline(fila)
            mini.grid(row=0, column=1, padx=Spacing.MD)
            mini.establecer(m.cierres, Palette.ALZA if m.variacion_pct >= 0 else Palette.BAJA)
            ttk.Label(fila, text=porcentaje(m.variacion_pct, con_signo=True), font=Fonts.VALUE,
                      **_estilo(m.variacion_pct)).grid(row=0, column=2, sticky="e")

    def _ir(self, seccion: str) -> None:
        if self._al_ir_a:
            self._al_ir_a(seccion)

    def _pulsar_rango(self) -> None:
        self._grafico.establecer_rango(dict(_RANGOS)[self._rango.get()])
