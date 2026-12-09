"""Reglas puras para reconstruir la curva de patrimonio de una cuenta (Administración · Reconstruir patrimonio).

Python puro (sin BD, sin tkinter, sin red). Dinero con Decimal.

La curva de Portafolio son fotos (una por minuto) que guarda el worker. Con el worker apagado faltan fotos y las que
guarda Portafolio al abrirse pueden salir con precios viejos. Aquí NO se confía en las fotos: la curva se CALCULA, en
cualquier momento, con tres fuentes:
  - saldo     = capital + dinero que movieron las ejecuciones + cambios de saldo que ninguna operación explica (los de
                la auditoría `movimientos_saldo`: dinero puesto a mano, con su hora exacta);
  - posiciones = lo que dicen las ejecuciones;
  - precio    = el cierre de la vela del tamaño que pide la densidad del gráfico: de 1 minuto (1 día y 1 semana), de 1 hora
                (1 mes) o de 1 día («Todo» con más de un mes). Sin vela de ese tamaño, la más fina que haya.
Las fotos solo se COMPARAN con lo calculado: si una se aparta (en el saldo o en el valor de las posiciones), es una foto
mala. Además se avisa de huecos sin fotos, de cambios de dinero fuera de las operaciones, de cambios del capital
inicial, de operaciones que no movieron el saldo y de un saldo de hoy que no coincide con lo calculado.
"""
from bisect import bisect_left, bisect_right
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, Iterator, List, Optional, Sequence, Set, Tuple

from simultradia.domain.entities.cuenta_simulada_entity import CuentaSimulada
from simultradia.domain.entities.movimiento_saldo_entity import ORIGEN_AJUSTE, MovimientoSaldo
from simultradia.domain.entities.orden_entity import Ejecucion
from simultradia.domain.entities.reconstruccion_entity import (
    CAPITAL_CAMBIADO, DINERO_A_MANO, EJECUCION_SIN_SALDO, FOTO_MALA, HUECO, SALDO_DESFASADO, AnalisisCuenta, Hallazgo)
from simultradia.domain.entities.snapshot_entity import SnapshotPortafolio
from simultradia.domain.entities.vela_entity import Vela
from simultradia.domain.enums import LadoOrden
from simultradia.domain.reglas.operaciones import redondear_dinero

UMBRAL_HUECO = timedelta(hours=3)          # entre dos fotos seguidas, más que esto es un hueco (las viejas se guardan 1 por hora)
TOLERANCIA_DINERO = Decimal("0.05")        # diferencia de saldo que se ignora (redondeos)
TOLERANCIA_PRECIO = Decimal("0.001")       # 0,1 % de margen sobre el rango de la vela
DIAS_VELAS_DE_MINUTO = 7                   # de 1 minuto solo se pueden bajar los últimos 7 días (Yahoo; Binance da más)
_UN_MINUTO = timedelta(minutes=1)
_CINCO_MINUTOS = timedelta(minutes=5)
_UNA_HORA = timedelta(hours=1)
_UN_DIA = timedelta(days=1)
_SIETE_DIAS = timedelta(days=DIAS_VELAS_DE_MINUTO)
_UN_ANO = timedelta(days=365)              # las velas de 1 h se guardan 1 año
_FRESCA = timedelta(minutes=5)             # una última foto más reciente que esto no es un hueco
_VENTANA_EMPAREJAR = timedelta(seconds=60)
_TOLERANCIA_EMPAREJAR = Decimal("0.0001")

# Rangos del gráfico: clave -> cuánto historial se ve (None = todo).
RANGOS: Dict[str, Optional[timedelta]] = {"1d": _UN_DIA, "1s": 7 * _UN_DIA, "1m": 30 * _UN_DIA, "todo": None}


def paso_por_duracion(duracion: timedelta) -> timedelta:
    """Cada cuánto conviene un punto para ver un tramo de esa duración: un día o menos, por minuto; hasta una semana,
    cada 5 min; hasta un mes, por hora; más, por día."""
    if duracion > RANGOS["1m"]:
        return _UN_DIA
    if duracion > RANGOS["1s"]:
        return _UNA_HORA
    if duracion > _UN_DIA:
        return _CINCO_MINUTOS
    return _UN_MINUTO


def paso_de(rango: str, historial: timedelta) -> timedelta:
    """Cada cuánto hay un punto en un rango: 1 día -> cada minuto, 1 semana -> cada 5 min, 1 mes -> cada hora.
    «Todo» depende de cuánto historial tiene la cuenta (ver `paso_por_duracion`)."""
    return {"1d": _UN_MINUTO, "1s": _CINCO_MINUTOS, "1m": _UNA_HORA}.get(rango) or paso_por_duracion(historial)


def reducir(puntos: Sequence[SnapshotPortafolio], paso: timedelta,
            conservar: Set[datetime] = frozenset()) -> List[SnapshotPortafolio]:
    """Deja un punto por cada tramo de `paso` (el último de cada uno), más los de `conservar`. `puntos` va en orden.
    Los tramos son los del reloj (minutos, horas o días UTC redondos)."""
    segundos = paso.total_seconds()
    salida = []
    for i, p in enumerate(puntos):
        ultimo_del_tramo = (i + 1 == len(puntos)
                            or p.momento.timestamp() // segundos != puntos[i + 1].momento.timestamp() // segundos)
        if ultimo_del_tramo or p.momento in conservar:
            salida.append(p)
    return salida


def hallazgos_entre(hallazgos: Sequence[Hallazgo], desde: datetime, hasta: datetime) -> List[Hallazgo]:
    """Los hallazgos que ocurren, en todo o en parte, dentro de [desde, hasta] (los puntuales, en un instante)."""
    return [h for h in hallazgos if h.hasta >= desde and h.desde <= hasta]


def _minuto(momento: datetime) -> datetime:
    return momento.replace(second=0, microsecond=0)


def _rejilla(desde: datetime, hasta: datetime, paso: timedelta) -> Iterator[datetime]:
    """Los momentos redondos (minutos, horas o días UTC según `paso`) entre `desde` y `hasta`."""
    segundos = int(paso.total_seconds())
    momento = datetime.fromtimestamp(-(-int(desde.timestamp()) // segundos) * segundos, tz=desde.tzinfo)
    while momento <= hasta:
        yield momento
        momento += paso


def flujo_de(e: Ejecucion) -> Decimal:
    """Lo que la ejecución movió en el saldo, igual que Operar: la compra resta monto + comisión; la venta suma monto - comisión."""
    monto = redondear_dinero(e.cantidad * e.precio)
    return -(monto + e.comision) if e.lado == LadoOrden.COMPRA else monto - e.comision


def emparejar(movimientos: Sequence[MovimientoSaldo],
              ejecuciones: Sequence[Ejecucion]) -> Tuple[List[MovimientoSaldo], List[Ejecucion]]:
    """Une cada ejecución con el movimiento de saldo que la refleja (misma diferencia, con menos de 60 s de distancia).
    Devuelve (movimientos que ninguna ejecución explica = dinero a mano, ejecuciones que no movieron el saldo)."""
    cambios = sorted((m for m in movimientos if m.diferencia), key=lambda m: m.momento)
    tiempos = [m.momento for m in cambios]
    libres = [True] * len(cambios)
    sin_movimiento: List[Ejecucion] = []
    for e in sorted(ejecuciones, key=lambda x: (x.ejecutada_en, x.id_ejecucion or 0)):
        flujo = flujo_de(e)
        i = bisect_left(tiempos, e.ejecutada_en - _VENTANA_EMPAREJAR)
        while i < len(cambios) and tiempos[i] <= e.ejecutada_en + _VENTANA_EMPAREJAR:
            if libres[i] and abs(cambios[i].diferencia - flujo) <= _TOLERANCIA_EMPAREJAR:
                libres[i] = False
                break
            i += 1
        else:
            sin_movimiento.append(e)
    return [m for m, libre in zip(cambios, libres) if libre], sin_movimiento


class LineaDeCuenta:
    """El dinero y las posiciones de una cuenta en cada momento, según sus ejecuciones y sus cambios de saldo a mano."""

    def __init__(self, saldo_inicial: Decimal, ejecuciones: Sequence[Ejecucion], a_mano: Sequence[MovimientoSaldo]):
        self._saldo_inicial = saldo_inicial
        self._tiempos: List[datetime] = []
        self._flujos: List[Decimal] = []
        self._cantidades: List[Dict[int, Decimal]] = []
        self._precios: List[Dict[int, Decimal]] = []
        flujo, cantidades, precios = Decimal(0), {}, {}
        for e in sorted(ejecuciones, key=lambda x: (x.ejecutada_en, x.id_ejecucion or 0)):
            cantidades, precios = dict(cantidades), dict(precios)
            anterior = cantidades.get(e.id_activo, Decimal(0))
            cantidades[e.id_activo] = anterior + e.cantidad if e.lado == LadoOrden.COMPRA else anterior - e.cantidad
            precios[e.id_activo] = e.precio
            flujo += flujo_de(e)
            self._tiempos.append(e.ejecutada_en)
            self._flujos.append(flujo)
            self._cantidades.append(cantidades)
            self._precios.append(precios)
        self.total = len(self._tiempos)
        ordenados = sorted(a_mano, key=lambda m: m.momento)
        self._tiempos_a_mano = [m.momento for m in ordenados]
        self._acumulado_a_mano: List[Decimal] = []
        suma = Decimal(0)
        for m in ordenados:
            suma += m.diferencia
            self._acumulado_a_mano.append(suma)
        self._cambios = sorted(self._tiempos + self._tiempos_a_mano)       # todo lo que mueve el saldo

    def _indice(self, momento: datetime) -> int:
        return bisect_right(self._tiempos, momento) - 1

    def saldo_en(self, momento: datetime) -> Decimal:
        i, j = self._indice(momento), bisect_right(self._tiempos_a_mano, momento) - 1
        return (self._saldo_inicial + (self._flujos[i] if i >= 0 else Decimal(0))
                + (self._acumulado_a_mano[j] if j >= 0 else Decimal(0)))

    def saldos_posibles(self, momento: datetime) -> Set[Decimal]:
        """Los saldos que pudo tener una foto "del minuto M" (se guarda en algún instante de ese minuto): el de M y el que
        queda tras cada cambio ocurrido dentro del minuto."""
        posibles = {self.saldo_en(momento)}
        i = bisect_right(self._cambios, momento)
        while i < len(self._cambios) and self._cambios[i] < momento + _UN_MINUTO:
            posibles.add(self.saldo_en(self._cambios[i]))
            i += 1
        return posibles

    def cantidades_en(self, momento: datetime) -> Dict[int, Decimal]:
        i = self._indice(momento)
        return {a: c for a, c in self._cantidades[i].items() if c > 0} if i >= 0 else {}

    def precio_de_ejecucion(self, momento: datetime, id_activo: int) -> Optional[Decimal]:
        i = self._indice(momento)
        return self._precios[i].get(id_activo) if i >= 0 else None

    def hay_ejecucion_entre(self, desde: datetime, hasta: datetime) -> bool:
        return bisect_left(self._tiempos, desde) < bisect_right(self._tiempos, hasta)


class _VelasDe:
    """Las velas de UN activo y UN intervalo, ordenadas."""

    def __init__(self, velas: Sequence[Vela], duracion: timedelta):
        self.velas = sorted(velas, key=lambda v: v.momento)
        self.inicios = [v.momento for v in self.velas]
        self.duracion = duracion

    def entre(self, desde: datetime, hasta: datetime) -> List[Vela]:
        """Las velas que se solapan con [desde, hasta]."""
        i, j = max(bisect_right(self.inicios, desde) - 1, 0), bisect_right(self.inicios, hasta)
        return [v for v in self.velas[i:j] if v.momento + self.duracion > desde]

    def terminada_antes_de(self, momento: datetime) -> Optional[Vela]:
        """La última vela ya TERMINADA en `momento` (no mira el futuro)."""
        i = bisect_right(self.inicios, momento - self.duracion) - 1
        return self.velas[i] if i >= 0 else None

    def ultima_desde(self, momento: datetime) -> Optional[Vela]:
        """La última vela que ya había empezado en `momento` (la que está en curso incluida)."""
        i = bisect_right(self.inicios, momento) - 1
        return self.velas[i] if i >= 0 else None


class PreciosVelas:
    """Velas de 1 minuto, 1 hora y 1 día de cada activo y las consultas de precio de la reconstrucción.
    Las de 1 minuto cubren solo los últimos días (no se guardan en la base: se bajan para calcular)."""

    def __init__(self, h1: Dict[int, Sequence[Vela]], m1: Optional[Dict[int, Sequence[Vela]]] = None,
                 d1: Optional[Dict[int, Sequence[Vela]]] = None, retrasos: Optional[Dict[int, timedelta]] = None):
        """`retrasos`: cuánto se atrasa la cotización de un activo respecto del mercado (Yahoo: ~15 min en acciones, ETF
        e índices; Binance, nada). Sin dato, ninguno."""
        self._retrasos = retrasos or {}
        self._series: Dict[int, List[_VelasDe]] = {}       # por activo, de la vela más fina a la más gruesa
        for duracion, velas in ((_UN_MINUTO, m1), (_UNA_HORA, h1), (_UN_DIA, d1)):
            for id_activo, lista in (velas or {}).items():
                if lista:
                    self._series.setdefault(id_activo, []).append(_VelasDe(lista, duracion))

    def cierre(self, id_activo: int, momento: datetime, preferido: timedelta) -> Optional[Decimal]:
        """Precio en `momento`: el cierre de la última vela terminada del tamaño `preferido` (o de uno más grande si no
        hay una reciente). Con el mercado cerrado ninguna es reciente: se queda el último cierre conocido."""
        candidatas = []
        for serie in self._series.get(id_activo, []):
            if serie.duracion < preferido:
                continue
            vela = serie.terminada_antes_de(momento)
            if vela is not None:
                candidatas.append((vela.momento + serie.duracion, serie.duracion, vela.cierre))
        for fin, duracion, cierre in candidatas:
            if momento - fin <= 2 * duracion:
                return cierre
        return max(candidatas)[2] if candidatas else None

    def ultimo(self, id_activo: int, momento: datetime) -> Optional[Decimal]:
        """El precio de "ahora": el cierre de la última vela (de cualquier tamaño) que ya empezó."""
        candidatas = []
        for serie in self._series.get(id_activo, []):
            vela = serie.ultima_desde(momento)
            if vela is not None:
                candidatas.append((vela.momento + serie.duracion, vela.cierre))
        return max(candidatas)[1] if candidatas else None

    def rango(self, id_activo: int, momento: datetime, ahora: datetime) -> Optional[Tuple[Decimal, Decimal]]:
        """(mínimo, máximo) que pudo tener el precio guardado en una foto de `momento`, según la vela más fina disponible
        para esa edad: de 1 minuto (hasta 7 días), de 1 hora (hasta 1 año) o de 1 día. Se miran las velas desde un minuto
        antes (la foto pudo tomar la cotización un instante antes) y desde el retraso de la fuente, hasta el momento. A
        eso se suma el último cierre anterior: con el mercado cerrado o recién abierto el precio guardado es el de la
        sesión anterior, que la vela del día (de la sesión que aún no empezó) no incluye. None si no hay con qué juzgar."""
        edad = ahora - momento
        desde = momento - self._retrasos.get(id_activo, timedelta(0)) - _UN_MINUTO
        for serie in self._series.get(id_activo, []):
            if (serie.duracion == _UN_MINUTO and edad > _SIETE_DIAS) or (serie.duracion == _UNA_HORA and edad > _UN_ANO):
                continue
            velas = serie.entre(desde, momento)
            if velas:
                anterior = serie.terminada_antes_de(desde)
                bajos = [v.minimo for v in velas] + ([anterior.cierre] if anterior is not None else [])
                altos = [v.maximo for v in velas] + ([anterior.cierre] if anterior is not None else [])
                return min(bajos), max(altos)
        return None


def _preferido_por_edad(edad: timedelta) -> timedelta:
    """El tamaño de vela con que se juzga una foto de esa edad (el mismo que usa `PreciosVelas.rango`)."""
    return _UN_MINUTO if edad <= _SIETE_DIAS else _UNA_HORA if edad <= _UN_ANO else _UN_DIA


def _preferido_del_paso(paso: timedelta) -> timedelta:
    """Con puntos cada minuto o cada 5 min se usa la vela de 1 minuto; de 1 hora, la de 1 hora; de 1 día, la de 1 día."""
    return _UN_MINUTO if paso < _UNA_HORA else paso


def valor_en(momento: datetime, linea: LineaDeCuenta, precios: PreciosVelas, preferido: timedelta,
             en_curso: bool = False) -> Decimal:
    """Valor de las posiciones en `momento` según las ejecuciones y las velas. Sin vela, al último precio de ejecución."""
    total = Decimal(0)
    for id_activo, cantidad in linea.cantidades_en(momento).items():
        precio = precios.ultimo(id_activo, momento) if en_curso else precios.cierre(id_activo, momento, preferido)
        if precio is None:
            precio = linea.precio_de_ejecucion(momento, id_activo)
        total += cantidad * precio
    return redondear_dinero(total)


class Calculadora:
    """Calcula el patrimonio de una cuenta en cualquier momento: saldo (ejecuciones + auditoría) y posiciones x precio."""

    def __init__(self, id_cuenta: int, linea: LineaDeCuenta, precios: PreciosVelas, inicio: datetime, ahora: datetime):
        self._id_cuenta = id_cuenta
        self._linea = linea
        self._precios = precios
        self._inicio = inicio
        self._ahora = ahora

    def punto(self, momento: datetime, preferido: timedelta = _UN_MINUTO) -> SnapshotPortafolio:
        saldo = self._linea.saldo_en(momento)
        valor = valor_en(momento, self._linea, self._precios, preferido)
        return SnapshotPortafolio(self._id_cuenta, momento, saldo, valor, redondear_dinero(saldo + valor))

    def curva(self, desde: datetime, hasta: datetime, paso: timedelta) -> List[SnapshotPortafolio]:
        """Un punto cada `paso` (en momentos redondos) entre `desde` y `hasta`, sin salir de la vida de la cuenta. Si el tramo
        llega a hoy, termina con el punto de ahora (al precio de la última vela, aunque siga abierta)."""
        preferido = _preferido_del_paso(paso)
        puntos = [self.punto(m, preferido) for m in _rejilla(max(desde, self._inicio), min(hasta, self._ahora), paso)]
        if hasta >= self._ahora and (not puntos or puntos[-1].momento < _minuto(self._ahora)):
            saldo = self._linea.saldo_en(self._ahora)
            valor = valor_en(self._ahora, self._linea, self._precios, _UN_MINUTO, en_curso=True)
            puntos.append(SnapshotPortafolio(self._id_cuenta, _minuto(self._ahora), saldo, valor,
                                             redondear_dinero(saldo + valor)))
        return puntos


def _motivo_de_foto_mala(foto: SnapshotPortafolio, linea: LineaDeCuenta, precios: PreciosVelas, ahora: datetime,
                         cache: Dict[Tuple[int, int], Optional[Tuple[Decimal, Decimal]]]) -> List[str]:
    """Por qué una foto no cuadra: "saldo" (no es ninguno de los saldos que la cuenta tuvo en ese minuto) y/o "precio"
    (el valor de sus posiciones queda fuera del rango de la vela). Lista vacía si cuadra o no hay con qué juzgarla."""
    motivos = []
    if all(abs(foto.saldo_disponible - saldo) > TOLERANCIA_DINERO for saldo in linea.saldos_posibles(foto.momento)):
        motivos.append("saldo")
    cantidades = linea.cantidades_en(foto.momento)
    # Con una ejecución en ese minuto no se sabe si la foto alcanzó a incluirla: el valor no se juzga.
    if cantidades and not linea.hay_ejecucion_entre(foto.momento - _UN_MINUTO, foto.momento + _UN_MINUTO):
        minuto = int(foto.momento.timestamp() // 60)
        minimo = maximo = Decimal(0)
        for id_activo, cantidad in cantidades.items():
            if (id_activo, minuto) not in cache:
                cache[(id_activo, minuto)] = precios.rango(id_activo, foto.momento, ahora)
            rango = cache[(id_activo, minuto)]
            if rango is None:
                break                                      # sin velas no se puede juzgar
            minimo += cantidad * rango[0]
            maximo += cantidad * rango[1]
        else:
            margen = maximo * TOLERANCIA_PRECIO
            if foto.valor_posiciones < minimo - margen or foto.valor_posiciones > maximo + margen:
                motivos.append("precio")
    return motivos


def _fotos_malas_agrupadas(fotos: Sequence[SnapshotPortafolio], motivos: Sequence[List[str]], calculadora: Calculadora,
                           ahora: datetime) -> List[Hallazgo]:
    """Un hallazgo por cada racha de fotos malas seguidas."""
    hallazgos, i = [], 0
    while i < len(fotos):
        if not motivos[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(fotos) and motivos[j + 1]:
            j += 1
        primera = fotos[i]
        motivo = " y ".join(m for m in ("saldo", "precio") if any(m in ms for ms in motivos[i:j + 1]))
        calculado = calculadora.punto(primera.momento, _preferido_por_edad(ahora - primera.momento))
        hallazgos.append(Hallazgo(FOTO_MALA, primera.momento, fotos[j].momento, fotos=j - i + 1, motivo=motivo,
                                  guardado=primera.patrimonio_total, corregido=calculado.patrimonio_total))
        i = j + 1
    return hallazgos


def analizar_cuenta(cuenta: CuentaSimulada, email: str, fotos: Sequence[SnapshotPortafolio],
                    ejecuciones: Sequence[Ejecucion], movimientos: Sequence[MovimientoSaldo], precios: PreciosVelas,
                    ahora: datetime) -> AnalisisCuenta:
    """Calcula la curva de una cuenta y la compara con sus fotos. `fotos` y `movimientos` vienen del más viejo al más
    nuevo. No toca nada: solo devuelve el análisis."""
    fotos = list(fotos)
    inicio = cuenta.creada_en or (fotos[0].momento if fotos else ahora)
    primero = movimientos[0] if movimientos else None
    saldo_inicial = primero.saldo_despues if primero is not None and primero.saldo_antes is None else cuenta.capital_inicial
    a_mano, sin_saldo = emparejar(movimientos, ejecuciones)
    linea = LineaDeCuenta(saldo_inicial, ejecuciones, a_mano)
    calculadora = Calculadora(cuenta.id_cuenta, linea, precios, inicio, ahora)

    hallazgos: List[Hallazgo] = []
    # Huecos: la curva "como está hoy" arranca con el capital si la primera foto llegó tarde y termina en ahora.
    como_hoy = ([SnapshotPortafolio(cuenta.id_cuenta, inicio, saldo_inicial, Decimal(0), saldo_inicial)]
                if not fotos or fotos[0].momento > inicio else []) + fotos
    momentos = [p.momento for p in como_hoy] + [ahora] if ahora - como_hoy[-1].momento > _FRESCA else [p.momento for p in como_hoy]
    for a, b in zip(momentos, momentos[1:]):
        if b - a > UMBRAL_HUECO:
            hallazgos.append(Hallazgo(HUECO, a, b, horas=int((b - a) // _UNA_HORA)))

    # Fotos que no cuadran con lo calculado.
    cache: Dict[Tuple[int, int], Optional[Tuple[Decimal, Decimal]]] = {}
    motivos = [_motivo_de_foto_mala(f, linea, precios, ahora, cache) for f in fotos]
    hallazgos += _fotos_malas_agrupadas(fotos, motivos, calculadora, ahora)

    # El dinero: lo que no explican las operaciones, el capital, las operaciones sin saldo y el saldo de hoy.
    hallazgos += [Hallazgo(DINERO_A_MANO, m.momento, m.momento, monto=m.diferencia, estimado=m.origen == ORIGEN_AJUSTE,
                           motivo=m.origen) for m in a_mano]
    hallazgos += [Hallazgo(CAPITAL_CAMBIADO, m.momento, m.momento, monto=m.capital_despues - m.capital_antes,
                           motivo=m.origen) for m in movimientos
                  if m.capital_antes is not None and m.capital_antes != m.capital_despues]
    hallazgos += [Hallazgo(EJECUCION_SIN_SALDO, e.ejecutada_en, e.ejecutada_en, monto=flujo_de(e)) for e in sin_saldo]
    desfase = cuenta.saldo_disponible - linea.saldo_en(ahora)
    if abs(desfase) > TOLERANCIA_DINERO:
        hallazgos.append(Hallazgo(SALDO_DESFASADO, ahora, ahora, monto=desfase))
    hallazgos.sort(key=lambda h: (h.desde, h.tipo))

    return AnalisisCuenta(
        id_cuenta=cuenta.id_cuenta, email=email, moneda=cuenta.moneda, capital_inicial=cuenta.capital_inicial,
        saldo_actual=cuenta.saldo_disponible, dinero_a_mano=sum((m.diferencia for m in a_mano), Decimal(0)),
        con_operaciones=linea.total > 0, guardadas=len(fotos), inicio=inicio, ahora=ahora, fotos=como_hoy,
        malas=[f for f, ms in zip(fotos, motivos) if ms], hallazgos=hallazgos, calculadora=calculadora,
        ultima_foto=fotos[-1].momento if fotos else None)
