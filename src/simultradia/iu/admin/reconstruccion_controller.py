"""Controlador de Administración · Reconstruir patrimonio: pide el análisis de todas las cuentas (al abrir y cuando se
pulsa «Analizar de nuevo») y se lo pasa a la vista. Tarda (puede bajar velas de internet): corre en segundo plano con el
botón quieto. Es solo lectura: no hay nada que guardar."""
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
        self._ejecutar(lambda: self._servicio.analizar(actor),
                       al_terminar=self._al_analizar, al_fallar=self._al_fallar_analisis)

    # --------------------------------------------------------------- interno
    def _al_analizar(self, resultado) -> None:
        self._vista.establecer_ocupado(False)
        self._vista.mostrar_resultado(resultado)
        if resultado.avisos:
            self._vista.mostrar_error("Algunas velas no se pudieron bajar; la reconstrucción usa solo las guardadas "
                                      "en esos activos:\n" + "\n".join(resultado.avisos[:5]))

    def _al_fallar_analisis(self, error: Exception) -> None:
        self._vista.establecer_ocupado(False)
        self._al_fallar(error)
