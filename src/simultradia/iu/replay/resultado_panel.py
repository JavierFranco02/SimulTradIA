"""Panel con el resultado de una sesión de Replay terminada: el lado derecho del historial.

Vista pasiva: `mostrar(resultado)` pinta lo que entrega ReplayService (terminar o detalle): arriba el activo y la
rentabilidad, debajo las cifras, la curva de capital con su caída desde el máximo y la tabla de operaciones.
`mostrar(None)` lo deja en blanco con una invitación a elegir una sesión de la lista.
"""
from datetime import timedelta
from decimal import Decimal
from typing import Optional

import ttkbootstrap as ttk

from simultradia.domain.enums import IntervaloVela
from simultradia.iu.components import Card, DataTable, EquityChart, MetricGrid
from simultradia.iu.formato import (TIPO_SINGULAR, dia_y_hora, dinero, fecha_hora, porcentaje, precio, puntos,
                                    rango_fechas, unidades)
from simultradia.iu.styles import Colors, Fonts, Spacing
from simultradia.services.replay_service import ResultadoReplay

_ALTO_GRAFICO = 260
_MENSAJE_SIN_CURVA = "Esta sesión terminó sin avanzar ninguna vela,\nasí que no hay curva que mostrar."
_INTERVALO_TEXTO = {IntervaloVela.M15: "15 min", IntervaloVela.H1: "1 h", IntervaloVela.D1: "1 día"}
_FILAS_OPERACIONES = 4
_COLUMNAS_OPERACIONES = (
    ("abierta", "Abierta", 130, "center"), ("cerrada", "Cerrada", 130, "center"), ("cantidad", "Cantidad", 110, "e"),
    ("entrada", "Entrada", 90, "e"), ("salida", "Salida", 90, "e"), ("ganancia", "Ganancia", 110, "e"),
    ("porcentaje", "%", 70, "e"),
)


def _color(valor: Decimal) -> Optional[str]:
    return Colors.SUCCESS if valor > 0 else Colors.DANGER if valor < 0 else None


def _fila_operacion(i: int, o, moneda: str):
    """Una operación cerrada: cuándo se abrió y cerró, a qué precios y cuánto se ganó o perdió (ya con comisiones)."""
    costo = o.precio_entrada * o.cantidad
    pct = (o.ganancia_realizada / costo * 100) if costo else Decimal(0)
    etiqueta = "alza" if o.ganancia_realizada > 0 else "baja" if o.ganancia_realizada < 0 else ""
    return (str(i), ("—" if o.abierta_en is None else fecha_hora(o.abierta_en), fecha_hora(o.cerrada_en),
                     unidades(o.cantidad), precio(o.precio_entrada), precio(o.precio_salida),
                     dinero(o.ganancia_realizada, moneda, con_signo=True), porcentaje(pct, con_signo=True)), etiqueta)


class ResultadoPanel(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        # --- sin sesión elegida
        self._aviso = ttk.Label(self, text="Elige una sesión de la lista para ver su resultado.",
                                font=Fonts.SUBTITLE)
        # --- con sesión elegida
        self._tarjeta = Card(self, padding=Spacing.LG)
        c = self._tarjeta.cuerpo
        cabecera = ttk.Frame(c)
        cabecera.pack(fill="x")
        izquierda = ttk.Frame(cabecera)
        izquierda.pack(side="left")
        self._ticker = ttk.Label(izquierda, text="", font=Fonts.HEADING)
        self._ticker.pack(anchor="w")
        self._nombre = ttk.Label(izquierda, text="", font=Fonts.SUBTITLE)          # "Dow Jones · Índice"
        self._nombre.pack(anchor="w")
        self._subtitulo = ttk.Label(izquierda, text="", font=Fonts.SMALL)          # velas │ período │ terminada
        self._subtitulo.pack(anchor="w", pady=(2, 0))
        derecha = ttk.Frame(cabecera)
        derecha.pack(side="right")
        self._rentabilidad = ttk.Label(derecha, text="", font=Fonts.HEADING)
        self._rentabilidad.pack(anchor="e")
        self._ganancia = ttk.Label(derecha, text="", font=Fonts.SMALL)
        self._ganancia.pack(anchor="e")

        self._cifras = MetricGrid(c, columnas=4)
        self._cifras.pack(fill="x", pady=(Spacing.MD, 0))

        self._grafico = EquityChart(c, mensaje_vacio=_MENSAJE_SIN_CURVA)
        self._grafico.pack(fill="both", expand=True, pady=(Spacing.SM, 0))
        self._grafico.pack_propagate(False)                  # el lienzo se ajusta a este tamaño, no al revés
        self._grafico.configure(height=_ALTO_GRAFICO)

        ttk.Label(c, text="Operaciones", font=Fonts.BODY).pack(anchor="w", pady=(Spacing.MD, Spacing.XS))
        self._operaciones = DataTable(c, _COLUMNAS_OPERACIONES, alto=_FILAS_OPERACIONES)
        self._sin_operaciones = ttk.Label(c, text="No cerraste ninguna operación en esta sesión.",
                                          font=Fonts.SUBTITLE)
        self._operaciones.pack(fill="x")
        self.mostrar(None)

    def mostrar(self, r: Optional[ResultadoReplay]) -> None:
        if r is None:
            self._tarjeta.pack_forget()
            self._aviso.pack(pady=Spacing.LG)
            return
        self._aviso.pack_forget()
        self._tarjeta.pack(fill="both", expand=True)
        s, e = r.sesion, r.operaciones
        ultimo_dia = s.fecha_fin - timedelta(microseconds=1)
        dias = (s.fecha_fin - s.fecha_inicio).days
        self._ticker.configure(text=s.ticker)
        tipo = TIPO_SINGULAR.get(s.tipo_activo)
        self._nombre.configure(text=" · ".join(t for t in (s.nombre_activo, tipo) if t))
        datos = ["Velas de %s" % _INTERVALO_TEXTO.get(s.intervalo, s.intervalo.value),
                 "%s (%d día%s)" % (rango_fechas(s.fecha_inicio, ultimo_dia), dias, "" if dias == 1 else "s")]
        if s.finalizada_en is not None:
            datos.append("Terminada el %s" % dia_y_hora(s.finalizada_en))
        self._subtitulo.configure(text="  │  ".join(datos))
        color = _color(r.rentabilidad_pct)
        self._rentabilidad.configure(text=porcentaje(r.rentabilidad_pct, con_signo=True),
                                     **({"bootstyle": color} if color else {"style": "TLabel"}))
        self._ganancia.configure(text=dinero(r.ganancia, r.moneda, con_signo=True))
        mantener = r.buscar_y_mantener_pct
        diferencia = None if mantener is None else r.rentabilidad_pct - mantener
        self._cifras.establecer([
            ("Patrimonio final", dinero(r.patrimonio_final, r.moneda)),
            ("Comprar y mantener", "—" if mantener is None else porcentaje(mantener, con_signo=True),
             None if mantener is None else _color(mantener)),
            ("Caída máxima", porcentaje(Decimal(str(round(r.caida_maxima_pct, 2))))),
            ("Operaciones", str(e.total)),
            ("Acierto", "—" if e.tasa_aciertos is None else porcentaje(e.tasa_aciertos)),
            ("Factor de beneficio", "—" if e.factor_beneficio is None else str(e.factor_beneficio).replace(".", ",")),
            ("Capital inicial", dinero(r.capital_inicial, r.moneda)),
            ("Operar vs. mantener", "—" if diferencia is None else puntos(diferencia, con_signo=True),
             None if diferencia is None else _color(diferencia)),
        ])
        self._grafico.establecer_datos(r.puntos, r.caidas, r.capital_inicial)     # sin curva, escribe su mensaje
        if r.lista_operaciones:
            self._sin_operaciones.pack_forget()
            self._operaciones.pack(fill="x")
            self._operaciones.establecer_filas([_fila_operacion(i, o, r.moneda)
                                                for i, o in enumerate(r.lista_operaciones)])
        else:
            self._operaciones.pack_forget()
            self._sin_operaciones.pack(anchor="w")
