"""Convierte un ResultadoBacktest en un diccionario simple (columna JSON `detalle`) y de vuelta.

Solo se guarda lo pedido y lo simulado; las métricas se recalculan al volver a armar el resultado.
Las fechas van como segundos desde 1970 (UTC) y el dinero como texto, para no perder decimales.
"""
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Dict

from simultradia.backtesting.motor import Simulacion
from simultradia.backtesting.resumen import construir_resultado
from simultradia.domain.entities.backtest_entity import OperacionSimulada, PuntoBacktest, ResultadoBacktest
from simultradia.domain.entities.operacion_cerrada_entity import OperacionCerrada
from simultradia.domain.enums import MotivoSalida, TipoActivo
from simultradia.domain.reglas import estrategia


def _segundos(momento: datetime) -> int:
    return int(momento.timestamp())


def _momento(segundos: int) -> datetime:
    return datetime.fromtimestamp(segundos, tz=timezone.utc)


def a_dict(r: ResultadoBacktest) -> Dict:
    return {
        "id_activo": r.id_activo, "ticker": r.ticker, "nombre_activo": r.nombre_activo, "moneda": r.moneda,
        "tipo": r.tipo.value, "desde": r.desde.isoformat(), "hasta": r.hasta.isoformat(),
        "capital_inicial": str(r.capital_inicial), "comision_pct": str(r.comision_pct),
        "deslizamiento_pct": str(r.deslizamiento_pct), "reglas": estrategia.a_dict(r.reglas),
        "velas_invertidas": r.velas_invertidas,
        "puntos": [[_segundos(p.momento), str(p.cierre), str(p.capital), str(p.buy_hold)] for p in r.puntos],
        "operaciones": [
            {"abierta_en": _segundos(o.operacion.abierta_en), "cerrada_en": _segundos(o.operacion.cerrada_en),
             "cantidad": str(o.operacion.cantidad), "precio_entrada": str(o.operacion.precio_entrada),
             "precio_salida": str(o.operacion.precio_salida), "comisiones": str(o.operacion.comisiones),
             "ganancia": str(o.operacion.ganancia_realizada), "motivo": o.motivo.value}
            for o in r.operaciones],
    }


def desde_dict(d: Dict) -> ResultadoBacktest:
    """Lanza ValueError / KeyError / TypeError si el diccionario no es un resultado válido."""
    id_activo = d["id_activo"]
    puntos = [PuntoBacktest(_momento(p[0]), Decimal(p[1]), Decimal(p[2]), Decimal(p[3])) for p in d["puntos"]]
    operaciones = [OperacionSimulada(
        OperacionCerrada(id_cuenta=0, id_activo=id_activo, cantidad=Decimal(o["cantidad"]),
                         precio_entrada=Decimal(o["precio_entrada"]), precio_salida=Decimal(o["precio_salida"]),
                         comisiones=Decimal(o["comisiones"]), ganancia_realizada=Decimal(o["ganancia"]),
                         abierta_en=_momento(o["abierta_en"]), cerrada_en=_momento(o["cerrada_en"])),
        MotivoSalida(o["motivo"])) for o in d["operaciones"]]
    if len(puntos) < 2:
        raise ValueError("resultado sin puntos")
    return construir_resultado(
        id_activo=id_activo, ticker=d["ticker"], nombre_activo=d["nombre_activo"], moneda=d["moneda"],
        tipo=TipoActivo(d["tipo"]), desde=date.fromisoformat(d["desde"]), hasta=date.fromisoformat(d["hasta"]),
        capital_inicial=Decimal(d["capital_inicial"]), comision_pct=Decimal(d["comision_pct"]),
        deslizamiento_pct=Decimal(d["deslizamiento_pct"]), reglas=estrategia.desde_dict(d["reglas"]),
        simulacion=Simulacion(puntos, operaciones, d["velas_invertidas"]))
