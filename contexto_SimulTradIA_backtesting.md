# Cambios al contexto por Backtesting v1 (pegar en `contexto_SimulTradIA.md`)

Cada bloque dice DÓNDE va. No reabre ninguna decisión anterior.

---

## En 1 · «Alcance funcional» → ya dice «backtesting con constructor visual de reglas y comparación contra comprar y mantener»: sin cambios.

## En 4.1 (tabla de capas) · fila **Análisis**
Agregar al final de «Hace»: `y la simulación del backtesting (backtesting/: motor, series, resumen)`.
(`backtesting/` deja de ser «previsto»: ver 4.2.)

## En 4.2 (Carpetas)

Sustituir la línea de `backtesting/` por:
```
  backtesting/       motor.py (simula vela por vela, puro), series.py (indicadores que usan las condiciones),
                     resumen.py (métricas del resultado), serializacion.py (resultado <-> JSON), textos en iu/backtesting
```
Agregar en `domain/entities/`: `estrategia_entity` (Estrategia), `backtest_entity` (PuntoBacktest, OperacionSimulada, ResultadoBacktest, BacktestGuardado).
Agregar en `domain/reglas/`: `estrategia.py` (catálogo de series y operadores, condiciones, plantillas, reglas <-> dict).
Agregar en `domain/enums.py`: `MotivoSalida`.
Agregar en `repositories/`: `backtesting_repository` (estrategias y backtests).
Agregar en `services/`: `backtesting_service`.
Agregar en `iu/`:
```
    backtesting/     backtesting_view (Notebook: Nueva prueba · Mis pruebas; «Nueva prueba» es un panel dividido formulario | resultados),
                     backtesting_controller, nueva_prueba_view (formulario), resultados_view, mis_pruebas_view,
                     condiciones (GrupoCondicionesView: tabla de frases + Agregar/Quitar), condicion_dialog (ventana para armar
                     una condición), nombre_dialog (guardar con nombre), ajuste (texto que se parte según el ancho),
                     textos (puro), pantallas.py
```
Agregar en `iu/components/`: `BacktestChart` (+ `backtest_render.py`: dibuja con matplotlib, sin tkinter).
Agregar en `database/`: `backtesting.sql` = tablas REALES de Backtesting (`estrategias`, `backtests`; se ejecuta una vez).
Agregar en `tests/`: carpeta `backtesting/` (con `__init__.py`).

## En 4.3 (Piezas que conviene entender) · agregar

- **Backtesting (motor):** `backtesting/motor.simular(velas, desde, reglas, capital, comision, deslizamiento)` es Python puro y usa las
  MISMAS reglas de dinero que Operar (`domain/reglas/operaciones.py`). Reglas del motor:
  la señal se evalúa al CIERRE de la vela i y la orden se ejecuta en la APERTURA de la vela i+1 (si no, el resultado mira
  el futuro); stop-loss y take-profit se revisan con el máximo y el mínimo de cada vela (si toca los dos en la misma
  vela gana el stop-loss; un hueco se ejecuta a la apertura); el deslizamiento afecta a entrada, salida por señal y
  stop-loss, no al take-profit; una posición a la vez, solo larga; lo que quede abierto se cierra al cierre de la última
  vela (motivo «fin del periodo»). «Comprar y mantener» compra en la apertura de la primera vela y vende al cierre de la
  última, con los mismos costos. Las velas incluyen historia ANTES del periodo para que los indicadores ya estén calculados.
- **Backtesting (reglas):** una estrategia = condiciones de compra + condiciones de venta (cada grupo «Todas» o «Alguna») +
  stop-loss % + take-profit % + tamaño (% del capital). Una condición compara una serie con otra serie o con un número:
  `mayor_que`, `menor_que`, `cruza_arriba`, `cruza_abajo`. Series disponibles (parámetros fijos): Precio, SMA 20/50,
  EMA 20/50, RSI 14, MACD, Señal MACD, Bollinger superior/media/inferior (`domain/reglas/estrategia.SERIES`).
  **Las claves de SERIES y OPERADORES quedan guardadas en la base: no se renombran ni se borran, solo se agregan.**
  Plantillas: Comprar y mantener, Cruce de medias, RSI sobreventa, Rebote en Bollinger, Cruce del MACD, En blanco.
- **Backtesting (servicio):** `BacktestingService` (solo para quien opera: `exigir_operador`). `ejecutar` lee las velas diarias
  CERRADAS en una conexión, simula SIN conexión y NO guarda nada; recibe todo como texto (`SolicitudBacktest`) y avisa de
  todos los campos incorrectos a la vez (claves: activo, desde, hasta, capital, comision, deslizamiento, entrada, salida,
  stop_loss, take_profit, tamano, nombre). Con menos de 30 velas en el periodo avisa. `guardar_estrategia`, `guardar_resultado`
  (conserva las últimas 50 pruebas por usuario), `abrir`, `borrar_prueba`, `borrar_estrategia`, `obtener_estado`.
  Solo velas DIARIAS (hay 10 años guardados). Volatilidad y Sharpe: 365 días al año en cripto, 252 en lo demás
  (`analisis/metricas` ahora recibe `dias_al_ano`; Portafolio sigue con 365).
- **Backtesting (guardado):** de cada prueba se guarda lo PEDIDO y lo SIMULADO (curva y operaciones) en la columna JSON
  `backtests.detalle`; las métricas se recalculan al abrirla (`serializacion.desde_dict` -> `resumen.construir_resultado`). Las columnas
  sueltas (rentabilidad, caída...) solo sirven para listar «Mis pruebas» sin leer el detalle.
- **Backtesting (pantalla):** título «Backtesting» y un `ttk.Notebook` con dos pestañas: **Nueva prueba** y **Mis pruebas**.
  - **Nueva prueba** = `ttk.Panedwindow` horizontal: a la IZQUIERDA el formulario (arranca en 400 px; el borde se arrastra, con mínimos de 360 px
    el formulario y 380 px los resultados; NO se puede ocultar) y a la DERECHA los resultados, para ajustar una regla, ejecutar y ver el efecto
    sin cambiar de pestaña. Antes de ejecutar, el panel derecho dice qué hacer.
  - **Formulario** (una columna en un `ScrollFrame`): 1 · plantilla (o estrategia guardada, «Mía · nombre») con su descripción; 2 · activo, desde/hasta
    (día/mes/año) y atajos 1 año / 3 años / 5 años / Todo; 3 · capital, comisión %, deslizamiento %; 4 · cuándo comprar y 5 · cuándo vender;
    6 · stop-loss %, take-profit %, % del capital. Abajo, siempre visible: «Qué hará esta estrategia» (texto en lenguaje simple que se actualiza al
    escribir) y los botones «Guardar estrategia» y «Ejecutar backtest».
  - **Condiciones (secciones 4 y 5):** «Todas / Alguna», una TABLA (`DataTable`, una columna) con cada condición escrita como frase («SMA 20 cruza arriba
    SMA 50») y, debajo, «+ Agregar condición» y «Quitar» (se activa al elegir una fila; borra esa fila). «+ Agregar condición» abre `CondicionDialog`:
    1 · qué indicador, 2 · qué debe pasar, 3 · contra qué se compara («Otro indicador» = una lista, «Un número» = una caja), con una ayuda corta bajo
    el indicador y la comparación (`textos.DESCRIPCION_SERIE` y `DESCRIPCION_OPERADOR`). **No** lleva un recuadro con la frase resultante (decisión del usuario).
    El controlador comprueba la condición con `BacktestingService.validar_condicion` (sin base de datos, al instante): si el número está mal, el error
    sale bajo el campo y la ventana sigue abierta; si está bien, se cierra y la condición pasa a la tabla.
  - **Resultados:** veredicto en una frase (verde si le ganó a comprar y mantener sin perder dinero; rojo SOLO si la estrategia perdió dinero y no le ganó; amarillo en los demás casos: ganó pero menos que comprar y mantener, no operó o empató) con una advertencia si hubo
    menos de 10 operaciones; seis cifras en dos filas de tres; selector del gráfico «Capital» (estrategia contra comprar y mantener) / «Precio y señales»
    (▲ compra, ▼ venta) con la caída desde el máximo debajo (alto fijo de 360 px: el panel se desplaza, el gráfico no se aplasta); tablas «Riesgo» y
    «Operaciones» una al lado de la otra; lista de operaciones simuladas (fila entera verde o roja; doble clic marca la operación en el gráfico).
    Botón «Guardar resultado» (pide un nombre).
  - **Mis pruebas:** pruebas guardadas («Ver resultados», que rellena el formulario y muestra el resultado en «Nueva prueba» para repetirla con ajustes;
    «Borrar») y estrategias guardadas («Usar en una prueba nueva», «Borrar»).
  - `BacktestingController`: no refresca solo (es el pasado); pide el estado al abrir y tras guardar o borrar; ejecutar corre en segundo plano con el botón
    «ocupado» y NO cambia de pestaña. Errores de validación del formulario: un diálogo con todos los mensajes; el nombre repetido sale bajo el campo de
    la ventana de nombre.
  - Con la ventana al mínimo (900 px) los resultados quedan angostos pero se desplazan; si hace falta más, se arrastra el borde.
  - Backtesting no lo ve el administrador (`_SOLO_USUARIOS` en `iu/shell/pantallas.py`).

## En 7 (Decisiones) · agregar al final

61. **Backtesting v1 (noviembre de 2026).** Motor puro que reutiliza las reglas de dinero de Operar; señal al cierre y ejecución en la
    apertura siguiente (sin mirar el futuro); solo velas diarias cerradas; una posición a la vez, solo larga. Constructor de reglas
    con condiciones armadas en una ventana (listas desplegables, sin escribir fórmulas), mostradas en una tabla de frases, «Todas/Alguna» y plantillas, pensado para principiantes: la pantalla
    explica la estrategia en lenguaje simple y el resultado se compara SIEMPRE con comprar y mantener. Se guardan estrategias y pruebas
    (máximo 50 pruebas por usuario). **Se descartaron por ahora:** optimizar parámetros (invita al sobreajuste), comparar dos pruebas,
    otros intervalos, parámetros editables de los indicadores (SMA 20/50, RSI 14... son fijos), vender solo una parte, varias posiciones.
    **Tablas:** dos (`estrategias`, `backtests` con una columna JSON `detalle`) en lugar de las tres de la guía (`backtest_resultados`,
    `backtest_curva_capital` y `backtest_operaciones` no existen): la curva y las operaciones solo se leen completas.

## En 8 (Base de datos) · agregar

- **Las de Backtesting, definidas de verdad en `database/backtesting.sql`** (se ejecuta una vez sobre la base real; reemplazan a las de la guía):
  - `estrategias`: `id_estrategia`, `id_usuario` (FK, CASCADE), `nombre` (único por usuario), `reglas` JSON, `creada_en`.
  - `backtests`: `id_backtest`, `id_usuario` (FK, CASCADE), `id_activo` (FK), `nombre`, `fecha_inicio`, `fecha_fin`, `capital_inicial`, `capital_final`,
    `rentabilidad_pct`, `rentabilidad_bh_pct` (la de comprar y mantener), `caida_maxima_pct`, `num_operaciones`, `detalle` JSON (lo pedido, la curva y las
    operaciones), `creado_en`. Índice `(id_usuario, creado_en DESC)`. Se conservan las últimas 50 por usuario.

## En 9 (Pruebas) · agregar

- **Backtesting:** `tests/backtesting/test_motor.py` (señales sin mirar el futuro, stop-loss, take-profit, huecos, costos, comprar y mantener, ida y vuelta por JSON),
  `tests/services/test_backtesting_service.py` (validación por campo, periodo, guardado, permisos), `tests/iu/test_backtesting_controller.py`,
  `tests/iu/test_backtesting_textos.py` y `tests/iu/test_backtest_render.py` (dibuja de verdad con matplotlib).

## En 11 (Estado actual y pendientes) · agregar en «Hecho»

- **Backtesting v1:** ver 4.3. Pendiente de validar en pantalla por el usuario (ver «Deuda técnica»).

**Pendiente de Backtesting (mejoras, sin decidir)**
- Comparar dos pruebas; otros intervalos (1 h tiene 365 días y 15 m, 60); parámetros editables de los indicadores; optimización con validación fuera de
  muestra (walk-forward, como la IA); condiciones entre indicadores con desplazamiento («RSI de hace 3 velas»).
- Glosario con tooltips para los términos (caída máxima, Sharpe, factor de beneficio...).

**Deuda técnica (agregar):** la pantalla de Backtesting solo se probó con widgets falsos (armado y flujo completo contra servicios con repositorios en
memoria). Falta verlo en pantalla: ancho de las filas de condiciones con la ventana mínima (900 px), el gráfico dentro del marco que se desplaza, la rueda
del mouse sobre las tablas (mueve la tabla y la página) y el SQL de `backtesting_repository` contra PostgreSQL real.
