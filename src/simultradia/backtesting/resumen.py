"""Arma el ResultadoBacktest: calcula las métricas a partir de la simulación. Python puro.

Todo lo derivado (rentabilidad, caída, Sharpe, estadísticas...) se calcula aquí al leer, no se guarda: lo que se
guarda es lo pedido y lo simulado (ver serializacion.py) y de ahí se vuelve a armar el resultado.
"""
from datetime import date
from decimal import Decimal
from typing import List

from simultradia.analisis import metricas
from simultradia.backtesting.motor import Simulacion
from simultradia.domain.entities.backtest_entity import ResultadoBacktest
from simultradia.domain.enums import TipoActivo
from simultradia.domain.reglas.estrategia import ReglasEstrategia
from simultradia.domain.reglas.portafolio import estadisticas_operaciones, rentabilidad_pct


def dias_al_ano(tipo: TipoActivo) -> int:
    """La cripto cotiza todos los días; lo demás, de lunes a viernes."""
    return 365 if tipo == TipoActivo.CRIPTO else 252


def construir_resultado(*, id_activo: int, ticker: str, nombre_activo: str, moneda: str, tipo: TipoActivo,
                        desde: date, hasta: date, capital_inicial: Decimal, comision_pct: Decimal,
                        deslizamiento_pct: Decimal, reglas: ReglasEstrategia,
                        simulacion: Simulacion) -> ResultadoBacktest:
    puntos = simulacion.puntos
    operaciones = simulacion.operaciones
    capital_final, buy_hold_final = puntos[-1].capital, puntos[-1].buy_hold
    valores = [float(p.capital) for p in puntos]
    momentos = [p.momento for p in puntos]
    retornos = metricas.retornos_diarios(momentos, valores)
    dias = dias_al_ano(tipo)
    duraciones: List[int] = [(o.operacion.cerrada_en - o.operacion.abierta_en).days for o in operaciones]
    return ResultadoBacktest(
        id_activo=id_activo, ticker=ticker, nombre_activo=nombre_activo, moneda=moneda, tipo=tipo,
        desde=desde, hasta=hasta, capital_inicial=capital_inicial, comision_pct=comision_pct,
        deslizamiento_pct=deslizamiento_pct, reglas=reglas,
        puntos=puntos, operaciones=operaciones, velas_invertidas=simulacion.velas_invertidas,
        capital_final=capital_final, rentabilidad_pct=rentabilidad_pct(capital_final, capital_inicial),
        buy_hold_final=buy_hold_final, buy_hold_pct=rentabilidad_pct(buy_hold_final, capital_inicial),
        caida_maxima=metricas.caida_maxima(valores),
        caida_maxima_buy_hold=metricas.caida_maxima([float(p.buy_hold) for p in puntos]),
        volatilidad_anual=metricas.volatilidad_anual(retornos, dias), sharpe=metricas.sharpe(retornos, dias),
        tiempo_invertido_pct=simulacion.velas_invertidas / len(puntos) * 100,
        duracion_media_dias=sum(duraciones) / len(duraciones) if duraciones else None,
        estadisticas=estadisticas_operaciones([o.operacion for o in operaciones]))
