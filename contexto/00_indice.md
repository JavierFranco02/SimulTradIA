# Índice: qué leer y cuándo (SimulTradIA)

**Léeme primero, luego `contexto/01_base.md`. No leas nada más hasta saber la tarea.**

## Reglas para ahorrar tokens
1. Siempre cargados: este archivo + `01_base.md`.
2. Según la tarea, lee SOLO los `contexto/*.md` de la tabla (normalmente 1 o 2).
3. Del código lee solo los archivos de "Archivos clave" (rutas bajo `src/simultradia/`). Si falta uno o un `contexto/*.md` que necesito, lo pido por nombre; no pido "todo el proyecto".
4. `tests/`, `database/`, `README.md`, `scripts/`, `experimental/` no se leen salvo que la tarea sea sobre eso. Antes de modificar un archivo, leo su estado actual.
5. Si la tarea cruza módulos, leo el contexto de cada uno, no los demás.
6. Al terminar, entrego en el zip los `contexto/*.md` que cambien (solo esos).
7. Si el código contradice un `contexto/*.md`, manda el código: lo digo y entrego el md corregido.
8. **Para escribir o actualizar estos archivos** sigo `01_base.md`§9: están escritos para mí, solo lo estrictamente necesario para entender y saber cómo trabajar, sin historial ni duplicados, y respetando los tamaños máximos a menos que sea estrictamente necesario agregar informacion, hablarlo con el usuario.

## Documentos
| Archivo | Contiene |
|---|---|
| `01_base.md` | Qué es el proyecto, reglas de trabajo, stack, capas, convenciones, qué evitar |
| `ui_diseno.md` | Reglas de interfaz, colores, límites de ttkbootstrap, mockups |
| `datos_mercado.md` | Ingesta, worker, intervalos, Mercado (pantalla) y gráfico de velas |
| `operar.md` | Operar: servicio, reglas de dinero, ticket y tablas |
| `portafolio.md` | Fotos del patrimonio, métricas, pantalla |
| `ia.md` | IA de volatilidad (motor, servicios, worker, pantallas) |
| `replay.md` | Replay histórico (sesiones, avance vela a vela, historial) |
| `backtesting.md` | Motor, reglas, servicio y pantalla de Backtesting |
| `inicio.md` | Pantalla de Inicio: resumen del usuario y estado del sistema para el admin |
| `admin_auth.md` | Login/registro, contraseña temporal, administración |
| `reconstruccion.md` | Admin · Reconstruir patrimonio (curva calculada, solo lectura) y auditoría del dinero (`movimientos_saldo`, trigger, siembra) |
| `db.md` | Tablas reales y reglas de PostgreSQL 9.3 |
| `estado.md` | Pendientes y deuda técnica |

## Tarea → qué leer
| Tarea | Contexto | Archivos clave |
|---|---|---|
| Operar: ticket, órdenes, SL/TP, calculadora | operar + ui_diseno | `iu/operar/*`, `iu/mercado/grafico_view.py`, `services/operar_service.py`, `domain/reglas/operaciones.py`, `repositories/{orden,posicion,cuenta}_repository.py` |
| Mercado: lista o gráfico | datos_mercado + ui_diseno | `iu/mercado/*`, `services/{mercado,grafico}_service.py`, `iu/components/candle_*.py`, `analisis/{velas,indicadores}.py` |
| Precios, ingesta, worker, clientes | datos_mercado | `services/ingesta_service.py`, `clients/*`, `worker.py`, `jobs/*`, `domain/reglas/intervalos.py` |
| Portafolio | portafolio + ui_diseno | `iu/portafolio/*`, `services/portafolio_service.py`, `analisis/metricas.py`, `domain/reglas/portafolio.py`, `iu/components/{equity_*,distribution_render}.py`, `repositories/snapshot_repository.py` |
| Reconstruir patrimonio (admin) | reconstruccion (+ portafolio, ui_diseno) | `iu/admin/reconstruccion_*`, `services/reconstruccion_service.py`, `domain/reglas/reconstruccion.py`, `domain/entities/reconstruccion_entity.py`, `iu/components/reconstruccion_*.py`, `repositories/{snapshot,orden,movimiento_saldo}_repository.py`, `database/auditoria_saldo.sql`, `scripts/sembrar_auditoria.py` |
| Inicio | inicio + ui_diseno | `iu/inicio/*`, `services/inicio_service.py`, `domain/reglas/inicio.py`, `domain/entities/resumen_inicio_entity.py`, `repositories/actividad_repository.py`, `iu/components/{sparkline,barra_apilada,distribution_render}.py` |
| IA / volatilidad / modelos | ia (+ admin_auth si es admin) | `ia/*`, `analisis/{volatilidad,montecarlo}.py`, `services/*volatilidad*.py`, `domain/reglas/volatilidad.py`, `iu/ia/*`, `iu/admin/modelos_ia_*` |
| Replay | replay + operar (+ ui_diseno) | `iu/replay/*`, `services/replay_service.py`, `domain/reglas/replay.py`, `domain/entities/sesion_replay_entity.py`, `repositories/sesion_replay_repository.py`, `iu/components/date_field.py`, `services/operar_service.py` |
| Backtesting | backtesting (+ ui_diseno) | `iu/backtesting/*`, `services/backtesting_service.py`, `backtesting/*`, `domain/reglas/estrategia.py`, `domain/entities/{estrategia,backtest}_entity.py`, `repositories/backtesting_repository.py`, `iu/components/backtest_*.py` |
| Login, sesión, contraseñas | admin_auth | `iu/auth/*`, `services/usuario_service.py`, `core/{security,session,exceptions}.py`, `iu/base/form_*` |
| Admin: usuarios / activos / ingesta | admin_auth | `iu/admin/*`, `services/{usuario_admin,activo_admin,fuente_admin}_service.py`, `services/permisos.py` |
| Pantalla nueva | ui_diseno + módulo parecido | una pantalla similar, `iu/base/*`, `iu/navegacion.py`, `iu/rutas.py`, `iu/shell/pantallas.py` |
| BD / SQL / repositorio | db | el repositorio afectado |
| Qué sigue | estado | ninguno |
| Watchlist, noticias, Coach (futuro) | estado + ui_diseno | lo que haga falta |

Para crear servicios o pantallas nuevas casi siempre necesito además: `composition.py`, `iu/base/panel_view.py`, `iu/base/panel_controller.py`.
