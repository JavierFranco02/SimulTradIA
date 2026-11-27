"""Casos de uso de Replay: repasar un rango pasado de un activo, vela a vela, operando como si fuera ahora.

Cómo funciona
  - Una SESIÓN elige un activo, un intervalo y un rango de días ya cerrados. Al crearla se descargan esas velas
    (más unas previas, para que los indicadores ya vengan calientes) y se guardan en `precios_velas`. Cada
    usuario tiene una sesión en curso a la vez, con su propia cuenta (`es_replay`): no toca su dinero real.
  - El "ahora" de la sesión es `momento_actual`: la última vela revelada. Su cierre es el precio de mercado y
    nada posterior se lee jamás (el gráfico, el precio y las órdenes solo ven hasta ahí).
  - Operar usa EXACTAMENTE las mismas reglas que la pantalla Operar: este servicio le presta al `OperarService`
    una cuenta, un precio y un reloj de la sesión (los adaptadores `_CuentaDeSesion` y `_ActivoDeSesion`) y no
    repite ninguna regla de saldo, comisión o posición.
  - Al AVANZAR se revelan velas una por una. Con cada una se miran, en este orden, el stop-loss / take-profit de la
    posición y las órdenes límite pendientes (ver `domain/reglas/replay.py`), y se guarda un punto de la curva
    de capital. El worker NO evalúa las cuentas de Replay: su precio sería el de hoy.
  - Terminar la sesión cierra lo que quede abierto al precio actual, calcula el resultado y la deja finalizada.
    Para el HISTORIAL se conserva: la fila de la sesión (con su resumen), la cuenta (ya desactivada), las
    operaciones cerradas y la curva de capital reducida. Se borran las órdenes, las ejecuciones y las posiciones.

Hay un tope de velas por sesión (`TOPE_VELAS`). No hay retroceso: lo revelado no se esconde.
"""
import logging
import threading
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Callable, Dict, List, Optional

from simultradia.analisis.metricas import caida_maxima, caidas
from simultradia.core.exceptions import DatosInvalidos, ErrorOperacionInvalida
from simultradia.domain.entities.activo_entity import Activo
from simultradia.domain.entities.cotizacion_entity import ActivoCotizado, Cotizacion
from simultradia.domain.entities.cuenta_simulada_entity import CuentaSimulada
from simultradia.domain.entities.operacion_cerrada_entity import OperacionCerrada
from simultradia.domain.entities.orden_entity import Orden
from simultradia.domain.entities.sesion_replay_entity import ResumenSesion, SesionReplay
from simultradia.domain.entities.snapshot_entity import SnapshotPortafolio
from simultradia.domain.entities.vela_entity import Vela
from simultradia.domain.enums import IntervaloVela, LadoOrden, TipoActivo, TipoOrden
from simultradia.domain.reglas.operaciones import redondear_dinero
from simultradia.domain.reglas.portafolio import EstadisticasOperaciones, estadisticas_operaciones, rentabilidad_pct
from simultradia.domain.reglas.replay import (
    INTERVALOS, TOPE_VELAS, VELAS_PREVIAS, ResumenPeriodo, inicio_del_dia, limite_en_vela, primer_dia_disponible,
    proteccion_en_vela, reducir_curva, resumen_del_periodo, validar_rango)
from simultradia.domain.reglas.intervalos import SEGUNDOS
from simultradia.services.grafico_service import DatosGrafico
from simultradia.services.operar_service import (
    EstadoOperar, OperarService, ResultadoOrden, ResumenOperar, SolicitudOrden)
from simultradia.services.permisos import exigir_operador

_log = logging.getLogger(__name__)
_UN_MICROSEGUNDO = timedelta(microseconds=1)
_VELAS_VISIBLES = 500          # velas reveladas que se leen para el gráfico (de sobra: se muestran hasta 500)
_MAX_PASOS = 1000              # velas que se pueden avanzar de una vez
_CAPITAL_MAXIMO = Decimal(10) ** 12
_DECIMALES_DINERO = Decimal("0.0001")


@dataclass(frozen=True)
class OpcionActivo:
    """Un activo que se puede repasar, con lo que hay que saber para elegir el rango."""
    activo: Activo
    primer_dia: Dict[IntervaloVela, Optional[date]]     # intervalo -> día más antiguo disponible (None: sin límite)


@dataclass(frozen=True)
class EstadoReplay:
    """Todo lo que la pantalla refresca de una vez."""
    sesion: SesionReplay
    datos: DatosGrafico                 # las velas ya reveladas, con sus indicadores
    precio: Decimal                     # cierre de la última vela revelada
    revelada: int                       # cuántas velas del rango ya se vieron
    total: int                          # cuántas tiene el rango
    operar: EstadoOperar                # resumen, posiciones, pendientes e historial de la cuenta de la sesión
    periodo: Optional[ResumenPeriodo] = None    # máximo, mínimo, volumen y cambio del día en ese momento del replay

    @property
    def al_final(self) -> bool:
        return self.revelada >= self.total


@dataclass(frozen=True)
class ResultadoAvance:
    avanzadas: int
    eventos: List[str] = field(default_factory=list)   # "Se ejecutó tu orden límite de compra...", "Stop-loss..."
    llego_al_final: bool = False


@dataclass(frozen=True)
class ResultadoReplay:
    """Cómo le fue en la sesión (la que se acaba de terminar)."""
    sesion: SesionReplay
    moneda: str
    capital_inicial: Decimal
    patrimonio_final: Decimal
    ganancia: Decimal
    rentabilidad_pct: Decimal
    buscar_y_mantener_pct: Optional[Decimal]    # lo que habría dado comprar al principio y mantener hasta el final
    caida_maxima_pct: float                     # peor caída desde un máximo (0 o negativo)
    operaciones: EstadisticasOperaciones
    puntos: List[SnapshotPortafolio]
    caidas: List[float]
    lista_operaciones: List[OperacionCerrada] = field(default_factory=list)    # de la más vieja a la más nueva


class _CuentaDeSesion:
    """Hace pasar la cuenta de la sesión por "la cuenta del usuario" ante el `OperarService`."""

    def __init__(self, cuentas):
        self._cuentas = cuentas
        self.id_cuenta: Optional[int] = None

    def buscar_de_usuario(self, conn, id_usuario: int, bloquear: bool = False):
        return self._cuentas.buscar_por_id(conn, self.id_cuenta, bloquear)

    def __getattr__(self, nombre):
        return getattr(self._cuentas, nombre)


class _ActivoDeSesion:
    """Le presta al `OperarService` el precio del momento de la sesión en vez de la cotización de hoy."""

    def __init__(self, activos):
        self._activos = activos
        self.precio: Optional[Decimal] = None
        self.momento: Optional[datetime] = None

    def _simulado(self, item: ActivoCotizado) -> ActivoCotizado:
        if self.precio is None:
            return ActivoCotizado(item.activo, None)
        return ActivoCotizado(item.activo, Cotizacion(precio=self.precio, id_activo=item.activo.id_activo,
                                                      actualizado_en=self.momento))

    def buscar_cotizado(self, conn, id_activo: int):
        item = self._activos.buscar_cotizado(conn, id_activo)
        return None if item is None else self._simulado(item)

    def listar_cotizados(self, conn, solo_activos: bool = True):
        return [self._simulado(i) for i in self._activos.listar_cotizados(conn, solo_activos)]

    def __getattr__(self, nombre):
        return getattr(self._activos, nombre)


def _texto(valor: Decimal) -> str:
    """Un precio sin ceros de sobra, para los avisos."""
    return format(valor.normalize(), "f")


def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


class ReplayService:
    def __init__(self, db, cuenta_repository, posicion_repository, orden_repository, activo_repository,
                 precio_repository, sesion_repository, grafico_service, clientes: Dict[str, object],
                 reloj: Callable[[], datetime] = _ahora_utc):
        self._db = db
        self._cuentas = cuenta_repository
        self._posiciones = posicion_repository
        self._ordenes = orden_repository
        self._activos = activo_repository
        self._precios = precio_repository
        self._sesiones = sesion_repository
        self._grafico = grafico_service
        self._clientes = clientes
        self._reloj = reloj
        # Operar de la sesión: mismas reglas, con la cuenta, el precio y el reloj del momento que se repasa.
        self._cuenta_sesion = _CuentaDeSesion(cuenta_repository)
        self._activo_sesion = _ActivoDeSesion(activo_repository)
        self._ahora_sesion: Optional[datetime] = None
        self._operar = OperarService(db, self._cuenta_sesion, posicion_repository, orden_repository,
                                     self._activo_sesion, precio_repository, reloj=lambda: self._ahora_sesion)
        self._cerrojo = threading.RLock()       # el adaptador guarda el momento de UNA sesión: una operación a la vez

    # ------------------------------------------------------------- consultas
    def listar_opciones(self, actor) -> List[OpcionActivo]:
        """Los activos que se pueden repasar (habilitados y con una fuente que sabe dar velas)."""
        exigir_operador(actor)
        ahora = self._reloj()
        with self._db.obtener_conexion() as conn:
            activos = self._activos.listar_activos(conn, solo_activos=True)
        return [OpcionActivo(a, {i: primer_dia_disponible(a.fuente, i, ahora) for i in INTERVALOS})
                for a in activos if a.fuente in self._clientes]

    def hay_sesion(self, actor) -> bool:
        exigir_operador(actor)
        with self._db.obtener_conexion() as conn:
            return self._sesiones.buscar_en_curso(conn, actor.id_usuario) is not None

    def obtener_estado(self, actor) -> Optional[EstadoReplay]:
        """El estado de la sesión en curso, o None si el usuario no tiene ninguna."""
        exigir_operador(actor)
        with self._cerrojo:
            with self._db.obtener_conexion() as conn:
                sesion = self._sesiones.buscar_en_curso(conn, actor.id_usuario)
                if sesion is None:
                    return None
                velas = self._precios.buscar_velas_hasta(
                    conn, sesion.id_activo, sesion.intervalo, sesion.momento_actual, _VELAS_VISIBLES)
                revelada = self._precios.contar_velas_entre(
                    conn, sesion.id_activo, sesion.intervalo, sesion.fecha_inicio, sesion.momento_actual)
                total = self._precios.contar_velas_entre(
                    conn, sesion.id_activo, sesion.intervalo, sesion.fecha_inicio,
                    sesion.fecha_fin - _UN_MICROSEGUNDO)
            if not velas:
                raise ErrorOperacionInvalida("La sesión no tiene velas guardadas. Termínala y empieza otra.")
            self._fijar(sesion, velas[-1])
            operar = self._operar.obtener_estado(actor, sesion.id_activo)
            cripto = operar.resumen is not None and operar.resumen.item.activo.tipo == TipoActivo.CRIPTO
            return EstadoReplay(sesion, self._grafico.con_velas(velas), velas[-1].cierre, revelada, total, operar,
                                resumen_del_periodo(velas, sesion.intervalo, cripto))

    # ------------------------------------------------------- crear una sesión
    def crear_sesion(self, actor, id_activo: Optional[int], intervalo: Optional[IntervaloVela],
                     inicio: Optional[date], fin: Optional[date], capital: str) -> SesionReplay:
        """Descarga el rango, lo guarda y abre la sesión en la primera vela. Lo lento (la descarga) va fuera
        de la conexión a la base."""
        exigir_operador(actor)
        ahora = self._reloj()
        capital_inicial = self._leer_capital(capital)
        with self._db.obtener_conexion() as conn:
            if self._sesiones.buscar_en_curso(conn, actor.id_usuario) is not None:
                raise ErrorOperacionInvalida("Ya tienes una sesión de replay en curso. Termínala antes de empezar otra.")
            item = None if id_activo is None else self._activos.buscar_cotizado(conn, id_activo)
        if item is None or not item.activo.activo:
            raise DatosInvalidos({"activo": "Elige un activo."})
        activo = item.activo
        cliente = self._clientes.get(activo.fuente)
        if cliente is None:
            raise ErrorOperacionInvalida("La fuente de %s no entrega velas." % activo.ticker)
        errores = validar_rango(inicio, fin, intervalo, activo.fuente, activo.tipo == TipoActivo.CRIPTO, ahora)
        if errores:
            raise DatosInvalidos(errores)

        desde, hasta = inicio_del_dia(inicio), inicio_del_dia(fin) + timedelta(days=1)
        previas = timedelta(seconds=SEGUNDOS[intervalo] * VELAS_PREVIAS)
        descargadas = cliente.obtener_velas(activo.ticker, intervalo, desde - previas, hasta=hasta)
        velas = sorted({v.momento: v for v in descargadas if v.momento < hasta}.values(), key=lambda v: v.momento)
        en_rango = [v for v in velas if v.momento >= desde]
        if not en_rango:
            raise ErrorOperacionInvalida("%s no tiene velas de %s en ese rango. Prueba con otras fechas."
                                         % (activo.fuente, intervalo.value))
        if len(en_rango) > TOPE_VELAS:
            raise DatosInvalidos({"fecha_fin": "Ese rango tiene %d velas y el máximo es %d. Acórtalo o usa un "
                                               "intervalo más grande." % (len(en_rango), TOPE_VELAS)})

        with self._db.obtener_conexion() as conn:
            if self._sesiones.buscar_en_curso(conn, actor.id_usuario, bloquear=True) is not None:
                raise ErrorOperacionInvalida("Ya tienes una sesión de replay en curso. Termínala antes de empezar otra.")
            self._precios.reemplazar_velas_en_rango(conn, activo.id_activo, intervalo, velas)
            cuenta = self._cuentas.insertar_replay(conn, CuentaSimulada(
                id_usuario=actor.id_usuario, nombre="Replay " + ahora.strftime("%Y%m%d-%H%M%S"),
                capital_inicial=capital_inicial, saldo_disponible=capital_inicial, moneda=activo.moneda))
            sesion = self._sesiones.insertar(conn, SesionReplay(
                id_usuario=actor.id_usuario, id_cuenta=cuenta.id_cuenta, id_activo=activo.id_activo,
                intervalo=intervalo, fecha_inicio=desde, fecha_fin=hasta, momento_actual=en_rango[0].momento,
                ticker=activo.ticker, nombre_activo=activo.nombre, moneda=activo.moneda))
            self._sesiones.insertar_puntos(conn, sesion.id_sesion, [SnapshotPortafolio(
                cuenta.id_cuenta, sesion.momento_actual, capital_inicial, Decimal(0), capital_inicial)])
        return sesion

    # --------------------------------------------------------------- avanzar
    def avanzar(self, actor, pasos: int = 1) -> ResultadoAvance:
        """Revela las próximas `pasos` velas. Con cada una se evalúan el stop-loss / take-profit de la posición y las
        órdenes límite pendientes, y se guarda un punto de la curva de capital. Todo en una sola transacción."""
        exigir_operador(actor)
        pasos = max(1, min(int(pasos), _MAX_PASOS))
        with self._cerrojo, self._db.obtener_conexion() as conn:
            sesion = self._sesiones.buscar_en_curso(conn, actor.id_usuario, bloquear=True)
            if sesion is None:
                raise ErrorOperacionInvalida("No tienes una sesión de replay en curso.")
            cuenta = self._cuentas.buscar_por_id(conn, sesion.id_cuenta, bloquear=True)
            siguientes = self._precios.buscar_velas_despues(
                conn, sesion.id_activo, sesion.intervalo, sesion.momento_actual, sesion.fecha_fin, pasos + 1)
            velas, quedan = siguientes[:pasos], len(siguientes) > pasos
            if not velas:
                return ResultadoAvance(0, [], True)
            item = self._activos.buscar_cotizado(conn, sesion.id_activo)
            posicion = self._posiciones.buscar(conn, cuenta.id_cuenta, sesion.id_activo)
            pendientes = self._ordenes.listar_pendientes(conn, cuenta.id_cuenta)
            eventos: List[str] = []
            puntos: List[SnapshotPortafolio] = []
            for vela in velas:
                if posicion is not None:
                    salida = proteccion_en_vela(posicion.stop_loss, posicion.take_profit, vela)
                    if salida is not None:
                        tipo, precio = salida
                        self._ejecutar(conn, cuenta, item, posicion, LadoOrden.VENTA, posicion.cantidad, tipo,
                                       vela, precio)
                        eventos.append("%s: %s, se vendió toda la posición a %s." % (
                            "Stop-loss" if tipo == TipoOrden.STOP_LOSS else "Take-profit",
                            sesion.ticker, _texto(precio)))
                        posicion = self._posiciones.buscar(conn, cuenta.id_cuenta, sesion.id_activo)
                        cuenta = self._cuentas.buscar_por_id(conn, cuenta.id_cuenta)
                for orden in list(pendientes):
                    precio = limite_en_vela(orden.lado, orden.precio_limite, vela)
                    if precio is None:
                        continue
                    pendientes.remove(orden)
                    try:
                        self._ejecutar(conn, cuenta, item, posicion, orden.lado, orden.cantidad, orden.tipo, vela,
                                       precio, orden)
                        eventos.append("Se ejecutó tu orden límite de %s de %s a %s." % (
                            "compra" if orden.lado == LadoOrden.COMPRA else "venta", sesion.ticker, _texto(precio)))
                    except ErrorOperacionInvalida as error:
                        self._ordenes.marcar_rechazada(conn, orden.id_orden, str(error))
                        eventos.append("Se rechazó tu orden límite: %s" % error)
                    posicion = self._posiciones.buscar(conn, cuenta.id_cuenta, sesion.id_activo)
                    cuenta = self._cuentas.buscar_por_id(conn, cuenta.id_cuenta)
                valor = redondear_dinero(posicion.cantidad * vela.cierre) if posicion is not None else Decimal(0)
                puntos.append(SnapshotPortafolio(cuenta.id_cuenta, vela.momento, cuenta.saldo_disponible, valor,
                                                 redondear_dinero(cuenta.saldo_disponible + valor)))
            self._sesiones.actualizar_momento(conn, sesion.id_sesion, velas[-1].momento)
            self._sesiones.insertar_puntos(conn, sesion.id_sesion, puntos)
        return ResultadoAvance(len(velas), eventos, not quedan)

    def _ejecutar(self, conn, cuenta: CuentaSimulada, item: ActivoCotizado, posicion, lado, cantidad, tipo,
                  vela: Vela, precio: Decimal, orden: Optional[Orden] = None) -> None:
        """Ejecuta (por el mismo camino que Operar) al precio que tocó la vela, con la hora de esa vela."""
        self._activo_sesion.precio, self._activo_sesion.momento = precio, vela.momento
        simulado = self._activo_sesion._simulado(item)
        self._operar._ejecutar(
            conn, cuenta, simulado, posicion, lado, cantidad, tipo, vela.momento,
            None if orden is None else orden.stop_loss, None if orden is None else orden.take_profit,
            id_orden=None if orden is None else orden.id_orden)

    # --------------------------------------------------------------- operar
    def estimar(self, actor, resumen: ResumenOperar, solicitud: SolicitudOrden,
                patrimonio: Optional[Decimal] = None):
        exigir_operador(actor)
        return self._operar.estimar(resumen, solicitud, patrimonio)

    def cantidad_para(self, actor, resumen: ResumenOperar, solicitud: SolicitudOrden, porcentaje: int) -> Decimal:
        exigir_operador(actor)
        return self._operar.cantidad_para(resumen, solicitud, porcentaje)

    def enviar(self, actor, solicitud: SolicitudOrden) -> ResultadoOrden:
        sesion = self._preparar(actor)
        return self._operar.enviar(actor, sesion.id_activo, solicitud)

    def vender_todo(self, actor):
        sesion = self._preparar(actor)
        return self._operar.vender_todo(actor, sesion.id_activo)

    def cancelar_orden(self, actor, id_orden: int) -> None:
        self._preparar(actor)
        self._operar.cancelar_orden(actor, id_orden)

    def editar_proteccion(self, actor, stop_loss: str, take_profit: str) -> None:
        sesion = self._preparar(actor)
        self._operar.editar_proteccion(actor, sesion.id_activo, stop_loss, take_profit)

    # --------------------------------------------------------------- terminar
    def terminar(self, actor) -> ResultadoReplay:
        """Cierra lo que quede abierto al precio actual, calcula el resultado, guarda su resumen en la sesión y
        la deja finalizada. Conserva solo lo que sirve para el historial (ver el encabezado del módulo)."""
        sesion = self._preparar(actor)
        with self._cerrojo:
            with self._db.obtener_conexion() as conn:
                tiene_posicion = self._posiciones.buscar(conn, sesion.id_cuenta, sesion.id_activo) is not None
            if tiene_posicion:
                self._operar.vender_todo(actor, sesion.id_activo)
            ahora = self._reloj()
            with self._db.obtener_conexion() as conn:
                sesion = self._sesiones.buscar_en_curso(conn, actor.id_usuario, bloquear=True)
                if sesion is None:
                    raise ErrorOperacionInvalida("No tienes una sesión de replay en curso.")
                cuenta = self._cuentas.buscar_por_id(conn, sesion.id_cuenta, bloquear=True)
                resultado = self._armar_resultado(conn, sesion, cuenta)
                self._sesiones.reemplazar_puntos(conn, sesion.id_sesion, resultado.puntos)
                self._sesiones.marcar_finalizada(conn, sesion.id_sesion, ahora, self._resumen_de(resultado))
                self._ordenes.eliminar_de_cuenta(conn, cuenta.id_cuenta)       # sus ejecuciones se van con ellas
                self._posiciones.eliminar_de_cuenta(conn, cuenta.id_cuenta)
                self._cuentas.desactivar(conn, cuenta.id_cuenta)
        return resultado

    # --------------------------------------------------------------- historial
    def listar_historial(self, actor, limite: int = 100) -> List[SesionReplay]:
        """Las sesiones terminadas del usuario, la más reciente primero (con su resumen)."""
        exigir_operador(actor)
        with self._db.obtener_conexion() as conn:
            return self._sesiones.listar_finalizadas(conn, actor.id_usuario, limite)

    def detalle(self, actor, id_sesion: int) -> ResultadoReplay:
        """El resultado de una sesión terminada, igual que se vio al terminarla (cifras, curva y caída)."""
        exigir_operador(actor)
        with self._db.obtener_conexion() as conn:
            sesion = self._sesiones.buscar_finalizada(conn, actor.id_usuario, id_sesion)
            if sesion is None:
                raise ErrorOperacionInvalida("Esa sesión ya no existe.")
            cuenta = self._cuentas.buscar_por_id(conn, sesion.id_cuenta)
            resultado = self._armar_resultado(conn, sesion, cuenta)
        if sesion.resumen is not None:      # la caída máxima guardada salió de la curva completa: es la exacta
            resultado = replace(resultado, caida_maxima_pct=float(sesion.resumen.caida_maxima_pct))
        return resultado

    def eliminar_sesion(self, actor, id_sesion: int) -> None:
        """Borra una sesión terminada del historial, con su cuenta, sus operaciones y su curva."""
        exigir_operador(actor)
        with self._cerrojo:
            with self._db.obtener_conexion() as conn:
                sesion = self._sesiones.buscar_finalizada(conn, actor.id_usuario, id_sesion)
                if sesion is None:
                    raise ErrorOperacionInvalida("Esa sesión ya no existe.")
                self._cuentas.eliminar(conn, sesion.id_cuenta)         # la sesión y su curva caen en cascada

    # --------------------------------------------------------------- resultado
    def _armar_resultado(self, conn, sesion: SesionReplay, cuenta: CuentaSimulada) -> ResultadoReplay:
        """El resultado de una sesión SIN posiciones abiertas (terminada, o a punto de terminarse): sale del saldo
        de su cuenta, su curva guardada y sus operaciones cerradas. Devuelve la curva ya reducida."""
        puntos = self._sesiones.listar_puntos(conn, sesion.id_sesion, cuenta.id_cuenta)
        operaciones = self._posiciones.listar_operaciones_cerradas(conn, cuenta.id_cuenta)
        primera = self._precios.buscar_velas_despues(
            conn, sesion.id_activo, sesion.intervalo, sesion.fecha_inicio - _UN_MICROSEGUNDO, sesion.fecha_fin, 1)
        actual = self._precios.buscar_velas_hasta(conn, sesion.id_activo, sesion.intervalo, sesion.momento_actual, 1)
        patrimonio = cuenta.saldo_disponible        # ya sin posiciones: todo es saldo
        final = SnapshotPortafolio(cuenta.id_cuenta, sesion.momento_actual, patrimonio, Decimal(0), patrimonio)
        if puntos and puntos[-1].momento == sesion.momento_actual:       # el último punto no vio lo operado después
            puntos[-1] = final
        else:
            puntos.append(final)
        caida = caida_maxima([float(p.patrimonio_total) for p in puntos])       # con la curva completa
        puntos = reducir_curva(puntos)
        valores = [float(p.patrimonio_total) for p in puntos]
        mantener = None
        if primera and actual and primera[0].apertura > 0:
            mantener = ((actual[0].cierre - primera[0].apertura) / primera[0].apertura * 100).quantize(
                Decimal("0.0001"), rounding=ROUND_HALF_UP)
        return ResultadoReplay(
            sesion=sesion, moneda=cuenta.moneda, capital_inicial=cuenta.capital_inicial,
            patrimonio_final=patrimonio, ganancia=patrimonio - cuenta.capital_inicial,
            rentabilidad_pct=rentabilidad_pct(patrimonio, cuenta.capital_inicial), buscar_y_mantener_pct=mantener,
            caida_maxima_pct=caida, operaciones=estadisticas_operaciones(operaciones),
            puntos=puntos, caidas=caidas(valores), lista_operaciones=list(reversed(operaciones)))

    @staticmethod
    def _resumen_de(r: ResultadoReplay) -> ResumenSesion:
        return ResumenSesion(
            capital_inicial=r.capital_inicial, patrimonio_final=r.patrimonio_final,
            rentabilidad_pct=r.rentabilidad_pct, buscar_mantener_pct=r.buscar_y_mantener_pct,
            caida_maxima_pct=Decimal(str(round(r.caida_maxima_pct, 4))), total_operaciones=r.operaciones.total,
            operaciones_ganadoras=r.operaciones.ganadoras)

    # --------------------------------------------------------------- interno
    def _preparar(self, actor) -> SesionReplay:
        """Deja el adaptador en el momento actual de la sesión del usuario (precio = cierre de la última vela
        revelada). Todo lo que opera pasa por aquí antes de llamar a Operar."""
        exigir_operador(actor)
        with self._cerrojo:
            with self._db.obtener_conexion() as conn:
                sesion = self._sesiones.buscar_en_curso(conn, actor.id_usuario)
                if sesion is None:
                    raise ErrorOperacionInvalida("No tienes una sesión de replay en curso.")
                velas = self._precios.buscar_velas_hasta(
                    conn, sesion.id_activo, sesion.intervalo, sesion.momento_actual, 1)
            if not velas:
                raise ErrorOperacionInvalida("La sesión no tiene velas guardadas. Termínala y empieza otra.")
            self._fijar(sesion, velas[-1])
            return sesion

    def _fijar(self, sesion: SesionReplay, vela: Vela) -> None:
        self._cuenta_sesion.id_cuenta = sesion.id_cuenta
        self._activo_sesion.precio, self._activo_sesion.momento = vela.cierre, vela.momento
        self._ahora_sesion = vela.momento

    @staticmethod
    def _leer_capital(texto: str) -> Decimal:
        texto = (texto or "").replace(" ", "").replace(" ", "").replace(",", ".")
        error = DatosInvalidos({"capital": "Ingresa el capital con el que empiezas (por ejemplo: 10000)."})
        if not texto:
            raise error
        try:
            valor = Decimal(texto)
        except ArithmeticError:
            raise error
        if not valor.is_finite() or valor <= 0 or valor >= _CAPITAL_MAXIMO:
            raise error
        valor = valor.quantize(_DECIMALES_DINERO)
        if valor <= 0:
            raise error
        return valor
