"""El gráfico de distribución (iu/components/distribution_render) se dibuja sin ventana: con tramos, sin tramos y en ancho mínimo."""
import io
import unittest

from matplotlib.figure import Figure

from simultradia.iu.components.distribution_render import dibujar_distribucion
from simultradia.iu.styles import Palette

TRAMOS = [("Saldo disponible", "25 852,34 USD", "42,31 %", 0.4231, Palette.TEXTO),
          ("ETH/USDT", "13 701,70 USD", "22,61 %", 0.2261, Palette.EMA),
          ("Otros (1)", "10,81 USD", "0,02 %", 0.0002, Palette.OTROS)]


def _dibujar(ancho_pulgadas: float, tramos) -> bytes:
    figura = Figure(figsize=(ancho_pulgadas, 2.3), dpi=100)
    dibujar_distribucion(figura, tramos, "Patrimonio", "61 107,61 USD")
    salida = io.BytesIO()
    figura.savefig(salida, format="png")
    return salida.getvalue()


class DistribucionPruebas(unittest.TestCase):
    def test_se_dibuja_en_varios_anchos(self):
        for ancho in (3.5, 5.6, 9.0):
            self.assertTrue(_dibujar(ancho, TRAMOS).startswith(b"\x89PNG"))

    def test_sin_tramos(self):
        self.assertTrue(_dibujar(5.6, []).startswith(b"\x89PNG"))


if __name__ == "__main__":
    unittest.main()
