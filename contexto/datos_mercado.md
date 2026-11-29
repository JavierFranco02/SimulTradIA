# datos_mercado: ingesta, worker, Mercado y gráfico (Operar está en `operar.md`)

> Para Claude. Al editar este archivo: solo lo estrictamente necesario (reglas en `01_base.md` §9).

## Datos e ingesta
- Cada activo tiene una fuente (`activos.id_fuente` → `fuentes_datos`; Binance cripto, Yahoo el resto). `fuentes_datos.nombre` enlaza con el cliente en `composition.py`. Fuente nueva = cliente en `clients/` + registro en `composition.py` + fila en `fuentes_datos`.
- `IngestaService` agrupa activos por fuente y pide a cada cliente a su ritmo (Binance: precios 2 s, velas 60 s; Yahoo: 30 s y 300 s; fijo en el código). Si una fuente/activo falla se registra y los demás siguen. Fuente deshabilitada no se consulta. Guardar velas = borrar rango + insertar en una transacción.
- Velas guardadas: 15 m (60 días), 1 h (365), 1 d (3650). **4 h y 1 sem no se guardan**: se arman agrupando 1 h y 1 d (`domain/reglas/intervalos.py`).
- Cotización (`cotizaciones_actuales`, UNA fila por activo) no depende del intervalo; operar es siempre al precio actual. "Tiempo real" = el worker escribe el precio cada pocos segundos y la UI lo lee (gráfico 2 s; lista y Operar 3 s); sin websocket. Vela en vivo = última vela con el precio aplicado (`analisis.velas.aplicar_precio`); solo la cripto abre velas nuevas en vivo.
- Worker (`worker.py`): cada 2 s precios + órdenes pendientes/SL/TP; cada 60 s velas (en su hilo) y fotos del patrimonio; cada hora IA (en su hilo). Bucle simple (no APScheduler).
- Admin puede agregar activos (el ticker debe cumplir `PATRON_TICKER` y existir en la fuente), probar fuente, cambiar fuente (borra velas y cotización).

## Mercado (pantalla)
Título «Mercado» y `ttk.Panedwindow` horizontal. **Izquierda**: encabezado «Activos» + «◀», lista (buscador, categoría, pestañas Todos/Suben/Bajan/Volumen, tabla ordenable: Activo, Nombre, Precio, Var. %). **Derecha**: gráfico y debajo barra con **«Operar AAPL»** (verde, derecha, solo usuarios que operan; la arma `MercadoView`). Oculta, la lista deja un riel con «▶» y recuerda su ancho. `ListaController` y `GraficoController` se enlazan en `iu/mercado/pantallas.py`. Cada petición lleva número; las respuestas viejas se descartan. El admin ve Mercado pero no el botón.

## Gráfico (`GraficoActivoView`, compartido por Mercado y Operar)
Encabezado + estadísticas + barra + dibujo (ver `ui_diseno.md`). Dibujo en `candle_render.dibujar_velas` (matplotlib sin Tk): velas + SMA 20, EMA 50, Bollinger; paneles opcionales volumen, RSI 14, MACD (12,26,9). Eje X con hora («16:30», y fecha al cambiar el día) en intradía o fecha (y año al cambiar) en diario+. Parámetros en `domain/reglas/indicadores.py`. `float` solo para dibujar. Sin volumen no se dibuja su panel (divisas/índices).
