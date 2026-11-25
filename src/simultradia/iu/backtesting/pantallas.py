"""Sección "backtesting" (dentro del shell): probar una estrategia con datos del pasado."""
from simultradia.iu.backtesting.backtesting_controller import BacktestingController
from simultradia.iu.backtesting.backtesting_view import BacktestingView


def _backtesting(padre, nav):
    vista = BacktestingView(padre)
    BacktestingController(vista, nav.servicios.backtesting, nav.servicios.mercado, nav.session).cargar()
    return vista


def registrar(navegador) -> None:
    navegador.registrar("backtesting", _backtesting, en_shell=True)
