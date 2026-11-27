"""Ventana emergente de Replay: el resultado de la sesión que se acaba de terminar.

Vista pasiva: muestra lo que entrega ReplayService.terminar (cifras, curva de capital y caída desde el máximo).
"""
from decimal import Decimal

import ttkbootstrap as ttk

from simultradia.iu.components import ActionButton, DataTable, Dialogo, EquityChart, MetricGrid
from simultradia.iu.formato import dinero, fecha_hora, porcentaje, precio, unidades
from simultradia.iu.styles import ButtonStyle, Colors, Fonts, Spacing
from simultradia.services.replay_service import ResultadoReplay

_ALTO_GRAFICO = 260
_FILAS_OPERACIONES = 6
_COLUMNAS_OPERACIONES = (
    ("abierta", "Abierta", 130, "center"), ("cerrada", "Cerrada", 130, "center"), ("cantidad", "Cantidad", 100, "e"),
    ("entrada", "Entrada", 90, "e"), ("salida", "Salida", 90, "e"), ("ganancia", "Ganancia", 110, "e"),
    ("porcentaje", "%", 70, "e"),
)
_ANCHO_GRAFICO = 720


def _color(valor: Decimal):
    return Colors.SUCCESS if valor > 0 else Colors.DANGER if valor < 0 else None


def _fila(i: int, o, moneda: str):
    """Una operación cerrada: cuándo se abrió y cerró, a qué precios y cuánto se ganó o perdió (ya con comisiones)."""
    costo = o.precio_entrada * o.cantidad
    pct = (o.ganancia_realizada / costo * 100) if costo else Decimal(0)
    etiqueta = "alza" if o.ganancia_realizada > 0 else "baja" if o.ganancia_realizada < 0 else ""
    return (str(i), ("—" if o.abierta_en is None else fecha_hora(o.abierta_en), fecha_hora(o.cerrada_en),
                     unidades(o.cantidad), precio(o.precio_entrada), precio(o.precio_salida),
                     dinero(o.ganancia_realizada, moneda, con_signo=True), porcentaje(pct, con_signo=True)), etiqueta)


class ResultadoDialog(Dialogo):
    def __init__(self, padre, r: ResultadoReplay):
        super().__init__(padre, "Resultado · %s" % r.sesion.ticker)
        for hijo in self.botones.winfo_children():      # aquí no hay nada que cancelar: solo se cierra
            hijo.destroy()
        e = r.operaciones
        ttk.Label(self.formulario, font=Fonts.SMALL, wraplength=_ANCHO_GRAFICO, justify="left",
                  text="%s · velas de %s · del %s al %s. Lo que quedaba abierto se vendió al último precio." % (
                      r.sesion.nombre_activo, r.sesion.intervalo.value,
                      r.sesion.fecha_inicio.strftime("%d/%m/%Y"),
                      (r.sesion.fecha_fin - r.sesion.fecha_fin.resolution).strftime("%d/%m/%Y"))
                  ).pack(anchor="w", pady=(Spacing.SM, Spacing.MD))
        metricas = MetricGrid(self.formulario, columnas=4)
        metricas.pack(fill="x")
        mantener = r.buscar_y_mantener_pct
        metricas.establecer([
            ("Rentabilidad", porcentaje(r.rentabilidad_pct, con_signo=True), _color(r.rentabilidad_pct)),
            ("Ganancia", dinero(r.ganancia, r.moneda, con_signo=True), _color(r.ganancia)),
            ("Patrimonio final", dinero(r.patrimonio_final, r.moneda)),
            ("Comprar y mantener", "—" if mantener is None else porcentaje(mantener, con_signo=True),
             None if mantener is None else _color(mantener)),
            ("Caída máxima", porcentaje(Decimal(str(round(r.caida_maxima_pct, 2))))),
            ("Operaciones", str(e.total)),
            ("Acierto", "—" if e.tasa_aciertos is None else porcentaje(e.tasa_aciertos)),
            ("Factor de beneficio", "—" if e.factor_beneficio is None else str(e.factor_beneficio).replace(".", ",")),
        ])
        grafico = EquityChart(self.formulario)
        grafico.pack(fill="x")
        grafico.pack_propagate(False)                       # el lienzo se ajusta a este tamaño, no al revés
        grafico.configure(width=_ANCHO_GRAFICO, height=_ALTO_GRAFICO)
        grafico.establecer_datos(r.puntos, r.caidas, r.capital_inicial)
        ttk.Label(self.formulario, text="Operaciones", font=Fonts.HEADING).pack(anchor="w", pady=(Spacing.MD, Spacing.XS))
        if r.lista_operaciones:
            tabla = DataTable(self.formulario, _COLUMNAS_OPERACIONES, alto=_FILAS_OPERACIONES)
            tabla.pack(fill="x")
            tabla.establecer_filas([_fila(i, o, r.moneda) for i, o in enumerate(r.lista_operaciones)])
        else:
            ttk.Label(self.formulario, text="No cerraste ninguna operación en esta sesión.", font=Fonts.SUBTITLE
                      ).pack(anchor="w")
        ActionButton(self.botones, "Cerrar", self.destroy, estilo=ButtonStyle.PRIMARY).pack(side="right")
        self._presentar()
