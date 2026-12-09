"""Acceso a "movimientos_saldo" (la auditoría del dinero de las cuentas). Aquí vive su SQL.
Las filas las escribe un trigger de la base; este repositorio las lee y, una sola vez, siembra el pasado."""
from typing import List, Sequence

import psycopg2
from psycopg2.extras import execute_values

from simultradia.core.exceptions import ErrorOperacionInvalida
from simultradia.domain.entities.movimiento_saldo_entity import MovimientoSaldo

_COLUMNAS = "id_movimiento, id_cuenta, momento, saldo_antes, saldo_despues, capital_antes, capital_despues, origen"


class MovimientoSaldoRepository:
    def listar_de_cuenta(self, conn, id_cuenta: int) -> List[MovimientoSaldo]:
        """Los movimientos de la cuenta, del más viejo al más nuevo."""
        with conn.cursor() as cur:
            self._ejecutar(cur, "SELECT " + _COLUMNAS + " FROM movimientos_saldo WHERE id_cuenta = %s "
                                "ORDER BY momento, id_movimiento", (id_cuenta,))
            return [MovimientoSaldo(
                id_movimiento=f.id_movimiento, id_cuenta=f.id_cuenta, momento=f.momento, saldo_antes=f.saldo_antes,
                saldo_despues=f.saldo_despues, capital_antes=f.capital_antes, capital_despues=f.capital_despues,
                origen=f.origen) for f in cur.fetchall()]

    def contar_de_cuenta(self, conn, id_cuenta: int) -> int:
        with conn.cursor() as cur:
            self._ejecutar(cur, "SELECT COUNT(*) AS total FROM movimientos_saldo WHERE id_cuenta = %s", (id_cuenta,))
            return cur.fetchone().total

    def insertar_varios(self, conn, movimientos: Sequence[MovimientoSaldo]) -> None:
        """Siembra filas con su hora ya decidida (lo usa scripts/sembrar_auditoria.py)."""
        if not movimientos:
            return
        with conn.cursor() as cur:
            execute_values(
                cur,
                """INSERT INTO movimientos_saldo (id_cuenta, momento, saldo_antes, saldo_despues, capital_antes,
                                                  capital_despues, origen) VALUES %s""",
                [(m.id_cuenta, m.momento, m.saldo_antes, m.saldo_despues, m.capital_antes, m.capital_despues, m.origen)
                 for m in movimientos])

    @staticmethod
    def _ejecutar(cur, sql: str, parametros) -> None:
        try:
            cur.execute(sql, parametros)
        except psycopg2.ProgrammingError as error:
            if error.pgcode == "42P01":      # la tabla no existe: falta instalar la auditoría
                raise ErrorOperacionInvalida(
                    "Falta la tabla de auditoría del dinero: ejecuta database/auditoria_saldo.sql y luego "
                    "scripts/sembrar_auditoria.py.") from error
            raise
