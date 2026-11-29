# backtesting: probar una estrategia con datos del pasado

> Para Claude. Al editar este archivo: solo lo estrictamente necesario (reglas en `01_base.md` §9).

Solo usuarios que operan. Solo velas **diarias y cerradas** (hay 10 años). El resultado se compara SIEMPRE con comprar y mantener.

## Motor (`backtesting/`, Python puro, sin BD ni UI)
- `motor.simular(velas, desde, reglas, capital, comision, deslizamiento, id_activo)` usa las MISMAS reglas de dinero que Operar (`domain/reglas/operaciones.py`). Las velas incluyen historia ANTES del periodo para que los indicadores ya estén calculados; hacen falta ≥2 velas en el periodo.
- Reglas del motor: señal al **CIERRE** de la vela i, orden en la **APERTURA** de i+1 (si no, mira el futuro); SL/TP con máximo y mínimo (si toca ambos gana el SL; con hueco, a la apertura); deslizamiento en entrada, salida por señal y SL (no en TP); una posición a la vez, solo larga; lo abierto se cierra al cierre de la última vela (motivo «fin del periodo»); «comprar y mantener» compra en la apertura de la primera y vende al cierre de la última con los mismos costos.
- `series.py` calcula las series de las condiciones; `resumen.construir_resultado` calcula las métricas (volatilidad y Sharpe con 365 días/año en cripto, 252 en lo demás); `serializacion.py` convierte `ResultadoBacktest` ↔ JSON (fechas como segundos UTC, dinero como texto).
- **Se guarda lo PEDIDO y lo SIMULADO; las métricas se recalculan al abrir.**

## Reglas (`domain/reglas/estrategia.py`)
Estrategia = condiciones de compra + de venta (cada grupo «Todas» o «Alguna») + stop-loss % + take-profit % + tamaño (% del capital). Condición = serie (o) serie/número con `mayor_que`, `menor_que`, `cruza_arriba`, `cruza_abajo`. `SERIES`: Precio, SMA 20/50, EMA 20/50, RSI 14, MACD, Señal MACD, Bollinger superior/media/inferior (parámetros fijos). **Las claves de `SERIES` y `OPERADORES` están guardadas en la BD: no se renombran ni se borran, solo se agregan.** Plantillas: Comprar y mantener, Cruce de medias, RSI sobreventa, Rebote en Bollinger, Cruce del MACD, En blanco.

## Servicio (`services/backtesting_service.py`)
`ejecutar` lee velas en una conexión, simula SIN conexión y NO guarda; recibe todo como TEXTO (`SolicitudBacktest`) y avisa de todos los campos incorrectos a la vez (claves en `ejecutar`: activo, desde, hasta, capital, comision, deslizamiento, entrada, salida, stop_loss, take_profit, tamano; `nombre` al guardar; `derecha` en `validar_condicion`). Menos de 30 velas en el periodo = error. `validar_condicion` (sin BD) valida lo de la ventana «Agregar condición». También `guardar_estrategia`, `guardar_resultado` (conserva las últimas 50 pruebas por usuario), `abrir`, `borrar_prueba`, `borrar_estrategia`, `obtener_estado` (pruebas + estrategias en una conexión).

## Pantalla (`iu/backtesting/`)
- `BacktestingView`: título + `ttk.Notebook` con **Nueva prueba** y **Mis pruebas (N)** (Notebook solo interno).
- **Nueva prueba** = `ttk.Panedwindow` horizontal: izquierda `NuevaPruebaView` (arranca en 400 px, mínimos 360/380; no se oculta), derecha `ResultadosView`. El formulario va en un `ScrollFrame`: 1 plantilla (o «Mía · nombre») con descripción · 2 activo + desde/hasta (día/mes/año, atajos 1 año/3 años/5 años/Todo) · 3 capital, comisión %, deslizamiento % · 4 cuándo comprar · 5 cuándo vender · 6 stop-loss %, take-profit %, % del capital. Abajo, siempre visible: «Qué hará esta estrategia» (lenguaje simple, se actualiza al escribir) y botones «Guardar estrategia» / «Ejecutar backtest».
- **Condiciones**: `GrupoCondicionesView` = «Todas/Alguna» + tabla de frases + «+ Agregar condición» (abre `CondicionDialog`: indicador, qué debe pasar, contra qué —otro indicador o un número—, con ayuda corta) y «Quitar». Sin recuadro con la frase resultante (decisión del usuario).
- **Resultados**: veredicto (verde si le ganó a comprar y mantener sin perder dinero; rojo SOLO si perdió dinero y no le ganó; amarillo en lo demás; aviso si <10 operaciones), 6 cifras en 2 filas, selector «Capital» / «Precio y señales» con la caída debajo (alto fijo 360 px), tablas Riesgo y Operaciones, lista de operaciones simuladas (doble clic marca la operación), «Guardar resultado». Todo en un `ScrollFrame`.
- **Mis pruebas**: pruebas guardadas («Ver resultados» rellena el formulario y muestra el resultado en Nueva prueba; «Borrar») y estrategias («Usar en una prueba nueva», «Borrar»).
- `BacktestingController`: no refresca solo (es el pasado); pide estado al abrir y tras guardar/borrar; ejecutar en hilo con botón «ocupado», sin cambiar de pestaña; elegir plantilla solo reescribe reglas (sin servicio); el nombre repetido sale bajo el campo del diálogo.
- Gráfico: `BacktestChart` + `backtest_render.dibujar_backtest` (sin Tk). Textos en `iu/backtesting/textos.py` (puro); `ajuste.ajustar_texto` parte textos largos según el ancho.

## Decisiones
Constructor de reglas con listas desplegables (sin fórmulas) pensado para principiantes. Dos tablas (`estrategias`, `backtests` con `detalle` JSON) en vez de las tres de la guía. Descartado por ahora: optimizar parámetros (sobreajuste), comparar dos pruebas, otros intervalos, parámetros editables de indicadores, vender una parte, varias posiciones.

## Pendiente / sin verificar
Mejoras (sin decidir): comparar dos pruebas; otros intervalos (1 h tiene 365 días, 15 m 60); parámetros editables; optimización con walk-forward; condiciones con desplazamiento («RSI de hace 3 velas»); glosario. Sin verificar: ancho de las filas de condiciones con la ventana mínima (900 px), gráfico dentro del marco que se desplaza, rueda del mouse sobre tablas, SQL de `backtesting_repository` contra PostgreSQL real.
