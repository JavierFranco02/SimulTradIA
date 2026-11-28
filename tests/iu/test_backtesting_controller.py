"""Pruebas del controlador de Backtesting, con vista y servicios FALSOS."""
import unittest
from unittest import mock

from simultradia.core.exceptions import DatosInvalidos, ErrorOperacionInvalida
from simultradia.core.session import Session
from simultradia.domain.entities.cotizacion_entity import PanelMercado
from simultradia.domain.entities.estrategia_entity import Estrategia
from simultradia.domain.entities.usuario_entity import Usuario
from simultradia.domain.reglas.estrategia import PLANTILLAS
from simultradia.iu.backtesting.backtesting_controller import BacktestingController
from simultradia.iu.backtesting.textos import reglas_a_texto
from simultradia.services.backtesting_service import EstadoBacktesting, SolicitudBacktest, SolicitudCondicion
from tests.fakes import EjecutorDiferido, ServicioGenerico, en_el_acto

_HILO = "simultradia.iu.base.panel_controller.ejecutar_en_hilo"
_REGLAS = PLANTILLAS["rsi_sobreventa"].reglas
COND_OK = SolicitudCondicion("sma_50", "mayor_que", "SMA 50")


class _Vista:
    def __init__(self, prueba=None, estrategia=None, confirma=True):
        self.viva, self._ocupado, self._prueba, self._estrategia, self._confirma = True, False, prueba, estrategia, confirma
        self.acciones, self.eventos, self.errores, self.exitos = {}, [], [], []

    ocupado = property(lambda self: self._ocupado)

    def esta_viva(self): return self.viva
    def vincular_acciones(self, **acciones): self.acciones = acciones
    def solicitud(self): return SolicitudBacktest(1, "01/01/2023", "01/01/2026", "10000", "0,1", "0", reglas_a_texto(_REGLAS))
    def prueba_elegida(self): return self._prueba
    def estrategia_elegida(self): return self._estrategia
    def confirmar(self, mensaje): return self._confirma
    def mostrar_error(self, texto): self.errores.append(texto)
    def mostrar_exito(self, texto): self.exitos.append(texto)
    def establecer_ocupado(self, ocupado):
        self._ocupado = ocupado
        self.eventos.append(("ocupado", ocupado))
    def establecer_activos(self, items): self.eventos.append(("activos", items))
    def establecer_plantillas(self, estrategias): self.eventos.append(("plantillas", estrategias))
    def establecer_plantilla(self, clave): self.eventos.append(("plantilla", clave))
    def establecer_reglas(self, reglas): self.eventos.append(("reglas", reglas))
    def cargar_prueba(self, resultado): self.eventos.append(("cargar_prueba", resultado))
    def mostrar_resultado(self, resultado): self.eventos.append(("resultado", resultado))
    def mostrar_pruebas(self, pruebas): self.eventos.append(("pruebas", pruebas))
    def mostrar_estrategias(self, estrategias): self.eventos.append(("estrategias", estrategias))
    def ir_a(self, pestana): self.eventos.append(("ir_a", pestana))
    def mostrar_errores_dialogo(self, errores): self.eventos.append(("errores_dialogo", dict(errores)))
    def limpiar_errores_dialogo(self): self.eventos.append(("limpiar_errores_dialogo",))
    def cerrar_dialogo(self): self.eventos.append(("cerrar_dialogo",))
    def agregar_condicion(self, grupo, condicion): self.eventos.append(("condicion", grupo, condicion))

    def ultimo(self, nombre):
        coincidencias = [e for e in self.eventos if e[0] == nombre]
        return coincidencias[-1][1:] if coincidencias else None

    def cuantos(self, nombre):
        return len([e for e in self.eventos if e[0] == nombre])


def _estado(estrategias=()):
    return EstadoBacktesting(["P1"], list(estrategias))


class PruebasBacktestingController(unittest.TestCase):
    def setUp(self):
        parche = mock.patch(_HILO, en_el_acto)
        parche.start()
        self.addCleanup(parche.stop)
        self.session = Session()
        self.ana = Usuario("Ana", "a@x.com", "h", id_usuario=2)
        self.session.iniciar(self.ana)

    def _crear(self, vista=None, estrategias=(), **respuestas):
        vista = vista or _Vista()
        base = dict(obtener_estado=_estado(estrategias), ejecutar="RESULTADO", validar_condicion=COND_OK, guardar_estrategia="E", guardar_resultado=7,
                    abrir="ABIERTO", borrar_prueba=None, borrar_estrategia=None)
        base.update(respuestas)
        servicio = ServicioGenerico(**base)
        mercado = ServicioGenerico(obtener_panel=PanelMercado(items=["A"]))
        controlador = BacktestingController(vista, servicio, mercado, self.session)
        return vista, servicio, controlador

    def _llamadas(self, servicio):
        return [c[0] for c in servicio.llamadas]

    # ------------------------------------------------------------------ carga
    def test_cargar_llena_la_pantalla_y_empieza_con_la_plantilla_cruce_de_medias(self):
        vista, servicio, controlador = self._crear()
        controlador.cargar()
        self.assertEqual(vista.ultimo("activos"), (["A"],))
        self.assertEqual(vista.ultimo("pruebas"), (["P1"],))
        self.assertEqual(vista.ultimo("plantilla"), ("plantilla:cruce_medias",))
        self.assertEqual(vista.ultimo("reglas"), (PLANTILLAS["cruce_medias"].reglas,))
        self.assertEqual(servicio.llamadas[0], ("obtener_estado", self.ana))

    def test_recargar_no_pisa_lo_que_el_usuario_ya_escribio(self):
        vista, _, controlador = self._crear()
        controlador.cargar()
        controlador.cargar()
        self.assertEqual(vista.cuantos("reglas"), 1)                  # la plantilla inicial solo la primera vez

    # ------------------------------------------------------------- plantillas
    def test_elegir_una_plantilla_o_una_estrategia_guardada_escribe_sus_reglas(self):
        mia = Estrategia(2, "Mía", _REGLAS, id_estrategia=5)
        vista, servicio, controlador = self._crear(estrategias=[mia])
        controlador.cargar()
        servicio.llamadas.clear()
        vista.acciones["al_elegir_plantilla"]("plantilla:macd")
        self.assertEqual(vista.ultimo("reglas"), (PLANTILLAS["macd"].reglas,))
        vista.acciones["al_elegir_plantilla"]("estrategia:5")
        self.assertEqual(vista.ultimo("reglas"), (_REGLAS,))
        n = vista.cuantos("reglas")
        for clave in ("plantilla:inventada", "estrategia:99", "estrategia:x", "sin_dos_puntos"):
            vista.acciones["al_elegir_plantilla"](clave)
        self.assertEqual((vista.cuantos("reglas"), servicio.llamadas), (n, []))

    # ---------------------------------------------------------------- ejecutar
    def test_ejecutar_simula_muestra_el_resultado_y_pasa_a_la_pestana(self):
        vista, servicio, _ = self._crear()
        vista.acciones["al_ejecutar"]()
        self.assertEqual(servicio.llamadas[0][:2], ("ejecutar", self.ana))
        self.assertIsInstance(servicio.llamadas[0][2], SolicitudBacktest)
        # el resultado sale en el mismo panel: no se cambia de pestaña
        self.assertEqual([e for e in vista.eventos if e[0] in ("ocupado", "resultado", "ir_a")],
                         [("ocupado", True), ("ocupado", False), ("resultado", "RESULTADO")])

    def test_un_error_de_validacion_libera_el_boton_y_se_muestra(self):
        vista, _, _ = self._crear(ejecutar=DatosInvalidos({"capital": "Capital mal.", "desde": "Fecha mal."}))
        vista.acciones["al_ejecutar"]()
        self.assertFalse(vista.ocupado)
        self.assertEqual(vista.errores, ["Capital mal. Fecha mal."])
        self.assertEqual(vista.cuantos("resultado"), 0)

    def test_otro_error_tambien_se_muestra_y_libera_el_boton(self):
        vista, _, _ = self._crear(ejecutar=ErrorOperacionInvalida("Hay muy pocas velas."))
        vista.acciones["al_ejecutar"]()
        self.assertEqual((vista.errores, vista.ocupado), (["Hay muy pocas velas."], False))

    def test_ignora_pulsaciones_mientras_hay_una_simulacion_en_curso(self):
        vista, servicio, _ = self._crear()
        vista._ocupado = True
        vista.acciones["al_ejecutar"]()
        self.assertEqual(servicio.llamadas, [])

    def test_si_sale_de_la_pantalla_el_resultado_se_descarta(self):
        vista, _, _ = self._crear()
        ejecutor = EjecutorDiferido()
        with mock.patch(_HILO, ejecutor):
            vista.acciones["al_ejecutar"]()
            vista.viva = False
            ejecutor.terminar_todo()
        self.assertEqual(vista.cuantos("resultado"), 0)

    # ------------------------------------------------------------- condiciones
    def test_una_condicion_valida_cierra_la_ventana_y_pasa_a_la_tabla_de_su_grupo(self):
        vista, servicio, _ = self._crear()
        entrante = SolicitudCondicion("sma_50", "mayor_que", "sma 50")
        vista.acciones["al_agregar_condicion"]("salida", entrante)
        self.assertEqual(servicio.llamadas, [("validar_condicion", entrante)])
        self.assertEqual(vista.ultimo("condicion"), ("salida", COND_OK))               # ya escrita como se mostrará
        self.assertEqual(vista.cuantos("cerrar_dialogo"), 1)
        self.assertEqual(vista.cuantos("errores_dialogo"), 0)

    def test_una_condicion_incorrecta_deja_la_ventana_abierta_con_el_error(self):
        vista, _, _ = self._crear(validar_condicion=DatosInvalidos({"derecha": "Escribe un número."}))
        vista.acciones["al_agregar_condicion"]("entrada", SolicitudCondicion("rsi_14", "menor_que", "mucho"))
        self.assertEqual(vista.ultimo("errores_dialogo"), ({"derecha": "Escribe un número."},))
        self.assertEqual((vista.cuantos("condicion"), vista.cuantos("cerrar_dialogo")), (0, 0))

    # ---------------------------------------------------------------- guardar
    def test_guardar_estrategia_cierra_la_ventana_avisa_y_refresca(self):
        vista, servicio, _ = self._crear()
        vista.acciones["al_guardar_estrategia"]("Mi cruce")
        self.assertEqual(servicio.llamadas[0], ("guardar_estrategia", self.ana, "Mi cruce", vista.solicitud().reglas))
        self.assertEqual(vista.cuantos("cerrar_dialogo"), 1)
        self.assertIn("Estrategia guardada", vista.exitos[0])
        self.assertEqual(self._llamadas(servicio)[-1], "obtener_estado")

    def test_un_nombre_incorrecto_va_a_la_ventana_y_no_la_cierra(self):
        vista, _, _ = self._crear(guardar_estrategia=DatosInvalidos({"nombre": "Ya existe."}))
        vista.acciones["al_guardar_estrategia"]("Repetida")
        self.assertEqual(vista.ultimo("errores_dialogo"), ({"nombre": "Ya existe."},))
        self.assertEqual((vista.cuantos("cerrar_dialogo"), vista.errores, vista.exitos), (0, [], []))

    def test_guardar_resultado_guarda_el_ultimo_resultado_mostrado(self):
        vista, servicio, _ = self._crear()
        vista.acciones["al_guardar_resultado"]("Sin resultado")
        self.assertEqual(servicio.llamadas, [])                        # todavía no hay nada que guardar
        vista.acciones["al_ejecutar"]()
        servicio.llamadas.clear()
        vista.acciones["al_guardar_resultado"]("Prueba 1")
        self.assertEqual(servicio.llamadas[0], ("guardar_resultado", self.ana, "Prueba 1", "RESULTADO"))
        self.assertIn("Resultado guardado", vista.exitos[0])
        self.assertEqual(self._llamadas(servicio)[-1], "obtener_estado")

    # ------------------------------------------------------------ mis pruebas
    def test_ver_una_prueba_guardada_rellena_el_formulario_y_muestra_el_resultado(self):
        vista, servicio, _ = self._crear(_Vista(prueba=3))
        vista.acciones["al_ver_prueba"]()
        self.assertEqual(servicio.llamadas[0], ("abrir", self.ana, 3))
        self.assertEqual([e[0] for e in vista.eventos], ["cargar_prueba", "resultado", "ir_a"])
        self.assertEqual(vista.ultimo("ir_a"), ("nueva",))

    def test_sin_nada_elegido_no_hace_nada(self):
        vista, servicio, _ = self._crear()
        for accion in ("al_ver_prueba", "al_borrar_prueba", "al_usar_estrategia", "al_borrar_estrategia"):
            vista.acciones[accion]()
        self.assertEqual(servicio.llamadas, [])

    def test_borrar_pide_confirmacion_y_refresca(self):
        vista, servicio, _ = self._crear(_Vista(prueba=3, estrategia=5, confirma=False))
        vista.acciones["al_borrar_prueba"]()
        vista.acciones["al_borrar_estrategia"]()
        self.assertEqual(servicio.llamadas, [])
        vista._confirma = True
        vista.acciones["al_borrar_prueba"]()
        self.assertEqual(servicio.llamadas[:2], [("borrar_prueba", self.ana, 3), ("obtener_estado", self.ana)])
        vista.acciones["al_borrar_estrategia"]()
        self.assertIn(("borrar_estrategia", self.ana, 5), servicio.llamadas)

    def test_usar_una_estrategia_guardada_escribe_sus_reglas_y_vuelve_a_nueva_prueba(self):
        mia = Estrategia(2, "Mía", _REGLAS, id_estrategia=5)
        vista, _, controlador = self._crear(_Vista(estrategia=5), estrategias=[mia])
        controlador.cargar()
        vista.acciones["al_usar_estrategia"]()
        self.assertEqual(vista.ultimo("plantilla"), ("estrategia:5",))
        self.assertEqual(vista.ultimo("reglas"), (_REGLAS,))
        self.assertEqual(vista.ultimo("ir_a"), ("nueva",))

    def test_un_fallo_al_abrir_se_muestra(self):
        vista, _, _ = self._crear(_Vista(prueba=3), abrir=ErrorOperacionInvalida("Esa prueba no existe."))
        vista.acciones["al_ver_prueba"]()
        self.assertEqual(vista.errores, ["Esa prueba no existe."])


if __name__ == "__main__":
    unittest.main()
