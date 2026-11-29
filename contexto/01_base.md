# SimulTradIA: contexto base (siempre cargado)

El código es la fuente de verdad. Este archivo da lo esencial; el detalle por módulo está en `contexto/*.md` y **`contexto/00_indice.md` dice cuál leer según la tarea**.

## 1. Qué es
Aplicación de **escritorio** (Python 3.8+, tkinter/ttkbootstrap, PostgreSQL 9.3): simulador de trading e inversión con IA, para principiantes (también proyecto de aprendizaje; 2 meses; alcance acotado y mantenible).
- Capital virtual, **precios reales** (Binance: cripto; Yahoo Finance: acciones, ETF, divisas, índices, bonos). 30 activos, 6 categorías.
- Solo posiciones **largas**, sin apalancamiento ni margen. Sin funciones sociales.
- **IA = predicción de VOLATILIDAD** (rango del día siguiente), no de dirección (la dirección está apartada en `experimental/direccion/`). Siempre se muestra que no es asesoría financiera.
- **Usuario**: cuenta simulada (10 000 USD), Mercado, Operar (mercado/límite, SL/TP, calculadora de riesgo), Portafolio, Predicciones IA, **Replay** (repasar un tramo pasado vela a vela y operar sin ver el futuro) y **Backtesting** (probar una estrategia de reglas visuales con datos del pasado, siempre contra comprar y mantener).
- **Administrador**: usuarios, activos, ingesta, modelos de IA. No opera ni ve Operar/Portafolio/Replay/Backtesting, nunca ve contraseñas, permisos validados en los servicios (no solo ocultando botones); el primer admin se crea con `scripts/crear_admin.py`.
- **Descartado**: social, tutoriales/retos, chat asistente, fundamentales, calendario, cortos, apalancamiento, exportar PDF/CSV, guardar configuraciones de gráfico.
- **Pendiente**: ver `contexto/estado.md`.

## 2. Cómo trabajar
1. Responde en **español, directo, sin saludos ni cortesías ni resúmenes finales**; texto corto. El usuario no conoce trading y se pierde con patrones (callbacks) o términos (ATR, P&L, slippage): usa analogías y ejemplos con números. Al proponer archivos, di para qué sirve cada uno.
2. **Recomienda con argumentos; él decide.** No reabras decisiones tomadas salvo problema real (dilo con el motivo). Avisa limitaciones de ttkbootstrap/tkinter **antes** de que elija.
3. **Entrega SIEMPRE un `.zip`** con archivos NUEVOS y MODIFICADOS, completos y con las mismas rutas del repo. Nada de fragmentos ni ediciones manuales de "dos líneas" (también `tests/fakes.py` si cambia). Un solo zip acumulativo por tema (`operar_v3.zip`). Junto al zip: archivos agregados, modificados, a borrar a mano, y lo que no pudiste verificar. Incluye los `contexto/*.md` que cambien (el del módulo tocado, `estado.md`, o este archivo si toca arquitectura o reglas de trabajo); nunca reescribas los demás.
4. **Lee el archivo actual antes de modificarlo.** Si no lo tienes, pídelo.
5. Respeta la arquitectura. No compliques: sin abstracciones o ajustes para valores de un solo uso.
6. **El SQL de `schema.sql` es guía, no la base real.** Antes de escribir SQL o entidades, confirma columnas reales (ver `contexto/db.md`).
7. **Verifica y sé honesto.** Corre las pruebas. Tu entorno no tiene tkinter, ttkbootstrap, psycopg2, ccxt, yfinance ni red: lo simulado valida lógica y cableado, no apariencia ni conexiones reales. **Las vistas tkinter solo se compilan**: en métodos que arman widgets usa nombres distintos para cada widget, revisa los `return` y el ORDEN de creación entre métodos que se llaman.
8. **Cambios visuales: mockup primero**, luego código (ver `contexto/ui_diseno.md`). Di qué archivos tocarías y qué no se puede hacer.

## 3. Stack
Python 3.8 (usa `Optional`/`Dict`, no `X | None`) · `tkinter`+`ttkbootstrap` (tema `darkly`, fuente Helvetica; no se cambian sin pedirlo) · PostgreSQL **9.3** con `psycopg2-binary` y `NamedTupleCursor` (sin JSONB, IDENTITY, FILTER, `ON CONFLICT`) · `argon2-cffi` · `python-dotenv` (`.env`: BD_HOST, BD_PUERTO, BD_NOMBRE, BD_USUARIO, BD_PASSWORD) · `ccxt` · `yfinance` (~15 min de retraso en acciones/ETF/índices) · `matplotlib` (`FigureCanvasTkAgg`) · LightGBM + scikit-learn · instalación `pip install -e .` (layout `src`, paquete `simultradia`) · pruebas `unittest`.

## 4. Arquitectura
Analogía: vista = mesa, controlador = mesero, servicio = cocinero, repositorio = despensa, cliente = proveedor externo, Navegador = encargado de sala.

```
Vista ──callbacks (vincular_acciones)──► Controlador ──► Servicio ──► Repositorio ──► PostgreSQL
                                                         └────────► Cliente ──► APIs (Binance, Yahoo)
                          Dominio (entidades, enums, reglas)  ·  Núcleo (core)  ·  Análisis (cálculo puro)
```
| Capa | Hace | No hace |
|---|---|---|
| Vista `iu/<módulo>/*_view.py` | Dibuja; expone métodos para leer/mostrar. Pasiva | Lógica, SQL, llamar servicios |
| Controlador `*_controller.py` | Intermediario: lee la vista, lanza trabajo en hilo, decide qué hacer (navegar, error, refrescar) | Importar vistas (la recibe creada) |
| Servicio `services/` | Reglas y **validaciones**; abre la transacción; usa repositorios y clientes. Admin/operar reciben `actor` y llaman `exigir_admin` / `exigir_operador` | tkinter, SQL; llamar una API externa con conexión de BD abierta |
| Repositorio `repositories/` | **Único lugar con SQL** (parámetros `%s`, filas por nombre) | Reglas de negocio |
| Cliente `clients/` | Solo trae datos externos; declara `NOMBRE`, `TIPOS`, `PATRON_TICKER`, `EJEMPLO_TICKER`, ritmo | Escribir en BD, decidir |
| Dominio `domain/` | Entidades (`dataclass`), enums, `reglas/` puras compartidas | Depender de nada |
| Análisis `analisis/` | Cálculo puro sobre series/velas | BD, red, interfaz |
| Núcleo `core/` | settings, db, security, session, exceptions, logging | negocio; importar services/repositories/iu |
| Composición | `composition.crear_servicios(db)` arma todo (lo usan `main.py`, `worker.py`, `scripts/`). `Servicios` (dataclass): `usuario, usuario_admin, mercado, grafico, ingesta, activo_admin, fuente_admin, operar, volatilidad, modelo_volatilidad, portafolio, replay, backtesting`; los clientes se registran por `NOMBRE` (= `fuentes_datos.nombre`). Servicio nuevo = sumarlo a `Servicios` y a `crear_servicios` | |

**Carpetas**: `main.py` (app), `worker.py` (proceso sin ventanas que programa jobs), `scripts/`, `database/`, `tests/` (`fakes.py` + subcarpetas), `src/simultradia/{app, composition, core, domain, repositories, services, clients, analisis, backtesting, ia, jobs, experimental, iu}`. `iu/` se agrupa por módulo (`auth, shell, inicio, mercado, ia, operar, portafolio, replay, backtesting, admin`) más `components/`, `base/`, `styles.py`, `formato.py`, `background.py`, `navegacion.py`, `rutas.py`. Cada módulo de `iu/` tiene `pantallas.py` con `registrar(navegador)`.

### Piezas transversales
- **Callbacks**: la vista tiene un "enchufe" (`vincular_acciones(al_algo=...)`) al que el controlador pasa su método sin paréntesis.
- **Hilos**: tkinter solo toca widgets desde el hilo principal. `ejecutar_en_hilo(trabajo, al_terminar, al_fallar)`; el resultado vuelve por una cola que `iniciar_revision` vacía cada 100 ms. `FormController/PanelController._ejecutar` descartan éxito **y error** si `vista.esta_viva()` es falso. **Pool de 5 conexiones**: una pantalla que refresca pide todo su estado en UNA llamada.
- **Navegador**: `ir_a(nombre, **params)`. Pantallas a ventana completa (login, registro, home, cambiar_password) y **secciones** (`en_shell=True`) dentro del shell. Se registran con una **fábrica** `(padre, nav, **params) -> vista` que arma vista+controlador y usa `nav.servicios` / `nav.session`. El tamaño lo declara cada ruta. Menú en `iu/shell/pantallas.py` (`_MENU`, `_SOLO_USUARIOS`). Para agregar sección: `en_shell=True` + `iu/rutas.py` + `_MENU`.
- **Sesión**: `Session` (core) creada por `App` e inyectada; el servicio solo autentica y devuelve el usuario; el **controlador abre la sesión** si la pantalla sigue vigente.
- **Errores**: heredan de `ErrorAplicacion` (mensaje seguro de mostrar): `DatosInvalidos({campo: msg})` (va bajo cada campo), `ErrorPermisos`, `ErrorOperacionInvalida`, `ErrorServicioExterno`, `ErrorBaseDatos`, `CredencialesInvalidas`, `CuentaDesactivada`. Otra excepción = inesperada: log + mensaje genérico. Las claves de campo son compartidas entre servicio y vista.
- **Avisos**: en secciones del panel (`PanelView`), `mostrar_error/exito` son **diálogos** (nunca texto fijo). Estados que se repiten en cada refresco van como texto en pantalla (pie). Fallos de refrescos periódicos: `_avisar_una_vez(clave, error)` / `_recuperado(clave)`. Formularios: error bajo cada campo y error general en el formulario (`StatusMessage`).
- **Transacciones**: `with db.obtener_conexion() as conn:` (commit/rollback/devuelve al pool). **Nunca una API externa con conexión abierta.**
- **Permisos**: validados en el servicio con `exigir_admin` / `exigir_operador` (`services/permisos.py`).
- **Estilos**: todo componente es una **clase**; fuentes/colores/espacios solo de `iu/styles.py`.
- **Agregar pantalla**: formulario → `FormView`+`FormController`; sección → `PanelView`+`PanelController` (+ `pantallas.py`, `rutas.py`, `_MENU`). Refrescos con `vista.programar` comprobando `esta_viva()`.

## 5. Convenciones
- **Nombres**: carpetas, archivos y clases estructurales en inglés (`usuario_entity.py`, `UsuarioService`); negocio, métodos, parámetros y variables en español. `snake_case` con sufijo de capa (`_entity,_repository,_service,_view,_controller,_client`); callbacks `al_*`; privados `_`.
- **BD**: PK `id_<entidad>` y FK con el mismo nombre; tablas de clave compuesta sin `id_` propia.
- **Código**: dinero con `Decimal` (nunca `float`); SQL con parámetros; filas por nombre; comentarios/docstrings en español explicando el porqué; cada carpeta con `__init__.py`; un valor de un solo uso va en línea (a `settings.py` solo lo que cambia por entorno o se usa en varios sitios; a `styles.py` tokens usados 2+ veces; a `domain/reglas` parámetros compartidos). Tickers como los entiende su fuente (`BTC/USDT`, `AAPL`, `EURUSD=X`, `^GSPC`). Cantidades 10 decimales, precios 8, dinero 4.
- **Dónde va**: widget/leer lo escrito → vista · reaccionar/decidir/navegar → controlador · regla o validación → servicio (funciones pequeñas por campo) · SQL → repositorio · concepto → entity/enum · regla pura compartida → `domain/reglas` · cálculo numérico → `analisis` · API externa → `clients` · tarea del worker → `jobs` · número/fecha en pantalla → `iu/formato.py` · estilo compartido → `iu/styles.py`.

## 6. Qué evitar
Archivos externos de "reglas" · singletons globales · SQL fuera de repositorios · lógica en vistas · tkinter en servicios/core · componentes como funciones · `float` para dinero · fuentes/colores a mano · filas por posición · `sys.path.insert` · sobrescribir sin ver el estado actual · afirmar que algo se ve bien sin haberlo visto · llamar API con conexión abierta · mezclar velas de dos fuentes · velas planas con mercado cerrado · escribir en BD antes de terminar de validar · bloquear en distinto orden (**siempre cuenta primero, luego orden**) · entregar código para copiar y pegar en vez del `.zip` · **reutilizar el nombre de variable para dos widgets** · **usar en `__init__` un widget creado en un método posterior** · varias consultas a la vez desde una pantalla que refresca · mensajes de éxito/error como texto fijo · diálogo de error en cada vuelta de un refresco · campos que no aplican deshabilitados (se ocultan) · versión "compacta" de un componente · botones de pantalla dentro de un componente genérico · texto vertical o leyendas fijas · proponer lo que ttkbootstrap no dibuja · código de rediseño antes de aprobar el mockup · gráfico de línea con escala forzada a incluir 0 · guardar en BD lo que se calcula al leer · tabla que crece sin compactación · mezclar métricas de distinta naturaleza en una tabla · editar la moneda de un activo suelto.

## 7. Pruebas
`python -m unittest discover -s tests -t . -v` (con `pip install -e .`). Sin PostgreSQL, ventanas ni internet. Falsos compartidos en `tests/fakes.py` (nombres según el contexto anterior, sin verificar contra el archivo: `DatabaseFalsa`, `RepositorioFalso`, `ClienteMercadoFalso`, `VistaFalsa`, `VistaPanelFalsa`, `ServicioGenerico`, `NavegadorFalso`, `EjecutorDiferido`): léelo antes de escribir una prueba. `ejecutar_en_hilo` se reemplaza con `mock.patch` en `simultradia.iu.base.form_controller` o `...panel_controller`. Las vistas tkinter no se prueban. Los renders de matplotlib (`candle_render`, `equity_render`, `backtest_render`, `iu/ia/graficos`) sí, con `Figure` + `savefig`.

## 8. Ejecutar y depurar
Dos terminales con el entorno activo: `python worker.py` (precios, velas, órdenes, IA) y `python main.py`. Sin worker no hay precios nuevos ni se ejecutan límites/SL/TP. `python main.py -u <email|id>` entra sin login (solo depuración; las líneas marcadas `# DEBUG` en `main.py`/`app.py` y `debug_login.py`). Scripts: `scripts/crear_admin.py`, `scripts/recargar_velas_diarias.py` (una vez, tras subir las velas 1d a 10 años).

## 9. Cómo escribir y mantener este contexto (instrucción para Claude)
Estos archivos son **para Claude en chats futuros**, no para el usuario ni documentación. Objetivo: que Claude entienda el proyecto y sepa cómo trabajar y qué no hacer, leyendo lo mínimo.
- **Prueba para cada línea**: «si la borro, ¿Claude se equivocaría o tendría que preguntar?». Si no, no va.
- **Sí incluir**: qué hace cada parte y dónde está; reglas no obvias con su porqué en una frase; invariantes (orden de bloqueo, UTC, claves guardadas en BD, 9.3); límites de ttkbootstrap; trampas ya vividas; decisiones del usuario que no se reabren (y lo descartado, para no volver a proponerlo); qué no se pudo verificar.
- **No incluir**: lo que se deduce leyendo el código (firmas, campos de entidades, listas de métodos); historial, fechas, numeración de decisiones; lo «ya hecho»; resultados de pruebas; textos literales de la UI; valores que cambian seguido; el mismo dato en dos archivos.
- **Formato**: frases cortas y bullets; nombres exactos de archivo/clase/función; sin relleno. Un tema vive en UN solo archivo.
- **Al cambiar el código**: edita solo el `.md` del módulo tocado. Si algo se borra o cambia, bórralo o corrígelo en el `.md` (no lo dejes «por si acaso»). Si el código contradice al `.md`, manda el código: corrige el `.md`.
- **Tamaño máximo**: este archivo ≈ 2 000 palabras; cada módulo ≈ 900. Si crece, primero recorta (aplica la prueba de arriba) y después añade, antes de recortar hablar con el usuario sobre los cambios ha realizar en los `.md`.
- **Archivo de módulo nuevo**: agrégalo a la tabla de `00_indice.md` (documentos y tarea → qué leer) y empieza con la línea «> Para Claude…» de los demás.
- **Cuando el usuario pida actualizar el contexto**: lee el `.md` actual y el código cambiado, edita, recorta, y entrega en el zip solo los `.md` modificados.
