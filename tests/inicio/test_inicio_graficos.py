"""Los gráficos de Inicio se dibujan sin errores (Figure + savefig: sin ventanas)."""
import io
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from matplotlib.figure import Figure

from simultradia.domain.entities.resumen_inicio_entity import GrupoReparto
from simultradia.domain.entities.snapshot_entity import SnapshotPortafolio
from simultradia.domain.enums import TipoActivo
from simultradia.iu.inicio import graficos
from simultradia.iu.styles import Palette

AHORA = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)


def _foto(minutos_atras, patrimonio):
    d = Decimal(str(patrimonio))
    return SnapshotPortafolio(1, AHORA - timedelta(minutes=minutos_atras), d, Decimal(0), d)


def _png(dibujar, *datos):
    figura = Figure()
    dibujar(figura, *datos)
    buffer = io.BytesIO()
    figura.savefig(buffer, format="png")
    return buffer.getvalue()


def _dibujado(puntos, referencia=None):
    figura = Figure()
    graficos.dibujar_patrimonio_24h(figura, puntos, referencia)
    return figura


class PatrimonioTest(unittest.TestCase):
    def test_dibuja_la_linea_con_un_hueco(self):
        puntos = [_foto(m, 10000 + (1500 - m) * 0.5) for m in range(1500, 700, -1)]        # 24 h menos 12 h sin datos...
        puntos += [_foto(m, 10300 - m) for m in range(120, 0, -1)]
        self.assertTrue(_png(graficos.dibujar_patrimonio_24h, puntos, 10100.0).startswith(b"\x89PNG"))

    def test_el_hueco_se_marca_punteado_y_el_resto_es_continuo(self):
        puntos = [_foto(m, 10000) for m in range(200, 150, -1)] + [_foto(m, 10050) for m in range(60, 0, -1)]
        lineas = _dibujado(puntos, 10000.0).axes[0].lines
        self.assertEqual(len([l for l in lineas if l.get_linestyle() == ":"]), 1)
        self.assertEqual(len([l for l in lineas if l.get_linestyle() == "-"]), 2)

    def test_solo_cuenta_las_ultimas_24_horas(self):
        figura = _dibujado([_foto(3000, 1), _foto(2000, 2), _foto(60, 10), _foto(0, 12)])
        datos = [l for l in figura.axes[0].lines if l.get_linestyle() == "-"]
        self.assertEqual(len(datos[0].get_xdata()), 2)

    def test_la_referencia_dada_decide_el_color_y_la_escala(self):
        puntos = [_foto(m, 10100) for m in range(60, -1, -1)]
        sube = _dibujado(puntos, 10000.0).axes[0]
        baja = _dibujado(puntos, 10500.0).axes[0]
        color = lambda e: [l for l in e.lines if l.get_linestyle() == "-"][0].get_color()
        self.assertEqual((color(sube), color(baja)), (Palette.ALZA, Palette.BAJA))
        self.assertLess(sube.get_ylim()[0], 10000.0)                    # en Inicio la referencia siempre cabe
        self.assertGreater(baja.get_ylim()[1], 10500.0)

    def test_sin_referencia_es_el_patrimonio_de_hace_24_horas(self):
        # la última foto anterior a las 24 h vale 10 000; ahora vale 9 900: el gráfico queda en rojo
        puntos = [_foto(2000, 5), _foto(1450, 10000)] + [_foto(m, 9900) for m in range(60, -1, -1)]
        figura = _dibujado(puntos)
        linea = [l for l in figura.axes[0].lines if l.get_linestyle() == "-"][0]
        self.assertEqual(linea.get_color(), Palette.BAJA)
        self.assertIn(10000.0, [l.get_ydata()[0] for l in figura.axes[0].lines if l.get_linestyle() == "--"])

    def test_pocos_puntos_escribe_un_mensaje(self):
        figura = Figure()
        graficos.dibujar_patrimonio_24h(figura, [_foto(0, 10000)], None)
        self.assertEqual(figura.axes, [])
        self.assertTrue(figura.texts)
        figura = Figure()
        graficos.dibujar_patrimonio_24h(figura, None, None)
        self.assertEqual(figura.axes, [])


class RepartoTest(unittest.TestCase):
    def test_tramos_para_el_anillo_de_portafolio(self):
        grupos = [GrupoReparto(None, 0, Decimal(6000), Decimal(60)),
                  GrupoReparto(TipoActivo.CRIPTO, 1, Decimal(3000), Decimal(30)),
                  GrupoReparto(TipoActivo.ACCION, 2, Decimal(1000), Decimal(10))]
        tramos = graficos.tramos_reparto(grupos, "USD")
        self.assertEqual([t[0] for t in tramos], ["Saldo disponible", "Cripto · 1 posición", "Acciones · 2 posiciones"])
        self.assertEqual([t[3] for t in tramos], [0.6, 0.3, 0.1])
        self.assertEqual(len({t[4] for t in tramos}), 3)           # un color distinto por tramo
        self.assertTrue(all(len(t) == 5 for t in tramos))

    def test_sin_grupos(self):
        self.assertEqual(graficos.tramos_reparto([], "USD"), [])


if __name__ == "__main__":
    unittest.main()
