"""Reglas puras de Inicio y sus textos (sin PostgreSQL, ventanas ni red)."""
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from simultradia.domain.entities.activo_entity import Activo
from simultradia.domain.entities.cotizacion_entity import ActivoCotizado, Cotizacion
from simultradia.domain.entities.resumen_inicio_entity import PosicionInicio
from simultradia.domain.entities.snapshot_entity import SnapshotPortafolio
from simultradia.domain.enums import TipoActivo
from simultradia.domain.reglas import inicio as reglas
from simultradia.iu.inicio import textos

AHORA = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)


def _foto(horas_atras, patrimonio):
    d = Decimal(str(patrimonio))
    return SnapshotPortafolio(1, AHORA - timedelta(hours=horas_atras), d, Decimal(0), d)


def _posicion(ticker, tipo, cantidad, promedio, valor=None, ganancia=None, stop=None):
    return PosicionInicio(1, ticker, ticker, tipo, Decimal(cantidad), Decimal(promedio), None,
                          None if valor is None else Decimal(valor),
                          None if ganancia is None else Decimal(ganancia), None, stop, None)


def _item(id_activo, variacion):
    cot = None if variacion is None else Cotizacion(precio=Decimal(10), variacion_pct_dia=Decimal(str(variacion)))
    return ActivoCotizado(Activo(ticker="T%d" % id_activo, nombre="N", id_activo=id_activo), cot)


class EstadoFuenteTest(unittest.TestCase):
    def test_estados(self):
        self.assertEqual(reglas.estado_fuente(False, 1, 2), "deshabilitada")
        self.assertEqual(reglas.estado_fuente(True, None, 2), "sin_datos")
        self.assertEqual(reglas.estado_fuente(True, 2, 2), "al_dia")
        self.assertEqual(reglas.estado_fuente(True, 11, 2), "atrasada")       # Binance: tolerancia mínima de 10 s
        self.assertEqual(reglas.estado_fuente(True, 80, 30), "al_dia")        # Yahoo: 3 veces su ritmo
        self.assertEqual(reglas.estado_fuente(True, 240, 30), "atrasada")

    def test_worker(self):
        self.assertTrue(reglas.worker_en_marcha(5))
        self.assertFalse(reglas.worker_en_marcha(31))
        self.assertFalse(reglas.worker_en_marcha(None))


class ResultadoTest(unittest.TestCase):
    def test_contra_hace_24_horas(self):
        puntos = [_foto(30, 10000), _foto(20, 10100), _foto(0, "10126.40")]
        dinero, pct = reglas.resultado_en_horas(puntos, AHORA)
        self.assertEqual(dinero, Decimal("126.40"))
        self.assertEqual(pct, Decimal("1.2640"))

    def test_curva_corta_usa_su_primer_punto(self):
        dinero, _pct = reglas.resultado_en_horas([_foto(3, 10000), _foto(0, 10050)], AHORA)
        self.assertEqual(dinero, Decimal(50))

    def test_sin_curva(self):
        self.assertEqual(reglas.resultado_en_horas([_foto(0, 10000)], AHORA), (Decimal(0), Decimal(0)))


class RepartoTest(unittest.TestCase):
    def test_saldo_y_tipos_de_mayor_a_menor(self):
        posiciones = [_posicion("BTC", TipoActivo.CRIPTO, 1, 1000, valor=2000),
                      _posicion("AAPL", TipoActivo.ACCION, 2, 100, valor=300),
                      _posicion("MSFT", TipoActivo.ACCION, 1, 200)]       # sin precio: cuenta lo que costó
        grupos = reglas.reparto(posiciones, Decimal(7500), Decimal(10000))
        self.assertEqual([g.tipo for g in grupos], [None, TipoActivo.CRIPTO, TipoActivo.ACCION])
        self.assertEqual(grupos[1].porcentaje, Decimal("20.0000"))
        self.assertEqual(grupos[2].valor, Decimal(500))
        self.assertEqual(grupos[2].posiciones, 2)
        self.assertEqual(sum(g.porcentaje for g in grupos), Decimal("100.0000"))

    def test_sin_patrimonio(self):
        self.assertEqual(reglas.reparto([], Decimal(0), Decimal(0)), [])


class TotalesTest(unittest.TestCase):
    def test_total_y_sin_stop_loss(self):
        posiciones = [_posicion("A", TipoActivo.CRIPTO, 1, 100, valor=110, ganancia=10, stop=Decimal(90)),
                      _posicion("B", TipoActivo.ACCION, 2, 50, valor=90, ganancia=-10)]
        t = reglas.totales_posiciones(posiciones)
        self.assertEqual((t.valor, t.ganancia, t.ganancia_pct, t.sin_stop_loss),
                         (Decimal(200), Decimal(0), Decimal("0.0000"), 1))

    def test_vacio(self):
        self.assertEqual(reglas.totales_posiciones([]).ganancia_pct, Decimal(0))


class MercadoTest(unittest.TestCase):
    def test_los_que_mas_suben_y_bajan(self):
        items = [_item(1, 6.4), _item(2, 3.1), _item(3, 2.2), _item(4, 0.5), _item(5, -1.1), _item(6, -1.8),
                 _item(7, -2.8), _item(8, -0.2), _item(9, None)]
        ids = [i.activo.id_activo for i in reglas.mayores_movimientos(items, 3)]
        self.assertEqual(ids, [1, 2, 3, 7, 6, 5])

    def test_pocos_activos_no_se_repiten(self):
        ids = [i.activo.id_activo for i in reglas.mayores_movimientos([_item(1, 1.0), _item(2, -1.0)], 3)]
        self.assertEqual(ids, [1, 2])


class ModeloTest(unittest.TestCase):
    def test_veredicto(self):
        self.assertEqual(reglas.veredicto_modelo(0.12, None), "sin_datos")
        self.assertEqual(reglas.veredicto_modelo(0.12, 0.09), "parecido")
        self.assertEqual(reglas.veredicto_modelo(0.12, 0.01), "peor")


class TextosTest(unittest.TestCase):
    def test_saludo(self):
        self.assertEqual(textos.saludo(datetime(2026, 1, 1, 9), "Ana Pérez"), "Buenos días, Ana")
        self.assertEqual(textos.saludo(datetime(2026, 1, 1, 15), "Ana"), "Buenas tardes, Ana")
        self.assertEqual(textos.saludo(datetime(2026, 1, 1, 22), ""), "Buenas noches")

    def test_numeros(self):
        self.assertEqual(textos.entero(1085000), "1\u00a0085\u00a0000")
        self.assertEqual(textos.tamano_bytes(1288490188), "1,2\u00a0GB")
        self.assertEqual(textos.tamano_bytes(None), "—")
        self.assertEqual(textos.etiqueta_reparto(None, 0), "Saldo disponible")
        self.assertEqual(textos.etiqueta_reparto(TipoActivo.CRIPTO, 1), "Cripto · 1 posición")
        self.assertEqual(textos.etiqueta_reparto(TipoActivo.ACCION, 2), "Acciones · 2 posiciones")


if __name__ == "__main__":
    unittest.main()
