"""Reglas puras de Inicio: qué cuenta como «al día», cómo se reparte el dinero y qué se muestra del mercado.

Python puro (sin BD, sin tkinter, sin red). Dinero con Decimal.
"""
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Dict, List, Optional, Sequence, Tuple

from simultradia.domain.entities.cotizacion_entity import ActivoCotizado
from simultradia.domain.entities.resumen_inicio_entity import GrupoReparto, PosicionInicio, TotalPosiciones
from simultradia.domain.entities.snapshot_entity import SnapshotPortafolio
from simultradia.domain.enums import TipoActivo

FRESCO_SEGUNDOS = 30          # el worker está en marcha si el último precio no es más viejo que esto
TOLERANCIA_RITMOS = 3         # una fuente está al día si su último precio tiene menos de 3 veces su ritmo...
MINIMO_TOLERANCIA = 10        # ...y nunca se le exige menos de 10 s (el worker tarda en pasar)
HORAS_VELAS_ATRASADAS = 3     # una cripto (no cierra nunca) con su última vela de 1 h más vieja que esto tiene un problema
DIAS_SIN_ENTRAR = 30
HORAS_ACTIVIDAD = 24
MOVIMIENTOS_MERCADO = 3       # cuántos que suben y cuántos que bajan se muestran
VELAS_MINIATURA = 24          # velas de 1 h del mini-gráfico
TOLERANCIA_MODELO = 0.10      # el modelo «rinde peor» si en vivo mejora 10 puntos menos de lo que midió al entrenar

_PORCENTAJE = Decimal("0.0001")


def worker_en_marcha(antiguedad_segundos: Optional[float]) -> bool:
    return antiguedad_segundos is not None and antiguedad_segundos <= FRESCO_SEGUNDOS


def estado_fuente(activa: bool, antiguedad_segundos: Optional[float], ritmo_segundos: Optional[int]) -> str:
    """al_dia | atrasada | sin_datos | deshabilitada."""
    if not activa:
        return "deshabilitada"
    if antiguedad_segundos is None:
        return "sin_datos"
    tolerancia = max((ritmo_segundos or FRESCO_SEGUNDOS) * TOLERANCIA_RITMOS, MINIMO_TOLERANCIA)
    return "al_dia" if antiguedad_segundos <= tolerancia else "atrasada"


def resultado_en_horas(puntos: Sequence[SnapshotPortafolio], ahora: datetime,
                       horas: int = HORAS_ACTIVIDAD) -> Tuple[Decimal, Decimal]:
    """(cambio del patrimonio, cambio en %) respecto de hace `horas` horas. Si la curva es más corta, desde su
    primer punto."""
    if len(puntos) < 2:
        return Decimal(0), Decimal(0)
    corte = ahora - timedelta(hours=horas)
    anteriores = [p for p in puntos if p.momento <= corte]
    referencia = anteriores[-1] if anteriores else puntos[0]
    diferencia = puntos[-1].patrimonio_total - referencia.patrimonio_total
    if referencia.patrimonio_total <= 0:
        return diferencia, Decimal(0)
    return diferencia, (diferencia / referencia.patrimonio_total * 100).quantize(_PORCENTAJE, rounding=ROUND_HALF_UP)


def reparto(posiciones: Sequence[PosicionInicio], saldo: Decimal, patrimonio: Decimal) -> List[GrupoReparto]:
    """El saldo y, por cada tipo de activo, lo que valen sus posiciones (a lo que costaron si no hay precio,
    igual que Operar). De mayor a menor."""
    if patrimonio <= 0:
        return []

    def porcentaje(valor: Decimal) -> Decimal:
        return (valor / patrimonio * 100).quantize(_PORCENTAJE, rounding=ROUND_HALF_UP)

    por_tipo: Dict[TipoActivo, List] = {}
    for p in posiciones:
        valor = p.valor if p.valor is not None else p.cantidad * p.precio_promedio
        acumulado = por_tipo.setdefault(p.tipo, [Decimal(0), 0])
        acumulado[0] += valor
        acumulado[1] += 1
    grupos = [GrupoReparto(None, 0, saldo, porcentaje(saldo))]
    for tipo, (valor, cantidad) in sorted(por_tipo.items(), key=lambda par: -par[1][0]):
        grupos.append(GrupoReparto(tipo, cantidad, valor, porcentaje(valor)))
    return grupos


def totales_posiciones(posiciones: Sequence[PosicionInicio]) -> TotalPosiciones:
    """La fila «Total» de la tabla. El P&L % es sobre lo que costaron las posiciones que tienen precio."""
    con_precio = [p for p in posiciones if p.ganancia is not None]
    ganancia = sum((p.ganancia for p in con_precio), Decimal(0))
    costo = sum((p.cantidad * p.precio_promedio for p in con_precio), Decimal(0))
    return TotalPosiciones(
        valor=sum((p.valor for p in posiciones if p.valor is not None), Decimal(0)),
        ganancia=ganancia,
        ganancia_pct=(ganancia / costo * 100).quantize(_PORCENTAJE, rounding=ROUND_HALF_UP) if costo > 0 else Decimal(0),
        sin_stop_loss=sum(1 for p in posiciones if p.stop_loss is None))


def mayores_movimientos(items: Sequence[ActivoCotizado], cantidad: int = MOVIMIENTOS_MERCADO) -> List[ActivoCotizado]:
    """Los que más suben (de mayor a menor) y, después, los que más bajan (el que más baja primero). Solo cuentan los
    que de verdad subieron o bajaron."""
    con = [i for i in items if i.cotizacion is not None and i.cotizacion.variacion_pct_dia is not None]
    con.sort(key=lambda i: i.cotizacion.variacion_pct_dia, reverse=True)
    suben = [i for i in con[:cantidad] if i.cotizacion.variacion_pct_dia > 0]
    bajan = [i for i in reversed(con[-cantidad:]) if i.cotizacion.variacion_pct_dia < 0]
    elegidos = {i.activo.id_activo for i in suben}
    return suben + [i for i in bajan if i.activo.id_activo not in elegidos]


def veredicto_modelo(mejora_prueba: float, mejora_vivo: Optional[float]) -> str:
    """sin_datos | parecido | peor: cómo rinde el modelo en vivo frente a lo que midió al entrenarse."""
    if mejora_vivo is None:
        return "sin_datos"
    return "peor" if mejora_vivo < mejora_prueba - TOLERANCIA_MODELO else "parecido"
