# contexto/reconstruccion: Administración · Reconstruir patrimonio + auditoría del dinero

> Para Claude. Al editar este archivo: solo lo estrictamente necesario (reglas en `01_base.md` §9).

Pantalla de admin **SOLO LECTURA** (v1): CALCULA la curva de patrimonio de cada cuenta operable y la compara con las fotos de Portafolio (`snapshots_portafolio`). No escribe nada en la BD (ni fotos ni velas). Pendiente: «Aplicar» (escribir fotos calculadas donde faltan o no cuadran; las de más de 7 días a 1 por hora, como `SnapshotRepository.compactar`, y las velas de 15 m/1 h/1 d que falten en `precios_velas`); el usuario lo pedirá cuando apruebe la vista previa.

## Dónde está
`domain/reglas/reconstruccion.py` (lógica pura), `domain/reglas/auditoria.py` (siembra), `domain/entities/{reconstruccion,movimiento_saldo}_entity.py`, `services/reconstruccion_service.py` (`analizar(actor)`, TODAS las cuentas), `repositories/movimiento_saldo_repository.py`, `OrdenRepository.listar_ejecuciones_de_cuenta`, `YahooCliente` (velas de 1 min), `iu/admin/reconstruccion_{view,controller}.py`, `iu/components/reconstruccion_{chart,render}.py` (gráfico PROPIO, no `EquityChart`), `database/auditoria_saldo.sql`, `scripts/sembrar_auditoria.py`. Menú: `admin_reconstruccion`.

## Auditoría del dinero (`movimientos_saldo`)
Un trigger (`AFTER INSERT/UPDATE OF saldo_disponible, capital_inicial` en `cuentas_simuladas`, cuentas no Replay) anota: `momento` (`clock_timestamp()`), saldo y capital antes/después y `origen` = `application_name`. `core/db.py` conecta como «simultradia» (app y worker); pgAdmin/psql quedan con su nombre. Se instala UNA vez (`auditoria_saldo.sql`, app y worker cerrados) y se siembra el pasado con `sembrar_auditoria.py` (una sola transacción; las cuentas con filas no se tocan): apertura + una fila por ejecución (origen `historial`) + UNA fila `ajuste estimado` con lo que ninguna operación explica (saldo de hoy − capital − operaciones). Se fecha un segundo antes de la primera operación que habría dejado el saldo en negativo; si nadie lo necesitó, al crear la cuenta; si falta dinero, al sembrar. Es una estimación (la fila se puede corregir con UPDATE del `momento`: el motor no depende de la cadena `saldo_antes/después`). El trigger no ve cambios a `ejecuciones` ni `posiciones`.

## Cómo calcula (decisiones del usuario, no se reabren)
- **Saldo(t)** = saldo inicial (capital al crear la cuenta) + flujo de las ejecuciones (compra resta monto+comisión; venta suma monto−comisión, igual que Operar) + movimientos de saldo que ninguna ejecución explica (`emparejar`: misma diferencia, ±60 s). **Posiciones(t)** = las de las ejecuciones. **Precio** = cierre de la vela del tamaño de la densidad (1 min, 1 h o 1 día; sin vela de ese tamaño, la más fina que haya; mercado cerrado: último cierre). Nunca se interpola entre velas grandes.
- Las fotos NO son anclas: solo se comparan. No hay lógica de «culpar» fotos ni de «saltos inciertos»: cada cambio de dinero tiene su hora en la auditoría.
- Velas: 1 h y 1 día de la base + lo que falta hasta hoy; 1 min de los últimos 7 días (la base no las guarda; Yahoo da ~6). Se bajan **en memoria**, fuera de la conexión de BD; si una fuente falla, se sigue con lo guardado y se avisa.

## Qué detecta (`Hallazgo`)
- **Hueco**: dos fotos seguidas (o la última y ahora, o la creación y la primera) a más de 3 h.
- **Foto que no cuadra**: su saldo no es ninguno de los que la cuenta tuvo en ese minuto, y/o el valor de sus posiciones queda fuera del mín–máx de las velas (de minuto ≤7 días, de hora ≤1 año, de día) ±0,1 %. Se miran desde un minuto antes y desde el RETRASO de la fuente (`retraso_precios` del cliente: Yahoo 15 min, Binance 0), y se suma el último cierre anterior: con el mercado cerrado o recién abierto el precio guardado es el de la sesión anterior, que la vela diaria (fechada a medianoche UTC, de la sesión que aún no empezó) no incluye. Sin velas, o con una ejecución en ese minuto, el valor no se juzga. Se agrupan las seguidas. La curva calculada NO aplica el retraso.
- **Dinero a mano**: movimiento sin operación, con hora y origen (o «estimado» si es el ajuste sembrado). **Capital cambiado**. **Operación sin saldo**: ejecución sin movimiento que la refleje. **Saldo desfasado**: saldo de hoy ≠ saldo calculado (falta sembrar o hay un cambio no registrado).
- Estado: «No cuadra» = alguno de los cuatro del dinero; «Sin fotos»; «Huecos» = hueco o foto que no cuadra; «Sana».

## Densidad y zoom
1 día = por minuto · 1 sem = cada 5 min · 1 mes = por hora · Todo = por día si hay más de 1 mes de historial; si no, como el rango en que cae (`paso_de`). La vista «Con la reconstrucción» pide `AnalisisCuenta.curva(desde, hasta, paso)` (calculada al momento, sin capas precalculadas); «Como está hoy» reduce las fotos (`reducir`, conservando las que rodean un hueco). Zoom: arrastrar (`SpanSelector` horizontal); doble clic, clic derecho o «Quitar zoom» vuelven; el tramo usa `paso_por_duracion`. Velas de minuto solo hay 7 días: un zoom más viejo es por hora. Al redibujar hay que soltar el selector (`disconnect_events`) y aplicar el zoom con `after(1, ...)`.

## Pantalla
Franja de cifras, tabla de cuentas (color por FILA), toggles Vista y rango, gráfico y lista «Qué se encontró», en un `ScrollFrame`. Analiza al abrir y con «Analizar de nuevo»; elegir fila, vista, rango o zoom NO consulta nada. El eje cubre todo el rango o tramo hasta ahora, con franja gris en las dos vistas. Marcas: franja gris = sin foto, ● rojo = foto que no cuadra, ◆ naranja = dinero a mano.

## Sin verificar
Tk y el arrastre del zoom (solo compilado), SQL del trigger y de `movimientos_saldo` (PostgreSQL 9.3 real), bajada real de velas de 1 min, rendimiento con meses de fotos por minuto.
