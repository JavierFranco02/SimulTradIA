"""Consultas de resumen para el Inicio del administrador: uso del simulador y estado del almacenamiento.

Solo cuentan las cuentas reales (las de Replay no son operaciones de verdad). Aquí vive el SQL de estos resúmenes;
no leen datos de una persona, solo totales.
"""
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from simultradia.domain.enums import IntervaloVela


class ActividadRepository:
    def ordenes_por_tipo(self, conn, desde: datetime) -> List[Tuple[str, str, int]]:
        """(tipo, estado, cuántas) de las órdenes ejecutadas o rechazadas desde `desde`."""
        with conn.cursor() as cur:
            cur.execute(
                """SELECT o.tipo::text AS tipo, o.estado::text AS estado, COUNT(*) AS total
                   FROM ordenes o JOIN cuentas_simuladas c ON c.id_cuenta = o.id_cuenta
                   WHERE NOT c.es_replay AND o.estado IN ('ejecutada', 'rechazada')
                     AND COALESCE(o.ejecutada_en, o.creada_en) >= %s
                   GROUP BY o.tipo, o.estado""", (desde,))
            return [(f.tipo, f.estado, f.total) for f in cur.fetchall()]

    def motivos_de_rechazo(self, conn, desde: datetime, limite: int) -> List[Tuple[str, int]]:
        with conn.cursor() as cur:
            cur.execute(
                """SELECT o.motivo_rechazo AS motivo, COUNT(*) AS total
                   FROM ordenes o JOIN cuentas_simuladas c ON c.id_cuenta = o.id_cuenta
                   WHERE NOT c.es_replay AND o.estado = 'rechazada' AND o.creada_en >= %s
                     AND o.motivo_rechazo IS NOT NULL
                   GROUP BY o.motivo_rechazo ORDER BY total DESC, motivo LIMIT %s""", (desde, limite))
            return [(f.motivo, f.total) for f in cur.fetchall()]

    def activos_mas_operados(self, conn, desde: datetime, limite: int) -> List[Tuple[str, int]]:
        with conn.cursor() as cur:
            cur.execute(
                """SELECT a.ticker AS ticker, COUNT(*) AS total
                   FROM ejecuciones e
                   JOIN cuentas_simuladas c ON c.id_cuenta = e.id_cuenta
                   JOIN activos a ON a.id_activo = e.id_activo
                   WHERE NOT c.es_replay AND e.ejecutada_en >= %s
                   GROUP BY a.ticker ORDER BY total DESC, a.ticker LIMIT %s""", (desde, limite))
            return [(f.ticker, f.total) for f in cur.fetchall()]

    def sesiones_replay_desde(self, conn, desde: datetime) -> int:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS total FROM sesiones_replay WHERE creada_en >= %s", (desde,))
            return cur.fetchone().total

    def backtests_desde(self, conn, desde: datetime) -> int:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS total FROM backtests WHERE creado_en >= %s", (desde,))
            return cur.fetchone().total

    def posiciones_abiertas_por_activo(self, conn) -> Dict[int, int]:
        """{id_activo: cuántas posiciones abiertas hay} en cuentas reales."""
        with conn.cursor() as cur:
            cur.execute(
                """SELECT p.id_activo AS id_activo, COUNT(*) AS total
                   FROM posiciones p JOIN cuentas_simuladas c ON c.id_cuenta = p.id_cuenta
                   WHERE NOT c.es_replay GROUP BY p.id_activo""")
            return {f.id_activo: f.total for f in cur.fetchall()}

    def ultima_vela_por_activo(self, conn, intervalo: IntervaloVela) -> Dict[int, datetime]:
        with conn.cursor() as cur:
            cur.execute("SELECT id_activo, MAX(momento) AS ultimo FROM precios_velas "
                        "WHERE intervalo = %s GROUP BY id_activo", (intervalo.value,))
            return {f.id_activo: f.ultimo for f in cur.fetchall()}

    def ultima_foto(self, conn) -> Optional[datetime]:
        with conn.cursor() as cur:
            cur.execute("SELECT MAX(momento) AS ultima FROM snapshots_portafolio")
            return cur.fetchone().ultima

    def contar_fotos(self, conn) -> int:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS total FROM snapshots_portafolio")
            return cur.fetchone().total

    def tamano_base(self, conn) -> int:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_database_size(current_database()) AS bytes")
            return int(cur.fetchone().bytes)
