"""Pruebas del dibujo compartido de la línea de patrimonio (matplotlib, sin ventana): referencia, sombreado, huecos y
sus dos modos (Inicio: la escala incluye la referencia; Portafolio y Replay: solo se dibuja si cabe)."""
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

from matplotlib.colors import to_rgba
from matplotlib.figure import Figure

from simultradia.analisis.metricas import caidas
from simultradia.domain.entities.snapshot_entity import SnapshotPortafolio
from simultradia.iu.components.equity_line_render import (
    dibujar_linea_patrimonio, patrimonio_al_inicio, referencia_del_periodo, tramos_continuos)
from simultradia.iu.components.equity_render import MENSAJE_SIN_PUNTOS, dibujar_curva
from simultradia.iu.styles import Palette

INICIO = datetime(2026, 11, 1, tzinfo=timezone.utc)


def _p(minutos, patrimonio):
    d = D(str(patrimonio))
    return SnapshotPortafolio(1, INICIO + timedelta(minutes=minutos), d, D(0), d)


def _serie(valores, paso=60):
    return [_p(i * paso, v) for i, v in enumerate(valores)]


def _ejes(puntos, referencia, **opciones):
    figura = Figure()
    ejes = figura.add_subplot(1, 1, 1)
    dibujar_linea_patrimonio(ejes, puntos, referencia, **opciones)
    return ejes


def _rellenos(ejes, color):
    """Las áreas sombreadas de ese color que tienen algo dibujado."""
    rgb = to_rgba(color)[:3]
    return [c for c in ejes.collections
            if all(abs(a - b) < 1e-6 for a, b in zip(c.get_facecolor()[0][:3], rgb))
            and any(len(p.vertices) for p in c.get_paths())]


def _lineas_de_datos(ejes):
    return [l for l in ejes.lines if l.get_linestyle() == "-"]


def _horizontales(ejes):
    return [l.get_ydata()[0] for l in ejes.lines if len(set(l.get_ydata())) == 1 and len(l.get_ydata()) == 2
            and l.get_linestyle() == "--"]


class PruebasReferencia(unittest.TestCase):
    def test_sin_periodo_es_el_capital_inicial(self):
        self.assertEqual(referencia_del_periodo(_serie([10, 20]), None, D("5000")), 5000.0)

    def test_con_periodo_es_el_patrimonio_al_empezar_el_periodo(self):
        puntos = [_p(0, 100), _p(60, 110), _p(120, 120), _p(180, 130)]       # el último, a las 3 h
        self.assertEqual(patrimonio_al_inicio(puntos, 2), 110.0)             # hace 2 h: la foto de la hora 1
        self.assertEqual(referencia_del_periodo(puntos, 2, D("5000")), 110.0)

    def test_una_foto_justo_en_el_inicio_del_periodo_es_la_referencia(self):
        self.assertEqual(patrimonio_al_inicio([_p(0, 100), _p(60, 110), _p(120, 120)], 1), 110.0)

    def test_si_la_curva_no_llega_tan_atras_es_su_primer_punto(self):
        self.assertEqual(patrimonio_al_inicio([_p(0, 100), _p(30, 105)], 24), 100.0)


class PruebasHuecos(unittest.TestCase):
    def _xs(self, minutos):
        return [m * 60.0 for m in minutos]

    def test_una_curva_pareja_no_tiene_huecos(self):
        self.assertEqual(tramos_continuos(self._xs(range(30))), [(0, 30)])

    def test_un_salto_grande_corta_en_dos_tramos(self):
        self.assertEqual(tramos_continuos(self._xs([0, 1, 2, 3, 120, 121, 122])), [(0, 4), (4, 7)])

    def test_un_atraso_corto_no_es_hueco(self):
        self.assertEqual(tramos_continuos(self._xs([0, 1, 2, 8, 9])), [(0, 5)])        # 6 min: menos de 10

    def test_lo_compactado_a_una_foto_por_hora_no_sale_punteado(self):
        horas = [i * 60 for i in range(10)]
        recientes = [horas[-1] + 60 + i for i in range(10)]                             # luego, una por minuto
        self.assertEqual(tramos_continuos(self._xs(horas + recientes)), [(0, 20)])


class PruebasDibujo(unittest.TestCase):
    def test_sombrea_verde_sobre_la_referencia_y_rojo_bajo_ella(self):
        puntos = _serie([100, 110, 120, 90, 80])
        ejes = _ejes(puntos, 100.0)
        self.assertTrue(_rellenos(ejes, Palette.ALZA))
        self.assertTrue(_rellenos(ejes, Palette.BAJA))

    def test_solo_ganancia_solo_sombrea_verde(self):
        ejes = _ejes(_serie([101, 105, 110]), 100.0)
        self.assertTrue(_rellenos(ejes, Palette.ALZA))
        self.assertEqual(_rellenos(ejes, Palette.BAJA), [])

    def test_el_color_de_la_linea_depende_de_donde_termina_frente_a_la_referencia(self):
        puntos = _serie([100, 120, 110])
        self.assertEqual(_lineas_de_datos(_ejes(puntos, 105.0))[0].get_color(), Palette.ALZA)
        self.assertEqual(_lineas_de_datos(_ejes(puntos, 115.0))[0].get_color(), Palette.BAJA)

    def test_sin_referencia_se_usa_el_primer_punto(self):
        self.assertEqual(_lineas_de_datos(_ejes(_serie([100, 90]), None))[0].get_color(), Palette.BAJA)

    def test_un_hueco_se_marca_punteado_sin_inventar_puntos_ni_sombrear_el_tramo(self):
        puntos = [_p(0, 110), _p(1, 112), _p(200, 111), _p(201, 113)]                  # faltan 199 minutos
        ejes = _ejes(puntos, 100.0)
        punteadas = [l for l in ejes.lines if l.get_linestyle() == ":"]
        self.assertEqual(len(punteadas), 1)
        a, b = puntos[1].momento.timestamp(), puntos[2].momento.timestamp()
        self.assertEqual(list(punteadas[0].get_xdata()), [a, b])                        # solo los dos puntos reales
        self.assertEqual(len(_lineas_de_datos(ejes)), 2)                                # dos tramos sólidos
        for c in ejes.collections:                                                      # nada sombreado dentro del hueco
            for ruta in c.get_paths():
                self.assertFalse(any(a < x < b for x in ruta.vertices[:, 0]))

    def test_sin_huecos_no_hay_linea_punteada(self):
        self.assertEqual([l for l in _ejes(_serie(range(100, 130)), 100.0).lines if l.get_linestyle() == ":"], [])

    def test_modo_inicio_la_escala_siempre_incluye_la_referencia(self):
        ejes = _ejes(_serie([1000, 1010, 1005]), 500.0, escala_incluye_referencia=True)
        inferior, superior = ejes.get_ylim()
        self.assertLess(inferior, 500.0)
        self.assertEqual(_horizontales(ejes), [500.0])

    def test_modo_portafolio_la_referencia_lejana_no_estira_la_escala_ni_se_dibuja(self):
        ejes = _ejes(_serie([1000, 1010, 1005]), 500.0)
        self.assertGreater(ejes.get_ylim()[0], 900)
        self.assertEqual(_horizontales(ejes), [])
        self.assertEqual(_horizontales(_ejes(_serie([1000, 1010, 1005]), 1004.0)), [1004.0])

    def test_la_etiqueta_de_la_referencia_solo_sale_si_la_referencia_se_dibuja(self):
        puntos = _serie([1000, 1010, 1005])
        textos = lambda e: [t.get_text() for t in e.texts]
        self.assertIn("Capital inicial", textos(_ejes(puntos, 1004.0, etiqueta_referencia="Capital inicial")))
        self.assertNotIn("Capital inicial", textos(_ejes(puntos, 500.0, etiqueta_referencia="Capital inicial")))

    def test_una_curva_sin_variacion_igual_tiene_escala(self):
        inferior, superior = _ejes(_serie([1000] * 5), 1000.0).get_ylim()
        self.assertTrue(inferior < 1000 < superior)


class PruebasCurvaConReferencia(unittest.TestCase):
    """`dibujar_curva` (Portafolio y Replay): la referencia cambia con el rango elegido."""

    def setUp(self):
        valores = [10000 + (i * 7) % 90 - (i % 5) * 20 for i in range(72)]            # 72 horas
        self.puntos = _serie(valores, paso=60)
        self.inicio_24h = float(self.puntos[47].patrimonio_total)                       # 10 019
        self.capital = D("10040")

    def _dibujar(self, horas):
        figura = Figure()
        valores = [float(p.patrimonio_total) for p in self.puntos]
        dibujar_curva(figura, self.puntos, caidas(valores), self.capital, horas)
        return figura.axes[0], figura

    def test_en_todo_la_referencia_es_el_capital_inicial(self):
        ejes, _ = self._dibujar(None)
        self.assertEqual(_horizontales(ejes), [10040.0])
        self.assertIn("Capital inicial", [t.get_text() for t in ejes.texts])
        self.assertEqual(_lineas_de_datos(ejes)[0].get_color(), Palette.BAJA)           # termina en 10 027 < 10 040

    def test_en_un_periodo_la_referencia_es_el_patrimonio_al_empezar_el_periodo(self):
        ejes, _ = self._dibujar(24)
        self.assertEqual(_horizontales(ejes), [self.inicio_24h])
        self.assertIn("Inicio del periodo", [t.get_text() for t in ejes.texts])
        self.assertEqual(_lineas_de_datos(ejes)[0].get_color(), Palette.ALZA)           # 10 027 >= 10 019

    def test_conserva_el_panel_de_caida_y_el_sombreado(self):
        ejes, figura = self._dibujar(24)
        self.assertEqual(len(figura.axes), 2)
        self.assertTrue(_rellenos(ejes, Palette.ALZA) or _rellenos(ejes, Palette.BAJA))

    def test_un_hueco_de_datos_sale_punteado_tambien_en_la_curva_de_portafolio(self):
        puntos = _serie(range(10000, 10030), paso=1) + [_p(29 + 600, 10100)]            # una foto por minuto y luego 10 h sin fotos
        figura = Figure()
        dibujar_curva(figura, puntos, caidas([float(p.patrimonio_total) for p in puntos]), D("10000"))
        self.assertEqual(len([l for l in figura.axes[0].lines if l.get_linestyle() == ":"]), 1)

    def test_sin_datos_conserva_el_mensaje_vacio(self):
        for puntos in (None, [], _serie([1])):
            figura = Figure()
            self.assertIsNone(dibujar_curva(figura, puntos, [], D("10000")))
            self.assertEqual([t.get_text() for t in figura.texts], [MENSAJE_SIN_PUNTOS])
            self.assertEqual(figura.axes, [])


if __name__ == "__main__":
    unittest.main()
