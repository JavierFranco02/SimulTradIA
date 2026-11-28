"""Pruebas del controlador de Replay, con vista y servicio FALSOS."""
import unittest
from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace
from unittest import mock

from simultradia.core.exceptions import DatosInvalidos, ErrorOperacionInvalida
from simultradia.core.session import Session
from simultradia.domain.entities.usuario_entity import Usuario
from simultradia.domain.enums import IntervaloVela, LadoOrden, TipoOrden
from simultradia.iu.replay.replay_controller import ReplayController
from simultradia.services.operar_service import EstadoOperar, ResultadoOrden, SolicitudOrden
from simultradia.services.replay_service import ResultadoAvance
from tests.fakes import EjecutorDiferido, ServicioGenerico, VistaPanelFalsa, en_el_acto

_HILO = "simultradia.iu.base.panel_controller.ejecutar_en_hilo"
_RESULTADO = SimpleNamespace(sesion=SimpleNamespace(id_sesion=1))      # lo que entrega terminar()


class _VistaReplay(VistaPanelFalsa):
    def __init__(self, hay_posicion=True, pendiente=None, confirma_orden=True, pausar=True, lado=LadoOrden.COMPRA):
        super().__init__(confirma=True)
        self._hay_posicion, self._pendiente, self._confirma_orden = hay_posicion, pendiente, confirma_orden
        self._pausar, self._lado = pausar, lado
        self.ocupado = False

    def solicitud(self): return SolicitudOrden(self._lado, TipoOrden.MERCADO, "0,5")
    def velocidad(self): return 500, 2
    def pausar_en_eventos(self): return self._pausar
    def hay_posicion_elegida(self): return self._hay_posicion
    def orden_pendiente_elegida(self): return self._pendiente
    def confirmar_orden(self): return self._confirma_orden
    def establecer_avanzando(self, avanzando): self.eventos.append(("avanzando", avanzando))
    def establecer_reproduciendo(self, reproduciendo): self.eventos.append(("reproduciendo", reproduciendo))
    def mostrar_sin_sesion(self): self.eventos.append(("sin_sesion", ()))
    def mostrar_estado(self, estado): self.eventos.append(("estado", estado))
    def mostrar_eventos(self, eventos): self.eventos.append(("eventos", list(eventos)))
    def limpiar_eventos(self): self.eventos.append(("limpiar_eventos", ()))
    def abrir_nueva_sesion(self, opciones): self.eventos.append(("nueva_sesion", opciones))
    def establecer_ocupado_dialogo(self, ocupado): self.eventos.append(("ocupado_dialogo", ocupado))
    def mostrar_errores_dialogo(self, errores): self.eventos.append(("errores_dialogo", dict(errores)))
    def limpiar_errores_dialogo(self): self.eventos.append(("limpiar_errores_dialogo", ()))
    def cerrar_dialogo(self): self.eventos.append(("cerrar_dialogo", ()))
    def mostrar_detalle(self, resultado): self.eventos.append(("detalle", resultado))
    def mostrar_historial(self, sesiones, elegir=None): self.eventos.append(("historial", (list(sesiones or []), elegir)))
    def establecer_cantidad(self, cantidad): self.eventos.append(("cantidad", cantidad))
    def mostrar_estimacion(self, estimacion): self.eventos.append(("estimacion", estimacion))
    def mostrar_error_estimacion(self, texto): self.eventos.append(("error_estimacion", texto))
    def mostrar_ejecucion(self, ejecucion): self.eventos.append(("ejecucion", ejecucion))
    def mostrar_pendiente(self, orden): self.eventos.append(("pendiente", orden))

    def nombres(self): return [nombre for nombre, _ in self.eventos]


def _estado(al_final=False, posicion=None):
    resumen = SimpleNamespace(posicion=posicion)
    return SimpleNamespace(al_final=al_final, operar=EstadoOperar(resumen, [], [], [], D("10000")))


class PruebasReplayController(unittest.TestCase):
    def setUp(self):
        parche = mock.patch(_HILO, en_el_acto)
        parche.start()
        self.addCleanup(parche.stop)
        self.session = Session()
        self.session.iniciar(Usuario("Ana", "a@x.com", "h", id_usuario=2))

    def armar(self, vista=None, **respuestas):
        self.vista = vista or _VistaReplay()
        self.servicio = ServicioGenerico(**respuestas)
        self.controlador = ReplayController(self.vista, self.servicio, self.session)
        return self.controlador

    # ------------------------------------------------------------------ cargar
    def test_cargar_sin_sesion_muestra_el_historial_y_no_abre_la_ventana_de_nueva_sesion(self):
        self.armar(obtener_estado=None, listar_opciones=["OPCIONES"]).cargar()
        self.assertEqual(self.vista.nombres(), ["sin_sesion", "historial"])

    def test_la_ventana_de_nueva_sesion_se_abre_al_pulsar_el_boton(self):
        controlador = self.armar(obtener_estado=None, listar_opciones=["OPCIONES"])
        controlador.cargar()
        controlador.nueva_sesion()
        self.assertEqual(self.vista.ultimo("nueva_sesion"), ["OPCIONES"])

    def test_sin_sesion_muestra_el_historial(self):
        self.armar(obtener_estado=None, listar_opciones=[], listar_historial=["S1", "S2"]).cargar()
        self.assertEqual(self.vista.ultimo("historial"), (["S1", "S2"], None))

    def test_elegir_una_sesion_muestra_su_resultado_al_lado(self):
        controlador = self.armar(obtener_estado=None, listar_opciones=[], detalle="RESULTADO")
        controlador.elegir_sesion("7")
        self.assertIn(("detalle", self.session.usuario, 7), self.servicio.llamadas)
        self.assertEqual(self.vista.ultimo("detalle"), "RESULTADO")
        controlador.elegir_sesion(None)                                 # sin fila elegida el panel se vacía
        self.assertIsNone(self.vista.ultimo("detalle"))

    def test_un_detalle_que_llega_tarde_se_descarta(self):
        diferido = EjecutorDiferido()
        with mock.patch(_HILO, diferido):
            controlador = self.armar(obtener_estado=None, detalle="RESULTADO")
            controlador.elegir_sesion("7")
            controlador.elegir_sesion("8")
            diferido.terminar_todo()
        self.assertEqual([e for e in self.vista.eventos if e[0] == "detalle"], [("detalle", "RESULTADO")])

    def test_eliminar_pide_confirmacion_y_refresca_el_historial(self):
        controlador = self.armar(vista=_VistaReplay(), obtener_estado=None, listar_historial=[])
        self.vista.confirmar = lambda mensaje: False
        controlador.eliminar_sesion("7")
        self.assertNotIn("eliminar_sesion", [llamada[0] for llamada in self.servicio.llamadas])
        self.vista.confirmar = lambda mensaje: True
        controlador.eliminar_sesion("7")
        self.assertIn(("eliminar_sesion", self.session.usuario, 7), self.servicio.llamadas)
        self.assertIn("historial", self.vista.nombres())

    def test_al_terminar_vuelve_al_historial_con_la_sesion_terminada_elegida(self):
        resultado = SimpleNamespace(sesion=SimpleNamespace(id_sesion=9))
        c = self.armar(obtener_estado=_estado(), terminar=resultado, listar_historial=["S9"])
        c.cargar()
        self.servicio._respuestas["obtener_estado"] = None          # ya no hay sesión en curso
        c.terminar()
        self.assertEqual(self.vista.ultimo("historial"), (["S9"], "9"))
        c._pedir_estado()                                           # otra recarga: ya no fuerza ninguna elegida
        self.assertEqual(self.vista.ultimo("historial"), (["S9"], None))

    def test_cargar_con_sesion_muestra_el_estado(self):
        estado = _estado()
        self.armar(obtener_estado=estado).cargar()
        self.assertEqual(self.vista.ultimo("estado"), estado)
        self.assertNotIn("nueva_sesion", self.vista.nombres())

    def test_en_el_final_no_se_puede_reproducir(self):
        controlador = self.armar(obtener_estado=_estado(al_final=True))
        controlador.cargar()
        controlador.alternar_reproduccion()
        self.assertNotIn(("reproduciendo", True), self.vista.eventos)

    # ------------------------------------------------------------- nueva sesión
    def test_comenzar_crea_cierra_la_ventana_y_pide_el_estado(self):
        c = self.armar(crear_sesion="SESION", obtener_estado=_estado())
        c.comenzar(1, IntervaloVela.H1, date(2026, 10, 1), date(2026, 10, 5), "1000")
        self.assertEqual(self.servicio.llamadas[0][0], "crear_sesion")
        self.assertIn("cerrar_dialogo", self.vista.nombres())
        self.assertIn("estado", self.vista.nombres())

    def test_errores_de_campo_salen_en_la_ventana(self):
        c = self.armar(crear_sesion=DatosInvalidos({"capital": "mal"}))
        c.comenzar(1, IntervaloVela.H1, date(2026, 10, 1), date(2026, 10, 5), "x")
        self.assertEqual(self.vista.ultimo("errores_dialogo"), {"capital": "mal"})
        self.assertEqual(self.vista.eventos[-2:], [("ocupado_dialogo", False), ("errores_dialogo", {"capital": "mal"})])

    def test_otro_error_sale_como_aviso(self):
        c = self.armar(crear_sesion=ErrorOperacionInvalida("Ya tienes una sesión"))
        c.comenzar(1, IntervaloVela.H1, date(2026, 10, 1), date(2026, 10, 5), "1000")
        self.assertEqual(self.vista.error, "Ya tienes una sesión")

    def test_varios_clics_en_comenzar_piden_una_sola_sesion(self):
        ejecutor = EjecutorDiferido()
        with mock.patch(_HILO, ejecutor):
            c = self.armar(crear_sesion="SESION", obtener_estado=_estado())
            for _ in range(3):
                c.comenzar(1, IntervaloVela.H1, date(2026, 10, 1), date(2026, 10, 5), "1000")
            ejecutor.terminar_todo()
        self.assertEqual([l[0] for l in self.servicio.llamadas].count("crear_sesion"), 1)

    def test_tras_un_error_se_puede_volver_a_comenzar(self):
        c = self.armar(crear_sesion=DatosInvalidos({"capital": "mal"}))
        for _ in range(2):
            c.comenzar(1, IntervaloVela.H1, date(2026, 10, 1), date(2026, 10, 5), "x")
        self.assertEqual([l[0] for l in self.servicio.llamadas].count("crear_sesion"), 2)

    # ------------------------------------------------------------- reproducción
    def test_avanzar_a_mano_pide_el_avance_y_refresca(self):
        c = self.armar(obtener_estado=_estado(), avanzar=ResultadoAvance(1))
        c.cargar()
        c.avanzar(10)
        avance = next(l for l in self.servicio.llamadas if l[0] == "avanzar")
        self.assertEqual(avance[2], 10)
        self.assertEqual(self.vista.nombres().count("estado"), 2)

    def test_reproducir_avanza_y_programa_el_siguiente(self):
        c = self.armar(obtener_estado=_estado(), avanzar=ResultadoAvance(2))
        c.cargar()
        c.alternar_reproduccion()
        self.assertIn(("reproduciendo", True), self.vista.eventos)
        self.assertEqual(self.vista.programadas[-1][0], 500)      # la velocidad elegida
        self.vista.programadas[-1][1]()                           # llega el siguiente ciclo
        self.assertEqual([l[0] for l in self.servicio.llamadas].count("avanzar"), 2)

    def test_pausar_detiene_los_ciclos(self):
        c = self.armar(obtener_estado=_estado(), avanzar=ResultadoAvance(2))
        c.cargar()
        c.alternar_reproduccion()
        c.alternar_reproduccion()
        self.assertEqual(self.vista.eventos.count(("reproduciendo", False)), 1)
        antes = len(self.servicio.llamadas)
        self.vista.programadas[-1][1]()
        self.assertEqual(len(self.servicio.llamadas), antes)

    def test_se_pausa_cuando_una_orden_se_ejecuta_si_asi_se_pidio(self):
        c = self.armar(_VistaReplay(pausar=True), obtener_estado=_estado(),
                       avanzar=ResultadoAvance(1, ["Se ejecutó tu orden límite"]))
        c.cargar()
        c.alternar_reproduccion()
        self.assertEqual(self.vista.ultimo("eventos"), ["Se ejecutó tu orden límite"])
        self.assertIn(("reproduciendo", False), self.vista.eventos)

    def test_sigue_si_no_se_pidio_pausar(self):
        c = self.armar(_VistaReplay(pausar=False), obtener_estado=_estado(),
                       avanzar=ResultadoAvance(1, ["Stop-loss"]))
        c.cargar()
        c.alternar_reproduccion()
        self.assertNotIn(("reproduciendo", False), self.vista.eventos)

    def test_se_pausa_al_llegar_al_final(self):
        c = self.armar(obtener_estado=_estado(), avanzar=ResultadoAvance(1, [], True))
        c.cargar()
        c.alternar_reproduccion()
        self.assertIn(("reproduciendo", False), self.vista.eventos)

    def test_un_error_al_avanzar_pausa_y_avisa(self):
        c = self.armar(obtener_estado=_estado(), avanzar=ErrorOperacionInvalida("sin velas"))
        c.cargar()
        c.alternar_reproduccion()
        self.assertEqual(self.vista.error, "sin velas")
        self.assertIn(("reproduciendo", False), self.vista.eventos)

    # ------------------------------------------------------------------- operar
    def test_enviar_estima_confirma_y_envia(self):
        c = self.armar(obtener_estado=_estado(), estimar="EST", enviar=ResultadoOrden(ejecucion="EJEC"))
        c.cargar()
        c.enviar()
        self.assertEqual(self.vista.ultimo("ejecucion"), "EJEC")
        self.assertIn("estado", self.vista.nombres())

    def test_enviar_no_envia_si_la_estimacion_falla_o_no_se_confirma(self):
        c = self.armar(obtener_estado=_estado(), estimar=ErrorOperacionInvalida("Saldo insuficiente"))
        c.cargar()
        c.enviar()
        self.assertEqual(self.vista.error, "Saldo insuficiente")
        self.assertNotIn("enviar", [l[0] for l in self.servicio.llamadas])
        c = self.armar(_VistaReplay(confirma_orden=False), obtener_estado=_estado(), estimar="EST")
        c.cargar()
        c.enviar()
        self.assertNotIn("enviar", [l[0] for l in self.servicio.llamadas])

    def test_enviar_sin_datos_avisa(self):
        self.armar(obtener_estado=None).enviar()
        self.assertIn("Todavía no hay datos", self.vista.error)

    def test_cerrar_posicion_y_cancelar_orden(self):
        c = self.armar(_VistaReplay(pendiente=7), obtener_estado=_estado(), vender_todo="EJEC",
                       cancelar_orden=None)
        c.cargar()
        c.cerrar_posicion()
        self.assertEqual(self.vista.ultimo("ejecucion"), "EJEC")
        c.cancelar_orden()
        self.assertEqual(self.vista.exito, "Orden cancelada.")

    def test_guardar_proteccion_cierra_la_ventana(self):
        c = self.armar(obtener_estado=_estado(), editar_proteccion=None)
        c.cargar()
        c.guardar_proteccion("90", "120")
        self.assertIn("cerrar_dialogo", self.vista.nombres())
        self.assertEqual(self.vista.exito, "Stop-loss y take-profit guardados.")

    def test_proteccion_invalida_se_muestra_bajo_su_campo(self):
        c = self.armar(obtener_estado=_estado(), editar_proteccion=DatosInvalidos({"stop_loss": "alto"}))
        c.cargar()
        c.guardar_proteccion("500", "")
        self.assertEqual(self.vista.ultimo("errores_dialogo"), {"stop_loss": "alto"})

    def test_cambiar_a_vender_propone_la_posicion_entera(self):
        posicion = SimpleNamespace(cantidad=D("3"))
        c = self.armar(_VistaReplay(lado=LadoOrden.VENTA), obtener_estado=_estado(posicion=posicion))
        c.cargar()
        c.cambiar_lado()
        self.assertEqual(self.vista.ultimo("cantidad"), D("3"))

    # ------------------------------------------------------------------ terminar
    def test_terminar_pide_confirmacion_pausa_y_muestra_el_resultado(self):
        c = self.armar(obtener_estado=_estado(), terminar=_RESULTADO, avanzar=ResultadoAvance(1))
        c.cargar()
        c.alternar_reproduccion()
        c.terminar()
        self.assertIn(("terminar", self.session.usuario), self.servicio.llamadas)
        self.assertIn(("reproduciendo", False), self.vista.eventos)

    def test_terminar_cancelado_no_hace_nada(self):
        vista = _VistaReplay()
        vista._confirma = False
        c = self.armar(vista, obtener_estado=_estado(), terminar=_RESULTADO)
        c.cargar()
        c.terminar()
        self.assertNotIn("terminar", [l[0] for l in self.servicio.llamadas])

    def test_si_la_pantalla_ya_no_esta_viva_no_se_toca(self):
        vista = _VistaReplay()
        vista.viva = False
        self.armar(vista, obtener_estado=_estado()).cargar()
        self.assertEqual(vista.nombres(), [])


if __name__ == "__main__":
    unittest.main()
