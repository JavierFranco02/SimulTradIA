"""Casos de uso de Administración · Reconstruir patrimonio: revisar la curva de Portafolio de cada cuenta y calcular
cómo se vería reconstruida. SOLO LECTURA: no escribe nada en la base (ni fotos ni velas).

- Lee, en UNA conexión, las cuentas con las que se opera, sus fotos, sus ejecuciones, su auditoría del dinero
  (`movimientos_saldo`) y las velas guardadas de 1 h y 1 día.
- Lo que el worker no alcanzó a guardar (desde la última vela de cada activo hasta ahora) y las velas de 1 minuto de los
  últimos 7 días (que la base no guarda) se bajan de la fuente DESPUÉS de cerrar la conexión y quedan solo en memoria.
  Si una fuente falla, se sigue con lo que hay y se avisa.
- La lógica está en `domain/reglas/reconstruccion.py`; aquí solo se juntan los datos.
"""
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional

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


def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class ResultadoReconstruccion:
    cuentas: List[AnalisisCuenta]
    avisos: List[str] = field(default_factory=list)      # fuentes que no respondieron
    analizado_en: Optional[datetime] = None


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

    def analizar(self, actor: Usuario) -> ResultadoReconstruccion:
        """Analiza todas las cuentas con las que se opera (activas y no de Replay)."""
        exigir_admin(actor)
        ahora = self._reloj()
        with self._db.obtener_conexion() as conn:
            cuentas = self._cuentas.listar_operables(conn)
            emails = {u.id_usuario: u.email for u in self._usuarios.listar(conn)}
            activos = {a.id_activo: a for a in self._activos.listar_activos(conn, solo_activos=False)}
            datos = [(c, self._snapshots.listar(conn, c.id_cuenta),
                      self._ordenes.listar_ejecuciones_de_cuenta(conn, c.id_cuenta),
                      self._movimientos.listar_de_cuenta(conn, c.id_cuenta)) for c in cuentas]
            usados = sorted({e.id_activo for _c, _f, ejecuciones, _m in datos for e in ejecuciones})
            velas = {intervalo: {i: self._precios.buscar_velas(conn, i, intervalo, limite) for i in usados}
                     for intervalo, limite in _VELAS_A_LEER.items()}

        avisos: List[str] = []              # fuera de la conexión: aquí se llama a las APIs
        for intervalo, por_activo in velas.items():
            for id_activo in usados:
                por_activo[id_activo] = self._completar(activos.get(id_activo), por_activo[id_activo],
                                                        intervalo, ahora, avisos)
        minutos = {i: self._bajar_minutos(activos.get(i), ahora, avisos) for i in usados}
        retrasos = {i: getattr(self._clientes.get(activos[i].fuente), "retraso_precios", timedelta(0))
                    for i in usados if i in activos}
        precios = PreciosVelas(h1=velas[IntervaloVela.H1], m1=minutos, d1=velas[IntervaloVela.D1], retrasos=retrasos)
        analisis = [analizar_cuenta(c, emails.get(c.id_usuario, "usuario %d" % c.id_usuario), fotos, ejecuciones,
                                    movimientos, precios, ahora) for c, fotos, ejecuciones, movimientos in datos]
        return ResultadoReconstruccion(analisis, avisos, ahora)

    # --------------------------------------------------------------- interno
    def _bajar(self, activo: Activo, intervalo: IntervaloVela, desde: datetime, avisos: List[str]) -> Optional[List[Vela]]:
        """Velas de la fuente del activo desde `desde`, o None si no hay cliente o la fuente falló (se avisa)."""
        cliente = self._clientes.get(activo.fuente)
        if cliente is None:
            return None
        try:
            return cliente.obtener_velas(activo.ticker, intervalo, desde)
        except ErrorAplicacion as error:
            _log.warning("Sin velas de %s %s: %s", activo.ticker, intervalo.value, error)
            avisos.append("No se pudieron bajar las velas de %s (%s): %s" % (activo.ticker, intervalo.value, error))
            return None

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
        nuevas = self._bajar(activo, intervalo, desde, avisos)
        if nuevas is None:
            return velas
        mezcladas = {v.momento: v for v in velas}
        mezcladas.update({v.momento: v for v in nuevas})
        return [mezcladas[m] for m in sorted(mezcladas)]

    def _bajar_minutos(self, activo: Optional[Activo], ahora: datetime, avisos: List[str]) -> List[Vela]:
        """Las velas de 1 minuto de los últimos días: la base no las guarda, solo sirven para calcular."""
        if activo is None:
            return []
        return self._bajar(activo, IntervaloVela.M1, ahora - timedelta(days=DIAS_VELAS_DE_MINUTO), avisos) or []
