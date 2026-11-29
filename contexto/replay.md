# replay: repasar un tramo pasado vela a vela y operar sin ver el futuro

> Para Claude. Al editar este archivo: solo lo estrictamente necesario (reglas en `01_base.md` §9).

Solo usuarios que operan (`exigir_operador`). Un activo por sesión, sin retroceso, intervalos 15 m / 1 h / 1 d.

## Servicio (`services/replay_service.py` + `domain/reglas/replay.py`)
- **No repite reglas de Operar**: le presta a un `OperarService` interno una cuenta, un precio y un reloj de la sesión (adaptadores `_CuentaDeSesion`, `_ActivoDeSesion`) y llama a `_operar._ejecutar`. Un `RLock` evita dos operaciones a la vez (el adaptador guarda el momento de UNA sesión). Todo lo que opera pasa antes por `_preparar(actor)` (deja el adaptador en el momento actual).
- **Sesión** (`sesiones_replay`): activo, intervalo, rango de días ya cerrados, `momento_actual` (inicio de la última vela revelada; nada posterior se lee jamás), cuenta propia (`cuentas_simuladas.es_replay=TRUE`, «Replay AAAAMMDD-HHMMSS», moneda del activo, `insertar_replay`). Una sesión en curso por usuario. Precio de mercado = cierre de la última vela revelada.
- **Crear**: valida con `validar_rango` (fecha final anterior a hoy; Yahoo solo da 59 días de 15 m y 729 de 1 h; en cripto estima el tope de velas), descarga rango + `VELAS_PREVIAS=100` con `cliente.obtener_velas(..., hasta=)` FUERA de la conexión, comprueba que haya velas y que no pasen de `TOPE_VELAS=7777` (en cualquier activo) y guarda con `PrecioRepository.reemplazar_velas_en_rango` (borra solo entre primera y última descargada). Siempre vuelve a descargar.
- **Avanzar** (hasta 1000 velas, UNA transacción): por cada vela primero SL/TP de la posición, luego órdenes límite pendientes, con máximo/mínimo (`proteccion_en_vela`, `limite_en_vela`: con hueco ejecuta a la apertura; si toca SL y TP gana el SL; lo enviado durante una vela se evalúa desde la siguiente). Ejecuta con la hora de la vela y guarda un punto de `sesiones_replay_curva`. Devuelve `ResultadoAvance` (eventos, llegó_al_final).
- **El worker NO evalúa cuentas de Replay** (`listar_pendientes_todas` y `listar_protegidas` excluyen `es_replay`).
- **Terminar**: vende lo abierto al precio actual, arma `ResultadoReplay` (rentabilidad, comprar y mantener, caída máxima, estadísticas, curva), guarda `ResumenSesion` en la fila, desactiva la cuenta y **borra** órdenes (y ejecuciones por cascada) y posiciones. Se conservan: sesión, cuenta inactiva, `operaciones_cerradas` y curva reducida a 300 puntos (`reducir_curva`, con primero y último).
- **Historial**: `listar_historial`, `detalle` (rearma el mismo `ResultadoReplay`; la caída máxima sale del resumen guardado), `eliminar_sesion` (borra cuenta; cascada). Sesiones antiguas sin resumen muestran «—».
- Cálculos de pantalla sin BD: `estimar`, `cantidad_para`. `obtener_estado` entrega todo en una llamada (`EstadoReplay`: sesión, datos del gráfico con las velas reveladas, precio, revelada/total, `EstadoOperar`, `ResumenPeriodo`). `GraficoService.con_velas` calcula indicadores de una lista ya leída.

## Pantalla (`iu/replay/`)
- **Sin sesión en curso** = historial, dentro de un `ScrollFrame`, apilado a todo el ancho: título + «Nueva sesión» (verde); lista «Sesiones anteriores» (5 filas visibles: terminada, activo, rango, rentabilidad, comprar y mantener, caída máx., operaciones, acierto) con «Eliminar»; debajo `ResultadoPanel` con el resultado de la fila elegida (cifras, curva con caída, tabla de operaciones). Sin sesiones terminadas: guía de 3 pasos. No hay ventana emergente de resultado: al terminar se vuelve al historial con la recién terminada elegida.
- **Con sesión**: misma estructura que Operar (franja con saldo, patrimonio y «Terminar sesión»; izquierda: encabezado del activo con datos del momento, controles ▶ Reproducir / +1 / +10 / velocidad / «Pausar al ejecutarse una orden» / fecha del replay, barra de progreso, gráfico con solo las velas reveladas, tablas Posición / Órdenes pendientes / Historial; derecha: ticket a todo el alto con tarjeta «En cartera»). Ticket de Operar **sin calculadora de riesgo** (leería velas de HOY).
- `ReplayController`: reproducir = pide un avance, espera, programa el siguiente (nunca dos a la vez); pausa al final o, si se marca, al ejecutarse algo. Pide todo el estado tras cada cambio, con número de petición. `elegir_sesion` pide el detalle con número (las respuestas viejas se descartan). «Nueva sesión» no se abre sola.
- `NuevaSesionDialog` usa `DateField` (`iu/components/date_field.py`): calendario propio `CalendarioEmergente` (días/meses/años; NO el `DateEntry` de ttkbootstrap, que no funciona en ventanas modales).

## Decisiones
Camino A (servicio delgado que reutiliza reglas y `OperarService`); sin escenarios rápidos; sin calculadora de riesgo; la hora de las ejecuciones es la de la vela (`ordenes.creada_en` es la real; el historial se ve por `ejecutada_en`); al terminar se conserva solo lo útil para repasar. Backtesting es otra cosa: lo compartido vive una sola vez en `domain/reglas` / `analisis`.

## Pendiente / sin verificar
- Mejoras: resolver el límite de intervalos/velas (más historial de 15 m y 1 h en Yahoo, intervalos derivados 4 h y 1 sem, revisar cobertura guardada antes de descargar); marcar compras/ventas en el gráfico; velocidad más fina; elegir vela de inicio con indicadores calientes.
- Sin verificar (solo falsos): el SQL, las descargas reales con `hasta` (Binance `until`, Yahoo `end`), el calendario y el aspecto de toda la pantalla.
