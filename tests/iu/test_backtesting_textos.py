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

    def test_el_veredicto_da_un_titulo_corto_frente_a_la_referencia(self):
        compra_siempre = PLANTILLAS["comprar_mantener"].reglas
        # la estrategia compra una vela DESPUÉS de comprar y mantener (señal al cierre, orden a la apertura siguiente)
        tarde = _resultado([100, 110, 90, 130, 140, 150, 160, 170], compra_siempre)
        titulo, tono, detalle = textos.veredicto(tarde)
        self.assertEqual((titulo, tono), ("Quedó por debajo de la referencia", "aviso"))     # ganó, pero menos: no es rojo
        self.assertIn("comprar y mantener habría ganado más", detalle)
        pierde = _resultado([100, 120, 90, 80, 70, 60, 50, 40], compra_siempre)
        titulo, tono, detalle = textos.veredicto(pierde)
        self.assertEqual((titulo, tono), ("Quedó por debajo de la referencia", "mal"))
        self.assertIn("Perdiste más que comprar y mantener", detalle)
        compra_barato = ReglasEstrategia(GrupoCondiciones("todas", (Condicion("cierre", "menor_que", 60.0),)))
        supera = _resultado([100, 100, 50, 50, 100, 200], compra_barato)
        titulo, tono, detalle = textos.veredicto(supera)
        self.assertEqual((titulo, tono), ("Superó la referencia", "bien"))
        self.assertIn("más que comprar y mantener", detalle)
        igual = _resultado([100] * 8, compra_siempre)
        self.assertEqual(textos.veredicto(igual)[:2], ("Igualó la referencia", "aviso"))
        nunca = _resultado([100, 110, 120], ReglasEstrategia(GrupoCondiciones("todas", (Condicion("cierre", "mayor_que", 1e9),))))
        self.assertEqual(textos.veredicto(nunca)[:2], ("Sin operaciones", "aviso"))

    def test_el_aviso_de_pocas_operaciones(self):
        compra_siempre = PLANTILLAS["comprar_mantener"].reglas
        una = _resultado([100, 110, 90, 130, 140, 150, 160, 170], compra_siempre)
        self.assertEqual(textos.aviso_pocas_operaciones(una),
                         "Con solo 1 operación el resultado no es confiable: puede ser suerte.")
        nunca = _resultado([100, 110, 120], ReglasEstrategia(GrupoCondiciones("todas", (Condicion("cierre", "mayor_que", 1e9),))))
        self.assertIsNone(textos.aviso_pocas_operaciones(nunca))                 # sin operaciones ya lo dice el título

    def test_las_lineas_de_reglas_de_la_cabecera_van_separadas_por_comas(self):
        self.assertEqual(textos.lineas_reglas(PLANTILLAS["cruce_medias"].reglas),
                         ("SMA 20 cruza arriba SMA 50", "SMA 20 cruza abajo SMA 50",
                          "Sin stop-loss · sin take-profit · invierte el 100 % del capital"))
        compra, venta, proteccion = textos.lineas_reglas(PLANTILLAS["rsi_sobreventa"].reglas)
        self.assertEqual(proteccion, "Stop-loss 10 % · sin take-profit · invierte el 100 % del capital")
        compra, venta, _ = textos.lineas_reglas(PLANTILLAS["comprar_mantener"].reglas)
        self.assertEqual((compra, venta), ("Precio es mayor que 0", "Sin condiciones de venta"))
        varias = ReglasEstrategia(GrupoCondiciones("alguna", (Condicion("rsi_14", "menor_que", 30.0),
                                                              Condicion("cierre", "menor_que", "bb_inferior"))))
        self.assertEqual(textos.lineas_reglas(varias)[0],
                         "Alguna: RSI 14 es menor que 30, Precio es menor que Bollinger inferior")

    def test_la_duracion_del_periodo_en_dias_meses_o_anos(self):
        casos = [(date(2026, 1, 1), date(2026, 1, 2), "1 día"), (date(2026, 1, 1), date(2026, 1, 21), "20 días"),
                 (date(2025, 12, 1), date(2026, 1, 1), "1 mes"), (date(2026, 1, 1), date(2026, 9, 1), "8 meses"),
                 (date(2025, 1, 1), date(2026, 1, 1), "1 año"), (date(2023, 12, 1), date(2026, 11, 27), "3 años")]
        for desde, hasta, esperado in casos:
            with self.subTest(esperado=esperado):
                self.assertEqual(textos.duracion_periodo(desde, hasta), esperado)

    def test_los_datos_de_la_cabecera_de_los_resultados(self):
        r = _resultado([100, 110, 120, 130, 140, 150, 160, 170], PLANTILLAS["comprar_mantener"].reglas)
        self.assertEqual(textos.nombre_y_tipo(r), "Bitcoin · Cripto")
        self.assertEqual(textos.rango_periodo(r), "01/01/2026 – 08/01/2026")
        self.assertTrue(textos.detalle_periodo(r).startswith("7 días · 8 velas diarias · capital "))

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
