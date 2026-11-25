"""Acceso a "estrategias" y "backtests" (van juntas: una prueba nace de una estrategia). Aquí vive su SQL."""
import json
from typing import Dict, List, Optional, Tuple

import psycopg2

from simultradia.core.exceptions import DatosInvalidos
from simultradia.domain.entities.backtest_entity import BacktestGuardado, ResultadoBacktest
from simultradia.domain.entities.estrategia_entity import Estrategia
from simultradia.domain.reglas import estrategia as reglas


def _como_dict(valor) -> Dict:
    return json.loads(valor) if isinstance(valor, str) else (valor or {})


class BacktestingRepository:
    # ---------------------------------------------------------------- estrategias
    def insertar_estrategia(self, conn, e: Estrategia) -> Estrategia:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO estrategias (id_usuario, nombre, reglas) VALUES (%s, %s, %s::json)
                       RETURNING id_estrategia, creada_en""",
                    (e.id_usuario, e.nombre, json.dumps(reglas.a_dict(e.reglas))))
                fila = cur.fetchone()
        except psycopg2.IntegrityError as error:
            if error.pgcode == "23505":      # mismo nombre para el mismo usuario
                raise DatosInvalidos({"nombre": "Ya tienes una estrategia con ese nombre."}) from error
            raise
        e.id_estrategia, e.creada_en = fila.id_estrategia, fila.creada_en
        return e

    def listar_estrategias(self, conn, id_usuario: int) -> List[Estrategia]:
        with conn.cursor() as cur:
            cur.execute("SELECT id_estrategia, id_usuario, nombre, reglas, creada_en FROM estrategias "
                        "WHERE id_usuario = %s ORDER BY nombre", (id_usuario,))
            return [self._a_estrategia(f) for f in cur.fetchall()]

    def borrar_estrategia(self, conn, id_usuario: int, id_estrategia: int) -> bool:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM estrategias WHERE id_estrategia = %s AND id_usuario = %s",
                        (id_estrategia, id_usuario))
            return cur.rowcount > 0

    # ---------------------------------------------------------------- pruebas guardadas
    def insertar_backtest(self, conn, id_usuario: int, nombre: str, r: ResultadoBacktest, detalle: Dict) -> int:
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO backtests (id_usuario, id_activo, nombre, fecha_inicio, fecha_fin, capital_inicial,
                                          capital_final, rentabilidad_pct, rentabilidad_bh_pct, caida_maxima_pct,
                                          num_operaciones, detalle)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::json) RETURNING id_backtest""",
                (id_usuario, r.id_activo, nombre, r.desde, r.hasta, r.capital_inicial, r.capital_final,
                 r.rentabilidad_pct, r.buy_hold_pct, round(r.caida_maxima, 4), len(r.operaciones),
                 json.dumps(detalle)))
            return cur.fetchone().id_backtest

    def recortar_backtests(self, conn, id_usuario: int, maximo: int) -> None:
        """Deja solo las `maximo` pruebas más nuevas del usuario (así la tabla no crece sin límite)."""
        with conn.cursor() as cur:
            cur.execute(
                """DELETE FROM backtests WHERE id_usuario = %s AND id_backtest NOT IN (
                       SELECT id_backtest FROM backtests WHERE id_usuario = %s
                       ORDER BY creado_en DESC, id_backtest DESC LIMIT %s)""", (id_usuario, id_usuario, maximo))

    def listar_backtests(self, conn, id_usuario: int) -> List[BacktestGuardado]:
        """De la más nueva a la más vieja, sin el detalle."""
        with conn.cursor() as cur:
            cur.execute(
                """SELECT b.id_backtest, b.nombre, a.ticker, b.fecha_inicio, b.fecha_fin, b.rentabilidad_pct,
                          b.rentabilidad_bh_pct, b.caida_maxima_pct, b.num_operaciones, b.creado_en
                   FROM backtests b JOIN activos a ON a.id_activo = b.id_activo
                   WHERE b.id_usuario = %s ORDER BY b.creado_en DESC, b.id_backtest DESC""", (id_usuario,))
            return [BacktestGuardado(
                id_backtest=f.id_backtest, nombre=f.nombre, ticker=f.ticker, fecha_inicio=f.fecha_inicio,
                fecha_fin=f.fecha_fin, rentabilidad_pct=f.rentabilidad_pct, rentabilidad_bh_pct=f.rentabilidad_bh_pct,
                caida_maxima_pct=float(f.caida_maxima_pct), num_operaciones=f.num_operaciones,
                creado_en=f.creado_en) for f in cur.fetchall()]

    def buscar_detalle(self, conn, id_usuario: int, id_backtest: int) -> Optional[Dict]:
        with conn.cursor() as cur:
            cur.execute("SELECT detalle FROM backtests WHERE id_backtest = %s AND id_usuario = %s",
                        (id_backtest, id_usuario))
            fila = cur.fetchone()
        return _como_dict(fila.detalle) if fila else None

    def borrar_backtest(self, conn, id_usuario: int, id_backtest: int) -> bool:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM backtests WHERE id_backtest = %s AND id_usuario = %s", (id_backtest, id_usuario))
            return cur.rowcount > 0

    # --------------------------------------------------------------- interno
    @staticmethod
    def _a_estrategia(f) -> Estrategia:
        return Estrategia(id_usuario=f.id_usuario, nombre=f.nombre, reglas=reglas.desde_dict(_como_dict(f.reglas)),
                          id_estrategia=f.id_estrategia, creada_en=f.creada_en)
