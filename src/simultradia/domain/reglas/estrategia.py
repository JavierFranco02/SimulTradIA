"""Reglas de una estrategia de backtesting: qué se puede comparar, cómo se escribe una condición y las plantillas.

Python puro (sin BD, sin tkinter, sin red). Lo usan el motor de simulación, el servicio y las pantallas.
Una estrategia es: CUÁNDO COMPRAR (condiciones), CUÁNDO VENDER (condiciones), y protección (stop-loss,
take-profit) y tamaño (% del capital).

Las claves de SERIES y de OPERADORES quedan guardadas en la base (columna JSON): NO se renombran ni se borran;
solo se pueden agregar claves nuevas.
"""
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, NamedTuple, Optional, Tuple, Union


class Serie(NamedTuple):
    texto: str                       # como lo ve el usuario
    tipo: str                        # qué calcula el motor (ver backtesting/series.py)
    parametros: Tuple = ()


SERIES: Dict[str, Serie] = {
    "cierre": Serie("Precio", "cierre"),
    "sma_20": Serie("SMA 20", "sma", (20,)),
    "sma_50": Serie("SMA 50", "sma", (50,)),
    "ema_20": Serie("EMA 20", "ema", (20,)),
    "ema_50": Serie("EMA 50", "ema", (50,)),
    "rsi_14": Serie("RSI 14", "rsi", (14,)),
    "macd": Serie("MACD", "macd", (12, 26, 9)),
    "macd_senal": Serie("Señal MACD", "macd_senal", (12, 26, 9)),
    "bb_superior": Serie("Bollinger superior", "bb_superior", (20, 2.0)),
    "bb_media": Serie("Bollinger media", "bb_media", (20, 2.0)),
    "bb_inferior": Serie("Bollinger inferior", "bb_inferior", (20, 2.0)),
}

OPERADORES: Dict[str, str] = {
    "mayor_que": "es mayor que",
    "menor_que": "es menor que",
    "cruza_arriba": "cruza arriba",
    "cruza_abajo": "cruza abajo",
}

MODOS: Dict[str, str] = {"todas": "Todas", "alguna": "Alguna"}

Operando = Union[str, float]         # clave de una serie, o un número


@dataclass(frozen=True)
class Condicion:
    izquierda: str                   # clave de SERIES
    operador: str                    # clave de OPERADORES
    derecha: Operando                # clave de SERIES o un número (por ejemplo, 30 para el RSI)


@dataclass(frozen=True)
class GrupoCondiciones:
    modo: str = "todas"              # "todas": se cumplen todas a la vez; "alguna": basta con una
    condiciones: Tuple[Condicion, ...] = ()


@dataclass(frozen=True)
class ReglasEstrategia:
    entrada: GrupoCondiciones = field(default_factory=GrupoCondiciones)
    salida: GrupoCondiciones = field(default_factory=GrupoCondiciones)
    stop_loss_pct: Optional[Decimal] = None      # vende si cae este % bajo el precio de entrada
    take_profit_pct: Optional[Decimal] = None    # vende si sube este % sobre el precio de entrada
    tamano_pct: Decimal = Decimal(100)           # % del capital que se invierte en cada compra


# ---------------------------------------------------------------- dict <-> reglas (columna JSON)
def _grupo_a_dict(g: GrupoCondiciones) -> Dict:
    return {"modo": g.modo, "condiciones": [
        {"izquierda": c.izquierda, "operador": c.operador, "derecha": c.derecha} for c in g.condiciones]}


def _grupo_desde_dict(d: Dict) -> GrupoCondiciones:
    if d["modo"] not in MODOS:
        raise ValueError("modo desconocido: %r" % d["modo"])
    condiciones = []
    for c in d["condiciones"]:
        derecha = c["derecha"]
        derecha = derecha if isinstance(derecha, str) else float(derecha)
        if c["izquierda"] not in SERIES or c["operador"] not in OPERADORES or (
                isinstance(derecha, str) and derecha not in SERIES):
            raise ValueError("condición desconocida: %r" % (c,))
        condiciones.append(Condicion(c["izquierda"], c["operador"], derecha))
    return GrupoCondiciones(d["modo"], tuple(condiciones))


def a_dict(r: ReglasEstrategia) -> Dict:
    return {
        "entrada": _grupo_a_dict(r.entrada), "salida": _grupo_a_dict(r.salida),
        "stop_loss_pct": None if r.stop_loss_pct is None else str(r.stop_loss_pct),
        "take_profit_pct": None if r.take_profit_pct is None else str(r.take_profit_pct),
        "tamano_pct": str(r.tamano_pct),
    }


def desde_dict(d: Dict) -> ReglasEstrategia:
    """Lanza ValueError / KeyError / TypeError si el diccionario no es una estrategia válida."""
    return ReglasEstrategia(
        entrada=_grupo_desde_dict(d["entrada"]), salida=_grupo_desde_dict(d["salida"]),
        stop_loss_pct=None if d["stop_loss_pct"] is None else Decimal(d["stop_loss_pct"]),
        take_profit_pct=None if d["take_profit_pct"] is None else Decimal(d["take_profit_pct"]),
        tamano_pct=Decimal(d["tamano_pct"]))


# ---------------------------------------------------------------- plantillas
class Plantilla(NamedTuple):
    nombre: str
    descripcion: str
    reglas: ReglasEstrategia


def _cond(izquierda: str, operador: str, derecha: Operando) -> GrupoCondiciones:
    return GrupoCondiciones("todas", (Condicion(izquierda, operador, derecha),))


PLANTILLAS: Dict[str, Plantilla] = {
    "comprar_mantener": Plantilla(
        "Comprar y mantener",
        "Compra el primer día y no vende nunca. Sirve de referencia: cualquier estrategia debería superarla.",
        ReglasEstrategia(entrada=_cond("cierre", "mayor_que", 0.0))),
    "cruce_medias": Plantilla(
        "Cruce de medias (SMA 20 / SMA 50)",
        "Compra cuando la media corta cruza hacia arriba a la larga y vende cuando cruza hacia abajo. Sigue tendencias.",
        ReglasEstrategia(entrada=_cond("sma_20", "cruza_arriba", "sma_50"),
                         salida=_cond("sma_20", "cruza_abajo", "sma_50"))),
    "rsi_sobreventa": Plantilla(
        "RSI sobreventa",
        "Compra cuando el RSI baja de 30 (el precio cayó mucho) y vende cuando pasa de 70. Apuesta a que rebota.",
        ReglasEstrategia(entrada=_cond("rsi_14", "menor_que", 30.0), salida=_cond("rsi_14", "mayor_que", 70.0),
                         stop_loss_pct=Decimal(10))),
    "rebote_bollinger": Plantilla(
        "Rebote en Bollinger",
        "Compra cuando el precio cae bajo la banda inferior y vende cuando vuelve a la media. Apuesta a que regresa a lo normal.",
        ReglasEstrategia(entrada=_cond("cierre", "menor_que", "bb_inferior"),
                         salida=_cond("cierre", "mayor_que", "bb_media"), stop_loss_pct=Decimal(5))),
    "macd": Plantilla(
        "Cruce del MACD",
        "Compra cuando el MACD cruza hacia arriba su señal y vende cuando cruza hacia abajo. Detecta cambios de impulso.",
        ReglasEstrategia(entrada=_cond("macd", "cruza_arriba", "macd_senal"),
                         salida=_cond("macd", "cruza_abajo", "macd_senal"))),
    "en_blanco": Plantilla(
        "En blanco",
        "Sin reglas: arma las tuyas con «Agregar condición».",
        ReglasEstrategia()),
}
