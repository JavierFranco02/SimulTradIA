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


class PatrimonioTest(unittest.TestCase):
    def test_dibuja_la_linea_con_un_hueco(self):
        puntos = [_foto(m, 10000 + (1500 - m) * 0.5) for m in range(1500, 700, -1)]        # 24 h menos 12 h sin datos...
        puntos += [_foto(m, 10300 - m) for m in range(120, 0, -1)]
        self.assertTrue(_png(graficos.dibujar_patrimonio_24h, puntos, 10100.0).startswith(b"\x89PNG"))

    def test_solo_cuenta_las_ultimas_24_horas(self):
        figura = Figure()
        graficos.dibujar_patrimonio_24h(figura, [_foto(3000, 1), _foto(2000, 2), _foto(60, 10), _foto(0, 12)], None)
        xs = figura.axes[0].lines[0].get_xdata()
        self.assertEqual(len(xs), 2)

    def test_pocos_puntos_escribe_un_mensaje(self):
        figura = Figure()
        graficos.dibujar_patrimonio_24h(figura, [_foto(0, 10000)], None)
        self.assertEqual(figura.axes, [])
        self.assertTrue(figura.texts)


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
