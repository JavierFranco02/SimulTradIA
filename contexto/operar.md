# operar: servicio, reglas y pantalla de Operar

> Para Claude. Al editar este archivo: solo lo estrictamente necesario (reglas en `01_base.md` §9).

El gráfico de Operar es `GraficoActivoView` (ver `datos_mercado.md`); aquí solo el ticket y las tablas.

## Operar: servicio y reglas (`OperarService` + `domain/reglas/operaciones.py`)
- **Orden a mercado**: se ejecuta en el acto contra `cotizaciones_actuales` en UNA transacción que bloquea la cuenta (`FOR UPDATE`). Todas las validaciones ANTES de escribir. Deja `ordenes` + `ejecuciones`; una venta deja una fila en `operaciones_cerradas` (por cada venta, total o parcial).
- **Comisión** (`cuentas_simuladas.comision_pct`, 0,1 %) al comprar y vender. El precio promedio NO incluye comisiones: se acumulan en `posiciones.comisiones_pagadas` y al vender se descuenta la parte proporcional. **Deslizamiento** (`deslizamiento_pct`, 0): la compra paga más, la venta recibe menos; solo en mercado y stop-loss.
- **Orden límite**: queda PENDIENTE; el worker la ejecuta al precio de mercado del momento cuando se alcanza (compra espera a que baje, venta a que suba). Límite de compra < precio actual, de venta > (si no, a mercado). **No reserva saldo**: se valida al enviar y al ejecutar; si falla al ejecutar queda `rechazada` con `motivo_rechazo` (solo ahí se guardan rechazadas; al enviar es error en pantalla).
- **SL/TP son niveles de la POSICIÓN** (no órdenes hijas): se ponen al comprar (también con compra límite) o con «Editar SL/TP»; al tocarlos el worker vende toda la posición y deja una orden `stop_loss`/`take_profit`. Compra sin niveles conserva los previos. Un SL y un TP por activo.
- **Worker** `evaluar_pendientes()` (sin actor, cada 2 s): cada orden/posición en su transacción. **Bloqueo: primero cuenta, luego orden.**
- **Una sola moneda**: activos en otra moneda (USDJPY=X, USDCAD=X, ^GDAXI, ^N225) se rechazan; no hay conversión (decisión 43: la moneda del activo no se edita).
- **Calculadora de riesgo** (solo compras): `sugerir_stop` = 2 ATR (14, Wilder, velas diarias) bajo el precio de entrada; `cantidad_por_riesgo` = unidades para perder como mucho un % del **patrimonio** (saldo + posiciones) si llega al stop; cuenta caída + comisiones de compra y venta, no deslizamiento; si el saldo no alcanza, compra lo que alcance y avisa.
- `estimar`, `cantidad_para`, `cantidad_por_riesgo` trabajan con el `ResumenOperar` ya leído (sin BD). `obtener_estado` entrega en UNA conexión: resumen, posiciones con P&L, pendientes, historial y patrimonio.
- Decisiones: mercado cerrado NO se controla (usa último precio guardado); admin no opera; SL/TP en la posición.

## Operar: pantalla
- Arriba, franja: «Operar» a la izquierda; **Saldo disponible** y **Patrimonio** a la derecha (rótulo pequeño + cifra VALUE). Debajo, panel horizontal: izquierda gráfico + pestañas (Posiciones abiertas / Órdenes pendientes / Historial, con borde vertical arrastrable, gráfico ~66 % del alto al abrir); derecha **ticket** de 340 px en `ScrollFrame`.
- **Ticket**: selector de Activo · línea «Tienes N X» + P&L · Comprar/Vender (toggles) · Tipo (Mercado/Límite) con Precio límite al lado solo si es Límite · Cantidad con «Máx.» y 25/50/75 % · [Comprar] SL y TP · [Comprar] Calculadora de riesgo plegable (empieza plegada) · [Vender] nota sobre «Editar SL/TP» · tarjeta resumen (precio, monto, comisión [+desliz.], total «Total a pagar»/«Recibirás», saldo después, «Riesgo hasta el stop» solo comprar / «Ganancia estimada» solo vender) · error de estimación en rojo · botón «Enviar orden de compra/venta».
- **Regla**: el ticket OCULTA lo que no aplica; bloques con `pack(before=tarjeta_resumen)`; campos del resumen con `grid_remove()/grid()`.
- Al pasar a Vender se propone la posición entera (`OperarController.cambiar_lado`); al volver a Comprar o sin posición, la caja se vacía.
- Tablas: botones DEBAJO de la tabla (Cerrar posición, Editar SL/TP, Cerrar todas; Cancelar orden). Doble clic en posición abre SL/TP (ventana emergente `Dialogo`). Antes de enviar se valida y se confirma.
- `OperarController` refresca todo cada 3 s con UNA llamada y recalcula la estimación al escribir; el gráfico lo maneja `GraficoController` (conectado en `iu/operar/pantallas.py`). `navegador.ir_a("operar", id_activo=5)` abre con activo elegido.
- **Orden de armado en `OperarView.__init__`**: el ticket se crea ANTES que el centro (`_crear_tablas` llama a `_actualizar_botones`, que lee `_boton_enviar`).
