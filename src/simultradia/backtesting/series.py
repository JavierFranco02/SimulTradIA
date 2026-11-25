"""Calcula las series (indicadores) que usan las condiciones de una estrategia. Python puro."""
from typing import Dict, List, Optional, Sequence, Set

from simultradia.analisis.indicadores import bollinger, ema, macd, rsi, sma
from simultradia.domain.entities.vela_entity import Vela
from simultradia.domain.reglas.estrategia import SERIES, GrupoCondiciones, ReglasEstrategia

Valores = List[Optional[float]]


def claves_usadas(reglas: ReglasEstrategia) -> Set[str]:
    """Las series que aparecen en las condiciones (a izquierda o a derecha)."""
    claves: Set[str] = set()
    for grupo in (reglas.entrada, reglas.salida):
        for c in grupo.condiciones:
            claves.add(c.izquierda)
            if isinstance(c.derecha, str):
                claves.add(c.derecha)
    return claves


def calcular_series(velas: Sequence[Vela], claves: Set[str]) -> Dict[str, Valores]:
    """Una lista por clave, del mismo largo que `velas`; None donde aún no hay datos suficientes.
    float solo para señales: el dinero de la simulación sigue en Decimal."""
    cierres = [float(v.cierre) for v in velas]
    series: Dict[str, Valores] = {}
    for clave in claves:
        s = SERIES[clave]
        if s.tipo == "cierre":
            series[clave] = list(cierres)
        elif s.tipo == "sma":
            series[clave] = sma(cierres, s.parametros[0])
        elif s.tipo == "ema":
            series[clave] = ema(cierres, s.parametros[0])
        elif s.tipo == "rsi":
            series[clave] = rsi(cierres, s.parametros[0])
        elif s.tipo in ("macd", "macd_senal"):
            linea, senal, _hist = macd(cierres, *s.parametros)
            series[clave] = linea if s.tipo == "macd" else senal
        else:                                   # bb_media, bb_superior, bb_inferior
            media, superior, inferior = bollinger(cierres, *s.parametros)
            series[clave] = {"bb_media": media, "bb_superior": superior, "bb_inferior": inferior}[s.tipo]
    return series


def senales(grupo: GrupoCondiciones, series: Dict[str, Valores], n: int) -> List[bool]:
    """Para cada vela: ¿se cumplen las condiciones del grupo al CIERRE de esa vela? Un grupo vacío nunca se cumple."""
    if not grupo.condiciones:
        return [False] * n
    por_condicion = [_condicion(c, series, n) for c in grupo.condiciones]
    combinar = all if grupo.modo == "todas" else any
    return [combinar(p[i] for p in por_condicion) for i in range(n)]


def _condicion(c, series: Dict[str, Valores], n: int) -> List[bool]:
    izq = series[c.izquierda]
    der = series[c.derecha] if isinstance(c.derecha, str) else [c.derecha] * n
    resultado = [False] * n
    for i in range(n):
        a, b = izq[i], der[i]
        if a is None or b is None:
            continue
        if c.operador == "mayor_que":
            resultado[i] = a > b
        elif c.operador == "menor_que":
            resultado[i] = a < b
        elif i > 0 and izq[i - 1] is not None and der[i - 1] is not None:
            anterior_a, anterior_b = izq[i - 1], der[i - 1]
            if c.operador == "cruza_arriba":
                resultado[i] = anterior_a <= anterior_b and a > b
            else:                               # cruza_abajo
                resultado[i] = anterior_a >= anterior_b and a < b
    return resultado
