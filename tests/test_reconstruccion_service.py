"""Pruebas del servicio de Reconstruir patrimonio con repositorios y cliente falsos (sin base ni internet)."""
import unittest
from contextlib import contextmanager
from datetime import timedelta

from simultradia.core.exceptions import ErrorPermisos, ErrorServicioExterno
from simultradia.domain.entities.activo_entity import Activo
from simultradia.domain.entities.usuario_entity import Usuario
from simultradia.domain.enums import RolUsuario, TipoActivo
from simultradia.services.reconstruccion_service import ReconstruccionService
from tests.test_reconstruccion import D, compra, cuenta, flujo_de, foto, fotos_por_minuto, mov, movimiento_de, t, velas_h1


class _Db:
    @contextmanager
    def obtener_conexion(self):
        yield object()


class _Datos:
    """Un solo objeto que hace de todos los repositorios."""
    def __init__(self):
        self.ejecucion = compra(t(20, 9), 1, 1000, 1)
        self.cuenta = cuenta(10000 + flujo_de(self.ejecucion), creada=t(19, 8))        # sin fotos hasta el día 20 a las 09:01
        self.lecturas = 0

    def listar_operables(self, conn):
        self.lecturas += 1
        return [self.cuenta]

    def listar(self, conn, id_cuenta=None):                    # usuarios y fotos
        if id_cuenta is None:
            return [Usuario("Ana", "ana@x.com", "x", RolUsuario.USUARIO, id_usuario=1)]
        return fotos_por_minuto(t(20, 9, 1), t(20, 11, 58), 10000 + flujo_de(self.ejecucion), D(1000))

    def listar_activos(self, conn, solo_activos=True):
        return [Activo("BTC/USDT", "Bitcoin", TipoActivo.CRIPTO, id_activo=7, fuente="Binance")]

    def listar_ejecuciones_de_cuenta(self, conn, id_cuenta):
        return [self.ejecucion]

    def listar_de_cuenta(self, conn, id_cuenta):
        return [mov(t(19, 8), None, 10000), movimiento_de(t(20, 9), 10000, self.ejecucion)]

    def buscar_velas(self, conn, id_activo, intervalo, limite):
        return []


class _Cliente:
    def __init__(self, falla=False):
        self.llamadas = 0
        self.falla = falla

    def obtener_velas(self, ticker, intervalo, desde, hasta=None):
        self.llamadas += 1
        if self.falla:
            raise ErrorServicioExterno("sin internet")
        return velas_h1(t(19), t(20, 12))


class ServicioTest(unittest.TestCase):
    def armar(self, falla=False):
        datos, cliente = _Datos(), _Cliente(falla)
        servicio = ReconstruccionService(_Db(), datos, datos, datos, datos, datos, datos, datos, {"Binance": cliente},
                                         reloj=lambda: t(20, 12))
        self.admin = Usuario("Admin", "admin@x.com", "x", RolUsuario.ADMIN, id_usuario=9)
        return servicio, datos, cliente

    def test_listar_es_rapido_no_toca_internet_y_marca_el_resultado_como_parcial(self):
        servicio, _datos, cliente = self.armar()
        resultado = servicio.listar(self.admin)
        self.assertTrue(resultado.parcial)
        self.assertEqual(cliente.llamadas, 0)
        self.assertEqual([a.email for a in resultado.cuentas], ["ana@x.com"])
        self.assertTrue(resultado.cuentas[0].con_huecos)         # los huecos y el dinero ya salen sin velas

    def test_analizar_baja_las_velas_reutiliza_la_lectura_y_recuerda_lo_bajado(self):
        servicio, datos, cliente = self.armar()
        servicio.listar(self.admin)
        resultado = servicio.analizar(self.admin)
        self.assertFalse(resultado.parcial)
        self.assertEqual(datos.lecturas, 1)                      # no volvió a leer las cuentas
        bajadas = cliente.llamadas
        self.assertGreater(bajadas, 0)
        servicio.analizar(self.admin)                            # «Analizar de nuevo»: nada que bajar otra vez
        self.assertEqual(cliente.llamadas, bajadas)

    def test_si_la_fuente_falla_se_sigue_y_se_avisa(self):
        servicio, _datos, _cliente = self.armar(falla=True)
        resultado = servicio.analizar(self.admin)
        self.assertTrue(resultado.avisos)
        self.assertEqual(len(resultado.cuentas), 1)

    def test_solo_el_administrador(self):
        servicio, _datos, _cliente = self.armar()
        with self.assertRaises(ErrorPermisos):
            servicio.listar(Usuario("Ana", "ana@x.com", "x", RolUsuario.USUARIO, id_usuario=1))


if __name__ == "__main__":
    unittest.main()
