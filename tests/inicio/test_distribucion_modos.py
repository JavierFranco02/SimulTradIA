"""El anillo compartido (iu/components/distribution_render) se dibuja en sus dos modos: completo (con barras) y resumido (para Inicio)."""
import io
import unittest

from matplotlib.figure import Figure

from simultradia.iu.components.distribution_render import dibujar_distribucion

TRAMOS = [("Saldo disponible", "21 303,79 USD", "34,34 %", 0.3434, "#adb5bd"),
          ("Cripto · 2 posiciones", "23 628,13 USD", "38,08 %", 0.3808, "#3498db"),
          ("ETF · 2 posiciones", "10 013,20 USD", "16,14 %", 0.1614, "#f39c12"),
          ("Divisas · 1 posición", "10,83 USD", "0,02 %", 0.0002, "#f1c40f")]


def _dibujar(**opciones):
    figura = Figure(figsize=(4.2, 2.0))
    dibujar_distribucion(figura, TRAMOS, "Patrimonio", "62 045,15 USD", **opciones)
    buffer = io.BytesIO()
    figura.savefig(buffer, format="png")
    return figura, buffer.getvalue()


class ModosTest(unittest.TestCase):
    def test_resumido_no_dibuja_barras(self):
        figura, png = _dibujar(resumido=True)
        textos = [t.get_text() for t in figura.texts]
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertEqual(len(figura.axes), 1)                      # solo el anillo
        self.assertIn("34,34 %", textos)                           # el % de cada tramo sí
        self.assertNotIn("21 303,79 USD", textos)                  # los importes no

    def test_completo_sigue_con_barras(self):
        figura = Figure(figsize=(8.0, 2.4))
        dibujar_distribucion(figura, TRAMOS, "Patrimonio", "62 045,15 USD")
        self.assertEqual(len(figura.axes), 2)                      # anillo y barras

    def test_sin_tramos(self):
        figura = Figure()
        dibujar_distribucion(figura, [], resumido=True)
        self.assertTrue(figura.texts)


if __name__ == "__main__":
    unittest.main()
