"""Campo de fecha con calendario: etiqueta, caja de texto con un botón de calendario y, debajo, el mensaje de error.

    campo = DateField(padre, "Desde")
    campo.obtener()        # -> datetime.date, o None si está vacío o mal escrito
    campo.establecer(date(2026, 10, 1))
    campo.limpiar()        # lo deja vacío
    campo.al_cambiar(accion)   # se llama al escribir, al elegir en el calendario y al limpiar

Se puede escribir a mano (dd/mm/aaaa) o elegir en el calendario. El calendario es propio (`CalendarioEmergente`)
y no el `DateEntry` de ttkbootstrap: ese no funciona dentro de una ventana modal (se abre, pero no deja elegir
fecha ni cerrarlo). El nuestro toma el "grab" de la ventana modal mientras está abierto y se lo devuelve al cerrar,
y tiene vistas de días, meses y años para llegar rápido a cualquier fecha.
"""
import calendar
import tkinter as tk
from datetime import date, datetime
from typing import Callable, Optional

import ttkbootstrap as ttk

from simultradia.iu.components.status_message import StatusMessage
from simultradia.iu.styles import Fonts, Palette, Spacing

FORMATO = "%d/%m/%Y"
_MESES = ("Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre",
          "Noviembre", "Diciembre")
_DIAS = ("LU", "MA", "MI", "JU", "VI", "SÁ", "DO")
_ANIO_MIN, _ANIO_MAX = 1900, 2100

# Colores del calendario (tema oscuro `darkly`; son widgets tk simples, no de ttkbootstrap, para controlar el color)
_SUPERFICIE = "#2b2b2b"
_BORDE = Palette.GRILLA
_TEXTO = "#e9ecef"
_TENUE = Palette.TEXTO               # nombres de los días, flechas
_ACENTO = "#3498db"                  # el día elegido (azul)
_ENCIMA = "#3a3f44"                  # fondo de lo que está bajo el mouse
_ANCHO, _ALTO = 330, 252             # tamaño fijo del cuerpo: no "salta" al cambiar de vista


class CalendarioEmergente(tk.Toplevel):
    """Ventanita para elegir una fecha, con tres vistas:

    - días: el mes. Encabezado «  ‹  Mes ▾  Año ▾  ›  »: las flechas simples cambian de mes, las dobles de año;
      un clic en el mes o en el año abre la lista de meses o de años;
    - meses: los 12 meses; elegir uno vuelve a los días (se conserva el año);
    - años: de a 12 (las flechas saltan de 12 en 12); elegir uno vuelve a los días (se conserva el mes).
    Mes y año se cambian por separado y siempre se vuelve a los días. La rueda del mouse cambia mes, año o tanda de
    años según la vista. Elegir un día llama a `al_elegir` y la cierra; Escape, clic fuera o perder el foco también.
    Todo lo clicable son etiquetas (no toman el foco), así que el foco queda en la ventanita."""

    def __init__(self, ancla, inicial: date, al_elegir: Callable[[date], None]):
        super().__init__(ancla)
        self._al_elegir = al_elegir
        self._elegido = inicial
        self._mes = inicial.replace(day=1)
        self._vista = "dias"
        self._agarrada_antes = self.grab_current()      # la ventana modal que ya tenía el grab (si había una)
        self.overrideredirect(True)
        self.configure(background=_BORDE)
        cuerpo = tk.Frame(self, background=_SUPERFICIE, padx=12, pady=10)
        cuerpo.pack(padx=1, pady=1)
        self._cabecera = tk.Frame(cuerpo, background=_SUPERFICIE)
        self._cabecera.pack(fill="x")
        self._rejilla = tk.Frame(cuerpo, background=_SUPERFICIE, width=_ANCHO, height=_ALTO)
        self._rejilla.pack(pady=(8, 4))
        self._rejilla.grid_propagate(False)
        pie = tk.Frame(cuerpo, background=_SUPERFICIE)
        pie.pack(fill="x")
        self._boton(pie, "Hoy", lambda: self._elegir(date.today()), _ACENTO).pack(side="right")
        self._pintar()

        self.bind("<Escape>", lambda _e: self.cerrar())
        self.bind("<Button-1>", self._clic)
        self.bind("<MouseWheel>", lambda e: self._rueda(-1 if e.delta > 0 else 1))
        self.bind("<Button-4>", lambda _e: self._rueda(-1))
        self.bind("<Button-5>", lambda _e: self._rueda(1))
        self.bind("<FocusOut>", lambda _e: self.after(60, self._revisar_foco))
        x, y = ancla.winfo_rootx(), ancla.winfo_rooty() + ancla.winfo_height() + 2
        self.update_idletasks()
        x = max(0, min(x, self.winfo_screenwidth() - self.winfo_reqwidth()))
        if y + self.winfo_reqheight() > self.winfo_screenheight():     # no cabe debajo: se abre encima del campo
            y = max(0, ancla.winfo_rooty() - self.winfo_reqheight() - 2)
        self.geometry("+%d+%d" % (x, y))
        self.wait_visibility()
        self.grab_set()                                     # recibe todos los clics; al cerrar se devuelve el grab
        self.focus_force()

    # ---- piezas ----
    @staticmethod
    def _boton(padre, texto: str, accion, color: str = _TENUE, fuente=Fonts.BODY, **opciones) -> tk.Label:
        """Una etiqueta que se comporta como botón plano: se ilumina al pasar el mouse."""
        boton = tk.Label(padre, text=texto, font=fuente, foreground=color, background=_SUPERFICIE, cursor="hand2",
                         padx=8, pady=3, **opciones)
        boton.bind("<Enter>", lambda _e: boton.configure(background=_ENCIMA, foreground=_TEXTO))
        boton.bind("<Leave>", lambda _e: boton.configure(background=_SUPERFICIE, foreground=color))
        boton.bind("<Button-1>", lambda _e: accion())
        return boton

    def _celda(self, texto: str, fila: int, columna: int, accion, elegida: bool = False, hoy: bool = False) -> None:
        fondo = _ACENTO if elegida else _SUPERFICIE
        celda = tk.Label(self._rejilla, text=texto, font=Fonts.VALUE if elegida else Fonts.BODY, cursor="hand2",
                         foreground="#ffffff" if elegida else _TEXTO, background=fondo,
                         highlightthickness=1, highlightbackground=_ACENTO if hoy and not elegida else fondo)
        celda.grid(row=fila, column=columna, sticky="nsew", padx=1, pady=1)
        if not elegida:
            celda.bind("<Enter>", lambda _e: celda.configure(background=_ENCIMA))
            celda.bind("<Leave>", lambda _e: celda.configure(background=_SUPERFICIE))
        celda.bind("<Button-1>", lambda _e: accion())

    def _repartir(self, filas: int, columnas: int) -> None:
        for fila in range(8):
            self._rejilla.grid_rowconfigure(fila, weight=1 if fila < filas else 0, uniform="f" if fila < filas else "")
        for columna in range(7):
            self._rejilla.grid_columnconfigure(columna, weight=1 if columna < columnas else 0,
                                               uniform="c" if columna < columnas else "")

    # ---- vistas ----
    def _pintar(self) -> None:
        for marco in (self._cabecera, self._rejilla):
            for hijo in marco.winfo_children():
                hijo.destroy()
        {"dias": self._pintar_dias, "meses": self._pintar_meses, "anios": self._pintar_anios}[self._vista]()

    def _cabecera_con(self, anterior, siguiente, *titulos, anterior_doble=None, siguiente_doble=None) -> None:
        """Flechas a los lados (simples y, si se pasan, dobles) y, al centro, uno o más títulos clicables."""
        izquierda = tk.Frame(self._cabecera, background=_SUPERFICIE)
        izquierda.pack(side="left")
        derecha = tk.Frame(self._cabecera, background=_SUPERFICIE)
        derecha.pack(side="right")
        if anterior_doble:
            self._boton(izquierda, "«", anterior_doble, fuente=Fonts.VALUE).pack(side="left")
        self._boton(izquierda, "‹", anterior, fuente=Fonts.VALUE).pack(side="left")
        self._boton(derecha, "›", siguiente, fuente=Fonts.VALUE).pack(side="left")
        if siguiente_doble:
            self._boton(derecha, "»", siguiente_doble, fuente=Fonts.VALUE).pack(side="left")
        centro = tk.Frame(self._cabecera, background=_SUPERFICIE)
        centro.pack(expand=True)
        for texto, accion in titulos:
            self._boton(centro, texto, accion, _TEXTO, Fonts.VALUE).pack(side="left")

    def _pintar_dias(self) -> None:
        self._cabecera_con(lambda: self._mover(-1), lambda: self._mover(1),
                           ("%s ▾" % _MESES[self._mes.month - 1], lambda: self._ir("meses")),
                           ("%d ▾" % self._mes.year, lambda: self._ir("anios")),
                           anterior_doble=lambda: self._cambiar_anio(-1), siguiente_doble=lambda: self._cambiar_anio(1))
        self._repartir(7, 7)
        for columna, nombre in enumerate(_DIAS):
            tk.Label(self._rejilla, text=nombre, font=Fonts.SMALL, foreground=_TENUE, background=_SUPERFICIE
                     ).grid(row=0, column=columna, sticky="nsew")
        hoy = date.today()
        for fila, semana in enumerate(calendar.Calendar(firstweekday=0).monthdayscalendar(
                self._mes.year, self._mes.month), start=1):
            for columna, dia in enumerate(semana):
                if dia:
                    fecha = self._mes.replace(day=dia)
                    self._celda(str(dia), fila, columna, lambda f=fecha: self._elegir(f),
                                elegida=fecha == self._elegido, hoy=fecha == hoy)

    def _pintar_meses(self) -> None:
        self._cabecera_con(lambda: self._cambiar_anio(-1), lambda: self._cambiar_anio(1),
                           ("%d ▾" % self._mes.year, lambda: self._ir("anios")))
        self._repartir(4, 3)
        hoy = date.today()
        for i, nombre in enumerate(_MESES):
            self._celda(nombre[:3], i // 3, i % 3, lambda m=i + 1: self._elegir_mes(m),
                        elegida=(self._mes.year, i + 1) == (self._elegido.year, self._elegido.month),
                        hoy=(self._mes.year, i + 1) == (hoy.year, hoy.month))

    def _pintar_anios(self) -> None:
        primero = self._mes.year - self._mes.year % 12
        self._cabecera_con(lambda: self._cambiar_anio(-12), lambda: self._cambiar_anio(12),
                           ("%d – %d" % (primero, primero + 11), lambda: None))
        self._repartir(4, 3)
        for i in range(12):
            anio = primero + i
            if _ANIO_MIN <= anio <= _ANIO_MAX:
                self._celda(str(anio), i // 3, i % 3, lambda a=anio: self._elegir_anio(a),
                            elegida=anio == self._elegido.year, hoy=anio == date.today().year)

    # ---- acciones ----
    def _ir(self, vista: str) -> None:
        self._vista = vista
        self._pintar()

    def _cambiar_anio(self, anios: int) -> None:
        anio = min(max(self._mes.year + anios, _ANIO_MIN), _ANIO_MAX)
        self._mes = self._mes.replace(year=anio)
        self._pintar()

    def _mover(self, meses: int) -> None:
        total = self._mes.year * 12 + self._mes.month - 1 + meses
        anio = min(max(total // 12, _ANIO_MIN), _ANIO_MAX)
        self._mes = date(anio, total % 12 + 1, 1)
        self._pintar()

    def _elegir_anio(self, anio: int) -> None:
        self._mes = self._mes.replace(year=anio)
        self._ir("dias")

    def _elegir_mes(self, mes: int) -> None:
        self._mes = self._mes.replace(month=mes)
        self._ir("dias")

    def _rueda(self, sentido: int) -> None:
        {"dias": lambda: self._mover(sentido), "meses": lambda: self._cambiar_anio(sentido),
         "anios": lambda: self._cambiar_anio(12 * sentido)}[self._vista]()

    def _elegir(self, fecha: date) -> None:
        self.cerrar()
        self._al_elegir(fecha)

    def _clic(self, evento) -> None:
        if not self.winfo_exists():         # un día recién elegido ya la cerró
            return
        dentro = (self.winfo_rootx() <= evento.x_root < self.winfo_rootx() + self.winfo_width()
                  and self.winfo_rooty() <= evento.y_root < self.winfo_rooty() + self.winfo_height())
        if not dentro:
            self.cerrar()

    def _revisar_foco(self) -> None:
        """Se cierra si el foco salió de la ventanita (otra aplicación u otra ventana). Se espera un instante y se
        mira dónde quedó el foco."""
        if not self.winfo_exists():
            return
        try:
            foco = self.focus_get()
        except KeyError:                    # un widget interno de Tk que no es nuestro
            foco = None
        if foco is None or not str(foco).startswith(str(self)):
            self.cerrar()

    def cerrar(self) -> None:
        if not self.winfo_exists():
            return
        self.grab_release()
        anterior = self._agarrada_antes
        self.destroy()
        if anterior is not None:
            try:
                anterior.grab_set()                         # la ventana modal vuelve a ser la única activa
            except tk.TclError:
                pass


class DateField(ttk.Frame):
    def __init__(self, parent, etiqueta: str):
        super().__init__(parent)
        self._al_cambiar: Optional[Callable[[], None]] = None
        ttk.Label(self, text=etiqueta, font=Fonts.BODY).pack(anchor="w", pady=(Spacing.SM, 2))
        fila = ttk.Frame(self)
        fila.pack(fill="x")
        self._caja = ttk.Entry(fila, font=Fonts.BODY)
        self._caja.pack(side="left", fill="x", expand=True)
        self._crear_boton_calendario(fila)
        self._abierto: Optional[CalendarioEmergente] = None
        self._error = StatusMessage(self, fuente=Fonts.SMALL)
        self._error.pack(fill="x")
        self._caja.bind("<KeyRelease>", lambda _evento: self._cambio())

    def _crear_boton_calendario(self, fila) -> None:
        """El botón del calendario, pegado a la caja y con su mismo fondo y borde, para que se lea como un solo
        campo. Es una etiqueta (con el icono en gris claro) dentro de un marco que pone el borde de arriba, abajo y la
        derecha; el borde izquierdo es el de la propia caja."""
        estilo = ttk.Style()
        fondo = estilo.lookup("TEntry", "fieldbackground") or _SUPERFICIE
        borde = estilo.lookup("TEntry", "bordercolor") or _BORDE
        marco = tk.Frame(fila, background=borde)
        marco.pack(side="right", fill="y")
        self._boton = tk.Label(marco, text="📅", font=Fonts.VALUE, foreground=_TEXTO, background=fondo,
                               cursor="hand2", padx=10)
        self._boton.pack(fill="both", expand=True, padx=(0, 1), pady=1)
        self._boton.bind("<Enter>", lambda _e: self._boton.configure(background=_ENCIMA))
        self._boton.bind("<Leave>", lambda _e: self._boton.configure(background=fondo))
        self._boton.bind("<Button-1>", lambda _e: self._abrir())

    def _abrir(self) -> None:
        if self._abierto is not None and self._abierto.winfo_exists():
            self._abierto.cerrar()
            return
        self._abierto = CalendarioEmergente(self._caja, self.obtener() or date.today(), self._poner)

    def _poner(self, dia: date) -> None:
        self.establecer(dia)
        self._error.limpiar()
        self._caja.focus_set()
        self._avisar()

    def _cambio(self) -> None:
        """El usuario escribió en la caja: el error ya no vale y se avisa a quien escuche."""
        self._error.limpiar()
        self._avisar()

    def _avisar(self) -> None:
        if self._al_cambiar:
            self._al_cambiar()

    def al_cambiar(self, accion: Callable[[], None]) -> None:
        self._al_cambiar = accion

    def obtener(self) -> Optional[date]:
        try:
            return datetime.strptime(self._caja.get().strip(), FORMATO).date()
        except ValueError:
            return None

    def establecer(self, dia: date) -> None:
        self._caja.delete(0, "end")
        self._caja.insert(0, dia.strftime(FORMATO))

    def limpiar(self) -> None:
        self._caja.delete(0, "end")
        self._error.limpiar()
        self._avisar()

    def mostrar_error(self, texto: str) -> None:
        self._error.mostrar_error(texto)

    def ocultar_error(self) -> None:
        self._error.limpiar()
