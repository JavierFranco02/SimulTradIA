"""Controlador de Administración · Reconstruir patrimonio. Carga en dos etapas para que la tabla aparezca enseguida:
primero `listar` (solo la base: huecos, dinero y fotos con saldo incoherente) y, sin que el usuario espere, `analizar`
(con las velas, que puede bajar de internet y tarda) que completa los precios. Se repite con «Analizar de nuevo». El
botón queda quieto hasta que termina la segunda etapa. Es solo lectura: no hay nada que guardar."""
from simultradia.iu.base.panel_controller import PanelController


class ReconstruccionController(PanelController):
    def __init__(self, vista, reconstruccion_service, session):
        super().__init__(vista)
        self._servicio = reconstruccion_service
        self._session = session
        vista.vincular_acciones(al_analizar=self.analizar)

    def cargar(self) -> None:
        self.analizar()

    def analizar(self) -> None:
        if self._vista.ocupado:
            return                      # ya hay un análisis en curso
        actor = self._session.usuario
        self._vista.establecer_ocupado(True)
        self._ejecutar(lambda: self._servicio.listar(actor),
                       al_terminar=self._al_listar, al_fallar=self._al_fallar_analisis)

    # --------------------------------------------------------------- interno
    def _al_listar(self, resultado) -> None:
        self._vista.mostrar_resultado(resultado)         # ya se ve la tabla; faltan los precios
        actor = self._session.usuario
        self._ejecutar(lambda: self._servicio.analizar(actor),
                       al_terminar=self._al_analizar, al_fallar=self._al_fallar_analisis)

    def _al_analizar(self, resultado) -> None:
        self._vista.establecer_ocupado(False)
        self._vista.mostrar_resultado(resultado)
        if resultado.avisos:
            self._vista.mostrar_error("Algunas velas no se pudieron bajar; la reconstrucción usa solo las guardadas "
                                      "en esos activos:\n" + "\n".join(resultado.avisos[:5]))

    def _al_fallar_analisis(self, error: Exception) -> None:
        self._vista.establecer_ocupado(False)
        self._al_fallar(error)
