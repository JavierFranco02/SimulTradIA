"""Campo de fecha con calendario: etiqueta, caja con botón de calendario (ttkbootstrap `DateEntry`) y, debajo,
el mensaje de error del campo.

    campo = DateField(padre, "Desde")
    campo.obtener()        # -> datetime.date, o None si está vacío o mal escrito
    campo.establecer(date(2026, 10, 1))

Se puede escribir a mano (dd/mm/aaaa) o elegir en el calendario. Si el calendario no se puede crear, queda una
caja de texto normal con el mismo formato: el resto de la pantalla no cambia. Es un componente aparte para poder
quitarlo o cambiarlo sin tocar las ventanas que lo usan.
"""
from datetime import date, datetime
from typing import Optional

import ttkbootstrap as ttk

from simultradia.iu.components.status_message import StatusMessage
from simultradia.iu.styles import Fonts, Spacing

FORMATO = "%d/%m/%Y"


class DateField(ttk.Frame):
    def __init__(self, parent, etiqueta: str):
        super().__init__(parent)
        ttk.Label(self, text=etiqueta, font=Fonts.BODY).pack(anchor="w", pady=(Spacing.SM, 2))
        try:
            self._calendario = ttk.DateEntry(self, dateformat=FORMATO, firstweekday=0)
            self._caja = self._calendario.entry
            self._calendario.pack(fill="x")
        except Exception:        # sin calendario: una caja de texto con el mismo formato
            self._calendario = None
            self._caja = ttk.Entry(self, font=Fonts.BODY)
            self._caja.pack(fill="x")
        self._error = StatusMessage(self, fuente=Fonts.SMALL)
        self._error.pack(fill="x")
        self._caja.bind("<KeyRelease>", lambda _evento: self._error.limpiar())

    def obtener(self) -> Optional[date]:
        try:
            return datetime.strptime(self._caja.get().strip(), FORMATO).date()
        except ValueError:
            return None

    def establecer(self, dia: date) -> None:
        self._caja.delete(0, "end")
        self._caja.insert(0, dia.strftime(FORMATO))

    def mostrar_error(self, texto: str) -> None:
        self._error.mostrar_error(texto)

    def ocultar_error(self) -> None:
        self._error.limpiar()
