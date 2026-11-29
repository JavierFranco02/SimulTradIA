# contexto/portafolio: servicio, métricas y pantalla

> Para Claude. Al editar este archivo: solo lo estrictamente necesario (reglas en `01_base.md` §9).

## Servicio (`PortafolioService`, solo usuarios que operan: `exigir_operador`)
- **Curva** de `snapshots_portafolio` (clave `id_cuenta`+`momento`): una foto por MINUTO (saldo, valor de posiciones, patrimonio). La guardan el worker cada 60 s (`guardar_snapshots`, job tras actualizar precios) y `obtener_portafolio` al abrir/refrescar (reescribe la fila del minuto), así la curva avanza con el worker apagado. Si la primera foto es posterior a `creada_en`, la curva arranca con el capital inicial. **No se reconstruye el pasado.** Posiciones sin precio se valoran a su costo.
- **Compactación**: una vez por hora, lo de más de 7 días queda en UNA foto por hora (`SnapshotRepository.compactar`, función de ventana).
- **Métricas** (`analisis/metricas.py` y `domain/reglas/portafolio.py`, Python puro; las reutiliza Backtesting): rentabilidad (vs capital inicial), exposición, caída máxima, volatilidad anual y Sharpe (retornos diarios, último valor de cada día UTC, sin tasa libre, 365 días/año, `None` con <20 días o sin movimiento), estadísticas de operaciones (tasa de aciertos, factor de beneficio, ganancia/pérdida media, por operación, mejor/peor). **Operación cerrada = una venta**; ganadora = ganancia realizada > 0. Comisiones pagadas = ventas cerradas + compras de lo que aún se tiene.
- `obtener_portafolio` entrega todo en una conexión. No se guardan `rentabilidad_pct` ni `drawdown_pct` (se calculan al leer).
- Descartados: Sortino, relación ganancia/pérdida, márgenes, modo «%» del gráfico (podría volver en Backtesting; sigue descartado).

## Pantalla (`PortafolioView`, `ttk.Notebook` con 2 pestañas)
- **Resumen**: franja de seis cifras (Patrimonio, Rentabilidad, Saldo disponible, En posiciones, P&L no realizado, P&L realizado; verde/rojo si tienen signo). Izquierda: toggles **1 día / 1 sem / 1 mes / Todo** (inicia «1 día») + curva con panel «caída desde el máximo». Derecha, dos tablas apiladas: **«Riesgo»** (Caída máxima, Volatilidad anual, Sharpe, Exposición) y **«Operaciones»** (Operaciones cerradas, Tasa de aciertos, Factor de beneficio, Ganancia media, Pérdida media, Por operación, Mejor/peor, Comisiones). Nota única: volatilidad y Sharpe necesitan 20 días. Lo no calculable sale «—».
- **Operaciones cerradas**: cada venta con ganancia y %, de la más nueva a la más vieja. Posiciones y órdenes siguen en Operar.
- **Gráfico** (`EquityChart` + `equity_render.dibujar_curva`, sin Tk): línea verde si patrimonio ≥ capital inicial, roja si no; escala vertical ajustada a lo visible (+8 %), línea punteada del capital inicial solo si cabe; eje X en tiempo real con marcas redondas y etiquetas bajo CADA panel; texto al pasar el mouse (fecha, hora, patrimonio, saldo, posiciones). El rango solo cambia el dibujo.
- `PortafolioController` pide el resumen cada 15 s, una consulta a la vez; fallo repetido se avisa una vez.
- Si hay reinicio de cuenta, debe borrar también sus fotos.
