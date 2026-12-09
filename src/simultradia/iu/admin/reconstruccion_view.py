"""Administración · Reconstruir patrimonio: calcula la curva de patrimonio de cada cuenta con sus operaciones, su auditoría
del dinero y los precios de las velas, y la compara con las fotos de Portafolio (huecos, fotos que no cuadran, dinero
puesto a mano). SOLO LECTURA: no guarda nada.

Arriba, una franja de cifras y la tabla de cuentas; al elegir una fila, debajo se ve su curva (vista «Como está hoy» o
«Con la reconstrucción», y rango 1 día / 1 sem / 1 mes / Todo) y la lista de lo que se encontró. Arrastrando sobre el
gráfico se acerca a un tramo (zoom); «Quitar zoom» o doble clic vuelve a todo el rango. Todo sale del análisis que
entrega ReconstruccionController: elegir otra fila, cambiar de vista o hacer zoom no vuelve a consultar nada.
Vista pasiva. Es más alta que la ventana: va dentro de un ScrollFrame.
"""
import tkinter as tk
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional, Tuple

import ttkbootstrap as ttk

from simultradia.domain.entities.reconstruccion_entity import (
    CAPITAL_CAMBIADO, DINERO_A_MANO, EJECUCION_SIN_SALDO, FOTO_MALA, HUECO, SANA, AnalisisCuenta, Hallazgo)
from simultradia.domain.reglas.reconstruccion import hallazgos_entre
from simultradia.iu.base.panel_view import PanelView
from simultradia.iu.components import ActionButton, Card, DataTable, ReconstruccionChart, ScrollFrame
from simultradia.iu.formato import dia_y_hora, dinero, hace
from simultradia.iu.styles import ButtonStyle, Colors, Fonts, Spacing, texto_normal
from simultradia.services.reconstruccion_service import ResultadoReconstruccion

_CIFRAS = (("cuentas", "Cuentas"), ("sanas", "Sanas"), ("huecos", "Con huecos o sin fotos"),
           ("malas", "Fotos que no cuadran"), ("no_cuadra", "Dinero no cuadra"), ("horas", "Horas sin foto"))
_COLUMNAS = (
    ("cuenta", "Cuenta", 260, "w"),
    ("ultima", "Última foto", 100, "center"),
    ("tramos", "Tramos sin foto", 110, "center"),
    ("horas", "Horas sin foto", 100, "center"),
    ("malas", "Fotos que no cuadran", 150, "center"),
    ("dinero", "Dinero", 200, "w"),
    ("estado", "Estado", 220, "center"),
)
_COLUMNAS_HALLAZGOS = (
    ("tipo", "Tipo", 100, "w"),
    ("desde", "Desde", 120, "center"),
    ("hasta", "Hasta", 120, "center"),
    ("detalle", "Detalle", 520, "w"),
)
_VISTAS = (("Como está hoy", "hoy"), ("Con la reconstrucción", "reconstruccion"))
_VISTA_INICIAL = "reconstruccion"
_RANGOS = (("1 día", "1d"), ("1 sem", "1s"), ("1 mes", "1m"), ("Todo", "todo"))
_RANGO_INICIAL = "1m"
_NOTA = ("«Como está hoy» muestra las fotos guardadas; «Con la reconstrucción» muestra la curva calculada con las operaciones, "
         "la auditoría del dinero y los precios de las velas (cierre de la vela de 1 minuto, 1 hora o 1 día según el rango). "
         "Una foto «no cuadra» si su saldo o el valor de sus posiciones se aparta de lo calculado.")


def _momento(segundos: float) -> datetime:
    return datetime.fromtimestamp(segundos, tz=timezone.utc)


class ReconstruccionView(PanelView):
    def __init__(self, parent):
        super().__init__(parent, "Reconstruir patrimonio",
                         "Fotos que faltan o quedaron mal valoradas en la curva de Portafolio de cada usuario")
        self._al_analizar: Optional[Callable[[], None]] = None
        self._cuentas: Dict[str, AnalisisCuenta] = {}
        self._zoom: Optional[Tuple[float, float]] = None      # el tramo acercado del gráfico (None = todo el rango)
        self._mostrado: Optional[AnalisisCuenta] = None      # la cuenta cuyo detalle se ve ahora
        self._cifras: Dict[str, ttk.Label] = {}

        marco = ScrollFrame(self, ancho=900)
        marco.pack(fill="both", expand=True)
        cuerpo = marco.cuerpo

        franja = ttk.Frame(cuerpo)
        franja.pack(fill="x", pady=(0, Spacing.MD))
        for columna, (clave, titulo) in enumerate(_CIFRAS):
            franja.columnconfigure(columna, weight=1, uniform="cifra")
            bloque = ttk.Frame(franja)
            bloque.grid(row=0, column=columna, sticky="w", padx=(0, Spacing.MD))
            ttk.Label(bloque, text=titulo.upper(), font=Fonts.SMALL).pack(anchor="w")
            etiqueta = ttk.Label(bloque, text="—", font=Fonts.VALUE)
            etiqueta.pack(anchor="w")
            self._cifras[clave] = etiqueta

        self._tabla = DataTable(cuerpo, _COLUMNAS, alto=6)
        self._tabla.pack(fill="x")
        self._tabla.al_seleccionar(lambda _iid: self._mostrar_detalle())

        barra = ttk.Frame(cuerpo)
        barra.pack(fill="x", pady=(Spacing.SM, Spacing.MD))
        self._boton = ActionButton(barra, "Analizar de nuevo", self._pulsar_analizar, "Analizando... (puede tardar)")
        self._boton.pack(side="left")
        self._aviso = ttk.Label(barra, text="Actualizando los precios de las velas: las fotos que no cuadran por precio "
                                            "se completan al terminar.", font=Fonts.SMALL)       # solo mientras falta ese paso
        ttk.Label(barra, text="Solo lectura: no se guarda nada en la base · Clic en una fila = ver su curva",
                  font=Fonts.SMALL).pack(side="right")

        tarjeta = Card(cuerpo)
        tarjeta.pack(fill="x")
        detalle = tarjeta.cuerpo
        self._titulo = ttk.Label(detalle, text="Elige una cuenta de la tabla", font=Fonts.VALUE)
        self._titulo.pack(anchor="w", pady=(0, Spacing.SM))

        controles = ttk.Frame(detalle)
        controles.pack(fill="x", pady=(0, Spacing.SM))
        ttk.Label(controles, text="VISTA", font=Fonts.SMALL).pack(side="left", padx=(0, Spacing.SM))
        self._vista = tk.StringVar(master=self, value=_VISTA_INICIAL)
        for texto, clave in _VISTAS:
            boton_vista = ttk.Radiobutton(controles, text=texto, value=clave, variable=self._vista,
                                          command=self._pulsar_vista, bootstyle=ButtonStyle.TOGGLE)
            boton_vista.pack(side="left", padx=(0, Spacing.XS))
            texto_normal(boton_vista)
        ttk.Frame(controles, width=Spacing.LG).pack(side="left")
        self._rango = tk.StringVar(master=self, value=_RANGO_INICIAL)
        for texto, clave in _RANGOS:
            boton_rango = ttk.Radiobutton(controles, text=texto, value=clave, variable=self._rango,
                                          command=self._pulsar_rango, bootstyle=ButtonStyle.TOGGLE)
            boton_rango.pack(side="left", padx=(0, Spacing.XS))
            texto_normal(boton_rango)
        ttk.Label(controles, text="Arrastra sobre el gráfico para acercar un tramo · doble clic para volver",
                  font=Fonts.SMALL).pack(side="right")
        self._boton_zoom = ActionButton(controles, "Quitar zoom", self._pulsar_quitar_zoom, estilo=ButtonStyle.LINK)

        self._grafico = ReconstruccionChart(detalle, alto=320, vista=_VISTA_INICIAL, rango=_RANGO_INICIAL)
        self._grafico.pack(fill="x")
        self._grafico.al_cambiar_zoom(self._al_cambiar_zoom)
        self._titulo_hallazgos = ttk.Label(detalle, text="Qué se encontró", font=Fonts.VALUE)
        self._titulo_hallazgos.pack(anchor="w", pady=(Spacing.MD, Spacing.XS))
        self._tabla_hallazgos = DataTable(detalle, _COLUMNAS_HALLAZGOS, alto=5)
        self._tabla_hallazgos.pack(fill="x")
        ttk.Label(detalle, text=_NOTA, font=Fonts.SMALL, justify="left", wraplength=900).pack(
            anchor="w", pady=(Spacing.SM, 0))

    def vincular_acciones(self, al_analizar: Callable[[], None]) -> None:
        self._al_analizar = al_analizar

    @property
    def ocupado(self) -> bool:
        return self._boton.ocupado

    # ------------------------------------------- lo que el controlador ordena
    def establecer_ocupado(self, ocupado: bool) -> None:
        self._boton.establecer_ocupado(ocupado)
        if not ocupado:
            self._aviso.pack_forget()

    def mostrar_resultado(self, resultado: ResultadoReconstruccion) -> None:
        cuentas = resultado.cuentas
        self._cuentas = {str(a.id_cuenta): a for a in cuentas}
        self._pintar_cifras(cuentas)
        self._tabla.establecer_filas([self._fila(a) for a in cuentas])
        if self._tabla.seleccionado() not in self._cuentas and cuentas:
            primera = next((a for a in cuentas if a.estado != SANA), cuentas[0])      # la primera que pide atención
            self._tabla.seleccionar(str(primera.id_cuenta))
        if resultado.parcial:
            self._aviso.pack(side="left", padx=(Spacing.MD, 0))
        else:
            self._aviso.pack_forget()
        self._mostrar_detalle()

    # --------------------------------------------------------------- interno
    def _pintar_cifras(self, cuentas: List[AnalisisCuenta]) -> None:
        valores = {
            "cuentas": (len(cuentas), None),
            "sanas": (sum(1 for a in cuentas if a.estado == SANA), Colors.SUCCESS),
            "huecos": (sum(1 for a in cuentas if a.con_huecos), Colors.WARNING),
            "malas": (sum(a.fotos_malas for a in cuentas), Colors.WARNING),
            "no_cuadra": (sum(1 for a in cuentas if a.no_cuadra), Colors.DANGER),
            "horas": (sum(a.horas_sin_foto for a in cuentas), None),
        }
        for clave, (cantidad, color) in valores.items():
            texto = "%d h" % cantidad if clave == "horas" else str(cantidad)
            self._cifras[clave].configure(text=texto, **({"bootstyle": color} if color and cantidad > 0
                                                         else {"style": "TLabel"}))

    @staticmethod
    def _fila(a: AnalisisCuenta) -> Tuple[str, Tuple[str, ...], str]:
        cuenta = "%d · %s%s" % (a.id_cuenta, a.email, "" if a.con_operaciones else " · sin operaciones")
        dinero_texto = ("Cuadra" if not a.no_cuadra else
                        dinero(a.dinero_a_mano, a.moneda, con_signo=True) + " a mano" if a.dinero_a_mano else "Revisar")
        problemas = ([] + (["No cuadra"] if a.no_cuadra else []) + (["Sin fotos"] if a.sin_fotos else
                     ["Huecos"] if a.con_huecos else []) + (["Fotos malas"] if a.fotos_malas else []))
        return (str(a.id_cuenta),
                (cuenta, hace(a.ultima_foto), "todo" if a.sin_fotos else str(a.tramos_sin_foto),
                 "%d h" % a.horas_sin_foto, str(a.fotos_malas) if a.guardadas else "—", dinero_texto,
                 " · ".join(problemas) or "Sana"),
                "baja" if a.no_cuadra else "alerta" if problemas else "")

    @staticmethod
    def _fila_hallazgo(posicion: int, h: Hallazgo, moneda: str) -> Tuple[str, Tuple[str, ...], str]:
        etiqueta = "alerta" if h.tipo in (HUECO, FOTO_MALA) else "baja"
        if h.tipo == HUECO:
            tipo, detalle = "Hueco", "%d h sin foto" % h.horas
        elif h.tipo == FOTO_MALA:
            tipo = "Foto que no cuadra"
            detalle = "%s con %s que no cuadra con lo calculado: guardado %s, calculado %s" % (
                "1 foto" if h.fotos == 1 else "%d fotos" % h.fotos, h.motivo, dinero(h.guardado, moneda),
                dinero(h.corregido, moneda))
        elif h.tipo == DINERO_A_MANO:
            tipo = "Dinero a mano"
            detalle = "%s sin ninguna operación que lo explique (%s)" % (
                dinero(h.monto, moneda, con_signo=True),
                "fecha estimada al sembrar la auditoría" if h.estimado else "hecho desde «%s»" % h.motivo)
        elif h.tipo == CAPITAL_CAMBIADO:
            tipo, detalle = "Capital inicial", "El capital inicial cambió %s (desde «%s»)" % (
                dinero(h.monto, moneda, con_signo=True), h.motivo)
        elif h.tipo == EJECUCION_SIN_SALDO:
            tipo, detalle = "Operación sin saldo", "Una operación de %s no movió el saldo de la cuenta" % dinero(
                h.monto, moneda, con_signo=True)
        else:
            tipo, detalle = "Saldo desfasado", ("El saldo de hoy se aparta %s de lo que dicen las operaciones y la "
                                                "auditoría (¿falta sembrar la auditoría?)" % dinero(h.monto, moneda, con_signo=True))
        return str(posicion), (tipo, dia_y_hora(h.desde), dia_y_hora(h.hasta), detalle), etiqueta

    def _mostrar_detalle(self) -> None:
        iid = self._tabla.seleccionado()
        analisis = self._cuentas.get(iid) if iid is not None else None
        if analisis is self._mostrado:
            return                              # ya se ve esta cuenta (elegirla dos veces no redibuja)
        misma_cuenta = (analisis is not None and self._mostrado is not None
                        and analisis.id_cuenta == self._mostrado.id_cuenta)
        self._mostrado = analisis
        self._titulo.configure(text="Elige una cuenta de la tabla" if analisis is None
                               else "Cuenta %d · %s" % (analisis.id_cuenta, analisis.email))
        # Los mismos datos recalculados (más precios, «Analizar de nuevo») no sacan al usuario del tramo que acercó.
        self._grafico.establecer_analisis(analisis, conservar_zoom=misma_cuenta)
        self._pintar_hallazgos()

    def _pintar_hallazgos(self) -> None:
        """La lista «Qué se encontró»: todo lo de la cuenta o, con zoom, solo lo que ocurre en el tramo acercado."""
        analisis = self._mostrado
        hallazgos = [] if analisis is None else analisis.hallazgos
        titulo = "Qué se encontró"
        if analisis is not None and self._zoom is not None:
            hallazgos = hallazgos_entre(hallazgos, _momento(self._zoom[0]), _momento(self._zoom[1]))
            titulo = "Qué se encontró en el tramo elegido (%d de %d)" % (len(hallazgos), len(analisis.hallazgos))
        self._titulo_hallazgos.configure(text=titulo)
        self._tabla_hallazgos.establecer_filas(
            [] if analisis is None else [self._fila_hallazgo(i, h, analisis.moneda) for i, h in enumerate(hallazgos)])

    # --------------------------------------------------------- eventos de la UI
    def _pulsar_analizar(self) -> None:
        if self._al_analizar:
            self._al_analizar()

    def _al_cambiar_zoom(self, tramo: Optional[Tuple[float, float]]) -> None:
        """El botón «Quitar zoom» solo está mientras se ve un tramo acercado, y la lista muestra solo ese tramo."""
        self._zoom = tramo
        if tramo is not None:
            self._boton_zoom.pack(side="left", padx=(Spacing.MD, 0))
        else:
            self._boton_zoom.pack_forget()
        self._pintar_hallazgos()

    def _pulsar_quitar_zoom(self) -> None:
        self._grafico.quitar_zoom()

    def _pulsar_vista(self) -> None:
        self._grafico.establecer_vista(self._vista.get())

    def _pulsar_rango(self) -> None:
        self._grafico.establecer_rango(self._rango.get())
