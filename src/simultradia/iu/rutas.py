"""Registro de TODAS las pantallas de la app.

Cada módulo de la interfaz tiene su `pantallas.py` con una función `registrar(navegador)`.
Para agregar un módulo nuevo: crea su carpeta en iu/ y suma una línea aquí.
"""
from simultradia.iu.admin import pantallas as admin
from simultradia.iu.auth import pantallas as auth
from simultradia.iu.backtesting import pantallas as backtesting
from simultradia.iu.ia import pantallas as ia
from simultradia.iu.inicio import pantallas as inicio
from simultradia.iu.mercado import pantallas as mercado
from simultradia.iu.operar import pantallas as operar
from simultradia.iu.portafolio import pantallas as portafolio
from simultradia.iu.replay import pantallas as replay
from simultradia.iu.shell import pantallas as shell


def registrar_pantallas(navegador) -> None:
    auth.registrar(navegador)
    shell.registrar(navegador)
    inicio.registrar(navegador)
    mercado.registrar(navegador)
    ia.registrar(navegador)
    operar.registrar(navegador)
    portafolio.registrar(navegador)
    replay.registrar(navegador)
    backtesting.registrar(navegador)
    admin.registrar(navegador)
