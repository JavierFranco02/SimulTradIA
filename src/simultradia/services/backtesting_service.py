"""Casos de uso de Backtesting: simular una estrategia sobre velas diarias guardadas, y guardar estrategias y pruebas.

- `ejecutar` lee las velas en UNA conexión y simula SIN conexión abierta (el motor es Python puro: `backtesting/`).
  No llama a ninguna API externa: usa las velas que el worker ya dejó en la base. No guarda nada por sí solo.
- Solo velas DIARIAS y CERRADAS (hay 10 años guardados; 15 m y 1 h tienen mucho menos).
- `solicitud` llega como TEXTO, tal como se escribió en la pantalla; aquí se valida y se avisa de todos los
  campos incorrectos a la vez (`DatosInvalidos`, con las claves: activo, desde, hasta, capital, comision,
  deslizamiento, entrada, salida, stop_loss, take_profit, tamano, nombre).
- Para quien opera (`exigir_operador`): el administrador no ve Backtesting.
- «Mis pruebas» guarda como mucho las últimas `MAXIMO_PRUEBAS` por usuario; las más viejas se borran solas.
"""
import math
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Callable, Dict, List, Optional, Tuple

from simultradia.analisis.velas import velas_cerradas
from simultradia.backtesting import serializacion
from simultradia.backtesting.motor import simular
from simultradia.backtesting.resumen import construir_resultado
from simultradia.core.exceptions import DatosInvalidos, ErrorOperacionInvalida
from simultradia.domain.entities.backtest_entity import BacktestGuardado, ResultadoBacktest
from simultradia.domain.entities.estrategia_entity import Estrategia
from simultradia.domain.entities.usuario_entity import Usuario
from simultradia.domain.enums import IntervaloVela
from simultradia.domain.reglas.estrategia import (
    MODOS, OPERADORES, SERIES, Condicion, GrupoCondiciones, Operando, ReglasEstrategia)
from simultradia.domain.reglas.volatilidad import dia_utc
from simultradia.services.permisos import exigir_operador
from simultradia.services.validacion import lanzar_si_hay_errores

_VELAS_A_LEER = 4000        # todo el historial diario guardado
_MINIMO_VELAS = 30          # con menos velas en el periodo no se puede concluir nada
MAXIMO_PRUEBAS = 50
_CLAVE_POR_TEXTO = {s.texto.lower(): clave for clave, s in SERIES.items()}


def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class SolicitudCondicion:
    izquierda: str            # clave de SERIES (viene de una lista desplegable)
    operador: str             # clave de OPERADORES
    derecha: str              # el nombre de una serie («SMA 50») o un número escrito a mano («30»)


@dataclass(frozen=True)
class SolicitudReglas:
    modo_entrada: str = "todas"
    entrada: Tuple[SolicitudCondicion, ...] = ()
    modo_salida: str = "todas"
    salida: Tuple[SolicitudCondicion, ...] = ()
    stop_loss: str = ""       # vacío = sin stop-loss
    take_profit: str = ""     # vacío = sin take-profit
    tamano: str = "100"


@dataclass(frozen=True)
class SolicitudBacktest:
    id_activo: Optional[int]
    desde: str                # día/mes/año
    hasta: str
    capital: str
    comision: str             # % por operación
    deslizamiento: str        # %
    reglas: SolicitudReglas


@dataclass(frozen=True)
class EstadoBacktesting:
    pruebas: List[BacktestGuardado]
    estrategias: List[Estrategia]


# ------------------------------------------------------------------ lectura de lo escrito
def _numero(texto: str) -> str:
    return (texto or "").replace("\u00a0", "").replace(" ", "").replace(",", ".")


def _decimal(texto: str, minimo: Decimal, maximo: Decimal, mensaje: str,
             incluye_minimo: bool = True) -> Tuple[Optional[Decimal], Optional[str]]:
    """(valor, None) si el texto es un número entre `minimo` y `maximo`; si no, (None, mensaje)."""
    try:
        valor = Decimal(_numero(texto))
    except InvalidOperation:
        return None, mensaje
    dentro = valor.is_finite() and valor <= maximo and (valor >= minimo if incluye_minimo else valor > minimo)
    return (valor, None) if dentro else (None, mensaje)


def _fecha(texto: str, mensaje: str) -> Tuple[Optional[date], Optional[str]]:
    try:
        return datetime.strptime((texto or "").strip().replace("-", "/").replace(".", "/"), "%d/%m/%Y").date(), None
    except ValueError:
        return None, mensaje


def _operando(texto: str) -> Optional[Operando]:
    """«SMA 50» -> "sma_50"; «30» o «-0,5» -> 30.0 / -0.5; otra cosa -> None."""
    t = (texto or "").strip()
    if t.lower() in _CLAVE_POR_TEXTO:
        return _CLAVE_POR_TEXTO[t.lower()]
    try:
        valor = float(_numero(t))
    except ValueError:
        return None
    return valor if math.isfinite(valor) else None


def _grupo(modo: str, condiciones: Tuple[SolicitudCondicion, ...], que: str,
           obligatorio: bool) -> Tuple[Optional[GrupoCondiciones], Optional[str]]:
    if modo not in MODOS:
        return None, "Elige si se cumplen «Todas» o «Alguna» de las condiciones de %s." % que
    if obligatorio and not condiciones:
        return None, "Agrega al menos una condición para %s." % que
    leidas = []
    for c in condiciones:
        derecha = _operando(c.derecha)
        if c.izquierda not in SERIES or c.operador not in OPERADORES:
            return None, "Revisa las condiciones para %s: falta elegir el indicador o la comparación." % que
        if derecha is None:
            return None, ("En las condiciones para %s, «%s» no es un número ni un indicador (por ejemplo: 30 o SMA 50)."
                          % (que, c.derecha.strip()))
        leidas.append(Condicion(c.izquierda, c.operador, derecha))
    return GrupoCondiciones(modo, tuple(leidas)), None


class BacktestingService:
    def __init__(self, db, activo_repository, precio_repository, backtesting_repository,
                 ahora: Callable[[], datetime] = _ahora_utc):
        self._db = db
        self._activos = activo_repository
        self._precios = precio_repository
        self._repo = backtesting_repository
        self._ahora = ahora

    # ------------------------------------------------------------- consultas
    def obtener_estado(self, actor: Usuario) -> EstadoBacktesting:
        """Las pruebas y las estrategias guardadas, en una sola conexión."""
        exigir_operador(actor)
        with self._db.obtener_conexion() as conn:
            return EstadoBacktesting(self._repo.listar_backtests(conn, actor.id_usuario),
                                     self._repo.listar_estrategias(conn, actor.id_usuario))

    def abrir(self, actor: Usuario, id_backtest: int) -> ResultadoBacktest:
        """Una prueba guardada, con sus métricas recalculadas."""
        exigir_operador(actor)
        with self._db.obtener_conexion() as conn:
            detalle = self._repo.buscar_detalle(conn, actor.id_usuario, id_backtest)
        if detalle is None:
            raise ErrorOperacionInvalida("Esa prueba no existe.")
        try:
            return serializacion.desde_dict(detalle)
        except (ValueError, KeyError, TypeError) as error:
            raise ErrorOperacionInvalida("Esa prueba guardada ya no se puede abrir.") from error

    @staticmethod
    def validar_condicion(condicion: SolicitudCondicion) -> SolicitudCondicion:
        """Comprueba una condición armada en la ventana «Agregar condición» y la deja escrita tal como se mostrará
        («sma 50» -> «SMA 50»). No toca la base. Lanza DatosInvalidos con la clave «derecha»."""
        derecha = _operando(condicion.derecha)
        if condicion.izquierda not in SERIES or condicion.operador not in OPERADORES:
            raise DatosInvalidos({"derecha": "Revisa la condición: falta elegir el indicador o la comparación."})
        if derecha is None:
            raise DatosInvalidos({"derecha": "Escribe un número (por ejemplo: 30 o -0,5)."})
        return SolicitudCondicion(condicion.izquierda, condicion.operador,
                                  SERIES[derecha].texto if isinstance(derecha, str) else condicion.derecha.strip())

    # ------------------------------------------------------------ simular
    def ejecutar(self, actor: Usuario, solicitud: SolicitudBacktest) -> ResultadoBacktest:
        exigir_operador(actor)
        reglas, errores = self._leer_reglas(solicitud.reglas)
        desde, errores["desde"] = _fecha(solicitud.desde, "Escribe la fecha inicial como día/mes/año (por ejemplo: 01/01/2023).")
        hasta, errores["hasta"] = _fecha(solicitud.hasta, "Escribe la fecha final como día/mes/año (por ejemplo: 22/11/2026).")
        capital, errores["capital"] = _decimal(solicitud.capital, Decimal(1), Decimal(10) ** 12,
                                               "El capital debe ser un número mayor que cero (por ejemplo: 10000).")
        comision, errores["comision"] = _decimal(solicitud.comision, Decimal(0), Decimal(10),
                                                 "La comisión debe estar entre 0 y 10 % (por ejemplo: 0,1).")
        deslizamiento, errores["deslizamiento"] = _decimal(
            solicitud.deslizamiento, Decimal(0), Decimal(10), "El deslizamiento debe estar entre 0 y 10 %.")
        if solicitud.id_activo is None:
            errores["activo"] = "Elige el activo."
        if desde and hasta and desde >= hasta:
            errores["desde"] = "La fecha inicial debe ser anterior a la final."
        lanzar_si_hay_errores(errores)

        with self._db.obtener_conexion() as conn:
            item = self._activos.buscar_cotizado(conn, solicitud.id_activo)
            velas = self._precios.buscar_velas(conn, solicitud.id_activo, IntervaloVela.D1, _VELAS_A_LEER)
        if item is None or not item.activo.activo:
            raise ErrorOperacionInvalida("Ese activo no existe o está deshabilitado.")

        cerradas = velas_cerradas(velas, self._ahora())
        dias = [dia_utc(v.momento) for v in cerradas]
        primero = next((i for i, d in enumerate(dias) if d >= desde), None)
        ultimo = max((i for i, d in enumerate(dias) if d <= hasta), default=None)
        n = 0 if primero is None or ultimo is None else ultimo - primero + 1
        if n < _MINIMO_VELAS:
            raise ErrorOperacionInvalida(
                "Hay muy pocas velas diarias de %s en ese periodo (%d; hacen falta al menos %d). "
                "Amplía las fechas o elige otro activo." % (item.activo.ticker, max(n, 0), _MINIMO_VELAS))
        simulacion = simular(cerradas[:ultimo + 1], primero, reglas, capital, comision, deslizamiento,
                             item.activo.id_activo)
        return construir_resultado(
            id_activo=item.activo.id_activo, ticker=item.activo.ticker, nombre_activo=item.activo.nombre,
            moneda=item.activo.moneda, tipo=item.activo.tipo, desde=dias[primero], hasta=dias[ultimo],
            capital_inicial=capital, comision_pct=comision, deslizamiento_pct=deslizamiento, reglas=reglas,
            simulacion=simulacion)

    # ------------------------------------------------------------ guardar y borrar
    def guardar_estrategia(self, actor: Usuario, nombre: str, reglas: SolicitudReglas) -> Estrategia:
        exigir_operador(actor)
        nombre = (nombre or "").strip()
        leidas, errores = self._leer_reglas(reglas)
        errores["nombre"] = self._error_nombre(nombre)
        lanzar_si_hay_errores(errores)
        with self._db.obtener_conexion() as conn:
            return self._repo.insertar_estrategia(conn, Estrategia(actor.id_usuario, nombre, leidas))

    def guardar_resultado(self, actor: Usuario, nombre: str, resultado: ResultadoBacktest) -> int:
        """Guarda una prueba (con su curva y sus operaciones) en «Mis pruebas». Devuelve su id."""
        exigir_operador(actor)
        nombre = (nombre or "").strip()
        lanzar_si_hay_errores({"nombre": self._error_nombre(nombre)})
        detalle = serializacion.a_dict(resultado)
        with self._db.obtener_conexion() as conn:
            id_backtest = self._repo.insertar_backtest(conn, actor.id_usuario, nombre, resultado, detalle)
            self._repo.recortar_backtests(conn, actor.id_usuario, MAXIMO_PRUEBAS)
        return id_backtest

    def borrar_estrategia(self, actor: Usuario, id_estrategia: int) -> None:
        exigir_operador(actor)
        with self._db.obtener_conexion() as conn:
            if not self._repo.borrar_estrategia(conn, actor.id_usuario, id_estrategia):
                raise ErrorOperacionInvalida("Esa estrategia no existe.")

    def borrar_prueba(self, actor: Usuario, id_backtest: int) -> None:
        exigir_operador(actor)
        with self._db.obtener_conexion() as conn:
            if not self._repo.borrar_backtest(conn, actor.id_usuario, id_backtest):
                raise ErrorOperacionInvalida("Esa prueba no existe.")

    # --------------------------------------------------------------- interno
    @staticmethod
    def _error_nombre(nombre: str) -> Optional[str]:
        if not nombre:
            return "Ingresa un nombre."
        if len(nombre) < 2 or len(nombre) > 100:
            return "El nombre debe tener entre 2 y 100 caracteres."
        return None

    @staticmethod
    def _leer_reglas(sr: SolicitudReglas) -> Tuple[Optional[ReglasEstrategia], Dict[str, Optional[str]]]:
        """(reglas, errores por campo). Con errores, las reglas no son confiables."""
        errores: Dict[str, Optional[str]] = {}
        entrada, errores["entrada"] = _grupo(sr.modo_entrada, sr.entrada, "comprar", True)
        salida, errores["salida"] = _grupo(sr.modo_salida, sr.salida, "vender", False)
        stop = take = None
        if sr.stop_loss.strip():
            stop, errores["stop_loss"] = _decimal(sr.stop_loss, Decimal(0), Decimal(100),
                                                  "El stop-loss es un % mayor que 0 y menor que 100 (por ejemplo: 5).",
                                                  incluye_minimo=False)
            if stop is not None and stop >= 100:
                stop, errores["stop_loss"] = None, "El stop-loss es un % mayor que 0 y menor que 100 (por ejemplo: 5)."
        if sr.take_profit.strip():
            take, errores["take_profit"] = _decimal(sr.take_profit, Decimal(0), Decimal(1000),
                                                    "El take-profit es un % mayor que 0 (por ejemplo: 10).",
                                                    incluye_minimo=False)
        tamano, errores["tamano"] = _decimal(sr.tamano, Decimal(0), Decimal(100),
                                             "El tamaño es el % del capital que se invierte: mayor que 0 y hasta 100.",
                                             incluye_minimo=False)
        if any(errores.values()):
            return None, errores
        return ReglasEstrategia(entrada, salida, stop, take, tamano), errores
