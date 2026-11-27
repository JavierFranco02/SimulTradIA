"""Pruebas de los textos de Backtesting (Python puro)."""
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D

from simultradia.backtesting.motor import simular
from simultradia.backtesting.resumen import construir_resultado
from simultradia.domain.entities.vela_entity import Vela
from simultradia.domain.enums import MotivoSalida, TipoActivo
from simultradia.domain.reglas.estrategia import PLANTILLAS, Condicion, GrupoCondiciones, ReglasEstrategia
from simultradia.iu.backtesting import textos
from simultradia.services.backtesting_service import SolicitudCondicion, SolicitudReglas

INICIO = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _resultado(precios, reglas, aperturas=None):
    velas = [Vela(INICIO + timedelta(days=i), D(a), D(max(a, c)), D(min(a, c)), D(c), D(1))
             for i, (a, c) in enumerate(zip(aperturas or precios, precios))]
    return construir_resultado(
        id_activo=1, ticker="BTC/USDT", nombre_activo="Bitcoin", moneda="USD", tipo=TipoActivo.CRIPTO,
        desde=date(2026, 1, 1), hasta=date(2026, 1, 1) + timedelta(days=len(precios) - 1), capital_inicial=D(1000),
        comision_pct=D(0), deslizamiento_pct=D(0), reglas=reglas,
        simulacion=simular(velas, 0, reglas, D(1000), D(0), D(0), 1))


class PruebasTextos(unittest.TestCase):
    def test_numeros_con_coma_decimal(self):
        self.assertEqual((textos.numero(30.0), textos.numero(70.5), textos.numero(D("0.10")), textos.numero(D(100))),
                         ("30", "70,5", "0,1", "100"))

    def test_las_reglas_pasan_a_texto_y_el_texto_de_la_plantilla_se_lee_bien(self):
        sr = textos.reglas_a_texto(PLANTILLAS["rsi_sobreventa"].reglas)
        self.assertEqual(sr.entrada, (SolicitudCondicion("rsi_14", "menor_que", "30"),))
        self.assertEqual((sr.stop_loss, sr.take_profit, sr.tamano), ("10", "", "100"))
        cruce = textos.reglas_a_texto(PLANTILLAS["cruce_medias"].reglas)
        self.assertEqual(cruce.entrada[0].derecha, "SMA 50")

    def test_la_descripcion_cuenta_que_hace_la_estrategia(self):
        sr = SolicitudReglas("todas", (SolicitudCondicion("sma_20", "cruza_arriba", "SMA 50"),
                                       SolicitudCondicion("rsi_14", "mayor_que", "40")),
                             "alguna", (SolicitudCondicion("sma_20", "cruza_abajo", "SMA 50"),), "5", "12", "100")
        texto = textos.describir_estrategia("BTC/USDT", sr)
        self.assertIn("Compra BTC/USDT cuando SMA 20 cruza arriba SMA 50 y RSI 14 es mayor que 40.", texto)
        self.assertIn("Vende cuando SMA 20 cruza abajo SMA 50, o si cae 5 % desde la entrada, o si sube 12 %", texto)
        self.assertTrue(texto.endswith("Invierte el 100 % del capital en cada compra."))

    def test_la_descripcion_con_el_formulario_incompleto_no_falla(self):
        texto = textos.describir_estrategia("", SolicitudReglas(entrada=(), tamano=""))
        self.assertIn("Todavía no definiste cuándo comprar.", texto)
        self.assertIn("No vende: mantiene hasta el final del periodo.", texto)
        textos.describir_estrategia("X", SolicitudReglas(entrada=(SolicitudCondicion("", "", " "),)))

    def test_el_veredicto_compara_con_comprar_y_mantener(self):
        # la estrategia compra una vela DESPUÉS de comprar y mantener (señal al cierre, orden a la apertura siguiente)
        tarde = _resultado([100, 110, 90, 130, 140, 150, 160, 170], PLANTILLAS["comprar_mantener"].reglas)
        titulo, tono, detalle = textos.veredicto(tarde)
        self.assertEqual((titulo, tono), ("Perdió contra comprar y mantener.", "aviso"))     # ganó, pero menos: no es rojo
        self.assertIn("Con solo 1 operación el resultado no es confiable", detalle)
        pierde = _resultado([100, 120, 90, 80, 70, 60, 50, 40], PLANTILLAS["comprar_mantener"].reglas)
        self.assertEqual(textos.veredicto(pierde)[:2], ("Dio lo mismo que comprar y mantener.", "aviso") if
                         pierde.rentabilidad_pct == pierde.buy_hold_pct else ("Perdió contra comprar y mantener.", "mal"))
        igual = _resultado([100] * 8, PLANTILLAS["comprar_mantener"].reglas)
        self.assertEqual(textos.veredicto(igual)[:2], ("Dio lo mismo que comprar y mantener.", "aviso"))
        nunca = _resultado([100, 110, 120], ReglasEstrategia(GrupoCondiciones("todas", (Condicion("cierre", "mayor_que", 1e9),))))
        self.assertEqual(textos.veredicto(nunca)[:2], ("No hizo ninguna operación", "aviso"))

    def test_hay_ayuda_para_cada_indicador_y_cada_comparacion(self):
        from simultradia.domain.reglas.estrategia import OPERADORES, SERIES
        self.assertEqual(set(textos.DESCRIPCION_SERIE), set(SERIES))
        self.assertEqual(set(textos.DESCRIPCION_OPERADOR), set(OPERADORES))

    def test_una_condicion_se_lee_como_una_frase(self):
        self.assertEqual(textos.texto_condicion(SolicitudCondicion("sma_20", "cruza_arriba", "SMA 50")),
                         "SMA 20 cruza arriba SMA 50")
        self.assertEqual(textos.texto_condicion(SolicitudCondicion("rsi_14", "menor_que", " 30 ")),
                         "RSI 14 es menor que 30")

    def test_motivos_y_nombre_sugerido(self):
        self.assertEqual([textos.motivo(m) for m in MotivoSalida],
                         ["Señal", "Stop-loss", "Take-profit", "Fin del periodo"])
        r = _resultado([100, 110, 120], PLANTILLAS["comprar_mantener"].reglas)
        self.assertEqual(textos.nombre_sugerido(r), "BTC/USDT · 01/01/2026 – 03/01/2026")

    def test_textos_de_la_tabla_de_estrategias(self):
        r = PLANTILLAS["rsi_sobreventa"].reglas
        self.assertEqual(textos.texto_compra(r), "RSI 14 es menor que 30")
        self.assertEqual(textos.texto_venta(r), "RSI 14 es mayor que 70 o cae 10 %")
        self.assertEqual(textos.texto_venta(PLANTILLAS["comprar_mantener"].reglas), "—")


if __name__ == "__main__":
    unittest.main()
