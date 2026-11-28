"""Un texto largo que se parte en líneas según el ancho que tenga su recuadro (en cualquier tamaño de ventana)."""


def ajustar_texto(marco, etiqueta, margen: int = 24) -> None:
    """Cada vez que `marco` cambia de ancho, `etiqueta` recalcula dónde cortar sus líneas."""
    marco.bind("<Configure>", lambda evento: etiqueta.configure(wraplength=max(evento.width - margen, 200)), add="+")
