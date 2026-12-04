"""Siembra la auditoría del dinero (tabla movimientos_saldo) con el pasado de cada cuenta. Se ejecuta UNA vez, justo
después de database/auditoria_saldo.sql y con la app y el worker cerrados:

    python scripts/sembrar_auditoria.py

Por cada cuenta con la que se opera (y que todavía no tenga filas) arma el historial: la apertura, una fila por
operación y, si sobra o falta dinero, un «ajuste estimado» (ver domain/reglas/auditoria.py para cómo se fecha).
Todo va en UNA transacción: o se siembran todas las cuentas o ninguna. Las cuentas que ya tienen filas no se tocan.
Requiere haber hecho antes:  pip install -e .
Usa los repositorios directamente porque es una tarea de mantenimiento de una sola vez.
"""
import sys
from datetime import datetime, timezone

from simultradia.core.db import Database
from simultradia.core.exceptions import ErrorAplicacion
from simultradia.core.logging_config import configurar_logging
from simultradia.core.settings import SETTINGS
from simultradia.domain.entities.movimiento_saldo_entity import ORIGEN_AJUSTE
from simultradia.domain.reglas.auditoria import armar_historial
from simultradia.repositories.cuenta_repository import CuentaRepository
from simultradia.repositories.movimiento_saldo_repository import MovimientoSaldoRepository
from simultradia.repositories.orden_repository import OrdenRepository


def main() -> int:
    configurar_logging()
    print("Se sembrará la auditoría del dinero de las cuentas que todavía no la tienen.")
    print("Cierra la app y el worker antes de seguir.")
    if input("Escribe SI para continuar: ").strip() != "SI":
        print("Cancelado.")
        return 0

    db = None
    try:
        db = Database(SETTINGS.database)
        cuentas, ordenes, movimientos = CuentaRepository(), OrdenRepository(), MovimientoSaldoRepository()
        ahora = datetime.now(timezone.utc)
        with db.obtener_conexion() as conn:
            for cuenta in cuentas.listar_operables(conn):
                if movimientos.contar_de_cuenta(conn, cuenta.id_cuenta):
                    print("Cuenta %d: ya tiene auditoría, no se toca." % cuenta.id_cuenta)
                    continue
                historial = armar_historial(cuenta, ordenes.listar_ejecuciones_de_cuenta(conn, cuenta.id_cuenta), ahora)
                movimientos.insertar_varios(conn, historial)
                ajuste = next((m for m in historial if m.origen == ORIGEN_AJUSTE), None)
                print("Cuenta %d: %d filas%s." % (cuenta.id_cuenta, len(historial), "" if ajuste is None else (
                    ", con un ajuste estimado de %s el %s" % (ajuste.diferencia, ajuste.momento.astimezone().strftime("%d/%m/%Y %H:%M")))))
    except ErrorAplicacion as error:
        print("Error: %s" % error)
        return 1
    finally:
        if db is not None:
            db.cerrar()
    print("Listo. Desde ahora el trigger anota cada cambio del saldo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
