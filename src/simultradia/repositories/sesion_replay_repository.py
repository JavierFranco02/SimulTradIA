"""Acceso a "sesiones_replay" y "sesiones_replay_curva". Aquí vive el SQL de Replay."""
from datetime import datetime
from typing import List, Optional, Sequence

from psycopg2.extras import execute_values

from simultradia.domain.entities.sesion_replay_entity import EN_CURSO, FINALIZADA, ResumenSesion, SesionReplay
from simultradia.domain.entities.snapshot_entity import SnapshotPortafolio
from simultradia.domain.enums import IntervaloVela, TipoActivo

_SELECT = """SELECT s.id_sesion, s.id_usuario, s.id_cuenta, s.id_activo, s.intervalo::text AS intervalo,
                    s.fecha_inicio, s.fecha_fin, s.momento_actual, s.estado, s.creada_en, s.finalizada_en,
                    a.ticker, a.nombre AS nombre_activo, a.moneda, a.tipo::text AS tipo_activo
             FROM sesiones_replay s JOIN activos a ON a.id_activo = s.id_activo"""

# Las columnas del resumen solo se piden al listar el historial: abrir o jugar una sesión no las necesita.
_SELECT_RESUMEN = """SELECT s.id_sesion, s.id_usuario, s.id_cuenta, s.id_activo, s.intervalo::text AS intervalo,
                            s.fecha_inicio, s.fecha_fin, s.momento_actual, s.estado, s.creada_en, s.finalizada_en,
                            a.ticker, a.nombre AS nombre_activo, a.moneda, a.tipo::text AS tipo_activo,
                            s.capital_inicial, s.patrimonio_final, s.rentabilidad_pct, s.buscar_mantener_pct,
                            s.caida_maxima_pct, s.total_operaciones, s.operaciones_ganadoras
                     FROM sesiones_replay s JOIN activos a ON a.id_activo = s.id_activo"""


class SesionReplayRepository:
    def insertar(self, conn, s: SesionReplay) -> SesionReplay:
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO sesiones_replay (id_usuario, id_cuenta, id_activo, intervalo, fecha_inicio,
                                                fecha_fin, momento_actual, estado)
                   VALUES (%s, %s, %s, %s::intervalo_vela, %s, %s, %s, %s)
                   RETURNING id_sesion, creada_en""",
                (s.id_usuario, s.id_cuenta, s.id_activo, s.intervalo.value, s.fecha_inicio, s.fecha_fin,
                 s.momento_actual, s.estado))
            fila = cur.fetchone()
        s.id_sesion, s.creada_en = fila.id_sesion, fila.creada_en
        return s

    def buscar_en_curso(self, conn, id_usuario: int, bloquear: bool = False) -> Optional[SesionReplay]:
        """La sesión en curso del usuario (hay una como mucho). Con `bloquear=True` la fila queda bloqueada
        hasta que termine la transacción: dos "avanzar" a la vez se hacen una tras otra."""
        sql = _SELECT + " WHERE s.id_usuario = %s AND s.estado = %s" + (" FOR UPDATE OF s" if bloquear else "")
        with conn.cursor() as cur:
            cur.execute(sql, (id_usuario, EN_CURSO))
            fila = cur.fetchone()
        return self._a_entidad(fila) if fila else None

    def actualizar_momento(self, conn, id_sesion: int, momento: datetime) -> None:
        with conn.cursor() as cur:
            cur.execute("UPDATE sesiones_replay SET momento_actual = %s WHERE id_sesion = %s",
                        (momento, id_sesion))

    def marcar_finalizada(self, conn, id_sesion: int, ahora: datetime, resumen: ResumenSesion) -> None:
        """Deja la sesión terminada y guarda en su fila cómo le fue."""
        with conn.cursor() as cur:
            cur.execute(
                """UPDATE sesiones_replay
                   SET estado = %s, finalizada_en = %s, capital_inicial = %s, patrimonio_final = %s,
                       rentabilidad_pct = %s, buscar_mantener_pct = %s, caida_maxima_pct = %s,
                       total_operaciones = %s, operaciones_ganadoras = %s
                   WHERE id_sesion = %s""",
                (FINALIZADA, ahora, resumen.capital_inicial, resumen.patrimonio_final, resumen.rentabilidad_pct,
                 resumen.buscar_mantener_pct, resumen.caida_maxima_pct, resumen.total_operaciones,
                 resumen.operaciones_ganadoras, id_sesion))

    def listar_finalizadas(self, conn, id_usuario: int, limite: int = 100) -> List[SesionReplay]:
        """Las sesiones terminadas del usuario, la más reciente primero."""
        with conn.cursor() as cur:
            cur.execute(_SELECT_RESUMEN + " WHERE s.id_usuario = %s AND s.estado = %s "
                        "ORDER BY s.finalizada_en DESC, s.id_sesion DESC LIMIT %s",
                        (id_usuario, FINALIZADA, limite))
            return [self._a_entidad(f, con_resumen=True) for f in cur.fetchall()]

    def buscar_finalizada(self, conn, id_usuario: int, id_sesion: int) -> Optional[SesionReplay]:
        with conn.cursor() as cur:
            cur.execute(_SELECT_RESUMEN + " WHERE s.id_sesion = %s AND s.id_usuario = %s AND s.estado = %s",
                        (id_sesion, id_usuario, FINALIZADA))
            fila = cur.fetchone()
        return self._a_entidad(fila, con_resumen=True) if fila else None

    def reemplazar_puntos(self, conn, id_sesion: int, puntos: Sequence[SnapshotPortafolio]) -> None:
        """Cambia la curva guardada por `puntos` (al terminar se guarda reducida)."""
        with conn.cursor() as cur:
            cur.execute("DELETE FROM sesiones_replay_curva WHERE id_sesion = %s", (id_sesion,))
        self.insertar_puntos(conn, id_sesion, puntos)

    def insertar_puntos(self, conn, id_sesion: int, puntos: Sequence[SnapshotPortafolio]) -> None:
        """Agrega puntos a la curva de capital (un punto por vela revelada)."""
        if not puntos:
            return
        with conn.cursor() as cur:
            execute_values(
                cur,
                """INSERT INTO sesiones_replay_curva
                       (id_sesion, momento, saldo_disponible, valor_posiciones, patrimonio_total) VALUES %s""",
                [(id_sesion, p.momento, p.saldo_disponible, p.valor_posiciones, p.patrimonio_total)
                 for p in puntos])

    def listar_puntos(self, conn, id_sesion: int, id_cuenta: int) -> List[SnapshotPortafolio]:
        """La curva de capital de la sesión, de la más vieja a la más nueva."""
        with conn.cursor() as cur:
            cur.execute(
                """SELECT momento, saldo_disponible, valor_posiciones, patrimonio_total
                   FROM sesiones_replay_curva WHERE id_sesion = %s ORDER BY momento""", (id_sesion,))
            return [SnapshotPortafolio(id_cuenta, f.momento, f.saldo_disponible, f.valor_posiciones,
                                       f.patrimonio_total) for f in cur.fetchall()]

    @staticmethod
    def _a_entidad(f, con_resumen: bool = False) -> SesionReplay:
        resumen = None
        if con_resumen and f.capital_inicial is not None:       # las terminadas antes del historial no lo tienen
            resumen = ResumenSesion(
                capital_inicial=f.capital_inicial, patrimonio_final=f.patrimonio_final,
                rentabilidad_pct=f.rentabilidad_pct, buscar_mantener_pct=f.buscar_mantener_pct,
                caida_maxima_pct=f.caida_maxima_pct, total_operaciones=f.total_operaciones,
                operaciones_ganadoras=f.operaciones_ganadoras)
        return SesionReplay(
            id_sesion=f.id_sesion, id_usuario=f.id_usuario, id_cuenta=f.id_cuenta, id_activo=f.id_activo,
            intervalo=IntervaloVela(f.intervalo), fecha_inicio=f.fecha_inicio, fecha_fin=f.fecha_fin,
            momento_actual=f.momento_actual, estado=f.estado, creada_en=f.creada_en,
            finalizada_en=f.finalizada_en, ticker=f.ticker, nombre_activo=f.nombre_activo,
            moneda=f.moneda.strip(), tipo_activo=TipoActivo(f.tipo_activo), resumen=resumen)
