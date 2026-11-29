# contexto/admin_auth: autenticación y administración

> Para Claude. Al editar este archivo: solo lo estrictamente necesario (reglas en `01_base.md` §9).

## Login, registro y sesión
- Servicios de usuario en `UsuarioService` (`autenticar`, `registrar`, `crear_administrador`, `cambiar_password_temporal`). Validaciones por campo (`_error_nombre/_email/_password/_confirmacion`) combinadas por caso de uso; `lanzar_si_hay_errores` (`services/validacion.py`) avisa de TODOS a la vez (`UsuarioService` conserva copia propia; unificar al renombrar a `AuthService`, aplazado al final).
- Login valida formato del email, no el largo de la contraseña. Seguridad: email inexistente → `gastar_tiempo_de_verificacion`; cuenta desactivada se avisa DESPUÉS de comprobar la contraseña. Contraseñas con argon2.
- Registro público: solo usuarios normales; crea su cuenta simulada (10 000 USD) en la MISMA transacción. El admin (por script) no tiene cuenta.
- `LoginController._al_autenticar`: si `debe_cambiar_password` → `ir_a("cambiar_password", email=...)` sin abrir sesión; si no, `session.iniciar(usuario)` y `ir_a("home")`.
- Formularios: `FormView` (tarjeta centrada con borde de 1 px `Colors.MUTED`, fondo de ventana `Colors.SURFACE`) + `FormController`. `FormField` incluye `StatusMessage` oculto sin ocupar espacio, a todo el ancho, que se oculta al escribir (`StringVar.trace_add`). La confirmación «¡Cuenta creada!» del login es un diálogo.

## Contraseña temporal (decisión 29)
No hay correo ni preguntas secretas. `UsuarioAdminService.restablecer_password`: genera 10 caracteres sin los que se confunden, guarda solo el hash con `debe_cambiar_password=TRUE`, la devuelve UNA vez (la vista la muestra y copia al portapapeles). No aplica a administradores ni a la propia. Con la temporal el usuario pasa a `cambiar_password` (pide temporal, nueva y confirmación) y luego vuelve al login. `cambiar_password_temporal` solo funciona con cambio pendiente. El admin nunca ve una contraseña real.

## Administración (todos los métodos reciben `actor` y llaman `exigir_admin`)
- **Usuarios** (`UsuarioAdminService`): listar con filtros (texto, rol, estado), activar/desactivar (no a uno mismo ni a otro admin), restablecer contraseña. Se hacen los filtros en Python dentro del servicio.
- **Activos** (`ActivoAdminService`): listar con filtros (incluye deshabilitados), agregar (ticker según `PATRON_TICKER` de la fuente, tipo ofrecido por la fuente, existe en la fuente; consulta a la fuente FUERA de la conexión), editar **solo el nombre**, habilitar/deshabilitar, cambiar fuente, probar ticker. Agregar y editar son **ventanas emergentes** (`iu/admin/activo_dialogs.py`, base `Dialogo`); doble clic edita.
- **Fuentes/Ingesta** (`FuenteAdminService`, `IngestaService`): estado, habilitar/deshabilitar fuente, `probar_fuente` (pide el precio del `EJEMPLO_TICKER`, mide ms, no guarda; un fallo es resultado, no error), `ejecutar_manual(actor, id_fuente=None)` (fuerza ritmo; con `id_fuente` debe estar habilitada). Vista refresca cada 5 s.
- **Modelos de IA**: ver `contexto/ia.md`.
- Pantallas admin con ventana emergente: la vista conserva la interfaz hacia el controlador y reenvía errores por campo; avisos se abren sobre la ventana emergente si hay una (`_padre_aviso()`).
- Menú «Administración»: Usuarios, Activos, Ingesta de datos, Modelos de IA.

## Decisiones
Servicios por tema (no por rol); se separa en dos archivos solo cuando hay parte de usuario y parte de admin. Migraciones descartadas: la BD se ajusta con scripts SQL sueltos.
