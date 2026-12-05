"""Pruebas de lo nuevo de Portafolio: cambio por periodo, racha, filtros, totales y distribución."""
import unittest
from collections import namedtuple
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from simultradia.domain.entities.operacion_cerrada_entity import OperacionCerrada
from simultradia.domain.entities.snapshot_entity import SnapshotPortafolio
from simultradia.domain.reglas.portafolio import cambio_en_periodo, racha_actual
from simultradia.iu.portafolio import textos

AHORA = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
Item = namedtuple("Item", "operacion ganancia_pct")
Pos = namedtuple("Pos", "ticker valor")


def punto(horas_atras, patrimonio):
    return SnapshotPortafolio(1, AHORA - timedelta(hours=horas_atras), Decimal(0), Decimal(0), Decimal(patrimonio))


def op(ganancia, ticker="BTC/USDT", dias_atras=1, abierta_horas=5):
    cerrada = AHORA - timedelta(days=dias_atras)
    return Item(OperacionCerrada(1, 1, Decimal(1), Decimal(10), Decimal(11), Decimal(1), Decimal(ganancia),
                                 cerrada - timedelta(hours=abierta_horas), cerrada, ticker=ticker), Decimal(0))


class CambioPeriodoPruebas(unittest.TestCase):
    def test_24_horas_contra_el_patrimonio_de_ahora(self):
        c = cambio_en_periodo([punto(48, 1000), punto(25, 1100), punto(1, 1200)], 24, AHORA, Decimal(1210))
        self.assertEqual(c.ganancia, Decimal(110))
        self.assertEqual(c.porcentaje, Decimal("10.0000"))

    def test_sin_historial_suficiente(self):
        self.assertIsNone(cambio_en_periodo([punto(2, 1000), punto(0, 1010)], 24, AHORA, Decimal(1010)))
        self.assertIsNone(cambio_en_periodo([], None, AHORA, Decimal(1000)))

    def test_desde_el_inicio(self):
        self.assertEqual(cambio_en_periodo([punto(5, 1000), punto(0, 900)], None, AHORA, Decimal(900)).ganancia,
                         Decimal(-100))


class RachaPruebas(unittest.TestCase):
    def test_rachas(self):
        ops = lambda *g: [op(x).operacion for x in g]
        self.assertEqual(racha_actual(ops(-1, -2, 3)), -2)
        self.assertEqual(racha_actual(ops(5, 1, -1)), 2)
        self.assertEqual(racha_actual(ops(0, 1)), 0)
        self.assertEqual(racha_actual([]), 0)
        self.assertEqual(textos.racha(-1), "1 perdedora")


class FiltrosPruebas(unittest.TestCase):
    def setUp(self):
        self.items = [op(10, "AAPL", 1), op(-5, "BTC/USDT", 3), op(-2, "BTC/USDT", 10)]

    def test_por_activo_y_resultado(self):
        self.assertEqual(len(textos.filtrar_operaciones(self.items, "BTC/USDT", "todas", None, None)), 2)
        self.assertEqual(len(textos.filtrar_operaciones(self.items, None, "ganadoras", None, None)), 1)
        self.assertEqual(len(textos.filtrar_operaciones(self.items, None, "perdedoras", None, None)), 2)

    def test_por_fechas(self):
        desde = (AHORA - timedelta(days=4)).astimezone().date()
        self.assertEqual(len(textos.filtrar_operaciones(self.items, None, "todas", desde, None)), 2)

    def test_totales(self):
        t = textos.totales(self.items)
        self.assertEqual((t.cantidad, t.ganancia, t.mejor, t.peor), (3, Decimal(3), Decimal(10), Decimal(-5)))
        self.assertEqual(t.duracion_media, 5 * 3600)
        self.assertEqual(textos.totales([]).mejor, None)


class DistribucionPruebas(unittest.TestCase):
    def test_agrupa_lo_pequeno_en_otros(self):
        pos = [Pos("A%d" % i, Decimal(100 - i)) for i in range(8)]
        t = textos.agrupar_distribucion(Decimal(100), pos, Decimal(1000), 5)
        self.assertEqual([x.texto for x in t][:2], ["Saldo disponible", "A0"])
        self.assertEqual(t[-1].texto, "Otros (3)")
        self.assertTrue(t[-1].es_otros)
        self.assertEqual(len(t), 7)

    def test_sin_patrimonio(self):
        self.assertEqual(textos.agrupar_distribucion(Decimal(0), [], Decimal(0), 5), [])

    def test_motivo(self):
        self.assertEqual((textos.motivo("stop_loss"), textos.motivo(None)), ("Stop-loss", "—"))


if __name__ == "__main__":
    unittest.main()
