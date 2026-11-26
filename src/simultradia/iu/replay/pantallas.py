"""Sección "replay" (dentro del shell): repasar un tramo del pasado vela a vela y operar en él."""
from simultradia.iu.replay.replay_controller import ReplayController
from simultradia.iu.replay.replay_view import ReplayView


def _replay(padre, nav):
    vista = ReplayView(padre)
    ReplayController(vista, nav.servicios.replay, nav.session).cargar()
    return vista


def registrar(navegador) -> None:
    navegador.registrar("replay", _replay, en_shell=True)
