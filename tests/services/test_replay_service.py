"""Pruebas del servicio de Replay: crear la sesión, avanzar velas, operar sin ver el futuro y terminar."""
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D

from simultradia.core.exceptions import DatosInvalidos, ErrorOperacionInvalida, ErrorPermisos
from simultradia.domain.entities.activo_entity import Activo
from simultradia.domain.entities.cotizacion_entity import Cotizacion
from simultradia.domain.entities.cuenta_simulada_entity import CuentaSimulada
from simultradia.domain.entities.usuario_entity import Usuario
from simultradia.domain.entities.vela_entity import Vela
from simultradia.domain.enums import EstadoOrden, IntervaloVela, LadoOrden, RolUsuario, TipoOrden
from simultradia.services.grafico_service import GraficoService
from simultradia.services.operar_service import SolicitudOrden
from simultradia.services.replay_service import ReplayService
from tests.fakes import ClienteMercadoFalso, DatabaseFalsa, RepoActivoFalso, RepoPrecioFalso
from tests.services.test_operar_service import CuentaRepoFalso, OrdenRepoFalso, PosicionRepoFalso

AHORA = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc)
ANA = Usuario("Ana", "a@x.com", "h", id_usuario=2)
ADMIN = Usuario("Jefe", "j@x.com", "h", rol=RolUsuario.ADMIN, id_usuario=1)
D1 = IntervaloVela.D1
COMPRA, VENTA = LadoOrden.COMPRA, LadoOrden.VENTA
INICIO = datetime(2026, 10, 1, tzinfo=timezone.utc)


def _vela(dia, apertura, maximo, minimo, cierre):
    return Vela(INICIO + timedelta(days=dia), D(apertura), D(maximo), D(minimo), D(cierre), D(10))


def _plana(dia, precio="100"):
    return _vela(dia, precio, precio, precio, precio)


def _s(lado, cantidad, tipo=TipoOrden.MERCADO, limite="", sl="", tp=""):
    return SolicitudOrden(lado, tipo, cantidad, limite, sl, tp)


class CuentaRepoReplay(CuentaRepoFalso):
    def __init__(self):
        super().__init__(None)
        self.cuentas = {}

    def insertar_replay(self, conn, cuenta):
        cuenta.id_cuenta = len(self.cuentas) + 10
        self.cuentas[cuenta.id_cuenta] = cuenta
        return cuenta

    def buscar_por_id(self, conn, id_cuenta, bloquear=False): return self.cuentas.get(id_cuenta)

    def actualizar_saldo(self, conn, id_cuenta, saldo):
        self.cuentas[id_cuenta].saldo_disponible = saldo
        return True

    def desactivar(self, conn, id_cuenta): self.cuentas[id_cuenta].activa = False


class PosicionRepoReplay(PosicionRepoFalso):
    def listar_operaciones_cerradas(self, conn, id_cuenta): return [o for o in self.cerradas if o.id_cuenta == id_cuenta]


class SesionRepoFalso:
    def __init__(self): self.sesiones, self.puntos = [], {}

    def insertar(self, conn, s):
        s.id_sesion = len(self.sesiones) + 1
        self.sesiones.append(s)
        self.puntos[s.id_sesion] = []
        return s

    def buscar_en_curso(self, conn, id_usuario, bloquear=False):
        return next((s for s in self.sesiones if s.id_usuario == id_usuario and s.estado == "en_curso"), None)

    def actualizar_momento(self, conn, id_sesion, momento): self.sesiones[id_sesion - 1].momento_actual = momento

    def marcar_finalizada(self, conn, id_sesion, ahora): self.sesiones[id_sesion - 1].estado = "finalizada"

    def insertar_puntos(self, conn, id_sesion, puntos): self.puntos[id_sesion].extend(puntos)

    def listar_puntos(self, conn, id_sesion, id_cuenta): return list(self.puntos[id_sesion])


class _Base(unittest.TestCase):
    def preparar(self, velas, capital="10000"):
        """Servicio con un activo BTC/USDT cuyas velas de la fuente son `velas` (diarias, desde el 1 oct 2026)."""
        self.precios = RepoPrecioFalso()
        # La cotización "de hoy": si el replay la usara por error, se notaría (precio absurdo).
        self.precios.cotizaciones[1] = Cotizacion(precio=D("999999"), id_activo=1)
        self.activos = RepoActivoFalso([Activo("BTC/USDT", "Bitcoin", id_activo=1, fuente="Binance")], self.precios)
        self.cliente = ClienteMercadoFalso(velas={("BTC/USDT", D1): velas})
        self.cuentas, self.posiciones, self.ordenes = CuentaRepoReplay(), PosicionRepoReplay(), OrdenRepoFalso()
        self.sesiones = SesionRepoFalso()
        self.servicio = ReplayService(DatabaseFalsa(), self.cuentas, self.posiciones, self.ordenes, self.activos,
                                      self.precios, self.sesiones, GraficoService(DatabaseFalsa(), self.precios),
                                      {"Binance": self.cliente}, reloj=lambda: AHORA)
        return self.servicio

    def abrir(self, velas, capital="10000", inicio=date(2026, 10, 1), fin=date(2026, 10, 20)):
        servicio = self.preparar(velas)
        sesion = servicio.crear_sesion(ANA, 1, D1, inicio, fin, capital)
        return servicio, sesion


class PruebasCrear(_Base):
    def test_crea_cuenta_propia_guarda_velas_y_abre_en_la_primera_vela(self):
        servicio, sesion = self.abrir([_plana(i) for i in range(10)], capital="5000")
        self.assertEqual(sesion.momento_actual, INICIO)
        cuenta = self.cuentas.cuentas[sesion.id_cuenta]
        self.assertEqual((cuenta.capital_inicial, cuenta.saldo_disponible, cuenta.moneda), (D("5000"), D("5000"), "USD"))
        self.assertEqual(len(self.precios.velas[(1, D1)]), 10)
        self.assertEqual(len(self.sesiones.puntos[sesion.id_sesion]), 1)      # el punto inicial de la curva

    def test_descarga_con_velas_previas_y_hasta_el_fin_del_rango(self):
        self.abrir([_plana(i) for i in range(30)], fin=date(2026, 10, 10))
        _ticker, _intervalo, desde = self.cliente.pedidos_velas[0]
        self.assertLess(desde, INICIO)                                        # velas previas para los indicadores
        self.assertEqual(max(v.momento for v in self.precios.velas[(1, D1)]), INICIO + timedelta(days=9))

    def test_solo_una_sesion_en_curso(self):
        servicio, _ = self.abrir([_plana(i) for i in range(10)])
        with self.assertRaises(ErrorOperacionInvalida):
            servicio.crear_sesion(ANA, 1, D1, date(2026, 10, 1), date(2026, 10, 5), "100")

    def test_valida_capital_activo_y_rango(self):
        servicio = self.preparar([_plana(i) for i in range(10)])
        for capital in ("", "abc", "0", "-5"):
            with self.assertRaises(DatosInvalidos) as ctx:
                servicio.crear_sesion(ANA, 1, D1, date(2026, 10, 1), date(2026, 10, 5), capital)
            self.assertIn("capital", ctx.exception.errores)
        with self.assertRaises(DatosInvalidos) as ctx:
            servicio.crear_sesion(ANA, 99, D1, date(2026, 10, 1), date(2026, 10, 5), "100")
        self.assertIn("activo", ctx.exception.errores)
        with self.assertRaises(DatosInvalidos) as ctx:
            servicio.crear_sesion(ANA, 1, D1, date(2026, 10, 5), date(2026, 10, 1), "100")
        self.assertIn("fecha_inicio", ctx.exception.errores)

    def test_sin_velas_en_el_rango_no_abre_nada(self):
        servicio = self.preparar([])
        with self.assertRaises(ErrorOperacionInvalida):
            servicio.crear_sesion(ANA, 1, D1, date(2026, 10, 1), date(2026, 10, 5), "100")
        self.assertEqual(self.cuentas.cuentas, {})

    def test_el_administrador_no_puede(self):
        with self.assertRaises(ErrorPermisos):
            self.preparar([]).crear_sesion(ADMIN, 1, D1, date(2026, 10, 1), date(2026, 10, 5), "100")


class PruebasEstadoYAvance(_Base):
    def test_no_muestra_velas_futuras_ni_el_precio_de_hoy(self):
        servicio, _ = self.abrir([_plana(i, str(100 + i)) for i in range(10)])
        estado = servicio.obtener_estado(ANA)
        self.assertEqual(len(estado.datos.velas), 1)
        self.assertEqual(estado.precio, D("100"))
        self.assertEqual(estado.operar.resumen.item.cotizacion.precio, D("100"))      # no el 999999 de "hoy"
        self.assertEqual((estado.revelada, estado.total), (1, 10))
        self.assertEqual((estado.periodo.maximo, estado.periodo.minimo, estado.periodo.periodo), (D("100"), D("100"), "24 h"))
        servicio.avanzar(ANA, 3)
        estado = servicio.obtener_estado(ANA)
        self.assertEqual([v.cierre for v in estado.datos.velas], [D("100"), D("101"), D("102"), D("103")])
        self.assertEqual(estado.revelada, 4)

    def test_avanzar_guarda_un_punto_por_vela_y_avisa_el_final(self):
        servicio, sesion = self.abrir([_plana(i) for i in range(5)])
        r = servicio.avanzar(ANA, 3)
        self.assertEqual((r.avanzadas, r.llego_al_final), (3, False))
        r = servicio.avanzar(ANA, 10)
        self.assertEqual((r.avanzadas, r.llego_al_final), (1, True))
        self.assertEqual(servicio.avanzar(ANA, 1).avanzadas, 0)
        self.assertEqual(len(self.sesiones.puntos[sesion.id_sesion]), 5)
        self.assertTrue(servicio.obtener_estado(ANA).al_final)

    def test_sin_sesion(self):
        servicio = self.preparar([])
        self.assertIsNone(servicio.obtener_estado(ANA))
        with self.assertRaises(ErrorOperacionInvalida):
            servicio.avanzar(ANA, 1)


class PruebasOperar(_Base):
    def test_compra_a_mercado_al_cierre_de_la_vela_actual_con_la_hora_simulada(self):
        servicio, sesion = self.abrir([_plana(i, str(100 + i)) for i in range(10)])
        servicio.avanzar(ANA, 2)                                            # ahora: 3.ª vela, cierre 102
        r = servicio.enviar(ANA, _s(COMPRA, "10"))
        self.assertEqual(r.ejecucion.precio, D("102"))
        self.assertEqual(r.ejecucion.ejecutada_en, INICIO + timedelta(days=2))
        self.assertEqual(self.cuentas.cuentas[sesion.id_cuenta].saldo_disponible, D("10000") - D("1020") - D("1.02"))

    def test_las_cuentas_reales_no_se_tocan(self):
        servicio, sesion = self.abrir([_plana(i) for i in range(5)])
        servicio.enviar(ANA, _s(COMPRA, "1"))
        self.assertTrue(all(p.id_cuenta == sesion.id_cuenta for p in self.posiciones.posiciones.values()))

    def test_limite_de_compra_se_ejecuta_cuando_una_vela_llega(self):
        velas = [_plana(0), _plana(1), _vela(2, "100", "101", "94", "98"), _plana(3, "98")]
        servicio, sesion = self.abrir(velas)
        r = servicio.enviar(ANA, _s(COMPRA, "5", TipoOrden.LIMITE, limite="95"))
        self.assertIsNotNone(r.pendiente)
        self.assertEqual(servicio.avanzar(ANA, 1).eventos, [])             # la vela 2 no llega a 95
        res = servicio.avanzar(ANA, 1)
        self.assertEqual(len(res.eventos), 1)
        self.assertIn("compra", res.eventos[0])
        orden = self.ordenes.ordenes[0]
        self.assertEqual((orden.estado, orden.precio_promedio, orden.ejecutada_en),
                         (EstadoOrden.EJECUTADA, D("95"), INICIO + timedelta(days=2)))
        self.assertEqual(self.posiciones.buscar(None, sesion.id_cuenta, 1).cantidad, D("5"))

    def test_lo_enviado_durante_una_vela_se_evalua_desde_la_siguiente(self):
        # Se manda un límite a 95 cuando la vela actual (la 0) ya tiene mínimo 94: no debe ejecutarse con ella.
        velas = [_vela(0, "100", "101", "94", "100"), _plana(1), _plana(2)]
        servicio, _ = self.abrir(velas)
        servicio.enviar(ANA, _s(COMPRA, "1", TipoOrden.LIMITE, limite="95"))
        self.assertEqual(self.ordenes.ordenes[0].estado, EstadoOrden.PENDIENTE)

    def test_stop_loss_vende_a_su_nivel(self):
        velas = [_plana(0), _plana(1), _vela(2, "100", "101", "89", "92"), _plana(3, "92")]
        servicio, sesion = self.abrir(velas)
        servicio.enviar(ANA, _s(COMPRA, "10", sl="90"))
        servicio.avanzar(ANA, 1)
        res = servicio.avanzar(ANA, 1)
        self.assertIn("Stop-loss", res.eventos[0])
        self.assertIsNone(self.posiciones.buscar(None, sesion.id_cuenta, 1))
        cerrada = self.posiciones.cerradas[0]
        self.assertEqual((cerrada.precio_salida, cerrada.cerrada_en), (D("90"), INICIO + timedelta(days=2)))
        self.assertLess(cerrada.ganancia_realizada, 0)

    def test_take_profit_vende_a_su_nivel(self):
        velas = [_plana(0), _vela(1, "100", "112", "99", "111"), _plana(2, "111")]
        servicio, sesion = self.abrir(velas)
        servicio.enviar(ANA, _s(COMPRA, "10", tp="110"))
        res = servicio.avanzar(ANA, 1)
        self.assertIn("Take-profit", res.eventos[0])
        self.assertEqual(self.posiciones.cerradas[0].precio_salida, D("110"))
        self.assertGreater(self.posiciones.cerradas[0].ganancia_realizada, 0)

    def test_editar_proteccion_usa_el_precio_de_la_sesion(self):
        servicio, sesion = self.abrir([_plana(i) for i in range(5)])
        servicio.enviar(ANA, _s(COMPRA, "1"))
        servicio.editar_proteccion(ANA, "90", "120")
        p = self.posiciones.buscar(None, sesion.id_cuenta, 1)
        self.assertEqual((p.stop_loss, p.take_profit), (D("90"), D("120")))
        with self.assertRaises(DatosInvalidos):                             # SL por encima del precio de la sesión (100)
            servicio.editar_proteccion(ANA, "150", "")

    def test_cancelar_orden_pendiente(self):
        servicio, _ = self.abrir([_plana(i) for i in range(5)])
        orden = servicio.enviar(ANA, _s(COMPRA, "1", TipoOrden.LIMITE, limite="90")).pendiente
        servicio.cancelar_orden(ANA, orden.id_orden)
        self.assertEqual(self.ordenes.ordenes[0].estado, EstadoOrden.CANCELADA)

    def test_limite_que_ya_no_se_puede_pagar_queda_rechazado(self):
        velas = [_plana(0), _vela(1, "100", "100", "50", "60")]
        servicio, sesion = self.abrir(velas, capital="1000")
        servicio.enviar(ANA, _s(COMPRA, "5", TipoOrden.LIMITE, limite="90"))
        self.cuentas.cuentas[sesion.id_cuenta].saldo_disponible = D("10")       # se quedó sin saldo
        res = servicio.avanzar(ANA, 1)
        self.assertEqual(self.ordenes.ordenes[0].estado, EstadoOrden.RECHAZADA)
        self.assertIn("rechaz", res.eventos[0])


class PruebasTerminar(_Base):
    def test_cierra_la_posicion_calcula_el_resultado_y_finaliza(self):
        velas = [_plana(0, "100"), _plana(1, "110"), _plana(2, "120"), _plana(3, "120")]
        servicio, sesion = self.abrir(velas, capital="10000")
        servicio.enviar(ANA, _s(COMPRA, "10"))                              # a 100
        servicio.avanzar(ANA, 2)                                            # termina en 120
        r = servicio.terminar(ANA)
        self.assertIsNone(self.posiciones.buscar(None, sesion.id_cuenta, 1))
        self.assertEqual(r.operaciones.total, 1)
        self.assertGreater(r.ganancia, 0)
        self.assertEqual(r.patrimonio_final, self.cuentas.cuentas[sesion.id_cuenta].saldo_disponible)
        self.assertEqual(r.buscar_y_mantener_pct, D("20.0000"))             # de 100 a 120
        self.assertEqual(r.caida_maxima_pct, 0.0)
        self.assertEqual(len(r.puntos), len(r.caidas))
        self.assertEqual(self.sesiones.sesiones[0].estado, "finalizada")
        self.assertFalse(self.cuentas.cuentas[sesion.id_cuenta].activa)
        self.assertIsNone(servicio.obtener_estado(ANA))
        # y se puede empezar otra
        servicio.crear_sesion(ANA, 1, D1, date(2026, 10, 1), date(2026, 10, 3), "100")

    def test_cancela_las_ordenes_pendientes(self):
        servicio, _ = self.abrir([_plana(i) for i in range(5)])
        servicio.enviar(ANA, _s(COMPRA, "1", TipoOrden.LIMITE, limite="50"))
        servicio.terminar(ANA)
        self.assertEqual(self.ordenes.ordenes[0].estado, EstadoOrden.CANCELADA)

    def test_la_caida_maxima_sale_de_la_curva(self):
        velas = [_plana(0, "100"), _plana(1, "80"), _plana(2, "100"), _plana(3, "100")]
        servicio, _ = self.abrir(velas, capital="10000")
        servicio.enviar(ANA, _s(COMPRA, "50"))
        servicio.avanzar(ANA, 3)
        r = servicio.terminar(ANA)
        self.assertLess(r.caida_maxima_pct, -5)

    def test_sin_sesion_no_hay_nada_que_terminar(self):
        with self.assertRaises(ErrorOperacionInvalida):
            self.preparar([]).terminar(ANA)


class PruebasOpciones(_Base):
    def test_lista_solo_activos_con_fuente_conocida(self):
        servicio = self.preparar([])
        self.activos.activos.append(Activo("X", "Sin fuente conocida", id_activo=2, fuente="Otra"))
        opciones = servicio.listar_opciones(ANA)
        self.assertEqual([o.activo.ticker for o in opciones], ["BTC/USDT"])
        self.assertIsNone(opciones[0].primer_dia[D1])


if __name__ == "__main__":
    unittest.main()
