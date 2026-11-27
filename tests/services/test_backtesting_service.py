"""Pruebas del servicio de Backtesting: validación del formulario, periodo, guardado y permisos."""
import math
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

from simultradia.core.exceptions import DatosInvalidos, ErrorOperacionInvalida, ErrorPermisos
from simultradia.domain.entities.activo_entity import Activo
from simultradia.domain.entities.cotizacion_entity import Cotizacion
from simultradia.domain.entities.estrategia_entity import Estrategia
from simultradia.domain.entities.usuario_entity import Usuario
from simultradia.domain.entities.vela_entity import Vela
from simultradia.domain.enums import IntervaloVela as I
from simultradia.domain.enums import RolUsuario
from simultradia.domain.reglas.estrategia import PLANTILLAS
from simultradia.services.backtesting_service import (
    MAXIMO_PRUEBAS, BacktestingService, SolicitudBacktest, SolicitudCondicion, SolicitudReglas)
from tests.fakes import DatabaseFalsa, RepoActivoFalso, RepoPrecioFalso

AHORA = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)
ANA = Usuario("Ana", "a@x.com", "h", id_usuario=2)
ADMIN = Usuario("Jefe", "j@x.com", "h", rol=RolUsuario.ADMIN, id_usuario=1)


def _velas(n=400):
    """Velas diarias que terminan ayer: el precio oscila para que el cruce de medias haga operaciones."""
    primero = AHORA.replace(hour=0) - timedelta(days=n)
    resultado = []
    for i in range(n):
        precio = D(str(round(100 + 20 * math.sin(i / 12.0) + i * 0.05, 4)))
        resultado.append(Vela(primero + timedelta(days=i), precio, precio + 1, precio - 1, precio, D(1)))
    return resultado


class RepoBacktestingFalso:
    def __init__(self):
        self.estrategias, self.pruebas, self._id = [], {}, 1

    def insertar_estrategia(self, conn, e):
        if any(x.nombre == e.nombre and x.id_usuario == e.id_usuario for x in self.estrategias):
            raise DatosInvalidos({"nombre": "Ya tienes una estrategia con ese nombre."})
        e.id_estrategia, self._id = self._id, self._id + 1
        self.estrategias.append(e)
        return e

    def listar_estrategias(self, conn, id_usuario):
        return [e for e in self.estrategias if e.id_usuario == id_usuario]

    def borrar_estrategia(self, conn, id_usuario, id_estrategia):
        antes = len(self.estrategias)
        self.estrategias = [e for e in self.estrategias
                            if not (e.id_estrategia == id_estrategia and e.id_usuario == id_usuario)]
        return len(self.estrategias) < antes

    def insertar_backtest(self, conn, id_usuario, nombre, r, detalle):
        id_backtest, self._id = self._id, self._id + 1
        self.pruebas[id_backtest] = (id_usuario, nombre, detalle)
        return id_backtest

    def recortar_backtests(self, conn, id_usuario, maximo):
        propias = sorted(i for i, (u, _n, _d) in self.pruebas.items() if u == id_usuario)
        for i in propias[:-maximo]:
            del self.pruebas[i]

    def listar_backtests(self, conn, id_usuario):
        return []

    def buscar_detalle(self, conn, id_usuario, id_backtest):
        p = self.pruebas.get(id_backtest)
        return p[2] if p and p[0] == id_usuario else None

    def borrar_backtest(self, conn, id_usuario, id_backtest):
        p = self.pruebas.get(id_backtest)
        if p and p[0] == id_usuario:
            del self.pruebas[id_backtest]
            return True
        return False


def _reglas_texto(r=PLANTILLAS["cruce_medias"].reglas, **cambios):
    from simultradia.iu.backtesting.textos import reglas_a_texto
    return reglas_a_texto(r) if not cambios else _con(reglas_a_texto(r), **cambios)


def _con(sr, **cambios):
    from dataclasses import replace
    return replace(sr, **cambios)


def _solicitud(**cambios):
    datos = dict(id_activo=1, desde="01/01/2026", hasta="19/11/2026", capital="10000", comision="0,1",
                 deslizamiento="0", reglas=_reglas_texto())
    datos.update(cambios)
    return SolicitudBacktest(**datos)


class _Base(unittest.TestCase):
    def setUp(self):
        precios = RepoPrecioFalso()
        precios.velas[(1, I.D1)] = _velas()
        precios.cotizaciones[1] = Cotizacion(precio=D("100"), id_activo=1)
        activos = RepoActivoFalso([Activo("BTC/USDT", "Bitcoin", id_activo=1),
                                   Activo("OLD/USDT", "Viejo", activo=False, id_activo=2)], precios)
        self.repo = RepoBacktestingFalso()
        self.servicio = BacktestingService(DatabaseFalsa(), activos, precios, self.repo, ahora=lambda: AHORA)

    def _errores(self, funcion, *args):
        with self.assertRaises(DatosInvalidos) as c:
            funcion(*args)
        return c.exception.errores


class PruebasEjecutar(_Base):
    def test_simula_el_periodo_pedido(self):
        r = self.servicio.ejecutar(ANA, _solicitud())
        self.assertEqual((r.ticker, r.capital_inicial, r.comision_pct), ("BTC/USDT", D("10000"), D("0.1")))
        self.assertEqual(r.desde.isoformat(), "2026-01-01")
        self.assertEqual(r.hasta.isoformat(), "2026-11-19")
        self.assertGreater(len(r.operaciones), 0)
        self.assertEqual(len(r.puntos), 323)

    def test_la_vela_en_curso_no_cuenta(self):
        r = self.servicio.ejecutar(ANA, _solicitud(hasta="31/12/2026"))
        self.assertEqual(r.puntos[-1].momento.date().isoformat(), "2026-11-19")

    def test_cada_error_indica_su_campo(self):
        casos = [
            (dict(desde="ayer"), "desde"), (dict(hasta="32/13/2026"), "hasta"), (dict(capital="abc"), "capital"),
            (dict(capital="0"), "capital"), (dict(comision="-1"), "comision"), (dict(comision="50"), "comision"),
            (dict(deslizamiento="x"), "deslizamiento"), (dict(id_activo=None), "activo"),
            (dict(desde="01/06/2026", hasta="01/01/2026"), "desde"),
        ]
        for cambios, campo in casos:
            with self.subTest(cambios=cambios):
                self.assertEqual(list(self._errores(self.servicio.ejecutar, ANA, _solicitud(**cambios))), [campo])

    def test_los_errores_de_las_reglas(self):
        base = _reglas_texto()
        casos = [
            (_con(base, entrada=()), "entrada"),
            (_con(base, modo_entrada="ninguna"), "entrada"),
            (_con(base, entrada=(SolicitudCondicion("rsi_14", "menor_que", "mucho"),)), "entrada"),
            (_con(base, salida=(SolicitudCondicion("inventada", "menor_que", "30"),)), "salida"),
            (_con(base, stop_loss="0"), "stop_loss"), (_con(base, stop_loss="100"), "stop_loss"),
            (_con(base, take_profit="abc"), "take_profit"),
            (_con(base, tamano="0"), "tamano"), (_con(base, tamano="101"), "tamano"),
        ]
        for reglas, campo in casos:
            with self.subTest(campo=campo, reglas=reglas):
                self.assertEqual(list(self._errores(self.servicio.ejecutar, ANA, _solicitud(reglas=reglas))), [campo])

    def test_avisa_de_todos_los_campos_incorrectos_a_la_vez(self):
        errores = self._errores(self.servicio.ejecutar, ANA, _solicitud(capital="x", comision="x"))
        self.assertEqual(sorted(errores), ["capital", "comision"])

    def test_acepta_numeros_con_coma_y_nombres_de_indicadores_en_cualquier_caso(self):
        reglas = _con(_reglas_texto(), entrada=(SolicitudCondicion("cierre", "mayor_que", "sma 50"),),
                      stop_loss="5,5", salida=(SolicitudCondicion("rsi_14", "mayor_que", "70,5"),))
        r = self.servicio.ejecutar(ANA, _solicitud(reglas=reglas))
        self.assertEqual(r.reglas.stop_loss_pct, D("5.5"))
        self.assertEqual(r.reglas.entrada.condiciones[0].derecha, "sma_50")
        self.assertEqual(r.reglas.salida.condiciones[0].derecha, 70.5)

    def test_con_pocas_velas_en_el_periodo_avisa(self):
        with self.assertRaises(ErrorOperacionInvalida) as c:
            self.servicio.ejecutar(ANA, _solicitud(desde="10/11/2026", hasta="19/11/2026"))
        self.assertIn("muy pocas velas", str(c.exception))
        with self.assertRaises(ErrorOperacionInvalida):
            self.servicio.ejecutar(ANA, _solicitud(desde="01/01/2010", hasta="01/02/2010"))

    def test_un_activo_inexistente_o_deshabilitado(self):
        for id_activo in (99, 2):
            with self.assertRaises(ErrorOperacionInvalida):
                self.servicio.ejecutar(ANA, _solicitud(id_activo=id_activo))

    def test_el_administrador_y_los_anonimos_no_pueden(self):
        for actor in (ADMIN, None):
            for llamada in (lambda a: self.servicio.ejecutar(a, _solicitud()), self.servicio.obtener_estado,
                            lambda a: self.servicio.guardar_estrategia(a, "x1", _reglas_texto()),
                            lambda a: self.servicio.abrir(a, 1), lambda a: self.servicio.borrar_prueba(a, 1),
                            lambda a: self.servicio.borrar_estrategia(a, 1)):
                with self.assertRaises(ErrorPermisos):
                    llamada(actor)


class PruebasCondicion(_Base):
    def test_deja_la_condicion_escrita_como_se_mostrara(self):
        validar = self.servicio.validar_condicion
        self.assertEqual(validar(SolicitudCondicion("sma_20", "cruza_arriba", " sma 50 ")),
                         SolicitudCondicion("sma_20", "cruza_arriba", "SMA 50"))
        self.assertEqual(validar(SolicitudCondicion("rsi_14", "menor_que", " 30,5 ")),
                         SolicitudCondicion("rsi_14", "menor_que", "30,5"))
        self.assertEqual(validar(SolicitudCondicion("macd", "cruza_arriba", "-0,5")).derecha, "-0,5")

    def test_rechaza_lo_que_no_es_un_numero_ni_un_indicador(self):
        for derecha in ("", "mucho", "1e999", "nan"):
            with self.subTest(derecha=derecha):
                self.assertEqual(list(self._errores(self.servicio.validar_condicion,
                                                    SolicitudCondicion("rsi_14", "menor_que", derecha))), ["derecha"])
        self.assertEqual(list(self._errores(self.servicio.validar_condicion,
                                            SolicitudCondicion("inventada", "menor_que", "30"))), ["derecha"])
        self.assertEqual(list(self._errores(self.servicio.validar_condicion,
                                            SolicitudCondicion("rsi_14", "inventado", "30"))), ["derecha"])


class PruebasGuardar(_Base):
    def test_guardar_estrategia_y_su_nombre(self):
        e = self.servicio.guardar_estrategia(ANA, "  Mi cruce ", _reglas_texto())
        self.assertEqual((e.nombre, e.id_usuario, e.reglas), ("Mi cruce", 2, PLANTILLAS["cruce_medias"].reglas))
        self.assertEqual(list(self._errores(self.servicio.guardar_estrategia, ANA, "Mi cruce", _reglas_texto())),
                         ["nombre"])
        self.assertEqual(list(self._errores(self.servicio.guardar_estrategia, ANA, "", _reglas_texto())), ["nombre"])

    def test_no_guarda_una_estrategia_con_reglas_incorrectas(self):
        errores = self._errores(self.servicio.guardar_estrategia, ANA, "", _con(_reglas_texto(), entrada=()))
        self.assertEqual(sorted(errores), ["entrada", "nombre"])
        self.assertEqual(self.repo.estrategias, [])

    def test_guardar_una_prueba_y_volver_a_abrirla(self):
        r = self.servicio.ejecutar(ANA, _solicitud())
        id_backtest = self.servicio.guardar_resultado(ANA, "Prueba 1", r)
        self.assertEqual(self.servicio.abrir(ANA, id_backtest), r)

    def test_solo_se_conservan_las_ultimas_pruebas(self):
        r = self.servicio.ejecutar(ANA, _solicitud())
        for i in range(MAXIMO_PRUEBAS + 3):
            self.servicio.guardar_resultado(ANA, "Prueba %d" % i, r)
        self.assertEqual(len(self.repo.pruebas), MAXIMO_PRUEBAS)

    def test_abrir_o_borrar_lo_de_otro_usuario_o_inexistente(self):
        r = self.servicio.ejecutar(ANA, _solicitud())
        id_backtest = self.servicio.guardar_resultado(ANA, "Mía", r)
        otra = Usuario("Otra", "o@x.com", "h", id_usuario=7)
        for llamada in (lambda: self.servicio.abrir(otra, id_backtest), lambda: self.servicio.abrir(ANA, 99),
                        lambda: self.servicio.borrar_prueba(otra, id_backtest),
                        lambda: self.servicio.borrar_estrategia(ANA, 99)):
            with self.assertRaises(ErrorOperacionInvalida):
                llamada()
        self.servicio.borrar_prueba(ANA, id_backtest)
        self.assertEqual(self.repo.pruebas, {})

    def test_una_prueba_guardada_danada_no_rompe_la_pantalla(self):
        self.repo.pruebas[50] = (2, "Rota", {"id_activo": 1})
        with self.assertRaises(ErrorOperacionInvalida):
            self.servicio.abrir(ANA, 50)


if __name__ == "__main__":
    unittest.main()
