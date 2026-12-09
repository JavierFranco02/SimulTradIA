# inicio: pantalla de Inicio (usuario y administrador)

> Para Claude. Al editar este archivo: solo lo estrictamente necesario (reglas en `01_base.md` §9).

Una sola sección «inicio» (`iu/inicio/pantallas.py`) que elige la vista según `session.es_admin`. Responde UNA pregunta: el usuario, «¿cómo voy?»; el admin, «¿está todo funcionando?». **No copia las otras secciones**: cada bloque es un resumen con un enlace «▸» a la sección donde está el detalle (no se repiten botones del menú). Las posiciones y las órdenes viven en **Operar**, no en Portafolio.

## Servicio (`services/inicio_service.py`, `InicioService`)
- **No repite reglas: arma el resumen con otros servicios** (se llaman uno tras otro, nunca dos conexiones a la vez). Usuario (`exigir_operador`): `PortafolioService.obtener_portafolio` (curva, patrimonio, P&L), `OperarService.listar_posiciones`, `PrediccionVolatilidadService.resumen` (solo las señales de SUS activos), cotizaciones + velas de 1 h (mini-gráficos de «Mercado hoy»). Admin (`exigir_admin`): `estado_ciclo`, `resumen` de volatilidad, `FuenteRepository`, `UsuarioRepository.listar`, `OrdenRepository.listar_pendientes_todas`, `PosicionRepository.listar_protegidas` y `ActividadRepository`.
- `resumen_usuario` / `resumen_admin` devuelven todo de una vez (`ResumenInicioUsuario` / `ResumenInicioAdmin`, en `domain/entities/resumen_inicio_entity.py`). Las pantallas se refrescan cada 15 s con UNA llamada.
- Reglas puras en `domain/reglas/inicio.py`: fuente «al día» = último precio < 3 veces su ritmo (mínimo 10 s); worker «en marcha» = último precio < 30 s; resultado de 24 h contra el último punto de la curva con ≥24 h (si no, el primero); reparto del dinero por tipo (sin precio = a lo que costó); «sin stop-loss» cuenta posiciones sin SL; veredicto del modelo («peor» si en vivo mejora 10 puntos menos que en la prueba).
- `ActividadRepository` (`repositories/actividad_repository.py`): solo TOTALES de cuentas reales (`NOT es_replay`): órdenes por tipo/estado y motivos de rechazo de 24 h, activos más operados, sesiones de Replay y backtests de 24 h, posiciones abiertas por activo, última vela por activo, fotos del patrimonio, tamaño de la base (`pg_database_size`). El admin nunca ve datos de una persona.

## Decisiones
- **Antigüedad por fuente, no por activo**: `cotizaciones_actuales.actualizado_en` se reescribe en cada pasada del worker aunque el mercado esté cerrado, así que por activo engaña. Por eso «Activos con problemas» solo lista: sin ninguna cotización, deshabilitado con posiciones abiertas y (solo cripto, que no cierra) velas de 1 h con más de 3 h de atraso.
- No hay gráfico de usuarios por día: `ultimo_login_en` solo guarda el último acceso. Se muestran «entraron en 24 h», «sin entrar hace más de 30 días» y «registrados en 24 h».
- **`ScrollFrame` conserva la posición**: recuerda hasta dónde bajó la persona (solo cuando ella se desplaza) y vuelve ahí cuando el contenido cambia de tamaño. Antes, cualquier refresco que volviera a armar una tarjeta mandaba la pantalla arriba.
- Descartado: botones de acceso rápido, selector 24 h / 7 d / Todo en Inicio (eso es de Portafolio) (el menú ya los tiene), contraseñas temporales pendientes, cobertura por activo, órdenes/replays de TODOS como cifra suelta sin contexto.

## Pantalla usuario (`inicio_usuario_view.py`, `ScrollFrame`)
- Título = saludo con la hora y el primer nombre; subtítulo «Precios actualizados hace…».
- Fila 1: patrimonio (cifra grande, resultado de 24 h y línea de las últimas 24 h) y «Cómo está repartido tu dinero» (el anillo compartido con Portafolio, `iu/components/distribution_render.dibujar_distribucion`, en su modo `resumido=True`: anillo + nombre y % de cada tramo, sin barras ni importes, para que el patrimonio conserve el ancho principal (3 de 5); lo alimenta `tramos_reparto`; debajo, «Resultado sin vender / ya vendido»). El modo completo (con barras) lo usa Portafolio. El gráfico reparte su espacio en píxeles, así que la vista lo redibuja al cambiar de tamaño. Los gráficos son `FigureView` de matplotlib; su alto/ancho se fija con `pack_propagate(False)` para que el lienzo no ensanche la tarjeta. **La línea de patrimonio NO es el `EquityChart` de Portafolio** (solo 24 h, sin selector ni panel de caída) **pero comparte su dibujo de línea** (`components/equity_line_render.dibujar_linea_patrimonio`, también usado por Portafolio y Replay): referencia = patrimonio de hace 24 h (`dibujar_patrimonio_24h`; sin referencia, el de la curva), sombreado verde/rojo contra ella, escala que siempre la incluye y huecos de datos (worker apagado) punteados sin inventar puntos.
- «Mercado hoy»: seis tarjetas (`Card` + `Sparkline` de 24 velas de 1 h), arriba las que suben y abajo las que bajan, ENCIMA de «Mis posiciones».
- «Mis posiciones»: `DataTable` de 6 filas con Activo, Valor, P&L, P&L % y Stop-loss (la tabla completa está en Operar). Los TOTALES van en una franja `MetricGrid` debajo de la tabla, fuera de ella: siempre se ven aunque la tabla tenga scroll. Sin posiciones: texto + «Ir a Mercado ▸».
- «Mañana en tus activos» a todo el ancho, en bloques de 3 por fila (`Medidor` con marca en 1×).
- **Los refrescos actualizan en su lugar**: cada bloque que cambia de forma (tarjetas de mercado, bloques de IA) guarda una «clave» de su estructura (qué filas o activos muestra); con la misma clave solo se reasignan textos, colores y mini-gráficos, y solo si cambia se destruye y vuelve a armar. `MetricGrid.establecer` también reutiliza sus celdas. La vista del admin y `BarList` todavía destruyen y recrean en cada refresco (sin síntoma hasta ahora).
- Tabla/«sin posiciones» solo se re-empaquetan cuando cambia el estado (re-empaquetar una pieza la manda al final del contenedor).
- Componentes: `Sparkline` solo para mini-gráficos de tendencia; `BarraApilada` la usa el admin. Textos puros en `iu/inicio/textos.py`.

## Pantalla admin (`inicio_admin_view.py`, `ScrollFrame`)
- Cuatro indicadores (Worker, Fuentes de datos, Modelo de IA, Usuarios; el worker detenido explica qué deja de funcionar). Filas de dos tarjetas iguales: Fuentes (tabla con «Debería ser» = ritmo del cliente) | ¿Sigue sirviendo el modelo? (prueba contra vivo + veredicto), y Activos con problemas (si no hay: «Todo en orden») | Almacenamiento. Abajo, «Uso del simulador · últimas 24 h» a todo el ancho en tres columnas (usuarios, órdenes por tipo y rechazos, activos más operados + replays y backtests).
- Los enlaces navegan con `navegador.ir_a` (`admin_ingesta`, `admin_modelos_ia`, `admin_activos`, `admin_usuarios`).

## Pendiente / sin verificar
- Sin verificar con datos reales: SQL de `ActividadRepository` (PostgreSQL 9.3), el aspecto de ambas pantallas y la altura de la tabla de posiciones.
- Ideas: estado de usuario nuevo con guía de 3 pasos; reubicar la tercera tarjeta en ventanas angostas.
