"""Controlador de Replay: abre o reanuda la sesión, avanza las velas (a mano o reproduciendo) y lanza las órdenes.

  - Al abrir pide el estado de la sesión en curso; si no hay ninguna, abre la ventana de «Nueva sesión» y pide el
    historial de sesiones terminadas (que se ve en esa misma pantalla: al elegir una se ve su resultado a la derecha,
    y se puede eliminar). Al terminar una sesión se vuelve a ese historial con la recién terminada elegida.
  - «Reproducir» avanza solo, a la velocidad elegida: pide un avance, espera su respuesta y programa el siguiente
    (nunca hay dos avances a la vez). Se pausa sola al llegar al final y, si el usuario lo pidió, cuando una orden
    límite o un stop-loss / take-profit se ejecuta.
  - Después de cada cambio se vuelve a pedir TODO el estado de una vez. Cada petición lleva un número: si llega una
    vieja, se descarta.
  - Antes de enviar una orden se valida y se pide confirmación; mientras se envía no se acepta otra.
"""
from simultradia.core.exceptions import DatosInvalidos, ErrorAplicacion
from simultradia.domain.enums import LadoOrden
from simultradia.iu.base.panel_controller import PanelController


class ReplayController(PanelController):
    def __init__(self, vista, replay_service, session):
        super().__init__(vista)
        self._servicio = replay_service
        self._session = session
        self._estado = None               # lo último que se supo de la sesión (None mientras llega o sin sesión)
        self._solicitud = 0
        self._reproduciendo = False
        self._avanzando = False
        self._al_final = False
        self._abriendo = False            # ya se pidió la lista de activos para la ventana de nueva sesión
        self._creando = False             # ya se pidió crear una sesión y la respuesta no ha llegado
        self._detalle = 0                 # número de la última petición de detalle (las viejas se descartan)
        self._elegir = None               # sesión recién terminada: queda elegida al llegar el historial
        vista.vincular_acciones(
            al_nueva_sesion=self.nueva_sesion, al_comenzar=self.comenzar, al_reproducir=self.alternar_reproduccion,
            al_avanzar=self.avanzar, al_cambiar_velocidad=self._cambiar_velocidad,
            al_cambiar_orden=self._actualizar_estimacion, al_cambiar_lado=self.cambiar_lado,
            al_porcentaje=self.elegir_porcentaje, al_enviar=self.enviar, al_cerrar_posicion=self.cerrar_posicion,
            al_cancelar_orden=self.cancelar_orden, al_guardar_proteccion=self.guardar_proteccion,
            al_terminar=self.terminar, al_elegir_sesion=self.elegir_sesion, al_eliminar_sesion=self.eliminar_sesion)

    def cargar(self) -> None:
        """Pide la sesión en curso; si no hay, ofrece empezar una."""
        self._pedir_estado(primera=True)

    # ---------------------------------------------------------------- sesión
    def nueva_sesion(self) -> None:
        if self._abriendo:
            return
        self._abriendo = True
        actor = self._session.usuario
        self._ejecutar(lambda: self._servicio.listar_opciones(actor), al_terminar=self._al_opciones,
                       al_fallar=self._al_fallar_opciones)

    def comenzar(self, id_activo, intervalo, inicio, fin, capital) -> None:
        """Lo que escribió la ventana de nueva sesión: descarga el rango (lento: segundo plano) y abre la sesión."""
        if self._creando:       # la descarga tarda: un segundo clic no debe pedir otra sesión
            return
        self._creando = True
        actor = self._session.usuario
        self._vista.limpiar_errores_dialogo()
        self._vista.establecer_ocupado_dialogo(True)
        self._ejecutar(lambda: self._servicio.crear_sesion(actor, id_activo, intervalo, inicio, fin, capital),
                       al_terminar=self._al_sesion_creada, al_fallar=self._al_fallar_creacion)

    def terminar(self) -> None:
        if self._estado is None or self._vista.ocupado:
            return
        if not self._vista.confirmar("¿Terminar la sesión? Lo que tengas abierto se vende al último precio y verás "
                                     "tu resultado."):
            return
        self._pausar()
        actor = self._session.usuario
        self._lanzar(lambda: self._servicio.terminar(actor), self._al_terminada)

    # ---------------------------------------------------------------- historial
    def _pedir_historial(self) -> None:
        actor = self._session.usuario
        self._ejecutar(lambda: self._servicio.listar_historial(actor), al_terminar=self._al_historial,
                       al_fallar=lambda error: self._avisar_una_vez("historial", error))

    def _al_historial(self, sesiones) -> None:
        self._recuperado("historial")
        elegir, self._elegir = self._elegir, None
        self._vista.mostrar_historial(sesiones, elegir)

    def elegir_sesion(self, id_sesion) -> None:
        """Se eligió (o se dejó de elegir) una sesión de la lista: pide su resultado para mostrarlo al lado."""
        self._detalle += 1
        numero, actor = self._detalle, self._session.usuario
        if not id_sesion:
            self._vista.mostrar_detalle(None)
            return
        self._ejecutar(lambda: self._servicio.detalle(actor, int(id_sesion)),
                       al_terminar=lambda resultado: self._al_detalle(numero, resultado),
                       al_fallar=lambda error: self._al_fallar_detalle(numero, error))

    def _al_detalle(self, numero: int, resultado) -> None:
        if numero == self._detalle:
            self._vista.mostrar_detalle(resultado)

    def _al_fallar_detalle(self, numero: int, error: Exception) -> None:
        if numero == self._detalle:
            self._al_fallar(error)

    def eliminar_sesion(self, id_sesion: str) -> None:
        if not id_sesion or self._vista.ocupado:
            return
        if not self._vista.confirmar("¿Eliminar esta sesión del historial? Se borran su resultado, sus operaciones y su "
                                     "curva. No se puede deshacer."):
            return
        actor = self._session.usuario
        self._lanzar(lambda: self._servicio.eliminar_sesion(actor, int(id_sesion)), self._al_eliminada)

    def _al_eliminada(self, _resultado) -> None:
        self._vista.establecer_ocupado(False)
        self._pedir_historial()

    # ------------------------------------------------------------ reproducción
    def avanzar(self, pasos: int) -> None:
        """Avanza `pasos` velas a mano (pausa la reproducción si estaba corriendo)."""
        self._pausar()
        self._pedir_avance(pasos)

    def alternar_reproduccion(self) -> None:
        if self._reproduciendo:
            self._pausar()
            return
        if self._estado is None or self._al_final:
            return
        self._reproduciendo = True
        self._vista.establecer_reproduciendo(True)
        self._tick()

    def _pausar(self) -> None:
        if self._reproduciendo:
            self._reproduciendo = False
            self._vista.establecer_reproduciendo(False)

    def _cambiar_velocidad(self) -> None:
        pass        # la nueva velocidad se lee en el próximo ciclo

    def _tick(self) -> None:
        if not self._reproduciendo or not self._vista.esta_viva():
            return
        _ms, pasos = self._vista.velocidad()
        if not self._pedir_avance(pasos):
            self._pausar()          # no hay nada que avanzar: que el botón no se quede en «Pausar»

    def _pedir_avance(self, pasos: int) -> bool:
        """Pide el avance. False si no se pudo pedir (ya hay uno en curso, no hay sesión o ya se llegó al final)."""
        if self._avanzando or self._al_final or self._estado is None:
            return False
        self._avanzando = True
        self._vista.establecer_avanzando(True)
        actor = self._session.usuario
        self._ejecutar(lambda: self._servicio.avanzar(actor, pasos), al_terminar=self._al_avance,
                       al_fallar=self._al_fallar_avance)
        return True

    def _al_avance(self, resultado) -> None:
        self._avanzando = False
        self._al_final = resultado.llego_al_final
        if resultado.eventos:
            self._vista.mostrar_eventos(resultado.eventos)
            if self._vista.pausar_en_eventos():
                self._pausar()
        if self._al_final:
            self._pausar()
        self._pedir_estado()
        if self._reproduciendo:
            ms, _pasos = self._vista.velocidad()
            self._vista.programar(ms, self._tick)

    def _al_fallar_avance(self, error: Exception) -> None:
        self._avanzando = False
        self._pausar()
        self._vista.establecer_avanzando(self._al_final)
        self._al_fallar(error)

    # ------------------------------------------------------------------ operar
    def cambiar_lado(self) -> None:
        """Comprar <-> Vender. Al vender se propone la posición entera; al comprar, la caja queda vacía."""
        resumen = self._resumen()
        posicion = resumen.posicion if resumen is not None else None
        if self._vista.solicitud().lado == LadoOrden.VENTA and posicion is not None:
            self._vista.establecer_cantidad(posicion.cantidad)
        else:
            self._vista.limpiar_cantidad()

    def elegir_porcentaje(self, porcentaje: int) -> None:
        resumen = self._resumen()
        if resumen is None:
            return
        actor = self._session.usuario
        try:
            self._vista.establecer_cantidad(
                self._servicio.cantidad_para(actor, resumen, self._vista.solicitud(), porcentaje))
        except ErrorAplicacion as error:
            self._al_fallar(error)

    def enviar(self) -> None:
        if self._vista.ocupado:
            return
        resumen = self._resumen()
        if resumen is None:
            self._vista.mostrar_error("Todavía no hay datos de la sesión. Espera un momento.")
            return
        solicitud, actor = self._vista.solicitud(), self._session.usuario
        try:
            self._servicio.estimar(actor, resumen, solicitud, self._estado.operar.patrimonio)   # que el error salga ANTES de confirmar
        except ErrorAplicacion as error:
            self._vista.mostrar_error(str(error))
            return
        if not self._vista.confirmar_orden():
            return
        self._lanzar(lambda: self._servicio.enviar(actor, solicitud), self._al_enviar)

    def cerrar_posicion(self) -> None:
        if not self._vista.hay_posicion_elegida() or self._vista.ocupado:
            return
        if not self._vista.confirmar("¿Vender toda tu posición al precio de mercado?"):
            return
        actor = self._session.usuario
        self._lanzar(lambda: self._servicio.vender_todo(actor), self._al_cerrar_posicion)

    def cancelar_orden(self) -> None:
        id_orden = self._vista.orden_pendiente_elegida()
        if id_orden is None or self._vista.ocupado:
            return
        if not self._vista.confirmar("¿Cancelar esta orden pendiente?"):
            return
        actor = self._session.usuario
        self._lanzar(lambda: self._servicio.cancelar_orden(actor, id_orden), self._al_cancelar)

    def guardar_proteccion(self, stop_loss: str, take_profit: str) -> None:
        actor = self._session.usuario
        self._vista.limpiar_errores_dialogo()
        self._ejecutar(lambda: self._servicio.editar_proteccion(actor, stop_loss, take_profit),
                       al_terminar=self._al_proteccion, al_fallar=self._al_fallar_dialogo)

    # --------------------------------------------------------------- interno
    def _resumen(self):
        return self._estado.operar.resumen if self._estado is not None else None

    def _pedir_estado(self, primera: bool = False) -> None:
        self._solicitud += 1
        numero, actor = self._solicitud, self._session.usuario
        self._ejecutar(lambda: self._servicio.obtener_estado(actor),
                       al_terminar=lambda estado: self._al_estado(numero, estado, primera),
                       al_fallar=lambda error: self._avisar_una_vez("estado", error))

    def _al_estado(self, numero: int, estado, primera: bool) -> None:
        if numero != self._solicitud:
            return
        self._recuperado("estado")
        self._estado = estado
        if estado is None:
            self._pausar()
            self._al_final = False
            self._vista.mostrar_sin_sesion()
            self._pedir_historial()
            if primera:
                self.nueva_sesion()
            return
        self._al_final = estado.al_final
        self._vista.mostrar_estado(estado)
        if estado.al_final:
            self._pausar()
        self._actualizar_estimacion()

    def _actualizar_estimacion(self) -> None:
        resumen = self._resumen()
        if resumen is None or not self._vista.solicitud().cantidad.strip():
            self._vista.mostrar_estimacion(None)
            return
        try:
            estimacion = self._servicio.estimar(self._session.usuario, resumen, self._vista.solicitud(),
                                                self._estado.operar.patrimonio)
        except ErrorAplicacion as error:
            self._vista.mostrar_error_estimacion(str(error))
            return
        self._vista.mostrar_estimacion(estimacion)

    def _lanzar(self, trabajo, al_terminar) -> None:
        self._vista.establecer_ocupado(True)
        self._ejecutar(trabajo, al_terminar=al_terminar, al_fallar=self._al_fallar_operar)

    def _al_opciones(self, opciones) -> None:
        self._abriendo = False
        self._vista.abrir_nueva_sesion(opciones)

    def _al_fallar_opciones(self, error: Exception) -> None:
        self._abriendo = False
        self._al_fallar(error)

    def _al_sesion_creada(self, _sesion) -> None:
        self._creando = False
        self._vista.cerrar_dialogo()
        self._vista.limpiar_eventos()
        self._al_final = False
        self._pedir_estado()

    def _al_fallar_creacion(self, error: Exception) -> None:
        self._creando = False
        self._vista.establecer_ocupado_dialogo(False)
        self._al_fallar_dialogo(error)

    def _al_fallar_dialogo(self, error: Exception) -> None:
        if isinstance(error, DatosInvalidos):
            self._vista.mostrar_errores_dialogo(error.errores)      # cada mensaje bajo su campo
        else:
            self._al_fallar(error)

    def _al_terminada(self, resultado) -> None:
        self._vista.establecer_ocupado(False)
        self._elegir = str(resultado.sesion.id_sesion)      # al volver al historial queda elegida esta
        self._pedir_estado()

    def _al_enviar(self, resultado) -> None:
        self._vista.establecer_ocupado(False)
        if resultado.ejecucion is not None:
            self._vista.mostrar_ejecucion(resultado.ejecucion)
        else:
            self._vista.mostrar_pendiente(resultado.pendiente)
        self._pedir_estado()

    def _al_cerrar_posicion(self, ejecucion) -> None:
        self._vista.establecer_ocupado(False)
        self._vista.mostrar_ejecucion(ejecucion)
        self._pedir_estado()

    def _al_cancelar(self, _resultado) -> None:
        self._vista.establecer_ocupado(False)
        self._vista.mostrar_exito("Orden cancelada.")
        self._pedir_estado()

    def _al_proteccion(self, _resultado) -> None:
        self._vista.cerrar_dialogo()
        self._vista.mostrar_exito("Stop-loss y take-profit guardados.")
        self._pedir_estado()

    def _al_fallar_operar(self, error: Exception) -> None:
        self._vista.establecer_ocupado(False)
        self._al_fallar(error)
