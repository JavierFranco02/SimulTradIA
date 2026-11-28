"""Pruebas del motor del backtesting: sin mirar el futuro, stop-loss / take-profit, costos y comprar y mantener."""
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D

from simultradia.backtesting.motor import simular
from simultradia.backtesting.resumen import construir_resultado
from simultradia.backtesting.serializacion import a_dict, desde_dict
from simultradia.domain.entities.vela_entity import Vela
from simultradia.domain.enums import MotivoSalida as M
from simultradia.domain.enums import TipoActivo
from simultradia.domain.reglas.estrategia import (
    PLANTILLAS, Condicion, GrupoCondiciones, ReglasEstrategia, a_dict as reglas_a_dict,
    desde_dict as reglas_desde_dict)

INICIO = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _velas(cierres, aperturas=None, altos=None, bajos=None):
    """Una vela diaria por cierre. Por omisión abre al cierre anterior y no tiene mechas."""
    resultado, anterior = [], D(cierres[0])
    for i, c in enumerate(cierres):
        c = D(c)
        a = D(aperturas[i]) if aperturas else anterior
        h = D(altos[i]) if altos else max(a, c)
        l = D(bajos[i]) if bajos else min(a, c)
        resultado.append(Vela(INICIO + timedelta(days=i), a, h, l, c, D(1)))
        anterior = c
    return resultado


def _reglas(entrada, salida=None, sl=None, tp=None, tamano=100):
    g = lambda c: GrupoCondiciones("todas", tuple(c)) if c else GrupoCondiciones()
    return ReglasEstrategia(g(entrada), g(salida), None if sl is None else D(sl), None if tp is None else D(tp),
                            D(tamano))


def _simular(velas, reglas, capital="1000", comision="0", desliz="0", desde=0):
    return simular(velas, desde, reglas, D(capital), D(comision), D(desliz))


# precio > 100 compra; precio < 100 vende
COMPRA_ALTA = Condicion("cierre", "mayor_que", 100.0)
VENTA_BAJA = Condicion("cierre", "menor_que", 100.0)


class PruebasSenales(unittest.TestCase):
    def test_la_senal_del_cierre_se_ejecuta_en_la_apertura_de_la_vela_siguiente(self):
        # cierra 110 en la vela 1 (señal) -> compra a la APERTURA de la vela 2 (que abre en 120)
        velas = _velas([90, 110, 130, 140], aperturas=[90, 100, 120, 135])
        s = _simular(velas, _reglas([COMPRA_ALTA]))
        [op] = s.operaciones
        self.assertEqual(op.operacion.precio_entrada, D("120"))
        self.assertEqual(op.motivo, M.FIN_DEL_PERIODO)
        self.assertEqual(op.operacion.precio_salida, D("140"))

    def test_sin_senal_no_hay_operaciones_y_el_capital_no_se_mueve(self):
        s = _simular(_velas([90, 95, 80, 85]), _reglas([COMPRA_ALTA]))
        self.assertEqual(s.operaciones, [])
        self.assertTrue(all(p.capital == D("1000") for p in s.puntos))
        self.assertEqual(s.velas_invertidas, 0)

    def test_vende_por_senal_a_la_apertura_siguiente(self):
        velas = _velas([90, 110, 120, 95, 90, 85], aperturas=[90, 100, 112, 118, 92, 88])
        s = _simular(velas, _reglas([COMPRA_ALTA], [VENTA_BAJA]))
        [op] = s.operaciones
        self.assertEqual((op.operacion.precio_entrada, op.operacion.precio_salida, op.motivo), (D("112"), D("92"), M.SENAL))

    def test_las_condiciones_todas_o_alguna(self):
        velas = _velas([90, 110, 130, 140, 150])
        solo_una = Condicion("cierre", "mayor_que", 1000.0)
        todas = ReglasEstrategia(GrupoCondiciones("todas", (COMPRA_ALTA, solo_una)))
        alguna = ReglasEstrategia(GrupoCondiciones("alguna", (COMPRA_ALTA, solo_una)))
        self.assertEqual(_simular(velas, todas).operaciones, [])
        self.assertEqual(len(_simular(velas, alguna).operaciones), 1)

    def test_un_cruce_solo_ocurre_en_la_vela_donde_cambia(self):
        # el precio sube de 90 a 110 en la vela 1: cruza arriba de 100 solo ahí (no se repite en la 2 ni en la 3)
        cruce = Condicion("cierre", "cruza_arriba", 100.0)
        velas = _velas([90, 110, 120, 130, 140])
        s = _simular(velas, _reglas([cruce], [Condicion("cierre", "cruza_abajo", 100.0)]))
        self.assertEqual(len(s.operaciones), 1)

    def test_la_ultima_vela_no_abre_posiciones(self):
        s = _simular(_velas([90, 95, 110]), _reglas([COMPRA_ALTA]))
        self.assertEqual(s.operaciones, [])

    def test_los_indicadores_usan_la_historia_anterior_al_periodo(self):
        # SMA 20 necesita 20 velas: con `desde=25` ya existe en la primera vela del periodo
        velas = _velas([100 + i for i in range(40)])
        regla = _reglas([Condicion("cierre", "mayor_que", "sma_20")])
        con_historia = _simular(velas, regla, desde=25)
        sin_historia = _simular(velas[25:], regla)
        self.assertGreater(len(con_historia.puntos), 0)
        self.assertEqual(con_historia.puntos[1].capital != D("1000"), True)   # ya compró
        self.assertEqual(sin_historia.puntos[1].capital, D("1000"))          # aún sin SMA: no compra


class PruebasProteccion(unittest.TestCase):
    def test_stop_loss_a_su_nivel(self):
        # compra a 100 (apertura de la vela 2); stop 5 % = 95; la vela 3 baja hasta 90
        velas = _velas([90, 105, 100, 92, 90], aperturas=[90, 100, 100, 99, 91], altos=[90, 105, 101, 99, 91],
                       bajos=[90, 100, 99, 90, 89])
        s = _simular(velas, _reglas([COMPRA_ALTA], sl=5))
        [op] = s.operaciones
        self.assertEqual((op.motivo, op.operacion.precio_salida), (M.STOP_LOSS, D("95")))

    def test_stop_loss_con_hueco_se_ejecuta_a_la_apertura(self):
        velas = _velas([90, 105, 100, 80, 70], aperturas=[90, 100, 100, 85, 75], altos=[90, 105, 101, 86, 75],
                       bajos=[90, 100, 99, 79, 69])
        [op] = _simular(velas, _reglas([COMPRA_ALTA], sl=5)).operaciones
        self.assertEqual((op.motivo, op.operacion.precio_salida), (M.STOP_LOSS, D("85")))

    def test_take_profit_a_su_nivel_y_sin_deslizamiento(self):
        velas = _velas([90, 105, 100, 112, 115], aperturas=[90, 100, 100, 104, 113], altos=[90, 105, 101, 112, 115],
                       bajos=[90, 100, 99, 103, 112])
        op = _simular(velas, _reglas([COMPRA_ALTA], tp=10), desliz="1").operaciones[0]
        self.assertEqual(op.motivo, M.TAKE_PROFIT)
        self.assertEqual(op.operacion.precio_salida, D("111.1"))      # entra a 101 (100 + 1 %); +10 % = 111,1

    def test_si_toca_los_dos_en_la_misma_vela_gana_el_stop(self):
        velas = _velas([90, 105, 100, 100, 100], aperturas=[90, 100, 100, 100, 100], altos=[90, 105, 101, 120, 100],
                       bajos=[90, 100, 99, 80, 100])
        [op] = _simular(velas, _reglas([COMPRA_ALTA], sl=5, tp=10)).operaciones
        self.assertEqual(op.motivo, M.STOP_LOSS)

    def test_el_stop_puede_saltar_en_la_misma_vela_de_la_entrada(self):
        velas = _velas([90, 105, 100, 100], aperturas=[90, 100, 100, 100], altos=[90, 105, 101, 100],
                       bajos=[90, 100, 90, 100])
        [op] = _simular(velas, _reglas([COMPRA_ALTA], sl=5)).operaciones
        self.assertEqual((op.motivo, op.operacion.abierta_en, op.operacion.cerrada_en),
                         (M.STOP_LOSS, INICIO + timedelta(days=2), INICIO + timedelta(days=2)))


class PruebasDinero(unittest.TestCase):
    def test_comision_y_capital_final_coinciden_con_la_cuenta_hecha_a_mano(self):
        # compra 10 a 100 (1000 + 1 de comisión no alcanza: compra 9,99001...); se comprueba contra las reglas de Operar
        velas = _velas([90, 110, 100, 200, 200], aperturas=[90, 100, 100, 150, 200])
        s = _simular(velas, _reglas([COMPRA_ALTA]), comision="0.1")
        [op] = s.operaciones
        o = op.operacion
        self.assertLessEqual(o.cantidad * o.precio_entrada * D("1.001"), D("1000"))
        self.assertEqual(s.puntos[-1].capital, D("1000") + o.ganancia_realizada)

    def test_el_tamano_de_posicion_deja_el_resto_en_efectivo(self):
        velas = _velas([90, 110, 100, 100], aperturas=[90, 100, 100, 100])
        s = _simular(velas, _reglas([COMPRA_ALTA], tamano=50))
        [op] = s.operaciones
        self.assertEqual(op.operacion.cantidad, D("5"))              # 500 / 100

    def test_el_deslizamiento_empeora_entrada_y_salida(self):
        velas = _velas([90, 110, 100, 100], aperturas=[90, 100, 100, 100])
        [op] = _simular(velas, _reglas([COMPRA_ALTA]), desliz="1").operaciones
        self.assertEqual((op.operacion.precio_entrada, op.operacion.precio_salida), (D("101"), D("99")))

    def test_comprar_y_mantener_con_los_mismos_costos(self):
        velas = _velas([100, 110, 120, 150], aperturas=[100, 100, 110, 120])
        s = _simular(velas, _reglas([Condicion("cierre", "mayor_que", 1e9)]))        # la estrategia nunca compra
        self.assertEqual(s.puntos[-1].buy_hold, D("1500"))                            # 10 x 150
        self.assertEqual(s.puntos[0].buy_hold, D("1000"))
        costoso = _simular(velas, _reglas([Condicion("cierre", "mayor_que", 1e9)]), comision="1")
        self.assertLess(costoso.puntos[-1].buy_hold, D("1500"))

    def test_necesita_al_menos_dos_velas(self):
        with self.assertRaises(ValueError):
            _simular(_velas([100]), _reglas([COMPRA_ALTA]))


class PruebasResultado(unittest.TestCase):
    def _resultado(self, tipo=TipoActivo.CRIPTO):
        velas = _velas([90, 110, 100, 120, 80, 130, 125, 140], aperturas=[90, 100, 105, 110, 90, 85, 128, 130])
        s = simular(velas, 0, _reglas([COMPRA_ALTA], [VENTA_BAJA], sl=5, tp=20), D("1000"), D("0.1"), D("0"), id_activo=1)
        return construir_resultado(id_activo=1, ticker="BTC/USDT", nombre_activo="Bitcoin", moneda="USD", tipo=tipo,
                                   desde=date(2026, 1, 1), hasta=date(2026, 1, 8), capital_inicial=D("1000"),
                                   comision_pct=D("0.1"), deslizamiento_pct=D("0"),
                                   reglas=_reglas([COMPRA_ALTA], [VENTA_BAJA], sl=5, tp=20), simulacion=s)

    def test_las_metricas_salen_de_la_simulacion(self):
        r = self._resultado()
        self.assertEqual(r.capital_final, r.puntos[-1].capital)
        self.assertEqual(r.estadisticas.total, len(r.operaciones))
        self.assertLessEqual(r.caida_maxima, 0)
        self.assertEqual((r.volatilidad_anual, r.sharpe), (None, None))        # menos de 20 días

    def test_guardar_y_volver_a_leer_da_lo_mismo(self):
        import json
        r = self._resultado()
        de_vuelta = desde_dict(json.loads(json.dumps(a_dict(r))))
        self.assertEqual(de_vuelta, r)

    def test_las_reglas_ida_y_vuelta_por_json(self):
        import json
        for plantilla in PLANTILLAS.values():
            d = json.loads(json.dumps(reglas_a_dict(plantilla.reglas)))
            self.assertEqual(reglas_desde_dict(d), plantilla.reglas)

    def test_una_clave_desconocida_no_se_acepta(self):
        d = reglas_a_dict(PLANTILLAS["cruce_medias"].reglas)
        d["entrada"]["condiciones"][0]["izquierda"] = "inventada"
        with self.assertRaises(ValueError):
            reglas_desde_dict(d)


if __name__ == "__main__":
    unittest.main()
