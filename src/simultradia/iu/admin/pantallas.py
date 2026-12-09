"""Pantallas de administración (secciones del shell, solo visibles para administradores)."""
from simultradia.iu.admin.activos_controller import ActivosAdminController
from simultradia.iu.admin.activos_view import ActivosAdminView
from simultradia.iu.admin.ingesta_controller import IngestaController
from simultradia.iu.admin.ingesta_view import IngestaView
from simultradia.iu.admin.modelos_ia_controller import ModelosIAController
from simultradia.iu.admin.modelos_ia_view import ModelosIAView
from simultradia.iu.admin.reconstruccion_controller import ReconstruccionController
from simultradia.iu.admin.reconstruccion_view import ReconstruccionView
from simultradia.iu.admin.usuarios_controller import UsuariosController
from simultradia.iu.admin.usuarios_view import UsuariosView


def _usuarios(padre, nav):
    vista = UsuariosView(padre)
    UsuariosController(vista, nav.servicios.usuario_admin, nav.session).cargar()
    return vista


def _activos(padre, nav):
    vista = ActivosAdminView(padre)
    ActivosAdminController(vista, nav.servicios.activo_admin, nav.servicios.fuente_admin,
                           nav.session).cargar()
    return vista


def _ingesta(padre, nav):
    vista = IngestaView(padre)
    IngestaController(vista, nav.servicios.ingesta, nav.servicios.fuente_admin, nav.session).cargar()
    return vista


def _modelos_ia(padre, nav):
    vista = ModelosIAView(padre)
    ModelosIAController(vista, nav.servicios.modelo_volatilidad, nav.servicios.volatilidad, nav.session).cargar()
    return vista


def _reconstruccion(padre, nav):
    vista = ReconstruccionView(padre)
    ReconstruccionController(vista, nav.servicios.reconstruccion, nav.session).cargar()
    return vista


def registrar(navegador) -> None:
    navegador.registrar("admin_usuarios", _usuarios, en_shell=True)
    navegador.registrar("admin_activos", _activos, en_shell=True)
    navegador.registrar("admin_ingesta", _ingesta, en_shell=True)
    navegador.registrar("admin_modelos_ia", _modelos_ia, en_shell=True)
    navegador.registrar("admin_reconstruccion", _reconstruccion, en_shell=True)
