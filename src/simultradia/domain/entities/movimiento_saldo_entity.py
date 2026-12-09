"""Un cambio en el saldo o el capital de una cuenta (espejo de la tabla movimientos_saldo, la auditoría del dinero)."""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional

APLICACION = "simultradia"            # con este nombre se conectan la app y el worker (core/db.py)
ORIGEN_HISTORIAL = "historial"        # fila sembrada a partir de una ejecución pasada
ORIGEN_AJUSTE = "ajuste estimado"     # fila sembrada con el dinero que ninguna operación explica (fecha estimada)


@dataclass(frozen=True)
class MovimientoSaldo:
    id_cuenta: int
    momento: datetime
    saldo_despues: Decimal
    capital_despues: Decimal
    origen: str
    saldo_antes: Optional[Decimal] = None        # None en la primera fila de la cuenta
    capital_antes: Optional[Decimal] = None
    id_movimiento: Optional[int] = None

    @property
    def diferencia(self) -> Optional[Decimal]:
        """Cuánto cambió el saldo (None en la primera fila, que solo dice con cuánto empezó)."""
        return None if self.saldo_antes is None else self.saldo_despues - self.saldo_antes
