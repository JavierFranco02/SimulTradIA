"""Casos de uso de Inicio: el resumen que ve cada persona al abrir la aplicación.

No repite reglas: arma el resumen con lo que ya hacen los demás servicios.
- USUARIO («¿cómo voy?»): patrimonio, curva y métricas salen de `PortafolioService`; las posiciones, de `OperarService`;
  las predicciones de sus activos, de `PrediccionVolatilidadService`; «Mercado hoy», de las cotizaciones y las velas
  de 1 h guardadas. Para quien opera (`exigir_operador`).
- ADMINISTRADOR («¿está todo funcionando?»): estado del worker y de las fuentes, activos con problemas, si el modelo de
  IA sigue rindiendo en vivo como en la prueba, uso del simulador (solo totales, nunca datos de una persona) y
  almacenamiento. `exigir_admin`.

Cada método se llama desde un hilo y devuelve todo de una vez (las pantallas se refrescan solas). Los servicios que
reutiliza abren y cierran su propia conexión, una tras otra: nunca hay dos abiertas a la vez.
"""
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional

from simultradia.domain.entities.cotizacion_entity import ActivoCotizado
from simultradia.domain.entities.resumen_inicio_entity import (
    Almacenamiento, ComparacionModelo, FuenteInicio, MovimientoMercado, PosicionInicio, ProblemaActivo,
    ResumenInicioAdmin, ResumenInicioUsuario, UsoSimulador)
from simultradia.domain.entities.usuario_entity import Usuario
from simultradia.domain.enums import IntervaloVela, TipoActivo, TipoOrden
from simultradia.domain.reglas import inicio as reglas
from simultradia.ia.volatilidad_serializacion import desde_dict
from simultradia.services.operar_service import PosicionValorada
from simultradia.services.permisos import exigir_admin, exigir_operador

_MOTIVOS_VISIBLES = 2
_ACTIVOS_OPERADOS_VISIBLES = 3


def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


def _segundos(momento: Optional[datetime], ahora: datetime) -> Optional[float]:
    return None if momento is None else max(0.0, (ahora - momento).total_seconds())


class InicioService:
    def __init__(self, db, portafolio_service, operar_service, volatilidad_service, activo_repository,
                 precio_repository, usuario_repository, fuente_repository, orden_repository, posicion_repository,
                 actividad_repository, clientes: Dict[str, object], reloj: Callable[[], datetime] = _ahora_utc):
        self._db = db
        self._portafolio = portafolio_service
        self._operar = operar_service
        self._volatilidad = volatilidad_service
        self._activos = activo_repository
        self._precios = precio_repository
        self._usuarios = usuario_repository
        self._fuentes = fuente_repository
        self._ordenes = orden_repository
        self._posiciones = posicion_repository
        self._actividad = actividad_repository
        self._clientes = clientes            # nombre de la fuente -> su cliente (para saber su ritmo)
        self._reloj = reloj

    # ------------------------------------------------------------------ usuario
    def resumen_usuario(self, actor: Usuario) -> ResumenInicioUsuario:
        exigir_operador(actor)
        ahora = self._reloj()
        portafolio = self._portafolio.obtener_portafolio(actor)
        valoradas = self._operar.listar_posiciones(actor)
        with self._db.obtener_conexion() as conn:
            items = self._activos.listar_cotizados(conn, solo_activos=False)
            mercado = self._mercado_hoy(conn, [i for i in items if i.activo.activo])
            actualizado = self._precios.ultima_actualizacion(conn)
        por_id = {i.activo.id_activo: i for i in items}
        posiciones = [self._posicion(v, por_id.get(v.posicion.id_activo)) for v in valoradas]
        volatilidad = self._volatilidad.resumen()
        ids = {p.id_activo for p in posiciones}
        resultado, resultado_pct = reglas.resultado_en_horas(portafolio.puntos, ahora)
        return ResumenInicioUsuario(
            moneda=portafolio.moneda, capital_inicial=portafolio.capital_inicial, patrimonio=portafolio.patrimonio,
            rentabilidad_pct=portafolio.rentabilidad_pct, saldo_disponible=portafolio.saldo_disponible,
            resultado_24h=resultado, resultado_24h_pct=resultado_pct,
            pnl_no_realizado=portafolio.pnl_no_realizado, pnl_realizado=portafolio.pnl_realizado,
            puntos=portafolio.puntos, caidas=portafolio.caidas,
            posiciones=posiciones, total=reglas.totales_posiciones(posiciones),
            reparto=reglas.reparto(posiciones, portafolio.saldo_disponible, portafolio.patrimonio),
            hay_modelo=volatilidad.modelo is not None,
            predicciones=[s for s in volatilidad.senales if s.prediccion.id_activo in ids],
            mercado=mercado, actualizado_en=actualizado)

    @staticmethod
    def _posicion(v: PosicionValorada, item: Optional[ActivoCotizado]) -> PosicionInicio:
        p = v.posicion
        return PosicionInicio(
            id_activo=p.id_activo, ticker=v.ticker, nombre=item.activo.nombre if item else v.ticker,
            tipo=item.activo.tipo if item else TipoActivo.ACCION, cantidad=p.cantidad,
            precio_promedio=p.precio_promedio_entrada, precio_actual=v.precio_actual, valor=v.valor,
            ganancia=v.ganancia, ganancia_pct=v.ganancia_pct, stop_loss=p.stop_loss, take_profit=p.take_profit)

    def _mercado_hoy(self, conn, items: List[ActivoCotizado]) -> List[MovimientoMercado]:
        salida = []
        for item in reglas.mayores_movimientos(items, reglas.MOVIMIENTOS_MERCADO):
            velas = self._precios.buscar_velas(conn, item.activo.id_activo, IntervaloVela.H1, reglas.VELAS_MINIATURA)
            salida.append(MovimientoMercado(item.activo.id_activo, item.activo.ticker, item.activo.nombre,
                                            item.cotizacion.variacion_pct_dia, [float(v.cierre) for v in velas]))
        return salida

    # ------------------------------------------------------------ administrador
    def resumen_admin(self, actor: Usuario) -> ResumenInicioAdmin:
        exigir_admin(actor)
        ahora = self._reloj()
        ciclo = self._volatilidad.estado_ciclo(actor)
        volatilidad = self._volatilidad.resumen()
        with self._db.obtener_conexion() as conn:
            fuentes = self._fuentes.listar(conn)
            items = self._activos.listar_cotizados(conn, solo_activos=False)
            velas = self._precios.contar_velas_por_intervalo(conn)
            ultima_cotizacion = self._precios.ultima_actualizacion(conn)
            ultimas_velas = self._actividad.ultima_vela_por_activo(conn, IntervaloVela.H1)
            abiertas = self._actividad.posiciones_abiertas_por_activo(conn)
            ordenes_vigiladas = len(self._ordenes.listar_pendientes_todas(conn))
            posiciones_protegidas = len(self._posiciones.listar_protegidas(conn))
            usuarios = self._usuarios.listar(conn)
            uso = self._uso(conn, usuarios, ahora)
            almacenamiento = Almacenamiento(self._actividad.tamano_base(conn), self._actividad.contar_fotos(conn),
                                            velas)
            ultima_foto = self._actividad.ultima_foto(conn)
        normales = [u for u in usuarios if not u.es_admin]
        limite_semana = ahora - timedelta(days=7)
        return ResumenInicioAdmin(
            ultima_cotizacion=ultima_cotizacion, ultima_foto=ultima_foto,
            worker_en_marcha=reglas.worker_en_marcha(_segundos(ultima_cotizacion, ahora)),
            ordenes_vigiladas=ordenes_vigiladas, posiciones_protegidas=posiciones_protegidas,
            fuentes=self._estado_fuentes(fuentes, ahora),
            activos_habilitados=sum(1 for i in items if i.activo.activo),
            activos_con_precio=sum(1 for i in items if i.activo.activo and i.cotizacion is not None),
            problemas=self._problemas(items, abiertas, ultimas_velas, ahora),
            modelo=self._comparar_modelo(volatilidad), ciclo=ciclo,
            usuarios_total=len(normales), usuarios_activos=sum(1 for u in normales if u.activo),
            usuarios_desactivados=sum(1 for u in normales if not u.activo),
            usuarios_nuevos=sum(1 for u in normales if u.creado_en and u.creado_en >= limite_semana),
            uso=uso, almacenamiento=almacenamiento)

    def _estado_fuentes(self, fuentes, ahora: datetime) -> List[FuenteInicio]:
        resultado = []
        for f in fuentes:
            ritmo = getattr(self._clientes.get(f.nombre), "segundos_entre_cotizaciones", None)
            estado = reglas.estado_fuente(f.activa, _segundos(f.ultima_cotizacion, ahora), ritmo)
            resultado.append(FuenteInicio(f.nombre, estado, f.total_activos, f.ultima_cotizacion, ritmo))
        return resultado

    @staticmethod
    def _problemas(items: List[ActivoCotizado], abiertas: Dict[int, int], ultimas_velas: Dict[int, datetime],
                   ahora: datetime) -> List[ProblemaActivo]:
        """Activos que necesitan que el administrador mire. Solo lo que no es normal: un mercado cerrado no da
        velas nuevas, así que el atraso de velas solo se revisa en cripto (que no cierra nunca)."""
        problemas = []
        for item in items:
            a = item.activo
            fuente = a.fuente or "—"
            if a.activo and item.cotizacion is None:
                problemas.append(ProblemaActivo(a.ticker, a.nombre, fuente, "Nunca recibió un precio"))
            elif not a.activo and abiertas.get(a.id_activo):
                n = abiertas[a.id_activo]
                problemas.append(ProblemaActivo(
                    a.ticker, a.nombre, fuente,
                    "Deshabilitado con %d %s" % (n, "posición abierta" if n == 1 else "posiciones abiertas")))
            elif a.activo and a.tipo == TipoActivo.CRIPTO and ultimas_velas.get(a.id_activo) is not None:
                horas = (ahora - ultimas_velas[a.id_activo]).total_seconds() / 3600
                if horas > reglas.HORAS_VELAS_ATRASADAS:
                    problemas.append(ProblemaActivo(a.ticker, a.nombre, fuente,
                                                    "Velas de 1 h con %d h de atraso" % int(horas)))
        return problemas

    @staticmethod
    def _comparar_modelo(volatilidad) -> Optional[ComparacionModelo]:
        modelo = volatilidad.modelo
        if modelo is None or not modelo.metricas:
            return None
        ev = desde_dict(modelo.metricas)
        vivo = volatilidad.precision
        hay = vivo.evaluadas > 0
        mejora_vivo = vivo.mejora_hoy if hay else None
        return ComparacionModelo(
            version=modelo.version, entrenado_en=modelo.entrenado_en, mejora_prueba=ev.mejora_hoy,
            nivel_prueba=ev.acierto_nivel, mejora_vivo=mejora_vivo,
            nivel_vivo=vivo.porcentaje_nivel / 100.0 if hay else None,
            intervalo_vivo=vivo.porcentaje_intervalo / 100.0 if hay else None,
            veredicto=reglas.veredicto_modelo(ev.mejora_hoy, mejora_vivo))

    def _uso(self, conn, usuarios, ahora: datetime) -> UsoSimulador:
        desde = ahora - timedelta(hours=reglas.HORAS_ACTIVIDAD)
        sin_entrar_desde = ahora - timedelta(days=reglas.DIAS_SIN_ENTRAR)
        activos = [u for u in usuarios if not u.es_admin and u.activo]
        filas = self._actividad.ordenes_por_tipo(conn, desde)
        por_tipo = sorted(((TipoOrden(t), n) for t, e, n in filas if e == "ejecutada"), key=lambda par: -par[1])
        return UsoSimulador(
            usuarios_activos=len(activos),
            entraron=sum(1 for u in activos if u.ultimo_login_en and u.ultimo_login_en >= desde),
            sin_entrar=sum(1 for u in activos if (u.ultimo_login_en or u.creado_en) < sin_entrar_desde),
            registrados=sum(1 for u in activos if u.creado_en and u.creado_en >= desde),
            ordenes_ejecutadas=sum(n for _t, e, n in filas if e == "ejecutada"),
            ordenes_rechazadas=sum(n for _t, e, n in filas if e == "rechazada"),
            ordenes_por_tipo=por_tipo,
            motivos_rechazo=self._actividad.motivos_de_rechazo(conn, desde, _MOTIVOS_VISIBLES),
            activos_mas_operados=self._actividad.activos_mas_operados(conn, desde, _ACTIVOS_OPERADOS_VISIBLES),
            sesiones_replay=self._actividad.sesiones_replay_desde(conn, desde),
            backtests=self._actividad.backtests_desde(conn, desde))
