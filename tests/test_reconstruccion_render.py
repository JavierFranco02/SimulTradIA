"""Pruebas del dibujo de Reconstruir patrimonio (matplotlib sin ventana: se dibuja y se guarda en memoria)."""
import io
import unittest
from datetime import timedelta

from matplotlib.figure import Figure

from simultradia.domain.reglas.reconstruccion import RANGOS, PreciosVelas, analizar_cuenta, flujo_de
from simultradia.iu.components.reconstruccion_render import VISTAS, dibujar_reconstruccion
from tests.test_reconstruccion import D, compra, cuenta, foto, fotos_por_minuto, mov, movimiento_de, t, velas_h1


class DibujoTest(unittest.TestCase):
    def setUp(self):
        # Fotos buenas hasta el día 18, un hueco de dos días, y fotos por minuto el último rato; con una compra abierta.
        ahora = t(20, 12)
        ejecucion = compra(t(10, 0, 30))
        movimientos = [mov(t(10), None, 10000), movimiento_de(t(10, 0, 30), 10000, ejecucion)]
        fotos = [foto(t(10) + timedelta(hours=h), 10000 + flujo_de(ejecucion), 1000) for h in range(1, 8 * 24)]
        fotos += fotos_por_minuto(t(20, 10), t(20, 11, 58), 10000 + flujo_de(ejecucion), D(1000))
        self.analisis = analizar_cuenta(cuenta(10000 + flujo_de(ejecucion), creada=t(10)), "a@x.com", fotos, [ejecucion],
                                        movimientos, PreciosVelas({7: velas_h1(t(1), t(20, 12))}), ahora)

    def test_todas_las_vistas_y_rangos_se_dibujan(self):
        for vista in VISTAS:
            for rango in RANGOS:
                figura = Figure()
                self.assertIsNotNone(dibujar_reconstruccion(figura, self.analisis, vista, rango), (vista, rango))
                figura.savefig(io.BytesIO(), format="png")

    def test_el_eje_cubre_todo_el_rango_y_el_hueco_se_ve_en_las_dos_vistas(self):
        for vista in VISTAS:
            dibujo = dibujar_reconstruccion(Figure(), self.analisis, vista, "1s")
            izquierda, derecha = dibujo.ejes.get_xlim()
            self.assertLessEqual(izquierda, (self.analisis.ahora - RANGOS["1s"]).timestamp())
            self.assertGreaterEqual(derecha, self.analisis.ahora.timestamp())
            self.assertGreaterEqual(len(dibujo.ejes.patches), 1, vista)      # la franja gris del hueco

    def test_la_vista_reconstruida_tiene_un_punto_por_minuto_en_el_rango_de_un_dia(self):
        dibujo = dibujar_reconstruccion(Figure(), self.analisis, "reconstruccion", "1d")
        self.assertGreater(len(dibujo.puntos), 1400)
        self.assertTrue(all(dibujo.calculados))

    def test_zoom_muestra_solo_el_tramo_elegido_con_la_densidad_de_su_duracion(self):
        desde, hasta = t(20, 10, 30).timestamp(), t(20, 11, 30).timestamp()
        for vista in VISTAS:
            figura = Figure()
            dibujo = dibujar_reconstruccion(figura, self.analisis, vista, "1m", zoom=(desde, hasta))
            self.assertIsNotNone(dibujo, vista)
            izquierda, derecha = dibujo.ejes.get_xlim()
            self.assertAlmostEqual(izquierda, desde - (hasta - desde) * 0.01, delta=1)
            self.assertAlmostEqual(derecha, hasta + (hasta - desde) * 0.01, delta=1)
            self.assertGreaterEqual(len([p for p in dibujo.puntos if desde <= p.momento.timestamp() <= hasta]), 55)
            figura.savefig(io.BytesIO(), format="png")

    def test_zoom_a_un_tramo_sin_fotos_dibuja_igual_la_franja_gris(self):
        desde, hasta = t(18, 12).timestamp(), t(19, 12).timestamp()      # dentro del hueco: no hay ninguna foto
        dibujo = dibujar_reconstruccion(Figure(), self.analisis, "hoy", "1m", zoom=(desde, hasta))
        self.assertIsNotNone(dibujo)
        self.assertGreaterEqual(len(dibujo.ejes.patches), 1)

    def test_un_tramo_demasiado_corto_o_sin_cuenta_no_dibuja(self):
        centro = t(20, 11).timestamp()
        self.assertIsNone(dibujar_reconstruccion(Figure(), self.analisis, "hoy", "1m", zoom=(centro, centro + 30)))
        self.assertIsNone(dibujar_reconstruccion(Figure(), None))

    def test_el_selector_de_tramos_se_puede_crear_sobre_los_ejes(self):
        from matplotlib.widgets import SpanSelector
        dibujo = dibujar_reconstruccion(Figure(), self.analisis, "reconstruccion", "1m")
        selector = SpanSelector(dibujo.ejes, lambda a, b: None, "horizontal", useblit=False,
                                props=dict(facecolor="#5bc0de", alpha=0.25), button=1)
        selector.disconnect_events()


if __name__ == "__main__":
    unittest.main()
