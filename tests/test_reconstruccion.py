"""Pruebas de las reglas de Reconstruir patrimonio (Python puro: sin BD, sin ventanas, sin internet)."""
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from simultradia.domain.entities.cuenta_simulada_entity import CuentaSimulada
from simultradia.domain.entities.movimiento_saldo_entity import ORIGEN_AJUSTE, ORIGEN_HISTORIAL, MovimientoSaldo
from simultradia.domain.entities.orden_entity import Ejecucion
from simultradia.domain.entities.reconstruccion_entity import (
    CAPITAL_CAMBIADO, DINERO_A_MANO, EJECUCION_SIN_SALDO, FOTO_MALA, HUECO, HUECOS, NO_CUADRA, SALDO_DESFASADO, SANA,
    SIN_FOTOS)
from simultradia.domain.entities.snapshot_entity import SnapshotPortafolio
from simultradia.domain.entities.vela_entity import Vela
from simultradia.domain.enums import LadoOrden
from simultradia.domain.reglas.auditoria import armar_historial
from simultradia.domain.reglas.reconstruccion import (
    PreciosVelas, analizar_cuenta, emparejar, flujo_de, hallazgos_entre, paso_de, paso_por_duracion, reducir)

UTC = timezone.utc
D = Decimal


def t(dia, hora=0, minuto=0, segundo=0):
    return datetime(2026, 11, dia, hora, minuto, segundo, tzinfo=UTC)


def velas_h1(desde, hasta, precio=D(1000), amplitud=D(10)):
    velas, momento = [], desde
    while momento <= hasta:
        velas.append(Vela(momento, precio, precio + amplitud, precio - amplitud, precio, D(1)))
        momento += timedelta(hours=1)
    return velas


def velas_m1(desde, minutos, base=D(1000), sube=D("0.5")):
    """Velas de 1 minuto que suben 0,5 por minuto: la vela k abre en base + k*0,5 y cierra 0,5 más arriba."""
    velas = []
    for k in range(minutos):
        abre = base + k * sube
        velas.append(Vela(desde + timedelta(minutes=k), abre, abre + sube + D("0.2"), abre - D("0.2"), abre + sube, D(1)))
    return velas


def foto(momento, saldo, valor=D(0)):
    return SnapshotPortafolio(1, momento, D(saldo), D(valor), D(saldo) + D(valor))


def fotos_por_minuto(desde, hasta, saldo, valor=D(0)):
    salida, momento = [], desde
    while momento <= hasta:
        salida.append(foto(momento, saldo, valor))
        momento += timedelta(minutes=1)
    return salida


def cuenta(saldo, creada=None, capital=10000):
    return CuentaSimulada(id_usuario=1, nombre="c", capital_inicial=D(capital), saldo_disponible=D(saldo),
                          id_cuenta=1, creada_en=creada or t(1))


def compra(momento, cantidad=1, precio=1000, comision=1, id_ejecucion=1):
    return Ejecucion(id_orden=1, id_cuenta=1, id_activo=7, lado=LadoOrden.COMPRA, cantidad=D(cantidad),
                     precio=D(precio), comision=D(comision), ejecutada_en=momento, id_ejecucion=id_ejecucion)


def venta(momento, cantidad=1, precio=1000, comision=1, id_ejecucion=2):
    return Ejecucion(id_orden=2, id_cuenta=1, id_activo=7, lado=LadoOrden.VENTA, cantidad=D(cantidad),
                     precio=D(precio), comision=D(comision), ejecutada_en=momento, id_ejecucion=id_ejecucion)


def mov(momento, antes, despues, origen="simultradia", capital=10000, capital_antes=None):
    return MovimientoSaldo(1, momento, D(despues), D(capital), origen, saldo_antes=None if antes is None else D(antes),
                           capital_antes=D(capital_antes if capital_antes is not None else capital))


def movimiento_de(momento, ejecucion_anterior_saldo, ejecucion):
    """El movimiento que dejaría el trigger al ejecutarse `ejecucion` estando el saldo en `ejecucion_anterior_saldo`."""
    return mov(momento, ejecucion_anterior_saldo, D(ejecucion_anterior_saldo) + flujo_de(ejecucion))


class DensidadTest(unittest.TestCase):
    def test_rangos_fijos(self):
        self.assertEqual(paso_de("1d", timedelta(days=90)), timedelta(minutes=1))
        self.assertEqual(paso_de("1s", timedelta(days=90)), timedelta(minutes=5))
        self.assertEqual(paso_de("1m", timedelta(hours=2)), timedelta(hours=1))

    def test_todo_depende_del_historial(self):
        self.assertEqual(paso_de("todo", timedelta(hours=20)), timedelta(minutes=1))
        self.assertEqual(paso_de("todo", timedelta(days=3)), timedelta(minutes=5))
        self.assertEqual(paso_de("todo", timedelta(days=20)), timedelta(hours=1))
        self.assertEqual(paso_de("todo", timedelta(days=45)), timedelta(days=1))

    def test_la_densidad_de_un_tramo_depende_de_su_duracion(self):
        self.assertEqual(paso_por_duracion(timedelta(hours=3)), timedelta(minutes=1))
        self.assertEqual(paso_por_duracion(timedelta(days=3)), timedelta(minutes=5))
        self.assertEqual(paso_por_duracion(timedelta(days=15)), timedelta(hours=1))
        self.assertEqual(paso_por_duracion(timedelta(days=90)), timedelta(days=1))

    def test_reducir_deja_el_ultimo_de_cada_tramo_y_lo_que_se_conserva(self):
        puntos = fotos_por_minuto(t(10, 9, 0), t(10, 9, 12), 100)
        self.assertEqual([p.momento.minute for p in reducir(puntos, timedelta(minutes=5))], [4, 9, 12])
        self.assertEqual([p.momento.minute for p in reducir(puntos, timedelta(minutes=5), {t(10, 9, 2)})], [2, 4, 9, 12])


class EmparejarTest(unittest.TestCase):
    def test_cada_operacion_se_une_con_su_movimiento_y_lo_demas_es_dinero_a_mano(self):
        c1, v1 = compra(t(10, 9, 30)), venta(t(10, 11), id_ejecucion=2)
        movimientos = [mov(t(1), None, 10000), movimiento_de(t(10, 9, 30, 1), 10000, c1),
                       mov(t(10, 10), 8999, 13999, "pgAdmin 4"),                      # +5000 a mano
                       movimiento_de(t(10, 11), 13999, v1)]
        a_mano, sin_saldo = emparejar(movimientos, [c1, v1])
        self.assertEqual([(m.momento, m.diferencia) for m in a_mano], [(t(10, 10), D(5000))])
        self.assertEqual(sin_saldo, [])

    def test_una_operacion_que_no_movio_el_saldo_se_detecta(self):
        c1 = compra(t(10, 9, 30))
        a_mano, sin_saldo = emparejar([mov(t(1), None, 10000)], [c1])
        self.assertEqual(a_mano, [])
        self.assertEqual(sin_saldo, [c1])


class PrecioDeUnaFotoTest(unittest.TestCase):
    """El rango de precios con que se juzga una foto no debe dar falsos positivos con mercado cerrado ni con retraso."""
    ahora = t(18, 12)

    def foto_mala(self, fotos, precios, ejecucion):
        movimientos = [mov(t(1), None, 10000), movimiento_de(ejecucion.ejecutada_en, 10000, ejecucion)]
        c = cuenta(10000 + flujo_de(ejecucion), creada=t(1))
        return analizar_cuenta(c, "a@x", fotos, [ejecucion], movimientos, precios, self.ahora).malas

    def test_antes_de_abrir_el_mercado_vale_el_cierre_de_ayer_aunque_el_dia_abra_con_un_hueco(self):
        # Velas diarias (Yahoo las fecha a medianoche UTC): ayer cerró en 100 (95-105); hoy todo el día está entre 110 y 120.
        # Una foto de las 08:24 de Buenos Aires (11:24 UTC), con el mercado cerrado, trae el cierre de ayer: está bien.
        d1 = [Vela(t(17), D(98), D(105), D(95), D(100), D(1)), Vela(t(18), D(112), D(120), D(110), D(115), D(1))]
        malas = self.foto_mala([foto(t(18, 11, 24), 9900, 100)], PreciosVelas({}, d1={7: d1}), compra(t(10), 1, 100, 0))
        self.assertEqual(malas, [])

    def test_un_precio_que_no_fue_ni_el_cierre_de_ayer_ni_ninguno_de_hoy_sigue_marcandose(self):
        d1 = [Vela(t(17), D(98), D(105), D(95), D(100), D(1)), Vela(t(18), D(112), D(120), D(110), D(115), D(1))]
        malas = self.foto_mala([foto(t(18, 11, 24), 9900, 60)], PreciosVelas({}, d1={7: d1}), compra(t(10), 1, 100, 0))
        self.assertEqual(len(malas), 1)

    def test_la_cotizacion_con_retraso_se_compara_con_las_velas_de_esos_minutos(self):
        # Yahoo se atrasa ~15 min: a las 10:30 la foto trae el precio de las 10:15 (la vela k=14 cierra en 1007,5).
        ejecucion = compra(t(18, 9), 1, 1000, 0)
        fotos = [foto(t(18, 10, 30), 9000, "1007.5")]
        m1 = {7: velas_m1(t(18, 10), 60)}
        sin_retraso = self.foto_mala(fotos, PreciosVelas({}, m1=m1), ejecucion)
        con_retraso = self.foto_mala(fotos, PreciosVelas({}, m1=m1, retrasos={7: timedelta(minutes=15)}), ejecucion)
        self.assertEqual(len(sin_retraso), 1)        # como crypto, sin retraso, esa foto sí estaría mal
        self.assertEqual(con_retraso, [])


class AnalisisTest(unittest.TestCase):
    ahora = t(20, 12)

    def analizar(self, c, fotos, ejecuciones=(), movimientos=None, velas=None, m1=None, ahora=None):
        precios = PreciosVelas({7: velas if velas is not None else velas_h1(t(1), t(20, 12))}, m1=m1)
        if movimientos is None:        # sin cambios a mano: la apertura y lo que dejan las operaciones
            movimientos, saldo = [mov(c.creada_en, None, c.capital_inicial)], c.capital_inicial
            for e in ejecuciones:
                movimientos.append(movimiento_de(e.ejecutada_en, saldo, e))
                saldo += flujo_de(e)
        return analizar_cuenta(c, "a@x.com", fotos, ejecuciones, movimientos, precios, ahora or self.ahora)

    def test_cuenta_sana_no_tiene_hallazgos(self):
        a = self.analizar(cuenta(10000, creada=t(20, 10)), fotos_por_minuto(t(20, 10), t(20, 11, 58), 10000))
        self.assertEqual(a.hallazgos, [])
        self.assertEqual(a.estado, SANA)
        self.assertEqual(a.malas, [])

    def test_hueco_con_una_compra_dentro_se_calcula_con_saldo_y_posiciones(self):
        # Fotos a las 08:00 y 12:00 con una compra de 1 unidad a 1000 (comisión 1) a las 09:30 que ninguna foto vio.
        c = cuenta(8999, creada=t(10, 8))
        fotos = [foto(t(10, 8), 10000), foto(t(10, 12), 8999, 1000)] + fotos_por_minuto(t(10, 12, 1), t(10, 12, 5), 8999, 1000)
        a = self.analizar(c, fotos, [compra(t(10, 9, 30))], ahora=t(10, 12, 6))
        huecos = [h for h in a.hallazgos if h.tipo == HUECO]
        self.assertEqual([h.horas for h in huecos], [4])
        self.assertEqual(a.estado, HUECOS)
        horarios = {p.momento: p for p in a.curva(t(10, 8), t(10, 12), timedelta(hours=1))}
        self.assertEqual(horarios[t(10, 9)].saldo_disponible, D(10000))             # todavía no compraba
        self.assertEqual(horarios[t(10, 10)].saldo_disponible, D(8999))
        self.assertEqual(horarios[t(10, 10)].valor_posiciones, D(1000))
        self.assertEqual(horarios[t(10, 10)].patrimonio_total, D(9999))

    def test_la_curva_usa_el_cierre_de_la_vela_de_cada_minuto(self):
        c = cuenta(8999, creada=t(19, 9))
        fotos = [foto(t(19, 10), 8999, 1000), foto(t(20, 0, 55), 8999, 1028)]
        a = self.analizar(c, fotos, [compra(t(19, 9))], ahora=t(20, 0, 56), velas=velas_h1(t(1), t(20, 0)),
                          m1={7: velas_m1(t(20, 0), 60)})
        puntos = {p.momento: p for p in a.curva(t(19, 23), t(20, 0, 10), timedelta(minutes=1))}
        # a las 00:05 el precio es el cierre de la vela de 1 min que empezó a las 00:04 (k=4: abre 1002, cierra 1002,5)
        self.assertEqual(puntos[t(20, 0, 5)].valor_posiciones, D("1002.5"))
        self.assertEqual(puntos[t(20, 0, 5)].saldo_disponible, D(8999))
        self.assertEqual(puntos[t(19, 23, 30)].valor_posiciones, D(1000))            # antes de las velas de minuto: la de 1 hora

    def test_foto_congelada_dentro_de_la_banda_de_la_hora_se_detecta_con_la_vela_del_minuto(self):
        velas_hora = [Vela(t(20, h), D(1000), D(1070), D(990), D(1000), D(1)) for h in range(0, 13)]
        fotos = ([foto(t(20, 9, m), 8999, 1000) for m in range(5, 10)]
                 + [foto(t(20, 10, 30), 8999, 1000), foto(t(20, 10, 31), 8999, 1000), foto(t(20, 10, 40), 8999, 1020)])
        c, ejecuciones = cuenta(8999, creada=t(20, 9)), [compra(t(20, 9))]
        solo_hora = analizar_cuenta(c, "a@x", fotos, ejecuciones, [mov(t(20, 9), None, 10000)] + [
            movimiento_de(t(20, 9), 10000, ejecuciones[0])], PreciosVelas({7: velas_hora}), t(20, 10, 41))
        con_minutos = analizar_cuenta(c, "a@x", fotos, ejecuciones, [mov(t(20, 9), None, 10000)] + [
            movimiento_de(t(20, 9), 10000, ejecuciones[0])],
            PreciosVelas({7: velas_hora}, m1={7: velas_m1(t(20, 10), 60)}), t(20, 10, 41))
        self.assertEqual(solo_hora.malas, [])
        self.assertEqual([f.momento for f in con_minutos.malas], [t(20, 10, 30), t(20, 10, 31)])
        malo = next(h for h in con_minutos.hallazgos if h.tipo == FOTO_MALA)
        self.assertEqual((malo.fotos, malo.motivo), (2, "precio"))

    def test_cuenta_sin_fotos_es_un_solo_hueco_desde_su_creacion(self):
        a = self.analizar(cuenta(10000), [])
        self.assertEqual(a.estado, SIN_FOTOS)
        self.assertEqual(a.tramos_sin_foto, 1)
        self.assertTrue(a.horas_sin_foto > 400)
        self.assertEqual(len(a.curva(t(20, 11), t(20, 12), timedelta(minutes=1))), 61)   # y aun así se puede calcular


class DineroTest(unittest.TestCase):
    """El caso de la cuenta demo, con la auditoría sembrada: creada el día 1 con 10 000, 5 000 puestos a mano; el día 10
    compra 2 unidades a 350 y el día 17 a las 08:26 las vende."""
    ahora = t(17, 11)

    def armar(self):
        ejecuciones = [compra(t(10, 0, 1), 2, 350, 1), venta(t(17, 8, 26), 2, 350, 1)]
        saldo_hoy = D(10000) + D(5000) + sum((flujo_de(e) for e in ejecuciones), D(0))
        c = cuenta(saldo_hoy)
        return c, ejecuciones, armar_historial(c, ejecuciones, self.ahora)

    def analizar(self, c, fotos, ejecuciones, movimientos):
        precios = PreciosVelas({7: velas_h1(t(1), t(20, 12), D(350), D(5))})
        return analizar_cuenta(c, "a@x.com", fotos, ejecuciones, movimientos, precios, self.ahora)

    def test_foto_con_el_saldo_de_una_venta_que_todavia_no_ocurria_es_una_foto_que_no_cuadra(self):
        c, ejecuciones, movimientos = self.armar()
        linea = analizar_cuenta(c, "a", [], ejecuciones, movimientos, PreciosVelas({}), self.ahora).calculadora
        saldo = lambda momento: linea.punto(momento).saldo_disponible
        venta_neta = flujo_de(ejecuciones[1])
        fotos = [foto(t(17, 8, 0), saldo(t(17, 8, 0)) + venta_neta, 700),            # mal: ya trae la venta
                 foto(t(17, 9, 59), saldo(t(17, 9, 59))), foto(t(17, 10, 59), saldo(t(17, 10, 59)))]
        a = self.analizar(c, fotos, ejecuciones, movimientos)
        malos = [h for h in a.hallazgos if h.tipo == FOTO_MALA]
        self.assertEqual([(h.desde, h.motivo) for h in malos], [(t(17, 8, 0), "saldo")])
        # y lo único que no explican las operaciones es el dinero puesto a mano, ya con su fecha (estimada)
        a_mano = [h for h in a.hallazgos if h.tipo == DINERO_A_MANO]
        self.assertEqual([(h.monto, h.estimado) for h in a_mano], [(D(5000), True)])
        self.assertEqual(a.dinero_a_mano, D(5000))
        self.assertEqual(a.estado, NO_CUADRA)

    def test_con_las_fotos_bien_solo_queda_el_dinero_a_mano(self):
        c, ejecuciones, movimientos = self.armar()
        linea = analizar_cuenta(c, "a", [], ejecuciones, movimientos, PreciosVelas({}), self.ahora).calculadora
        fotos = [foto(m, linea.punto(m).saldo_disponible, linea.punto(m).valor_posiciones) if False else
                 foto(m, linea.punto(m).saldo_disponible) for m in (t(17, 9, 0), t(17, 9, 59), t(17, 10, 59))]
        a = self.analizar(c, fotos, ejecuciones, movimientos)
        self.assertEqual([h.tipo for h in a.hallazgos if h.tipo == FOTO_MALA], [])

    def test_un_cambio_hecho_desde_pgadmin_queda_con_su_hora_y_su_origen(self):
        c = cuenta(15000, creada=t(1))
        movimientos = [mov(t(1), None, 10000), mov(t(17, 9, 15, 30), 10000, 15000, "pgAdmin 4 - DB:simulador")]
        a = self.analizar(c, fotos_por_minuto(t(17, 10), t(17, 10, 59), 15000), [], movimientos)
        cambio = next(h for h in a.hallazgos if h.tipo == DINERO_A_MANO)
        self.assertEqual((cambio.desde, cambio.monto, cambio.estimado, cambio.motivo),
                         (t(17, 9, 15, 30), D(5000), False, "pgAdmin 4 - DB:simulador"))

    def test_una_cuenta_que_no_cuadra_y_ademas_tiene_huecos_lo_dice_en_las_dos_cosas(self):
        c = cuenta(15000, creada=t(1))
        movimientos = [mov(t(1), None, 10000), mov(t(17, 9, 15), 10000, 15000, "psql")]
        a = self.analizar(c, fotos_por_minuto(t(17, 10), t(17, 10, 59), 15000), [], movimientos)
        self.assertTrue(a.no_cuadra)
        self.assertTrue(a.con_huecos)             # desde la creación hasta la primera foto
        self.assertEqual(a.estado, NO_CUADRA)     # el «peor» estado sigue siendo uno solo, pero los dos problemas se ven

    def test_los_hallazgos_de_un_tramo(self):
        c = cuenta(15000, creada=t(1))
        movimientos = [mov(t(1), None, 10000), mov(t(17, 9, 15), 10000, 15000, "psql")]
        a = self.analizar(c, fotos_por_minuto(t(17, 10), t(17, 10, 59), 15000), [], movimientos)
        self.assertEqual(len(a.hallazgos), 2)                                       # el hueco y el dinero a mano
        self.assertEqual(len(hallazgos_entre(a.hallazgos, t(17, 9), t(17, 10))), 2)   # el hueco lo cubre y el dinero cae dentro
        self.assertEqual([h.tipo for h in hallazgos_entre(a.hallazgos, t(17, 9, 16), t(17, 9, 59))], [HUECO])
        self.assertEqual(hallazgos_entre(a.hallazgos, t(17, 10, 5), t(17, 10, 30)), [])   # fotos seguidas: nada que ver

    def test_un_cambio_de_capital_inicial_se_avisa(self):
        c = cuenta(10000, capital=20000)
        movimientos = [mov(t(1), None, 10000, capital=10000), mov(t(5), 10000, 10000, "psql", capital=20000, capital_antes=10000)]
        a = self.analizar(c, fotos_por_minuto(t(17, 10), t(17, 10, 59), 10000), [], movimientos)
        cambio = next(h for h in a.hallazgos if h.tipo == CAPITAL_CAMBIADO)
        self.assertEqual((cambio.monto, cambio.motivo), (D(10000), "psql"))

    def test_una_operacion_que_no_movio_el_saldo_y_un_saldo_desfasado_se_avisan(self):
        c = cuenta(10000, creada=t(1))
        ejecuciones = [compra(t(10, 9), 1, 1000, 1)]
        a = self.analizar(c, fotos_por_minuto(t(17, 10), t(17, 10, 59), 10000), ejecuciones, [mov(t(1), None, 10000)])
        tipos = {h.tipo for h in a.hallazgos}
        self.assertIn(EJECUCION_SIN_SALDO, tipos)
        self.assertIn(SALDO_DESFASADO, tipos)          # el saldo de hoy (10 000) no es el que dicen las operaciones (8 999)
        self.assertEqual(a.estado, NO_CUADRA)


class SiembraTest(unittest.TestCase):
    ahora = t(30, 12)

    def test_el_dinero_que_sobra_se_fecha_antes_de_la_primera_operacion_que_lo_necesito(self):
        # Capital 10 000; compra de 2 000 el día 3 (alcanza) y de 60 000 el día 5 (no alcanza sin el dinero a mano).
        ejecuciones = [compra(t(3, 9), 2, 1000, 0, 1), compra(t(5, 9, 0, 30), 60, 1000, 0, 2)]
        c = cuenta(10000 + 55000 - 62000)         # sobran 55 000
        historial = armar_historial(c, ejecuciones, self.ahora)
        ajuste = next(m for m in historial if m.origen == ORIGEN_AJUSTE)
        self.assertEqual((ajuste.momento, ajuste.diferencia), (t(5, 9, 0, 29), D(55000)))
        self.assertEqual(historial[0].origen, ORIGEN_HISTORIAL)
        self.assertIsNone(historial[0].saldo_antes)
        self.assertEqual(historial[-1].saldo_despues, c.saldo_disponible)
        self.assertTrue(all(a.saldo_despues == b.saldo_antes for a, b in zip(historial, historial[1:])))

    def test_si_nadie_necesito_el_dinero_se_fecha_al_crear_la_cuenta(self):
        c = cuenta(10000 + 500)
        ajuste = next(m for m in armar_historial(c, [], self.ahora) if m.origen == ORIGEN_AJUSTE)
        self.assertEqual((ajuste.momento, ajuste.diferencia), (c.creada_en, D(500)))

    def test_si_falta_dinero_se_fecha_al_sembrar(self):
        c = cuenta(10000 - 300)
        ajuste = next(m for m in armar_historial(c, [], self.ahora) if m.origen == ORIGEN_AJUSTE)
        self.assertEqual((ajuste.momento, ajuste.diferencia), (self.ahora, D(-300)))

    def test_una_cuenta_que_cuadra_no_lleva_ajuste(self):
        ejecuciones = [compra(t(3, 9), 2, 1000, 1)]
        c = cuenta(10000 + flujo_de(ejecuciones[0]))
        historial = armar_historial(c, ejecuciones, self.ahora)
        self.assertEqual([m.origen for m in historial], [ORIGEN_HISTORIAL, ORIGEN_HISTORIAL])
        a_mano, sin_saldo = emparejar(historial, ejecuciones)
        self.assertEqual((a_mano, sin_saldo), ([], []))


if __name__ == "__main__":
    unittest.main()
