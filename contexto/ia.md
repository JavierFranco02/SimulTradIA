# contexto/ia: IA de volatilidad (vigente)

La dirección (AUC≈0,61, no superó la base) quedó apartada en `experimental/direccion/` (ignorada por git, sin ejecutarse; sus tablas siguen en la BD). Los horizontes 3/5/10 días se quitaron. Todo lo de abajo es lo vigente.

## Qué se predice
Rango del próximo día: `(máximo − mínimo) / cierre` de la vela diaria (fracción: 0,023 = 2,3 %), solo diario, los 30 activos. Objetivo en logaritmo: `ln(rango_{i+1}) − ln(media de los últimos 20 rangos hasta i)` («veces lo normal»); predicción = `exp(ŷ + ln media20)`.

## Motor (sin BD ni UI)
- `analisis/volatilidad.py`: 22 features en Python puro (`ARRANQUE=120`), sin mirar el futuro; `etiquetar`. `analisis/montecarlo.py`: dispersión de precio (NO es la predicción).
- `ia/volatilidad.py`: LightGBM regresor (en pruebas se inyecta `HistGradientBoostingRegressor` vía `crear_modelo`; Random forest para comparar). Validación **walk-forward de 4 tramos con purga** contra DOS bases: «repetir el rango de hoy» y «promedio de 20 días». z pareado por día (promedio de activos de cada día) corregido por autocorrelación AR(1). Modelo **ACTIVO solo si el menor de los dos z ≥ 1,65** (`Z_MINIMO`); si no, ARCHIVADO. Salida: rango, intervalo ~80 % (sigma del error de validación), **nivel** baja/normal/alta (percentil 25/75 de los últimos 90 rangos del mismo activo; umbrales guardados con la predicción), factores (`pred_contrib`), calibración, importancias.
- `ia/volatilidad_serializacion.py` (Evaluacion ↔ dict JSON), `ia/almacen.py` (pickle en `modelos/modelo_<id>.pkl`, ruta relativa en BD; solo se leen los escritos por la app).
- Reglas en `domain/reglas/volatilidad.py` (`HORIZONTE=1`, ventanas 20/90, percentiles, `Z_MINIMO`, `fecha_objetivo`, utilidades UTC).

## Servicios
- `ModeloVolatilidadService` (admin): `entrenar(actor)` (lee velas en una conexión, entrena SIN conexión, guarda en otra), `comparar(actor)` (LightGBM vs RF, no guarda), `listar`, `activar` (solo archivados que superan la base).
- `PrediccionVolatilidadService`: worker `generar_predicciones` (UNA por vela objetivo, última vela diaria CERRADA, omite activos sin velas al día; no repite si ya hay pendiente para esa vela objetivo) y `evaluar_vencidas` (rango_real, nivel_real, acierto_nivel); lecturas `resumen`, `detalle`, `estado_ciclo(actor)`, `proyectar`.
- Reutiliza `modelos_ia` (`tipo='volatilidad'`, nombre `volatilidad_1d`) y `entrenamientos_modelo`, más `predicciones_volatilidad` (ver `db.md`). En `Servicios`: `volatilidad`, `modelo_volatilidad`. Jobs: `generar_volatilidad_job`, `evaluar_volatilidad_job` (cada hora, en hilo aparte).

## UTC (decisión 59)
Las velas diarias empiezan 00:00 UTC pero PostgreSQL las devuelve en la zona de la sesión (p. ej. −03). El día de una vela y su día de semana son los de **UTC** (`a_utc`, `dia_utc`, `dia_de_la_vela_objetivo`); `fecha_objetivo` devuelve UTC; la pantalla muestra «se comprueba con la vela del lun 23/11». El worker no genera predicciones con `fecha_objetivo` ya pasada. Los instantes (`generada_en`, entrenamiento) siguen en hora local. Tras cambios de features: reentrenar.

## Pantallas
- **«Predicciones IA»** (usuario y admin; `Notebook` solo interno): escáner a la izquierda (botones Todos/Alta/Normal/Baja con conteo, orden por ticker A–Z, columnas Activo/Rango/Nivel/vs. normal; color en el texto de la fila) + pestañas **Volatilidad** (3 tarjetas: nivel, rango, frente a lo normal; gráfico últimos 30 días + mañana; tarjetas hoy/normal/umbrales; factores; «Cómo se puede usar») · **Proyección de precio** (Monte Carlo, 5 días, «nivel a vigilar») · **Evaluación** (6 secciones) · **Registro vs. realidad** (predicho/real, banda 80 %). Sin modelo activo se explica por qué. Refresco cada 60 s; si cambia la predicción vigente se repide el detalle. Aviso: «Estimación estadística con fines educativos. No es asesoría financiera.»
- **Admin «Modelos de IA»**: estado del ciclo, «Entrenar y evaluar» (confirma, en hilo, varios minutos), tabla de versiones, «Activar esta versión», «Comparar algoritmos». Si el admin sale, el entrenamiento termina y se guarda.
- Textos y reglas de presentación en `iu/ia/textos.py` (puro); gráficos en `iu/ia/graficos.py` (matplotlib puro).

## Verificado por el usuario (22/11/2026)
Modelo v1 «Aprobado»: error ±38 % vs ±52 % (hoy) y ±44 % (promedio), mejor que ambas bases en 30/30 activos, nivel acertado 52 % vs 45 % (hoy) y 50 % (siempre normal).

## Ideas evaluadas, no hechas
Volatilidad por hora (solo 1 h; medir antes contra el promedio de esa hora; requiere calendarios de sesión). Sentimiento de noticias, coach con modelo de lenguaje, explicación con SHAP (previsto, sin hacer).
