---
name: login
triggers: login logueo autenticacion autenticar passkey passkeys webauthn fido2 oidc oauth google sesion sesiones cookie cookies token tokens contrasena sso acceso
---
# Receta: ingreso con passkey y Google de respaldo

Disparador: automático — `herramientas-para.py <tema>` y el freno «antes de construir» la muestran al arrancar un trabajo de ingreso o sesiones de usuario.

Sirve para una app interna de pocas personas, en Python, detrás de una red privada. Si es pública o de muchos usuarios, esta receta no alcanza: `decisiones-tecnicas` primero y revisión de una persona que sepa de seguridad.

1. **Librerías:** passkeys con `py_webauthn` (paquete `webauthn`, solo lado servidor); Google con `authlib`, con PKCE y validando la firma del `id_token`. Fijá la versión con hash, corré `pip-audit` sobre el archivo de versiones y mirá los cambios al actualizar.
2. **NUNCA a mano:** criptografía, validación del `id_token`, PKCE, generación de desafíos ni comparación de dominio u origen. Tampoco contraseñas propias, códigos de ingreso propios por mail o SMS (el enlace de alta y los de recuperación de más abajo son la excepción) ni «recordarme» casero. Si falta una función, se usa la librería o se cambia de librería.
3. **Passkey**
   - `rp_id` (el dominio) y `origin` exacto salen de la configuración, nunca de la dirección del pedido, y sin comodines. Cambiar el dominio deja huérfanas las passkeys.
   - Exigí verificación de la persona (huella, cara o PIN) al registrar y al ingresar, y pasá `require_user_verification=True` en las DOS funciones `verify_*`: por defecto es `False`. Probá que sin verificación falle.
   - Contador: pasá el guardado en `credential_current_sign_count` y guardá `new_sign_count`. No escribas un chequeo propio: la librería acepta el caso 0 y 0, que dan las passkeys sincronizadas.
   - Desafío de un solo uso, con vencimiento corto, borrado ANTES de verificar.
   - El alta, solo por un enlace de un solo uso que vence en minutos, guardado como hash y generado por una persona autorizada.
4. **Google (respaldo)**
   - Flujo con código, PKCE, `state` y `nonce`. En TODOS los ingresos exigí firma, `iss`, `aud` y `email_verified`. El primero, además, solo con un correo de una lista cerrada: ahí se guarda el `sub` de la cuenta y desde entonces se la identifica por él. Fuera de la lista no se crea cuenta.
   - El secreto de Google y el de la cookie los carga la persona y se leen por referencia (regla 2 del método).
   - La cookie del intercambio: `SameSite=Lax`, solo HTTPS, pocos minutos. Terminá en una página propia que navegue a la app.
   - Una sesión que entró por Google vence antes y **no habilita acciones delicadas** (exportar, sumar dispositivo, borrar): esas piden passkey de nuevo.
5. **Sesiones, falsificación de pedidos y registros**
   - Identificador aleatorio de 32 bytes; en la base, solo su hash. Cookie `__Host-` con `Secure`, `HttpOnly`, `SameSite=Strict`, `Path=/`. Vence por inactividad y con un tope; sesión nueva en cada ingreso; salir la borra en el servidor. Nada de tokens en `localStorage`.
   - En todo pedido que cambia algo: `Origin` exacto, `Sec-Fetch-Site: same-origin`, JSON y un encabezado propio.
   - Los códigos viajan en la dirección: registrá sin la parte de la consulta y mandá `Referrer-Policy: no-referrer`. Nunca registres desafíos, códigos ni cookies.
6. **Códigos de recuperación:** al menos 10, largos y aleatorios, guardados como hash, de un solo uso, con límite de intentos. La persona los ve una sola vez.
7. **Quién lo hace** (los subagentes no heredan skills: nombralas en su pedido): el agente `python-pro` para el código; si están, las skills `agent-skills:security-and-hardening` y `agent-skills:test-driven-development`. Pruebas mínimas: contador que retrocede, desafío reusado, origen ajeno, `nonce` equivocado, correo sin verificar, sesión vencida. Datos y credenciales de prueba, siempre inventados.
8. **Revisión final:** agentes `security-reviewer` (pasale los archivos en el pedido) y `critic`, y después `/escala-desarrollo:revision-seguridad`. Lo grave frena la publicación.
9. **Probalo en el aparato real de la persona** antes de cargar datos reales. Lo que no se probó, se dice.
