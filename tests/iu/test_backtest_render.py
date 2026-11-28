"""Prueba que el gráfico del backtesting se dibuja de verdad (matplotlib, sin ventana)."""
import io
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D

from matplotlib.figure import Figure

from simultradia.backtesting.motor import simular
from simultradia.backtesting.resumen import construir_resultado
from simultradia.domain.entities.vela_entity import Vela
from simultradia.domain.enums import TipoActivo
from simultradia.domain.reglas.estrategia import PLANTILLAS
from simultradia.iu.components.backtest_render import dibujar_backtest, etiquetas_eje_x, texto_de_punto

INICIO = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _resultado(n=150, reglas="cruce_medias"):
    velas = []
    for i in range(n):
        precio = D(str(round(100 + 15 * __import__("math").sin(i / 9.0) + i * 0.1, 4)))
        velas.append(Vela(INICIO + timedelta(days=i), precio, precio + 1, precio - 1, precio, D(1)))
    r = PLANTILLAS[reglas].reglas
    return construir_resultado(id_activo=1, ticker="BTC/USDT", nombre_activo="Bitcoin", moneda="USD",
                               tipo=TipoActivo.CRIPTO, desde=date(2026, 1, 1), hasta=date(2026, 5, 30),
                               capital_inicial=D("10000"), comision_pct=D("0.1"), deslizamiento_pct=D(0), reglas=r,
                               simulacion=simular(velas, 0, r, D("10000"), D("0.1"), D(0), 1))


def _png(figura):
    buffer = io.BytesIO()
    figura.savefig(buffer, format="png")
    return buffer.getvalue()


class PruebasDibujoBacktest(unittest.TestCase):
    def test_los_dos_modos_se_dibujan(self):
        r = _resultado()
        self.assertGreater(len(r.operaciones), 0)
        for modo in ("capital", "precio"):
            with self.subTest(modo=modo):
                figura = Figure()
                dibujo = dibujar_backtest(figura, r, modo)
                self.assertEqual(len(figura.axes), 2)
                self.assertEqual(len(dibujo.puntos), 150)
                self.assertTrue(_png(figura).startswith(b"\x89PNG"))

    def test_resaltar_una_operacion(self):
        figura = Figure()
        dibujar_backtest(figura, _resultado(), "capital", resaltar=0)
        self.assertTrue(_png(figura))
        dibujar_backtest(figura, _resultado(), "precio", resaltar=999)        # una que no existe: no falla

    def test_sin_resultado_o_sin_operaciones_no_falla(self):
        figura = Figure()
        self.assertIsNone(dibujar_backtest(figura, None))
        self.assertTrue(_png(figura))
        sin_ops = _resultado(reglas="en_blanco") if False else _resultado(reglas="rsi_sobreventa")
        for modo in ("capital", "precio"):
            dibujar_backtest(Figure(), sin_ops, modo)

    def test_se_puede_redibujar_muchas_veces_sobre_la_misma_figura(self):
        figura, r = Figure(), _resultado()
        for modo in ("capital", "precio", "capital"):
            dibujar_backtest(figura, r, modo)
        self.assertEqual(len(figura.axes), 2)

    def test_el_eje_horizontal_pone_el_ano_al_empezar_y_al_cambiar(self):
        r = _resultado(400)
        etiquetas = etiquetas_eje_x(r.puntos, [0, 100, 300, 399])
        self.assertTrue(etiquetas[0].endswith("2026"))
        self.assertNotIn("\n", etiquetas[1])
        self.assertTrue(etiquetas[3].endswith("2027"))

    def test_el_texto_de_la_vela(self):
        r = _resultado()
        self.assertRegex(texto_de_punto(r.puntos[0]), r"^01/01/2026   Estrategia .*Comprar y mantener")
        self.assertRegex(texto_de_punto(r.puntos[0], "precio"), r"^01/01/2026   Precio ")


if __name__ == "__main__":
    unittest.main()
