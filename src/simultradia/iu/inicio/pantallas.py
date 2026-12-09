"""Sección "inicio" (dentro del shell): el usuario ve cómo va su cuenta; el administrador, el estado del sistema."""
from simultradia.iu.inicio.inicio_admin_view import InicioAdminView
from simultradia.iu.inicio.inicio_controller import InicioAdminController, InicioUsuarioController
from simultradia.iu.inicio.inicio_usuario_view import InicioUsuarioView


def _inicio(padre, nav):
    if nav.session.es_admin:
        vista = InicioAdminView(padre)
        InicioAdminController(vista, nav.servicios.inicio, nav.session, nav).cargar()
    else:
        vista = InicioUsuarioView(padre, nav.session.usuario.nombre)
        InicioUsuarioController(vista, nav.servicios.inicio, nav.session, nav).cargar()
    return vista


def registrar(navegador) -> None:
    navegador.registrar("inicio", _inicio, en_shell=True)
