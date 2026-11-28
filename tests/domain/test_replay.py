"""Pruebas de las reglas puras de Replay: rango permitido y qué toca cada vela."""
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D

from simultradia.domain.entities.vela_entity import Vela
from simultradia.domain.enums import IntervaloVela, LadoOrden, TipoOrden
from simultradia.domain.reglas.replay import (
    TOPE_VELAS, limite_en_vela, primer_dia_disponible, proteccion_en_vela, reducir_curva, resumen_del_periodo, validar_rango,
    velas_estimadas)

AHORA = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc)
M15, H1, D1 = IntervaloVela.M15, IntervaloVela.H1, IntervaloVela.D1


def _vela(apertura, maximo, minimo, cierre):
    return Vela(AHORA, D(apertura), D(maximo), D(minimo), D(cierre), D(1))


class PruebasLimites(unittest.TestCase):
    def test_compra_limite_se_ejecuta_si_el_minimo_llega(self):
        self.assertEqual(limite_en_vela(LadoOrden.COMPRA, D("95"), _vela("100", "101", "94", "98")), D("95"))

    def test_compra_limite_no_se_ejecuta_si_la_vela_no_baja_hasta_el_limite(self):
        self.assertIsNone(limite_en_vela(LadoOrden.COMPRA, D("95"), _vela("100", "101", "96", "98")))

    def test_compra_con_hueco_se_ejecuta_a_la_apertura(self):
        self.assertEqual(limite_en_vela(LadoOrden.COMPRA, D("95"), _vela("90", "93", "88", "92")), D("90"))

    def test_venta_limite_se_ejecuta_si_el_maximo_llega(self):
        self.assertEqual(limite_en_vela(LadoOrden.VENTA, D("105"), _vela("100", "106", "99", "104")), D("105"))
        self.assertIsNone(limite_en_vela(LadoOrden.VENTA, D("105"), _vela("100", "104", "99", "103")))

    def test_venta_con_hueco_se_ejecuta_a_la_apertura(self):
        self.assertEqual(limite_en_vela(LadoOrden.VENTA, D("105"), _vela("110", "112", "108", "111")), D("110"))


class PruebasProteccion(unittest.TestCase):
    def test_stop_loss_tocado(self):
        self.assertEqual(proteccion_en_vela(D("95"), D("110"), _vela("100", "102", "94", "96")),
                         (TipoOrden.STOP_LOSS, D("95")))

    def test_take_profit_tocado(self):
        self.assertEqual(proteccion_en_vela(D("95"), D("110"), _vela("100", "111", "99", "109")),
                         (TipoOrden.TAKE_PROFIT, D("110")))

    def test_si_toca_los_dos_gana_el_stop_loss(self):
        self.assertEqual(proteccion_en_vela(D("95"), D("110"), _vela("100", "112", "90", "100"))[0],
                         TipoOrden.STOP_LOSS)

    def test_hueco_bajo_el_stop_sale_a_la_apertura(self):
        self.assertEqual(proteccion_en_vela(D("95"), None, _vela("90", "92", "88", "89")),
                         (TipoOrden.STOP_LOSS, D("90")))

    def test_sin_niveles_o_sin_tocar_no_pasa_nada(self):
        self.assertIsNone(proteccion_en_vela(None, None, _vela("100", "120", "50", "100")))
        self.assertIsNone(proteccion_en_vela(D("95"), D("110"), _vela("100", "105", "96", "100")))


class PruebasRango(unittest.TestCase):
    def _errores(self, inicio, fin, intervalo=H1, fuente="Binance", cripto=True):
        return validar_rango(inicio, fin, intervalo, fuente, cripto, AHORA)

    def test_rango_valido(self):
        self.assertEqual(self._errores(date(2026, 10, 1), date(2026, 10, 10)), {})

    def test_faltan_datos(self):
        self.assertEqual(set(validar_rango(None, None, None, "Binance", True, AHORA)),
                         {"intervalo", "fecha_inicio", "fecha_fin"})

    def test_el_fin_debe_ser_anterior_a_hoy(self):
        self.assertIn("fecha_fin", self._errores(date(2026, 11, 1), date(2026, 11, 25)))

    def test_el_inicio_no_puede_pasar_del_fin(self):
        self.assertIn("fecha_inicio", self._errores(date(2026, 10, 10), date(2026, 10, 1)))

    def test_tope_de_velas_en_cripto(self):
        self.assertIn("fecha_fin", self._errores(date(2026, 1, 1), date(2026, 10, 1), intervalo=M15))
        self.assertEqual(self._errores(date(2026, 10, 1), date(2026, 10, 30), intervalo=M15), {})
        self.assertEqual(velas_estimadas(datetime(2026, 1, 1, tzinfo=timezone.utc),
                                         datetime(2026, 1, 2, tzinfo=timezone.utc), M15), 96)
        self.assertGreater(TOPE_VELAS, 0)

    def test_yahoo_limita_el_historial_de_velas_pequenas(self):
        errores = self._errores(date(2025, 1, 1), date(2025, 1, 10), intervalo=M15, fuente="Yahoo Finance",
                                cripto=False)
        self.assertIn("fecha_inicio", errores)
        self.assertEqual(self._errores(date(2026, 11, 1), date(2026, 11, 10), intervalo=M15,
                                       fuente="Yahoo Finance", cripto=False), {})

    def test_yahoo_diario_no_tiene_limite(self):
        self.assertEqual(self._errores(date(2015, 1, 1), date(2015, 6, 1), intervalo=D1, fuente="Yahoo Finance",
                                       cripto=False), {})
        self.assertIsNone(primer_dia_disponible("Yahoo Finance", D1, AHORA))
        self.assertIsNone(primer_dia_disponible("Binance", M15, AHORA))
        self.assertLess(primer_dia_disponible("Yahoo Finance", M15, AHORA), AHORA.date())
        self.assertGreater(primer_dia_disponible("Yahoo Finance", M15, AHORA), AHORA.date() - timedelta(days=60))


class PruebasResumenPeriodo(unittest.TestCase):
    def _horas(self, desde_hora, cierres, dia=1):
        base = datetime(2026, 10, dia, tzinfo=timezone.utc)
        return [Vela(base + timedelta(hours=desde_hora + i), D(c), D(c) + 1, D(c) - 1, D(c), D(10))
                for i, c in enumerate(cierres)]

    def test_cripto_mira_las_ultimas_24_horas(self):
        velas = self._horas(0, range(100, 130))                    # 30 velas de 1 h: 100..129
        r = resumen_del_periodo(velas, H1, cripto=True)
        self.assertEqual(r.periodo, "24 h")
        self.assertEqual((r.maximo, r.minimo), (D("130"), D("105")))      # velas 6..29
        self.assertEqual(r.cambio_pct, (D("129") - D("105")) / D("105") * 100)   # contra el cierre de la vela 5

    def test_resto_mira_el_dia_de_la_ultima_vela(self):
        velas = self._horas(20, [10, 11, 12, 13, 14, 15])          # 20h..23h del día 1 y 0h..1h del día 2
        r = resumen_del_periodo(velas, H1, cripto=False)
        self.assertEqual(r.periodo, "del día")
        self.assertEqual((r.maximo, r.minimo), (D("16"), D("13")))
        self.assertEqual(r.cambio_pct, (D("15") - D("13")) / D("13") * 100)

    def test_sin_velas_anteriores_usa_la_apertura_y_el_volumen_es_dinero(self):
        r = resumen_del_periodo(self._horas(0, [100, 110]), H1, cripto=False)
        self.assertEqual(r.cambio_pct, D("10"))
        self.assertEqual(r.volumen, D("2100"))
        self.assertIsNone(resumen_del_periodo([], H1, cripto=False))


class PruebasReducirCurva(unittest.TestCase):
    def test_con_pocos_puntos_no_toca_nada(self):
        self.assertEqual(reducir_curva(list(range(10)), 300), list(range(10)))

    def test_deja_el_maximo_con_el_primero_y_el_ultimo_en_orden(self):
        r = reducir_curva(list(range(1000)), 300)
        self.assertEqual(len(r), 300)
        self.assertEqual((r[0], r[-1]), (0, 999))
        self.assertEqual(r, sorted(set(r)))

    def test_caso_limite(self):
        self.assertEqual(reducir_curva(list(range(7)), 2), [0, 6])
        self.assertEqual(reducir_curva([], 300), [])


if __name__ == "__main__":
    unittest.main()
