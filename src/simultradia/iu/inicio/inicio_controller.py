"""Controladores de Inicio (usuario y administrador): piden el resumen cada pocos segundos y se lo pasan a la vista.

  - Una sola consulta a la vez: si la anterior no ha terminado, el ciclo siguiente la espera.
  - Se pide TODO de una vez (una sola llamada al servicio): así no se agota el pool de conexiones.
  - Si la consulta falla y sigue fallando, el error se avisa una sola vez (no un diálogo cada ciclo).
  - Los enlaces de las tarjetas («Ver en Operar ▸»...) solo navegan: el detalle vive en cada sección.
"""
from simultradia.iu.base.panel_controller import PanelController

_CADA_MS = 15000


class _InicioController(PanelController):
    def __init__(self, vista, inicio_service, session, navegador):
        super().__init__(vista)
        self._servicio = inicio_service
        self._session = session
        self._navegador = navegador
        self._consultando = False
        vista.vincular_acciones(al_ir_a=self.ir_a)

    def cargar(self) -> None:
        """Primera carga y, desde ahí, refresco automático mientras la pantalla siga viva."""
        self._ciclo()

    def ir_a(self, seccion: str) -> None:
        self._navegador.ir_a(seccion)

    def _obtener(self, actor):
        raise NotImplementedError

    # --------------------------------------------------------------- interno
    def _ciclo(self) -> None:
        if not self._vista.esta_viva():
            return
        self._pedir()
        self._vista.programar(_CADA_MS, self._ciclo)

    def _pedir(self) -> None:
        if self._consultando:
            return
        self._consultando = True
        actor = self._session.usuario
        self._ejecutar(lambda: self._obtener(actor), al_terminar=self._al_cargar, al_fallar=self._al_fallar_carga)

    def _al_cargar(self, resumen) -> None:
        self._consultando = False
        self._recuperado("resumen")
        self._vista.mostrar_resumen(resumen)

    def _al_fallar_carga(self, error: Exception) -> None:
        self._consultando = False
        self._avisar_una_vez("resumen", error)


class InicioUsuarioController(_InicioController):
    def _obtener(self, actor):
        return self._servicio.resumen_usuario(actor)


class InicioAdminController(_InicioController):
    def _obtener(self, actor):
        return self._servicio.resumen_admin(actor)
