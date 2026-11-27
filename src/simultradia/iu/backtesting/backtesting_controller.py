"""Controlador de Backtesting: carga los activos y lo guardado, ejecuta la simulación y guarda o borra lo que se pida.

  - No refresca solo: no hay nada que cambie con el tiempo (es el pasado). Se pide el estado al abrir y después de
    guardar o borrar.
  - Elegir una plantilla o una estrategia guardada solo vuelve a escribir las reglas en el formulario: no llama al
    servicio (las estrategias ya llegaron con el estado).
  - Ejecutar corre en segundo plano con el botón «ocupado». El resultado queda en el controlador para poder guardarlo.
  - Si el usuario sale de la pantalla mientras corre, el resultado se descarta (lo garantiza PanelController).
  - Los resultados salen en el mismo panel donde se arma la estrategia; no se cambia de pestaña al ejecutar.
  - Cada condición se arma en una ventana; aquí se comprueba (sin base de datos, al instante) y, si está bien, pasa
    a la tabla de condiciones; si no, el error sale bajo el campo de la ventana, que sigue abierta.
"""
from typing import Dict, Optional

from simultradia.core.exceptions import DatosInvalidos
from simultradia.domain.entities.estrategia_entity import Estrategia
from simultradia.domain.reglas.estrategia import PLANTILLAS
from simultradia.iu.base.panel_controller import PanelController

_PLANTILLA_INICIAL = "plantilla:cruce_medias"


class BacktestingController(PanelController):
    def __init__(self, vista, backtesting_service, mercado_service, session):
        super().__init__(vista)
        self._servicio = backtesting_service
        self._mercado = mercado_service
        self._session = session
        self._resultado = None                       # el último resultado mostrado (lo que «Guardar resultado» guarda)
        self._estrategias: Dict[int, Estrategia] = {}
        self._inicializado = False
        vista.vincular_acciones(
            al_elegir_plantilla=self.elegir_plantilla, al_ejecutar=self.ejecutar,
            al_guardar_estrategia=self.guardar_estrategia, al_guardar_resultado=self.guardar_resultado,
            al_agregar_condicion=self.agregar_condicion, al_ver_prueba=self.ver_prueba, al_borrar_prueba=self.borrar_prueba,
            al_usar_estrategia=self.usar_estrategia, al_borrar_estrategia=self.borrar_estrategia)

    def cargar(self) -> None:
        """Pide los activos y lo guardado; al llegar, llena la pantalla (la primera vez, con la plantilla inicial)."""
        actor = self._session.usuario
        self._ejecutar(lambda: (self._mercado.obtener_panel().items, self._servicio.obtener_estado(actor)),
                       al_terminar=self._al_cargar)

    def elegir_plantilla(self, clave: str) -> None:
        tipo, _, nombre = clave.partition(":")
        if tipo == "plantilla" and nombre in PLANTILLAS:
            self._vista.establecer_reglas(PLANTILLAS[nombre].reglas)
        elif tipo == "estrategia" and nombre.isdigit() and int(nombre) in self._estrategias:
            self._vista.establecer_reglas(self._estrategias[int(nombre)].reglas)

    def ejecutar(self) -> None:
        if self._vista.ocupado:
            return   # ya hay una simulación en curso
        solicitud, actor = self._vista.solicitud(), self._session.usuario
        self._vista.establecer_ocupado(True)
        self._ejecutar(lambda: self._servicio.ejecutar(actor, solicitud),
                       al_terminar=self._al_resultado, al_fallar=self._al_fallar_ejecutar)

    def agregar_condicion(self, grupo: str, condicion) -> None:
        """`grupo` es «entrada» (compra) o «salida» (venta)."""
        self._vista.limpiar_errores_dialogo()
        try:
            condicion = self._servicio.validar_condicion(condicion)
        except DatosInvalidos as error:
            self._vista.mostrar_errores_dialogo(error.errores)
            return
        self._vista.cerrar_dialogo()
        self._vista.agregar_condicion(grupo, condicion)

    def guardar_estrategia(self, nombre: str) -> None:
        reglas, actor = self._vista.solicitud().reglas, self._session.usuario
        self._vista.limpiar_errores_dialogo()
        self._ejecutar(lambda: self._servicio.guardar_estrategia(actor, nombre, reglas),
                       al_terminar=self._al_guardar_estrategia, al_fallar=self._al_fallar_nombre)

    def guardar_resultado(self, nombre: str) -> None:
        if self._resultado is None:
            return
        resultado, actor = self._resultado, self._session.usuario
        self._vista.limpiar_errores_dialogo()
        self._ejecutar(lambda: self._servicio.guardar_resultado(actor, nombre, resultado),
                       al_terminar=self._al_guardar_resultado, al_fallar=self._al_fallar_nombre)

    def ver_prueba(self) -> None:
        id_backtest = self._vista.prueba_elegida()
        if id_backtest is None:
            return
        actor = self._session.usuario
        self._ejecutar(lambda: self._servicio.abrir(actor, id_backtest), al_terminar=self._al_abrir)

    def borrar_prueba(self) -> None:
        id_backtest = self._vista.prueba_elegida()
        if id_backtest is None or not self._vista.confirmar("¿Borrar esta prueba guardada?"):
            return
        actor = self._session.usuario
        self._ejecutar(lambda: self._servicio.borrar_prueba(actor, id_backtest),
                       al_terminar=lambda _resultado: self._pedir_estado())

    def usar_estrategia(self) -> None:
        id_estrategia = self._vista.estrategia_elegida()
        if id_estrategia is None or id_estrategia not in self._estrategias:
            return
        self._vista.establecer_plantilla("estrategia:%d" % id_estrategia)
        self._vista.establecer_reglas(self._estrategias[id_estrategia].reglas)
        self._vista.ir_a("nueva")

    def borrar_estrategia(self) -> None:
        id_estrategia = self._vista.estrategia_elegida()
        if id_estrategia is None or not self._vista.confirmar("¿Borrar esta estrategia guardada?"):
            return
        actor = self._session.usuario
        self._ejecutar(lambda: self._servicio.borrar_estrategia(actor, id_estrategia),
                       al_terminar=lambda _resultado: self._pedir_estado())

    # --------------------------------------------------------------- interno
    def _pedir_estado(self) -> None:
        actor = self._session.usuario
        self._ejecutar(lambda: self._servicio.obtener_estado(actor), al_terminar=self._mostrar_estado)

    def _al_cargar(self, resultado) -> None:
        items, estado = resultado
        self._vista.establecer_activos(items)
        self._mostrar_estado(estado)
        if not self._inicializado:
            self._inicializado = True
            self._vista.establecer_plantilla(_PLANTILLA_INICIAL)
            self.elegir_plantilla(_PLANTILLA_INICIAL)

    def _mostrar_estado(self, estado) -> None:
        self._estrategias = {e.id_estrategia: e for e in estado.estrategias}
        self._vista.establecer_plantillas(estado.estrategias)
        self._vista.mostrar_pruebas(estado.pruebas)
        self._vista.mostrar_estrategias(estado.estrategias)

    def _al_resultado(self, resultado) -> None:
        self._vista.establecer_ocupado(False)
        self._resultado = resultado
        self._vista.mostrar_resultado(resultado)

    def _al_abrir(self, resultado) -> None:
        self._resultado = resultado
        self._vista.cargar_prueba(resultado)
        self._vista.mostrar_resultado(resultado)
        self._vista.ir_a("nueva")

    def _al_guardar_estrategia(self, _estrategia) -> None:
        self._vista.cerrar_dialogo()
        self._vista.mostrar_exito("Estrategia guardada. La encuentras en la lista de plantillas y en «Mis pruebas».")
        self._pedir_estado()

    def _al_guardar_resultado(self, _id_backtest) -> None:
        self._vista.cerrar_dialogo()
        self._vista.mostrar_exito("Resultado guardado en «Mis pruebas».")
        self._pedir_estado()

    def _al_fallar_ejecutar(self, error: Exception) -> None:
        self._vista.establecer_ocupado(False)
        self._al_fallar(error)

    def _al_fallar_nombre(self, error: Exception) -> None:
        if isinstance(error, DatosInvalidos):
            self._vista.mostrar_errores_dialogo(error.errores)       # «nombre» bajo su campo; lo demás, en un diálogo
        else:
            self._al_fallar(error)
