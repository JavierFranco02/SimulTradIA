"""Inicio del administrador: «¿está todo funcionando?».

Cuatro indicadores arriba (worker, fuentes de datos, modelo de IA, usuarios); debajo, las fuentes con su ritmo, si el
modelo sigue rindiendo en vivo como en la prueba, los activos con problemas, el almacenamiento y el uso del
simulador (solo totales: el administrador nunca ve datos de una persona). Cada tarjeta enlaza con la pantalla donde
se arregla. Lo que no es normal sale en naranja; si no hay problemas, la tabla lo dice.

Vista pasiva: InicioAdminController le entrega el resumen. Todo va en un `ScrollFrame`.
"""
from typing import Callable, Dict, List, Optional, Tuple

import ttkbootstrap as ttk

from simultradia.domain.entities.resumen_inicio_entity import ResumenInicioAdmin
from simultradia.iu.base.panel_view import PanelView
from simultradia.iu.components import (
    ActionButton, BarList, BarraApilada, Card, DataTable, Medidor, MetricGrid, ScrollFrame)
from simultradia.iu.formato import hace
from simultradia.iu.ia import textos as textos_ia
from simultradia.iu.inicio import textos
from simultradia.iu.styles import ButtonStyle, Colors, Fonts, Palette, Spacing

_COLUMNAS_FUENTES = (
    ("fuente", "Fuente", 140, "w"),
    ("estado", "Estado", 100, "center"),
    ("activos", "Activos", 70, "center"),
    ("ultimo", "Último precio", 110, "center"),
    ("ritmo", "Debería ser", 100, "center"),
)
_COLUMNAS_MODELO = (
    ("medida", "Medida", 220, "w"),
    ("prueba", "En prueba", 90, "e"),
    ("vivo", "En vivo", 90, "e"),
)
_COLUMNAS_PROBLEMAS = (
    ("activo", "Activo", 140, "w"),
    ("fuente", "Fuente", 110, "center"),
    ("problema", "Problema", 260, "w"),
)
_ETIQUETA_FUENTE = {"al_dia": "", "atrasada": "alerta", "sin_datos": "baja", "deshabilitada": ""}
_FILAS_PROBLEMAS = 4
_ANCHO_TEXTO = 230


def _estilo(color: Optional[str]) -> dict:
    return {"bootstyle": color} if color else {"style": "TLabel"}


def _pct(valor: Optional[float]) -> str:
    return "—" if valor is None else textos_ia.pct(valor, 0)


class InicioAdminView(PanelView):
    def __init__(self, parent):
        super().__init__(parent, "Inicio", "Estado del sistema", padding=Spacing.MD)
        self._al_ir_a: Optional[Callable[[str], None]] = None
        self._kpi: Dict[str, Tuple[ttk.Label, ttk.Label, ttk.Label]] = {}
        marco = ScrollFrame(self, ancho=900, padding=Spacing.SM)
        marco.pack(fill="both", expand=True)
        c = marco.cuerpo

        # --- indicadores
        fila = self._fila(c, 4)
        for columna, (clave, titulo) in enumerate((("worker", "Worker"), ("fuentes", "Fuentes de datos"),
                                                   ("modelo", "Modelo de IA"), ("usuarios", "Usuarios"))):
            self._kpi[clave] = self._crear_kpi(fila, columna, titulo)

        # --- fuentes y modelo
        izquierda, derecha = self._tarjetas(c, 2)
        self._encabezado(izquierda, "Fuentes de datos", "Probar y actualizar en Ingesta ▸", "admin_ingesta")
        self._tabla_fuentes = DataTable(izquierda, _COLUMNAS_FUENTES, alto=3)
        self._tabla_fuentes.pack(fill="x")
        self._encabezado(derecha, "¿Sigue sirviendo el modelo?", "Ver modelos ▸", "admin_modelos_ia")
        ttk.Label(derecha, text="Lo medido al entrenar contra lo que pasa en vivo (últimos 90 días)",
                  font=Fonts.SMALL).pack(anchor="w", pady=(0, Spacing.SM))
        self._tabla_modelo = DataTable(derecha, _COLUMNAS_MODELO, alto=3)
        self._sin_modelo = ttk.Label(derecha, text="No hay un modelo de volatilidad activo.", font=Fonts.BODY)
        self._veredicto = ttk.Label(derecha, text="", font=Fonts.BODY, wraplength=420, justify="left")
        self._ciclo = ttk.Label(derecha, text="", font=Fonts.SMALL)
        self._tabla_modelo.pack(fill="x")
        self._veredicto.pack(anchor="w", pady=(Spacing.SM, 0))
        self._ciclo.pack(anchor="w")

        # --- problemas y almacenamiento
        izq_problemas, der_almacen = self._tarjetas(c, 2)
        self._encabezado(izq_problemas, "Activos con problemas", "Ir a Activos ▸", "admin_activos")
        self._tabla_problemas = DataTable(izq_problemas, _COLUMNAS_PROBLEMAS, alto=_FILAS_PROBLEMAS)
        self._sin_problemas = ttk.Label(izq_problemas, text="Todo en orden: ningún activo tiene problemas.",
                                        font=Fonts.BODY, bootstyle=Colors.SUCCESS)
        self._tabla_problemas.pack(fill="x")
        ttk.Label(der_almacen, text="Almacenamiento", font=Fonts.VALUE).pack(anchor="w", pady=(0, Spacing.SM))
        self._metricas_almacen = MetricGrid(der_almacen, columnas=2)
        self._metricas_almacen.pack(fill="x")
        ttk.Label(der_almacen, text="VELAS GUARDADAS", font=Fonts.SMALL).pack(anchor="w", pady=(Spacing.SM, Spacing.XS))
        self._barras_velas = BarList(der_almacen, ancho_texto=14, ancho_valor=9)
        self._barras_velas.pack(fill="x")

        # --- uso del simulador (a todo el ancho, en tres columnas)
        uso = Card(c, padding=Spacing.MD)
        uso.pack(fill="x", pady=(Spacing.MD, 0))
        ttk.Label(uso.cuerpo, text="Uso del simulador · últimas 24 h", font=Fonts.VALUE).pack(anchor="w")
        ActionButton(uso.cuerpo, "Ver usuarios ▸", lambda: self._ir("admin_usuarios"),
                     estilo=ButtonStyle.LINK).place(relx=1.0, y=0, anchor="ne")
        cuerpo = ttk.Frame(uso.cuerpo)
        cuerpo.pack(fill="x", pady=(Spacing.SM, 0))
        for columna in (0, 2, 4):
            cuerpo.columnconfigure(columna, weight=1, uniform="uso")
        for columna in (1, 3):
            ttk.Separator(cuerpo, orient="vertical").grid(row=0, column=columna, sticky="ns", padx=Spacing.MD)
        usuarios, ordenes, activos = (ttk.Frame(cuerpo) for _ in range(3))
        usuarios.grid(row=0, column=0, sticky="nsew")
        ordenes.grid(row=0, column=2, sticky="nsew")
        activos.grid(row=0, column=4, sticky="nsew")

        ttk.Label(usuarios, text="USUARIOS QUE ENTRARON", font=Fonts.SMALL).pack(anchor="w")
        self._entraron = ttk.Label(usuarios, text="—", font=Fonts.HEADING)
        self._entraron.pack(anchor="w")
        self._medidor_entraron = Medidor(usuarios)
        self._medidor_entraron.pack(fill="x", pady=(Spacing.XS, Spacing.SM))
        self._sin_entrar = self._linea(usuarios, "Sin entrar hace más de 30 días")
        self._registrados = self._linea(usuarios, "Registrados en 24 h")

        ttk.Label(ordenes, text="ÓRDENES", font=Fonts.SMALL).pack(anchor="w")
        self._ejecutadas = ttk.Label(ordenes, text="—", font=Fonts.HEADING)
        self._ejecutadas.pack(anchor="w")
        self._rechazadas = ttk.Label(ordenes, text="", font=Fonts.SMALL)
        self._rechazadas.pack(anchor="w")
        self._barra_ordenes = BarraApilada(ordenes)
        self._barra_ordenes.pack(fill="x", pady=(Spacing.XS, Spacing.SM))
        self._barras_tipos = BarList(ordenes, ancho_texto=11, ancho_valor=4)
        self._barras_tipos.pack(fill="x")
        self._motivos = ttk.Label(ordenes, text="", font=Fonts.SMALL, bootstyle=Colors.WARNING,
                                  wraplength=_ANCHO_TEXTO, justify="left")
        self._motivos.pack(anchor="w", pady=(Spacing.XS, 0))

        ttk.Label(activos, text="ACTIVOS MÁS OPERADOS", font=Fonts.SMALL).pack(anchor="w", pady=(0, Spacing.XS))
        self._barras_operados = BarList(activos, ancho_texto=11, ancho_valor=4)
        self._barras_operados.pack(fill="x")
        ttk.Separator(activos).pack(fill="x", pady=Spacing.SM)
        self._replays = self._linea(activos, "Sesiones de Replay")
        self._backtests = self._linea(activos, "Backtests guardados")

    def vincular_acciones(self, al_ir_a: Callable[[str], None]) -> None:
        self._al_ir_a = al_ir_a

    # ------------------------------------------------------------- armado
    @staticmethod
    def _fila(padre, columnas: int):
        fila = ttk.Frame(padre)
        fila.pack(fill="x", pady=(0, Spacing.MD))
        for columna in range(columnas):
            fila.columnconfigure(columna, weight=1, uniform="fila")
        return fila

    def _tarjetas(self, padre, cuantas: int) -> List[ttk.Frame]:
        """Una fila de tarjetas del mismo ancho; devuelve el cuerpo de cada una."""
        fila = self._fila(padre, cuantas)
        cuerpos = []
        for columna in range(cuantas):
            tarjeta = Card(fila, padding=Spacing.MD)
            tarjeta.grid(row=0, column=columna, sticky="nsew", padx=(0 if columna == 0 else Spacing.SM, 0))
            cuerpos.append(tarjeta.cuerpo)
        return cuerpos

    def _crear_kpi(self, fila, columna: int, titulo: str):
        tarjeta = Card(fila, padding=Spacing.MD)
        tarjeta.grid(row=0, column=columna, sticky="nsew", padx=(0 if columna == 0 else Spacing.SM, 0))
        ttk.Label(tarjeta.cuerpo, text=titulo.upper(), font=Fonts.SMALL).pack(anchor="w")
        valor = ttk.Label(tarjeta.cuerpo, text="—", font=Fonts.HEADING)
        valor.pack(anchor="w")
        linea1 = ttk.Label(tarjeta.cuerpo, text="", font=Fonts.BODY, wraplength=_ANCHO_TEXTO, justify="left")
        linea1.pack(anchor="w")
        linea2 = ttk.Label(tarjeta.cuerpo, text="", font=Fonts.SMALL, wraplength=_ANCHO_TEXTO, justify="left")
        linea2.pack(anchor="w")
        return valor, linea1, linea2

    def _encabezado(self, padre, titulo: str, enlace: str, seccion: str) -> None:
        fila = ttk.Frame(padre)
        fila.pack(fill="x", pady=(0, Spacing.XS))
        ttk.Label(fila, text=titulo, font=Fonts.VALUE).pack(side="left")
        ActionButton(fila, enlace, lambda: self._ir(seccion), estilo=ButtonStyle.LINK).pack(side="right")

    @staticmethod
    def _linea(padre, texto: str) -> ttk.Label:
        """Una fila «texto … valor»; devuelve la etiqueta del valor."""
        fila = ttk.Frame(padre)
        fila.pack(fill="x", pady=2)
        ttk.Label(fila, text=texto, font=Fonts.BODY).pack(side="left")
        valor = ttk.Label(fila, text="—", font=Fonts.BODY)
        valor.pack(side="right")
        return valor

    # ------------------------------------------- lo que el controlador ordena
    def mostrar_resumen(self, r: ResumenInicioAdmin) -> None:
        self._mostrar_indicadores(r)
        self._mostrar_fuentes(r)
        self._mostrar_modelo(r)
        self._mostrar_problemas(r)
        self._mostrar_almacenamiento(r)
        self._mostrar_uso(r)

    # --------------------------------------------------------------- interno
    def _poner_kpi(self, clave: str, valor: str, color: Optional[str], linea1: str, linea2: str,
                   color2: Optional[str] = None) -> None:
        etiqueta, primera, segunda = self._kpi[clave]
        etiqueta.configure(text=valor, **_estilo(color))
        primera.configure(text=linea1)
        segunda.configure(text=linea2, **_estilo(color2))

    def _mostrar_indicadores(self, r: ResumenInicioAdmin) -> None:
        self.establecer_subtitulo("Estado del sistema · último precio %s" % hace(r.ultima_cotizacion))
        self._poner_kpi(
            "worker", "En marcha" if r.worker_en_marcha else "Detenido",
            Colors.SUCCESS if r.worker_en_marcha else Colors.DANGER,
            "Último precio %s" % hace(r.ultima_cotizacion) if r.ultima_cotizacion else "Aún no llegó ningún precio",
            "Vigila %s y %s con SL/TP · foto del patrimonio %s" % (
                textos.plural(r.ordenes_vigiladas, "orden límite", "órdenes límite"),
                textos.plural(r.posiciones_protegidas, "posición", "posiciones"), hace(r.ultima_foto))
            if r.worker_en_marcha else "Ejecuta «python worker.py»: sin él no hay precios nuevos ni se ejecutan las "
                                       "órdenes límite, los stop-loss ni los take-profit.")
        todas = r.fuentes_habilitadas and r.fuentes_al_dia == r.fuentes_habilitadas
        self._poner_kpi(
            "fuentes", "%d de %d al día" % (r.fuentes_al_dia, r.fuentes_habilitadas),
            Colors.SUCCESS if todas else Colors.WARNING,
            "%d de %d activos con precio" % (r.activos_con_precio, r.activos_habilitados),
            "Velas guardadas: %s" % textos.entero(sum(r.almacenamiento.velas_por_intervalo.values())))
        m = r.modelo
        self._poner_kpi(
            "modelo", ("%s · Activo" % m.version) if m else "Sin modelo activo",
            Colors.SUCCESS if m else Colors.WARNING,
            ("Entrenado %s" % hace(m.entrenado_en)) if m and m.entrenado_en else "Entrénalo en Modelos de IA",
            "Predicciones de hoy: %d de %d" % (r.ciclo.de_hoy, r.activos_habilitados))
        self._poner_kpi(
            "usuarios", str(r.usuarios_total), None,
            "%d activos · %d desactivados" % (r.usuarios_activos, r.usuarios_desactivados),
            "+%d esta semana" % r.usuarios_nuevos, Colors.SUCCESS if r.usuarios_nuevos else None)

    def _mostrar_fuentes(self, r: ResumenInicioAdmin) -> None:
        self._tabla_fuentes.establecer_filas([
            (f.nombre,
             (f.nombre, textos.ESTADO_FUENTE[f.estado], str(f.activos),
              hace(f.ultima_cotizacion), "cada %d s" % f.ritmo_segundos if f.ritmo_segundos else "—"),
             _ETIQUETA_FUENTE[f.estado])
            for f in r.fuentes])

    def _mostrar_modelo(self, r: ResumenInicioAdmin) -> None:
        m = r.modelo
        if m is None:
            self._tabla_modelo.pack_forget()
            self._veredicto.pack_forget()
            self._sin_modelo.pack(anchor="w")
        else:
            self._sin_modelo.pack_forget()
            self._tabla_modelo.pack(fill="x")
            self._veredicto.pack(anchor="w", pady=(Spacing.SM, 0))
            self._tabla_modelo.establecer_filas([
                ("intervalo", ("Real dentro del intervalo", "≈ 80 %", _pct(m.intervalo_vivo)), ""),
                ("nivel", ("Nivel acertado", _pct(m.nivel_prueba), _pct(m.nivel_vivo)), ""),
                ("mejora", ("Menos error que repetir hoy", _pct(m.mejora_prueba), _pct(m.mejora_vivo)), ""),
            ])
            texto, color = {
                "parecido": ("Funciona de forma parecida a la prueba.", Colors.SUCCESS),
                "peor": ("En vivo rinde peor que en la prueba: conviene reentrenarlo.", Colors.WARNING),
                "sin_datos": ("Todavía no hay predicciones evaluadas en vivo.", None),
            }[m.veredicto]
            self._veredicto.configure(text=texto, **_estilo(color))
        c = r.ciclo
        self._ciclo.configure(text="Última predicción %s · %d pendientes · %s evaluadas" % (
            hace(c.ultima_generada_en) if c.ultima_generada_en else "—", c.pendientes, textos.entero(c.evaluadas)))

    def _mostrar_problemas(self, r: ResumenInicioAdmin) -> None:
        if not r.problemas:
            self._tabla_problemas.pack_forget()
            self._sin_problemas.pack(anchor="w", pady=Spacing.SM)
            return
        self._sin_problemas.pack_forget()
        self._tabla_problemas.pack(fill="x")
        self._tabla_problemas.establecer_filas([
            (str(i), ("%s · %s" % (p.ticker, p.nombre), p.fuente, p.problema), "alerta")
            for i, p in enumerate(r.problemas)])

    def _mostrar_almacenamiento(self, r: ResumenInicioAdmin) -> None:
        a = r.almacenamiento
        self._metricas_almacen.establecer([("Base de datos", textos.tamano_bytes(a.bytes_base)),
                                           ("Fotos del patrimonio", textos.entero(a.fotos_patrimonio))])
        mayor = max(a.velas_por_intervalo.values(), default=0) or 1
        self._barras_velas.establecer([
            (nombre, a.velas_por_intervalo.get(clave, 0) / mayor, Palette.EMA,
             textos.entero(a.velas_por_intervalo.get(clave, 0)))
            for clave, nombre in textos.ETIQUETA_INTERVALO])

    def _mostrar_uso(self, r: ResumenInicioAdmin) -> None:
        u = r.uso
        self._entraron.configure(text="%d de %d" % (u.entraron, u.usuarios_activos))
        self._medidor_entraron.establecer(u.entraron / u.usuarios_activos if u.usuarios_activos else 0.0, Palette.EMA)
        self._sin_entrar.configure(text=str(u.sin_entrar))
        self._registrados.configure(text=str(u.registrados))

        total = u.ordenes_ejecutadas + u.ordenes_rechazadas
        self._ejecutadas.configure(text="%d ejecutadas" % u.ordenes_ejecutadas)
        self._rechazadas.configure(
            text="%d rechazadas (%d %%)" % (u.ordenes_rechazadas, round(u.ordenes_rechazadas * 100 / total))
            if u.ordenes_rechazadas else "Ninguna rechazada",
            **_estilo(Colors.WARNING if u.ordenes_rechazadas else None))
        self._barra_ordenes.establecer(
            [(u.ordenes_ejecutadas / total, Palette.ALZA), (u.ordenes_rechazadas / total, Palette.ALERTA)]
            if total else [])
        mayor = max((n for _t, n in u.ordenes_por_tipo), default=0) or 1
        self._barras_tipos.establecer([
            (textos.ETIQUETA_ORDEN[tipo], n / mayor, Palette.BAJA if tipo.value == "stop_loss" else Palette.EMA,
             str(n)) for tipo, n in u.ordenes_por_tipo])
        self._motivos.configure(text="; ".join("%s (%d)" % (motivo, n) for motivo, n in u.motivos_rechazo))

        mayor = max((n for _t, n in u.activos_mas_operados), default=0) or 1
        self._barras_operados.establecer([(ticker, n / mayor, Palette.EMA, str(n))
                                          for ticker, n in u.activos_mas_operados])
        self._replays.configure(text=str(u.sesiones_replay))
        self._backtests.configure(text=str(u.backtests))

    def _ir(self, seccion: str) -> None:
        if self._al_ir_a:
            self._al_ir_a(seccion)
