"""Dibuja la curva de patrimonio de una cuenta con lo que le falta o está mal, en una Figure de matplotlib
(Administración · Reconstruir patrimonio).

No usa tkinter: recibe la figura y el análisis y los dibuja. Así se puede probar sin ventana.
ReconstruccionChart (el componente) solo pone esta figura dentro de la interfaz.

Dos vistas (en las dos, los tramos sin foto llevan una franja gris):
  - "hoy": las fotos tal como están guardadas; los tramos sin foto se unen con una línea gris punteada (dato desconocido).
  - "reconstruccion": la curva CALCULADA (saldo + posiciones x precio; ver `domain/reglas/reconstruccion.py`). Se ve igual en
    todo el rango, haya o no fotos: donde una foto cuadra, coincide con ella.
Marcas: ● rojo = foto que no cuadra (en su valor guardado), ◆ naranja = cambio de dinero que ninguna operación explica.

Cuántos puntos se ven depende del rango (ver `paso_de`): 1 día = uno por minuto, 1 semana = uno cada 5 min, 1 mes = uno por
hora, «Todo» = por día si hay más de un mes de historial (si no, como el rango en que cae). Con `zoom=(desde, hasta)`
(segundos desde 1970) se ve solo ese tramo, con la densidad que corresponde a su duración (`paso_por_duracion`). Las
fotos guardadas se reducen a esa densidad (la última de cada tramo); las que rodean un hueco se conservan siempre.
El verde o rojo de la línea sigue la regla de Portafolio (sobre o bajo el capital inicial). Eje horizontal: tiempo real,
con marcas redondas en la zona horaria del equipo; siempre cubre todo el rango o tramo pedido hasta ahora.
"""
from bisect import bisect_left, bisect_right
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import List, NamedTuple, Optional, Sequence, Set, Tuple

from matplotlib.ticker import FuncFormatter, MaxNLocator

from simultradia.domain.entities.reconstruccion_entity import DINERO_A_MANO, HUECO, AnalisisCuenta
from simultradia.domain.entities.snapshot_entity import SnapshotPortafolio
from simultradia.domain.reglas.reconstruccion import RANGOS, paso_de, paso_por_duracion, reducir
from simultradia.iu.components.candle_render import _MESES, _estilizar
from simultradia.iu.formato import dinero, unidades
from simultradia.iu.styles import Palette

VISTAS = ("hoy", "reconstruccion")
_MARCAS_EJE_X = 8       # cuántas marcas (como máximo) lleva el eje horizontal
_PASOS_HORAS = (1, 2, 3, 6, 12, 24, 48, 96, 168, 336, 720, 1440, 2160, 4320, 8760)   # de 1 hora a 1 año
_TRAMO_MINIMO = timedelta(minutes=2)


class Dibujo(NamedTuple):
    ejes: object                          # los ejes (para saber si el mouse está encima)
    puntos: List[SnapshotPortafolio]      # los puntos que se ven ahora, en orden
    xs: List[float]                       # su posición horizontal (segundos desde 1970)
    calculados: List[bool]                # True en los puntos que no son una foto guardada
    texto: object                         # la línea de datos de arriba a la izquierda


def _cifra(valor: Decimal) -> str:
    return dinero(valor, "").strip()


def texto_de_punto(punto: SnapshotPortafolio, calculado: bool = False) -> str:
    """Una línea con la fecha y hora del punto y sus datos; si no es una foto guardada, lo dice."""
    fecha = punto.momento.astimezone().strftime("%d/%m/%Y %H:%M")
    return "%s   Patrimonio %s   Saldo %s   Posiciones %s%s" % (
        fecha, _cifra(punto.patrimonio_total), _cifra(punto.saldo_disponible), _cifra(punto.valor_posiciones),
        "   (calculado)" if calculado else "")


def marcas_eje_x(inicio: datetime, fin: datetime) -> List[datetime]:
    """Las marcas del eje horizontal entre `inicio` y `fin`: horas o días redondos, unas 6 a 9."""
    inicio, fin = inicio.astimezone(), fin.astimezone()
    horas = (fin - inicio).total_seconds() / 3600
    paso = next((p for p in _PASOS_HORAS if horas / p <= _MARCAS_EJE_X), _PASOS_HORAS[-1])
    marca = inicio.replace(minute=0, second=0, microsecond=0)
    marca = marca.replace(hour=0) if paso >= 24 else marca.replace(hour=marca.hour // paso * paso)
    marcas = []
    while marca <= fin:
        if marca >= inicio:
            marcas.append(marca)
        marca += timedelta(hours=paso)
    if len(marcas) < 2:     # un rato tan corto que no cae ninguna hora redonda: se reparte parejo
        marcas = [inicio + (fin - inicio) * i / 4 for i in range(5)]
    return marcas


def etiquetas_eje_x(marcas: Sequence[datetime]) -> List[str]:
    """El texto de cada marca. Si distan menos de un día: la hora y, en la primera o al cambiar el día, debajo la
    fecha. Si distan un día o más: la fecha y, en la primera o al cambiar el año, debajo el año."""
    con_hora = len(marcas) > 1 and marcas[1] - marcas[0] < timedelta(days=1)
    etiquetas, anterior = [], None
    for marca in marcas:
        momento = marca.astimezone()
        dia = "%d %s" % (momento.day, _MESES[momento.month - 1])
        if con_hora:
            texto = momento.strftime("%H:%M")
            if anterior is None or momento.date() != anterior.date():
                texto += "\n" + dia
        else:
            texto = dia
            if anterior is None or momento.year != anterior.year:
                texto += "\n%d" % momento.year
        etiquetas.append(texto)
        anterior = momento
    return etiquetas


def _fotos_en(a: AnalisisCuenta, izquierda: datetime, derecha: datetime,
              paso: timedelta) -> Tuple[List[SnapshotPortafolio], Set[Tuple[datetime, datetime]]]:
    """Las fotos del tramo con la densidad `paso` (más una antes y una después, para que la línea entre y salga) y los
    pares de fotos unidos por un hueco."""
    huecos = {(h.desde, h.hasta) for h in a.hallazgos if h.tipo == HUECO}
    momentos = [p.momento for p in a.fotos]
    desde = max(bisect_left(momentos, izquierda) - 1, 0)
    hasta = min(bisect_right(momentos, derecha) + 1, len(a.fotos))
    return reducir(a.fotos[desde:hasta], paso, {m for par in huecos for m in par}), huecos


def _tramos(estilos: Sequence[str]) -> List[Tuple[str, int, int]]:
    """Junta segmentos seguidos del mismo estilo: (estilo, primer punto, último punto). `estilos[i]` es el del
    segmento que va del punto i al i+1."""
    tramos, primero = [], 0
    for i in range(1, len(estilos)):
        if estilos[i] != estilos[i - 1]:
            tramos.append((estilos[i - 1], primero, i))
            primero = i
    tramos.append((estilos[-1], primero, len(estilos)))
    return tramos


def _numero_eje(valor: float, _posicion) -> str:
    return unidades(Decimal(str(round(valor, 2))))


def _mensaje(figura, texto: str) -> None:
    figura.text(0.5, 0.5, texto, ha="center", va="center", color=Palette.TEXTO, fontsize=Palette.TAMANO_TEXTO + 2)


def _momento(segundos: float) -> datetime:
    return datetime.fromtimestamp(segundos, tz=timezone.utc)


def dibujar_reconstruccion(figura, a: Optional[AnalisisCuenta], vista: str = "reconstruccion",
                           rango: str = "1m", zoom: Optional[Tuple[float, float]] = None) -> Optional[Dibujo]:
    """Redibuja todo. `rango` es una clave de RANGOS ("1d", "1s", "1m", "todo"); `zoom`, un tramo (desde, hasta) en
    segundos desde 1970 que reemplaza al rango."""
    figura.clear()
    figura.set_facecolor(Palette.FONDO)
    if a is None:
        _mensaje(figura, "Elige una cuenta de la tabla para ver su curva.")
        return None
    if zoom is not None:
        izquierda, derecha = max(_momento(zoom[0]), a.inicio), min(_momento(zoom[1]), a.ahora)
        paso = paso_por_duracion(derecha - izquierda)
    else:
        ventana = RANGOS[rango]
        derecha = a.ahora
        izquierda = a.inicio if ventana is None else max(derecha - ventana, a.inicio)
        paso = paso_de(rango, a.ahora - a.inicio)
    if derecha - izquierda < _TRAMO_MINIMO:
        _mensaje(figura, "El tramo elegido es muy corto: elige uno más grande.")
        return None

    if vista == "hoy":
        puntos, huecos = _fotos_en(a, izquierda, derecha, paso)
    else:
        puntos, huecos = a.curva(izquierda, derecha, paso), set()
    x_izq, x_der = izquierda.timestamp(), derecha.timestamp()
    xs = [p.momento.timestamp() for p in puntos]
    ys = [float(p.patrimonio_total) for p in puntos]
    calculados = [vista != "hoy"] * len(puntos)
    en_vista = [i for i, x in enumerate(xs) if x_izq <= x <= x_der]
    base = float(a.capital_inicial)
    color = Palette.ALZA if not en_vista or ys[en_vista[-1]] >= base else Palette.BAJA

    cuadricula = figura.add_gridspec(1, 1, left=0.03, right=0.92, top=0.98, bottom=0.14)
    ejes = figura.add_subplot(cuadricula[0, 0])
    _estilizar(ejes)

    # ---- tramos sin foto (franja gris) ----
    rotulado = False
    for h in a.hallazgos:
        if h.tipo == HUECO and h.hasta >= izquierda and h.desde <= derecha:
            ejes.axvspan(h.desde.timestamp(), h.hasta.timestamp(), color=Palette.GRILLA, alpha=0.45, linewidth=0,
                         label="_nolegend_" if rotulado else "Tramo sin foto")
            rotulado = True

    # ---- la curva ----
    if len(puntos) >= 2:
        if vista == "hoy":
            estilos = ["hueco" if (p.momento, q.momento) in huecos else "real" for p, q in zip(puntos, puntos[1:])]
        else:
            estilos = ["calculado"] * (len(puntos) - 1)
        formas = {"real": dict(linestyle="-", color=color, linewidth=1.5, label="Foto guardada"),
                  "calculado": dict(linestyle="-", color=color, linewidth=1.5, label="Curva calculada"),
                  "hueco": dict(linestyle="--", color=Palette.TEXTO, linewidth=1.2, label="Sin foto (dato desconocido)")}
        usados = set()
        for estilo, desde, hasta in _tramos(estilos):
            forma = dict(formas[estilo])
            if estilo in usados:
                forma["label"] = "_nolegend_"
            usados.add(estilo)
            ejes.plot(xs[desde:hasta + 1], ys[desde:hasta + 1], **forma)

    # ---- fotos que no cuadran y cambios de dinero ----
    malas = [p for p in reducir(a.malas, paso) if izquierda <= p.momento <= derecha]
    extra = [float(p.patrimonio_total) for p in malas]
    if malas:
        ejes.scatter([p.momento.timestamp() for p in malas], extra, s=14, color=Palette.BAJA, zorder=4,
                     label="Foto que no cuadra")
    cambios = [(h.desde.timestamp(), float(a.punto(h.desde).patrimonio_total)) for h in a.hallazgos
               if h.tipo == DINERO_A_MANO and izquierda <= h.desde <= derecha]
    if cambios:
        ejes.scatter([c[0] for c in cambios], [c[1] for c in cambios], s=40, marker="D", color=Palette.ALERTA,
                     zorder=5, label="Cambio de dinero")
        extra += [c[1] for c in cambios]

    # ---- escala ajustada a lo que se ve; el capital inicial solo si cabe ----
    visibles = [ys[i] for i in en_vista] + extra or [base]
    minimo, maximo = min(visibles), max(visibles)
    holgura = (maximo - minimo) * 0.08 or max(abs(maximo) * 0.005, 1.0)
    inferior, superior = minimo - holgura, maximo + holgura
    ejes.set_ylim(inferior, superior)
    if inferior <= base <= superior:
        ejes.axhline(base, color=Palette.TEXTO, linestyle="--", linewidth=0.8, alpha=0.8)
    margen = (x_der - x_izq) * 0.01
    ejes.set_xlim(x_izq - margen, x_der + margen)
    ejes.yaxis.set_major_locator(MaxNLocator(nbins=6))
    ejes.yaxis.set_major_formatter(FuncFormatter(_numero_eje))
    if en_vista:
        ultimo = en_vista[-1]
        ejes.annotate(_cifra(puntos[ultimo].patrimonio_total), xy=(1, ys[ultimo]), xycoords=("axes fraction", "data"),
                      xytext=(3, 0), textcoords="offset points", va="center", fontsize=Palette.TAMANO_TEXTO,
                      color=Palette.FONDO, annotation_clip=False,
                      bbox=dict(boxstyle="square,pad=0.25", fc=color, ec="none"))
        resumen = texto_de_punto(puntos[ultimo], calculados[ultimo])
    else:
        resumen = "Sin fotos en este tramo"
    if ejes.get_legend_handles_labels()[0]:
        ejes.legend(loc="upper left", bbox_to_anchor=(0.0, 0.93), ncol=3, frameon=False,
                    labelcolor=Palette.TEXTO, fontsize=Palette.TAMANO_TEXTO)
    texto = ejes.text(0.01, 0.97, resumen, transform=ejes.transAxes, va="top", ha="left", color=Palette.TEXTO,
                      fontsize=Palette.TAMANO_TEXTO)

    marcas = marcas_eje_x(izquierda, derecha)
    ejes.set_xticks([m.timestamp() for m in marcas])
    ejes.set_xticklabels(etiquetas_eje_x(marcas))
    return Dibujo(ejes, puntos, xs, calculados, texto)
