"""Ventana emergente de Replay: elegir activo, intervalo y rango de fechas para empezar una sesión nueva.

Vista pasiva: ReplayView la abre y le reenvía los errores que ordena el controlador. Las fechas se eligen en un
calendario (o se escriben); el rango por omisión es de las últimas semanas, que cabe en el tope de velas.
"""
from datetime import date, timedelta
from decimal import Decimal
from typing import Callable, List, Optional

import ttkbootstrap as ttk

from simultradia.domain.enums import IntervaloVela
from simultradia.domain.reglas.replay import TOPE_VELAS
from simultradia.iu.components import ActionButton, DateField, Dialogo, FormField, SelectField
from simultradia.iu.formato import unidades
from simultradia.iu.styles import Fonts, Spacing
from simultradia.services.replay_service import OpcionActivo

_INTERVALOS = ((IntervaloVela.M15.value, "15 minutos"), (IntervaloVela.H1.value, "1 hora"),
               (IntervaloVela.D1.value, "1 día"))
# Días del rango que se proponen según el intervalo (caben de sobra en el tope de velas).
_DIAS_POR_OMISION = {IntervaloVela.M15: 7, IntervaloVela.H1: 30, IntervaloVela.D1: 180}
_CAPITAL_POR_OMISION = "10000"


class NuevaSesionDialog(Dialogo):
    def __init__(self, padre, opciones: List[OpcionActivo], al_comenzar: Callable[..., None]):
        super().__init__(padre, "Nueva sesión de replay")
        self._opciones = {str(o.activo.id_activo): o for o in opciones}
        self._al_comenzar = al_comenzar
        ttk.Label(self.formulario, font=Fonts.SMALL, justify="left", wraplength=380,
                  text="Elige un tramo del pasado. Las velas avanzan cuando tú lo decides y las futuras no se ven. "
                       "Operas con dinero virtual en una cuenta aparte: no afecta a tu cuenta real."
                  ).pack(anchor="w", pady=(Spacing.SM, 0))
        self._activo = SelectField(self.formulario, "Activo",
                                   [(clave, "%s · %s" % (o.activo.ticker, o.activo.nombre))
                                    for clave, o in self._opciones.items()], ancho=40)
        self._activo.pack(fill="x")
        self._activo.al_cambiar(self._al_cambiar_eleccion)
        self._intervalo = SelectField(self.formulario, "Intervalo de las velas", _INTERVALOS, ancho=40)
        self._intervalo.establecer(IntervaloVela.H1.value)
        self._intervalo.pack(fill="x")
        self._intervalo.al_cambiar(self._al_cambiar_intervalo)
        self._inicio = DateField(self.formulario, "Desde")
        self._inicio.pack(fill="x")
        self._fin = DateField(self.formulario, "Hasta (inclusive)")
        self._fin.pack(fill="x")
        self._nota = ttk.Label(self.formulario, text="", font=Fonts.SMALL, justify="left", wraplength=380)
        self._nota.pack(anchor="w", pady=(Spacing.XS, 0))
        self._capital = FormField(self.formulario, "Capital inicial", ancho=40)
        self._capital.pack(fill="x")
        self._capital.establecer(_CAPITAL_POR_OMISION)
        self._campos = {"fecha_inicio": self._inicio, "fecha_fin": self._fin, "capital": self._capital}

        self._boton = ActionButton(self.botones, "Comenzar", self._pulsar_comenzar, "Descargando velas...")
        self._boton.pack(side="right")
        self._proponer_fechas()
        self._actualizar_nota()
        self._presentar()

    # ------------------------------------------------------ lo que el controlador ordena
    def establecer_ocupado(self, ocupado: bool) -> None:
        self._boton.establecer_ocupado(ocupado)

    # --------------------------------------------------------------- interno
    def _intervalo_elegido(self) -> Optional[IntervaloVela]:
        clave = self._intervalo.obtener()
        return IntervaloVela(clave) if clave else None

    def _proponer_fechas(self) -> None:
        """Las últimas semanas (que terminan ayer), o desde el primer día disponible si la fuente no llega tan atrás."""
        intervalo = self._intervalo_elegido()
        fin = date.today() - timedelta(days=1)
        inicio = fin - timedelta(days=_DIAS_POR_OMISION.get(intervalo, 30))
        opcion = self._opciones.get(self._activo.obtener() or "")
        primero = opcion.primer_dia.get(intervalo) if opcion else None
        if primero is not None and inicio < primero:
            inicio = min(primero, fin)
        self._inicio.establecer(inicio)
        self._fin.establecer(fin)

    def _actualizar_nota(self) -> None:
        intervalo = self._intervalo_elegido()
        opcion = self._opciones.get(self._activo.obtener() or "")
        texto = "Máximo %s velas por sesión." % unidades(Decimal(TOPE_VELAS))
        primero = opcion.primer_dia.get(intervalo) if opcion else None
        if primero is not None:
            texto += " %s entrega velas de %s solo desde el %s." % (
                opcion.activo.fuente, intervalo.value, primero.strftime("%d/%m/%Y"))
        self._nota.configure(text=texto)

    def _al_cambiar_eleccion(self) -> None:
        self._proponer_fechas()
        self._actualizar_nota()

    def _al_cambiar_intervalo(self) -> None:
        self._proponer_fechas()
        self._actualizar_nota()

    def _pulsar_comenzar(self) -> None:
        clave = self._activo.obtener()
        self._al_comenzar(int(clave) if clave else None, self._intervalo_elegido(), self._inicio.obtener(),
                          self._fin.obtener(), self._capital.obtener())
