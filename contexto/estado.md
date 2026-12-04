# estado: pendientes y deuda técnica (lo hecho está en el código)

> Para Claude. Al editar este archivo: solo lo estrictamente necesario (reglas en `01_base.md` §9).

Hecho = todo lo que está en el código y en los demás `.md` (incluidos Replay, Backtesting e Inicio). Aquí solo lo que falta.

## Orden de lo que falta
Watchlist → noticias → Coach → Glosario con tooltips. Más adelante: **moneda de la aplicación** configurable con tasa de cambio. Cada pantalla nueva sigue `ui_diseno.md` (mockup primero).

## Mejoras pendientes por módulo
- **Inicio**: guía de 3 pasos para el usuario sin operaciones; mover la tercera tarjeta debajo en ventanas angostas; si se quiere «usuarios por día», hay que guardar un registro de accesos.
- **Operar**: mercado cerrado (propuesta: `domain/reglas/horarios.py` con `mercado_abierto(tipo, ahora)`; acciones/ETF/bonos en horario de Nueva York, requiere `backports.zoneinfo` en 3.8; avisar si el precio está viejo); avisos al ejecutarse/rechazarse una orden o saltar un SL; cancelar órdenes de venta pendientes al cerrar la posición; orden por monto; varios SL/TP; stop de compra y stop-límite; reservar saldo en límites.
- **Portafolio**: foto en cada operación ejecutada (toca `OperarService`; solo si lo pide); modo «%»; pestaña «Por activo»; ordenar por columna; glosario.
- **Rediseño visual**: cantidad con 10 decimales al usar Máx./% (decidir decimales según precio); subtítulo de Mercado; modo reducido de la lista; color solo en «Var. %» (descartado); verificar en pantalla `texto_normal`, etiquetas del eje X y ancho del ticket (340 px) con ventana mínima; barra lateral ocultable (opcional).
- **Administración**: reiniciar cuenta (borrar órdenes, posiciones, operaciones cerradas y fotos; devolver saldo; `reiniciada_en`; considerar cuentas de Replay), detalle de usuario, estado de datos por activo y recargar velas de uno, historial de errores de ingesta, ritmo editable por fuente, auditoría, revalidar al `actor` contra la BD, glosario. **Cambiar rol (propuesta sin aprobar)**: al ascender se conserva la cuenta simulada sin usarse; al volver a usuario se reutiliza o se crea una nueva en la misma transacción; no cambiar el propio rol ni dejar sin admins.
- **IA**: volatilidad por hora; sentimiento de noticias; coach.

## Deuda técnica
- Renombrar `UsuarioService` → `AuthService` y usar `validacion.py` (aplazado al final).
- `yfinance` no probado contra internet real; Binance puede estar bloqueado en algunos países.
- Lo visual nunca lo ha visto Claude: lo valida el usuario; si algo se ve mal, pasa captura.
- Sin verificar contra PostgreSQL real: SQL de IA de volatilidad (índice único por día UTC), `SnapshotRepository.compactar`, SQL de Replay y Backtesting, SQL de `ActividadRepository` (Inicio); `explicar` con `pred_contrib` no probado con LightGBM real.
- Activos en otra moneda (USDJPY=X, USDCAD=X, ^GDAXI, ^N225) no se pueden operar hasta que haya conversión.
- Si cambian las features de IA (`NOMBRES_FEATURES`), hay que reentrenar: `PrediccionVolatilidadService` omite modelos entrenados con otras features.
