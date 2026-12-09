"""Casos de uso de Administración · Reconstruir patrimonio: revisar la curva de Portafolio de cada cuenta y calcular
cómo se vería reconstruida. SOLO LECTURA: no escribe nada en la base (ni fotos ni velas).

Se hace en DOS etapas para que la pantalla aparezca enseguida:
  - `listar`: solo la base (cuentas, fotos, ejecuciones y auditoría del dinero, en UNA conexión). Sin velas ni internet:
    ya da los huecos, el dinero y las fotos cuyo saldo no cuadra. Lo que depende de los precios queda sin juzgar.
  - `analizar`: lo mismo con las velas. Lo que el worker no alcanzó a guardar (desde la última vela de cada activo hasta
    ahora) y las velas de 1 minuto de los últimos 7 días (que la base no guarda) se bajan de la fuente DESPUÉS de cerrar la
    conexión y quedan solo en memoria. Si una fuente falla, se sigue con lo que hay y se avisa. Reutiliza lo que `listar`
    ya leyó y recuerda 5 minutos lo que bajó, así «Analizar de nuevo» no repite la descarga.
La lógica está en `domain/reglas/reconstruccion.py`; aquí solo se juntan los datos. Cada etapa deja en el log cuánto tardó.
"""
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional, Tuple

from simultradia.core.exceptions import ErrorAplicacion
from simultradia.domain.entities.activo_entity import Activo
from simultradia.domain.entities.reconstruccion_entity import AnalisisCuenta
from simultradia.domain.entities.usuario_entity import Usuario
from simultradia.domain.entities.vela_entity import Vela
from simultradia.domain.enums import IntervaloVela
from simultradia.domain.reglas.intervalos import SEGUNDOS
from simultradia.domain.reglas.reconstruccion import DIAS_VELAS_DE_MINUTO, PreciosVelas, analizar_cuenta
from simultradia.services.permisos import exigir_admin

_log = logging.getLogger(__name__)
_VELAS_A_LEER = {IntervaloVela.H1: 9000, IntervaloVela.D1: 4000}    # de sobra para lo que se guarda (1 año y 10 años)
_DIAS_SIN_VELAS = 30                                                 # si un activo no tiene ninguna vela, cuánto se baja
_VIGENCIA = timedelta(minutes=5)                                     # cuánto se reutiliza lo ya leído o bajado


def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class ResultadoReconstruccion:
    cuentas: List[AnalisisCuenta]
    avisos: List[str] = field(default_factory=list)      # fuentes que no respondieron
    analizado_en: Optional[datetime] = None
    parcial: bool = False                                # True: sin velas todavía (falta `analizar`)


@dataclass
class _Lectura:
    """Lo leído de la base (se reutiliza entre `listar` y `analizar`)."""
    momento: datetime
    cuentas: list
    emails: Dict[int, str]
    activos: Dict[int, Activo]
    datos: list                                           # (cuenta, fotos, ejecuciones, movimientos) de cada cuenta
    usados: List[int]                                     # activos con ejecuciones
    velas: Optional[Dict[IntervaloVela, Dict[int, List[Vela]]]] = None


class ReconstruccionService:
    def __init__(self, db, cuenta_repository, usuario_repository, activo_repository, precio_repository,
                 orden_repository, snapshot_repository, movimiento_repository, clientes: Dict[str, object],
                 reloj: Callable[[], datetime] = _ahora_utc):
        self._db = db
        self._cuentas = cuenta_repository
        self._usuarios = usuario_repository
        self._activos = activo_repository
        self._precios = precio_repository
        self._ordenes = orden_repository
        self._snapshots = snapshot_repository
        self._movimientos = movimiento_repository
        self._clientes = clientes            # nombre de la fuente -> su cliente
        self._reloj = reloj
        self._lectura: Optional[_Lectura] = None
        self._bajadas: Dict[Tuple[int, IntervaloVela], Tuple[datetime, List[Vela]]] = {}    # lo bajado de internet

    def listar(self, actor: Usuario) -> ResultadoReconstruccion:
        """Etapa rápida: solo la base, sin velas ni internet."""
        exigir_admin(actor)
        ahora, inicio = self._reloj(), time.perf_counter()
        lectura = self._leer(ahora)
        lectura_s = time.perf_counter() - inicio
        analisis = self._calcular(lectura, PreciosVelas({}), ahora)
        _log.info("Reconstruir patrimonio · listar: lectura de la base %.1f s, cálculo %.1f s (%d cuentas)",
                  lectura_s, time.perf_counter() - inicio - lectura_s, len(analisis))
        return ResultadoReconstruccion(analisis, [], ahora, parcial=True)

    def analizar(self, actor: Usuario) -> ResultadoReconstruccion:
        """Análisis completo, con las velas (guardadas, las que faltan y las de 1 minuto)."""
        exigir_admin(actor)
        ahora, inicio = self._reloj(), time.perf_counter()
        lectura = self._lectura if self._lectura is not None and ahora - self._lectura.momento <= _VIGENCIA \
            else self._leer(ahora)
        if lectura.velas is None:
            self._leer_velas(lectura)
        lectura_s = time.perf_counter() - inicio

        avisos: List[str] = []              # fuera de la conexión: aquí se llama a las APIs
        velas = {intervalo: {i: self._completar(lectura.activos.get(i), por_activo[i], intervalo, ahora, avisos)
                             for i in lectura.usados} for intervalo, por_activo in lectura.velas.items()}
        minutos = {i: self._bajar_minutos(lectura.activos.get(i), ahora, avisos) for i in lectura.usados}
        descarga_s = time.perf_counter() - inicio - lectura_s
        retrasos = {i: getattr(self._clientes.get(lectura.activos[i].fuente), "retraso_precios", timedelta(0))
                    for i in lectura.usados if i in lectura.activos}
        precios = PreciosVelas(h1=velas[IntervaloVela.H1], m1=minutos, d1=velas[IntervaloVela.D1], retrasos=retrasos)
        analisis = self._calcular(lectura, precios, ahora)
        _log.info("Reconstruir patrimonio · analizar: base %.1f s, velas de internet %.1f s, cálculo %.1f s",
                  lectura_s, descarga_s, time.perf_counter() - inicio - lectura_s - descarga_s)
        return ResultadoReconstruccion(analisis, avisos, ahora)

    # --------------------------------------------------------------- interno
    def _leer(self, ahora: datetime) -> _Lectura:
        with self._db.obtener_conexion() as conn:
            cuentas = self._cuentas.listar_operables(conn)
            emails = {u.id_usuario: u.email for u in self._usuarios.listar(conn)}
            activos = {a.id_activo: a for a in self._activos.listar_activos(conn, solo_activos=False)}
            datos = [(c, self._snapshots.listar(conn, c.id_cuenta),
                      self._ordenes.listar_ejecuciones_de_cuenta(conn, c.id_cuenta),
                      self._movimientos.listar_de_cuenta(conn, c.id_cuenta)) for c in cuentas]
        usados = sorted({e.id_activo for _c, _f, ejecuciones, _m in datos for e in ejecuciones})
        self._lectura = _Lectura(ahora, cuentas, emails, activos, datos, usados)
        return self._lectura

    def _leer_velas(self, lectura: _Lectura) -> None:
        with self._db.obtener_conexion() as conn:
            lectura.velas = {intervalo: {i: self._precios.buscar_velas(conn, i, intervalo, limite)
                                         for i in lectura.usados} for intervalo, limite in _VELAS_A_LEER.items()}

    @staticmethod
    def _calcular(lectura: _Lectura, precios: PreciosVelas, ahora: datetime) -> List[AnalisisCuenta]:
        return [analizar_cuenta(c, lectura.emails.get(c.id_usuario, "usuario %d" % c.id_usuario), fotos, ejecuciones,
                                movimientos, precios, ahora) for c, fotos, ejecuciones, movimientos in lectura.datos]

    def _bajar(self, activo: Activo, intervalo: IntervaloVela, desde: datetime, ahora: datetime,
               avisos: List[str]) -> Optional[List[Vela]]:
        """Velas de la fuente del activo desde `desde` (se recuerdan 5 min), o None si no hay cliente o la fuente falló."""
        cliente = self._clientes.get(activo.fuente)
        if cliente is None:
            return None
        recordadas = self._bajadas.get((activo.id_activo, intervalo))
        if recordadas is not None and ahora - recordadas[0] <= _VIGENCIA:
            return recordadas[1]
        try:
            nuevas = cliente.obtener_velas(activo.ticker, intervalo, desde)
        except ErrorAplicacion as error:
            _log.warning("Sin velas de %s %s: %s", activo.ticker, intervalo.value, error)
            avisos.append("No se pudieron bajar las velas de %s (%s): %s" % (activo.ticker, intervalo.value, error))
            return None
        self._bajadas[(activo.id_activo, intervalo)] = (ahora, nuevas)
        return nuevas

    def _completar(self, activo: Optional[Activo], velas: List[Vela], intervalo: IntervaloVela, ahora: datetime,
                   avisos: List[str]) -> List[Vela]:
        """Las velas guardadas más las que faltan hasta ahora (bajadas en memoria, sin guardarlas)."""
        if activo is None:
            return velas
        duracion = timedelta(seconds=SEGUNDOS[intervalo])
        ultima = velas[-1].momento if velas else None
        if ultima is not None and ahora - ultima <= 2 * duracion:
            return velas                    # el worker está al día
        desde = ultima - 2 * duracion if ultima is not None else ahora - timedelta(days=_DIAS_SIN_VELAS)
        nuevas = self._bajar(activo, intervalo, desde, ahora, avisos)
        if nuevas is None:
            return velas
        mezcladas = {v.momento: v for v in velas}
        mezcladas.update({v.momento: v for v in nuevas})
        return [mezcladas[m] for m in sorted(mezcladas)]

    def _bajar_minutos(self, activo: Optional[Activo], ahora: datetime, avisos: List[str]) -> List[Vela]:
        """Las velas de 1 minuto de los últimos días: la base no las guarda, solo sirven para calcular."""
        if activo is None:
            return []
        return self._bajar(activo, IntervaloVela.M1, ahora - timedelta(days=DIAS_VELAS_DE_MINUTO), ahora, avisos) or []
