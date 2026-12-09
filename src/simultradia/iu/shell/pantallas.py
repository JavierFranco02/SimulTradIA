"""El shell ("home"): ventana principal con menú lateral y contenido intercambiable.

Para agregar una sección al menú: regístrala (con en_shell=True) en el pantallas.py de
su módulo y súmala a _MENU.
"""
from simultradia.iu.shell.shell_controller import ShellController
from simultradia.iu.shell.shell_view import ShellView

# (nombre de la pantalla, texto del botón, solo administrador)
_MENU = (
    ("inicio", "Inicio", False),
    ("mercado", "Mercado", False),
    ("ia", "Predicciones IA", False),
    ("operar", "Operar", False),
    ("portafolio", "Portafolio", False),
    ("backtesting", "Backtesting", False),
    ("replay", "Replay", False),
    ("admin_usuarios", "Usuarios", True),
    ("admin_activos", "Activos", True),
    ("admin_ingesta", "Ingesta de datos", True),
    ("admin_modelos_ia", "Modelos de IA", True),
    ("admin_reconstruccion", "Reconstruir patrimonio", True),
)
# Secciones que el administrador no ve: él gestiona, no opera (no tiene cuenta simulada).
_SOLO_USUARIOS = ("operar", "portafolio", "backtesting", "replay")


def _home(padre, nav):
    es_admin = nav.session.es_admin
    menu = [(nombre, texto) for nombre, texto, solo_admin in _MENU
            if not solo_admin and not (es_admin and nombre in _SOLO_USUARIOS)]
    menu_admin = [(nombre, texto) for nombre, texto, solo_admin in _MENU if solo_admin and es_admin]
    vista = ShellView(padre, nav.session.usuario, menu, menu_admin)
    ShellController(vista, nav.session, nav)
    return vista


def registrar(navegador) -> None:
    navegador.registrar("home", _home, tamano=(1280, 780), minimo=(900, 600),
                        seccion_inicial="inicio")
