"""Textos y reglas de presentación de Inicio. Python puro (sin tkinter): se prueba solo."""
from datetime import datetime
from typing import Optional

from simultradia.domain.enums import TipoActivo, TipoOrden

ESPACIO = "\u00a0"

ETIQUETA_TIPO = {TipoActivo.CRIPTO: "Cripto", TipoActivo.ACCION: "Acciones", TipoActivo.ETF: "ETF",
                 TipoActivo.DIVISA: "Divisas", TipoActivo.INDICE: "Índices", TipoActivo.BONO: "Bonos"}
ETIQUETA_ORDEN = {TipoOrden.MERCADO: "Mercado", TipoOrden.LIMITE: "Límite", TipoOrden.STOP_LOSS: "Stop-loss",
                  TipoOrden.TAKE_PROFIT: "Take-profit", TipoOrden.STOP_LIMITE: "Stop-límite"}
ETIQUETA_INTERVALO = (("15m", "15 minutos"), ("1h", "1 hora"), ("1d", "1 día"))
ESTADO_FUENTE = {"al_dia": "Al día", "atrasada": "Atrasada", "sin_datos": "Sin datos",
                 "deshabilitada": "Deshabilitada"}


def saludo(ahora: datetime, nombre: str) -> str:
    """«Buenos días, Ana»: solo el primer nombre."""
    primero = (nombre or "").split()[0] if (nombre or "").strip() else ""
    momento = "Buenos días" if ahora.hour < 12 else "Buenas tardes" if ahora.hour < 20 else "Buenas noches"
    return "%s, %s" % (momento, primero) if primero else momento


def entero(valor: int) -> str:
    """12345 -> «12 345»."""
    return "{:,}".format(valor).replace(",", ESPACIO)


def tamano_bytes(valor: Optional[int]) -> str:
    """Tamaño de la base: 1 288 490 188 -> «1,2 GB»."""
    if valor is None:
        return "—"
    for limite, sufijo in ((1024 ** 3, "GB"), (1024 ** 2, "MB"), (1024, "KB")):
        if valor >= limite:
            return "{:.1f}".format(valor / limite).replace(".", ",") + ESPACIO + sufijo
    return "%d B" % valor


def plural(n: int, singular: str, en_plural: str) -> str:
    return "%d %s" % (n, singular if n == 1 else en_plural)


def etiqueta_reparto(tipo: Optional[TipoActivo], posiciones: int) -> str:
    """«Saldo disponible», «Cripto · 1 posición», «Acciones · 2 posiciones»."""
    if tipo is None:
        return "Saldo disponible"
    return "%s · %s" % (ETIQUETA_TIPO[tipo], plural(posiciones, "posición", "posiciones"))
