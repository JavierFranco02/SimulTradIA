# contexto/ui_diseno: reglas de interfaz (leer antes de tocar cualquier pantalla)

> Para Claude. Al editar este archivo: solo lo estrictamente necesario (reglas en `01_base.md` §9).

## Principios
1. **Mostrar solo lo que aplica**: lo que no se usa se OCULTA (`pack_forget`, `grid_remove`), no se deshabilita.
2. **Un componente, un solo aspecto**: si dos pantallas muestran lo mismo usan el mismo componente; el tamaño lo decide el contenedor (sin modo compacto).
3. **La acción de una pantalla va en la pantalla**, no en el componente genérico («Operar AAPL» lo arma `MercadoView`).
4. Tarjetas (`Card`) solo donde agrupan datos relacionados; lo demás son filas «etiqueta … valor».
5. Jerarquía por tamaño (`Fonts.HEADING`, `VALUE`), no por gris; rótulos pequeños en mayúsculas con `Fonts.SMALL`.
6. Datos de un vistazo en una **franja** (saldo/patrimonio en Operar; seis cifras en Portafolio).
7. Ocultar/mostrar un panel: botón con flecha «◀»/«▶» pegado al encabezado; oculto, queda un riel angosto con la flecha contraria.
8. Texto explicativo permanente, mínimo (si se deduce, se quita).
9. Gráficos de línea: escala ajustada a lo visible (no empieza en 0); línea de referencia solo si cabe; etiquetas de tiempo bajo cada panel.
10. Datos de naturaleza distinta, en tablas distintas, cada una con título.

## Colores (estricto)
- Texto de widgets: color normal del tema (`ttk.Label` sin `foreground` ni `bootstyle`). NO `Palette.TEXTO` ni `Colors.MUTED` en textos.
- `Colors.MUTED` solo bordes/cosas apagadas. `Palette` solo para gráfico (matplotlib) y etiquetas `alza/baja/alerta/calma` de `DataTable`.
- Color solo si significa algo: verde (`SUCCESS`) sube/ganancia/comprar; rojo (`DANGER`) baja/pérdida/vender/error; amarillo (`WARNING`) desactualizado. Con `bootstyle=`.
- Volver al color normal: `label.configure(style="TLabel")` (no `foreground`).
- Toggles (`outline-toolbutton`): `styles.texto_normal(boton)` tras crear cada uno.
- `SelectField.al_cambiar` ya hace `selection_clear()` (evita resaltado azul).
- La volatilidad no usa verde/rojo (no es bueno ni malo): naranja (`ALERTA`) = agitado, celeste (`CALMA`) = tranquilo; verde/rojo solo en aciertos/fallos.
- Gráficos con tramos (distribución): los colores de las series no son verde ni rojo; el tramo «Otros» usa `Palette.OTROS` (NO `GRILLA`: es el gris de la pista de las barras y se confunde con ella).

## Estructuras de referencia
- Encabezado de activo: izquierda `AAPL` (HEADING) y debajo «Apple · Acción · Yahoo Finance» (SUBTITLE); derecha precio (HEADING) y debajo variación con signo y color, sin triángulo, + «(del día)»/«(24 h)» (SMALL). Debajo, línea SMALL: máx/mín/volumen/actualizado.
- Barra del gráfico: intervalos (toggles) a la izquierda; a la derecha «N velas ▾» e «Indicadores ▾».
- Resumen de orden: etiqueta izquierda, valor derecha, separador antes del total (en VALUE).
- Cifras de una pantalla: una `Card` por cifra en una fila (rótulo SMALL en mayúsculas, valor VALUE, apoyo SMALL).

## Qué NO se puede en ttkbootstrap/tkinter (decirlo ANTES de proponer)
Esquinas redondeadas · widgets dentro de celdas de `Treeview` (botones van debajo de la tabla) · color por celda (solo por fila) · texto rotado · íconos nuevos (solo «◀ ▶ ▾ ▸») · `ttk.Notebook` para las secciones de la app (sí dentro de una sección) · cambiar fuente/tema sin pedirlo · `ttk.Button` más angosto que su relleno (usar `tk.Label` con clic). Usar `ttk.Panedwindow` (no `tkinter.PanedWindow`).
- Gráficos matplotlib: la fuente depende del equipo (en Windows es más ancha que en el entorno de Claude). Si un gráfico reparte texto, debe MEDIR los textos (`TextPath`) en vez de reservar anchos fijos.

## Proceso
Cambio visual = **mockup primero** (HTML/artefacto, varias propuestas si hay dudas; solo lo que ttkbootstrap dibuja: mismo tema, fuente, esquinas rectas, sin íconos). Cada propuesta dice qué es viable, qué no y qué archivos toca. Código solo tras aprobación (un ajuste chico descrito y aprobado con palabras puede ir directo). Si una pantalla se ve mal, pide captura. Entrega en `.zip` acumulativo.
Decisión: el menú lateral del shell se queda como está (si se quiere ahorrar ancho, la opción válida es una barra lateral ocultable con ◀/▶).

## Componentes disponibles (`iu/components`, importar de `simultradia.iu.components`)
`ActionButton` (botón con estado «ocupado») · `Card` (recuadro con borde; contenido en `.cuerpo`) · `Seccion` (Card con título y ayuda) · `DataTable` (Treeview; filas `(id, textos, etiqueta)`; etiquetas alza/baja/alerta/calma; actualiza en su lugar) · `SelectField` (combobox con claves) · `FormField` / `PasswordField` / `ShowPasswordToggle` / `DateField` (calendario propio; `al_cambiar`, `limpiar`) · `StatusMessage` (solo errores de formulario) · `ScrollFrame` (contenido en `.cuerpo`) · `MetricGrid` (cifras en cuadrícula) · `BarList` y `Medidor` (barras con Canvas) · `FigureView` (figura matplotlib genérica: `dibujar(figura, *datos)`) · `CandleChart`, `EquityChart`, `BacktestChart` (gráficos propios con su `*_render.py` sin Tk) · `Dialogo` (ver abajo).
- **Ventanas emergentes**: heredan de `Dialogo` (modal, centrada; contenido en `self.formulario`, botones en `self.botones`, `self._campos` = clave del servicio → campo para repartir errores, y `self._presentar()` al final del constructor). Son vistas pasivas que abre la vista de la sección; esta reenvía errores por campo y sobreescribe `_padre_aviso()` para que los diálogos de aviso salgan sobre la ventana abierta.
- **Formato en pantalla** (`iu/formato.py`, puro): `dinero`, `precio` (decimales según valor), `unidades`, `porcentaje`, `puntos`, `compacto`, `hace`, `duracion`, `fecha_hora`, `rango_fechas`, `dia_y_hora`; `TIPO_SINGULAR/PLURAL`. Toda cifra visible pasa por aquí.

## Tokens (`iu/styles.py`; nunca fuentes/colores/espacios a mano)
- `Fonts`: DISPLAY 24 b, TITLE 22 b, HEADING 18 b, SUBTITLE 11, BODY 10, VALUE 12 b, SMALL 8 (familia en `Fonts.FAMILY`). `Spacing`: XS 4, SM 8, MD 12, LG 20.
- `Colors`: PRIMARY, MUTED, SUCCESS, DANGER, WARNING, INFO, SURFACE. `ButtonStyle`: PRIMARY, SUCCESS, LINK, DANGER_OUTLINE, SUCCESS_OUTLINE, LIGHT_OUTLINE, TOGGLE, TOGGLE_COMPRA, TOGGLE_VENTA, SWITCH. `Palette`: ALZA, BAJA, ALERTA, CALMA, FONDO, GRILLA, TEXTO, SMA, EMA, BOLLINGER, RSI, MACD, SENAL, OTROS, TAMANO_TEXTO.

## API de las bases (`iu/base/`)
- `PanelView(parent, titulo=None, subtitulo="", padding)`: `establecer_subtitulo`, `mostrar_error`, `mostrar_exito` (diálogos), `esta_viva()`, `programar(ms, accion)` (se cancela solo al destruir), `_padre_aviso()` (sobreescribir si hay ventana emergente). Cada vista de sección define su `vincular_acciones(...)` y expone métodos `mostrar_*` / lectores.
- `PanelController(vista)`: `_ejecutar(trabajo, al_terminar, al_fallar=None)` (hilo; descarta si la vista murió), `_al_fallar`, `_avisar_una_vez(clave, error)`, `_recuperado(clave)`. Para respuestas que pueden llegar tarde: contador de petición propio y descartar las viejas.
- `FormView(parent, titulo, subtitulo)`: `_agregar_campo(clave, campo)`, `_agregar_mensaje()`, `_agregar_boton_principal(texto, texto_ocupado, comando)`, `valores()`, `ocupado`, `establecer_ocupado`, `mostrar_errores_campos`, `limpiar_errores`, `limpiar_campo`. `FormController(vista, servicio, navegador)`: `_ejecutar(trabajo, al_terminar)` evita doble envío, limpia errores y reparte `DatosInvalidos` bajo cada campo.
- `Navegador.registrar(nombre, fabrica, en_shell=False, tamano=None, minimo=None, seccion_inicial=None)`.
