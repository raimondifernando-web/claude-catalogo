---
herramientas: mcp__.*n8n.*|Bash|PowerShell
patron: n8n
lecturas: pasan
---
# n8n: cuidado al tocar flujos

Disparador: automático — reglas-al-actuar la muestra UNA vez por sesión, justo antes de la primera acción sobre n8n. Prueba de disparo: en una sesión nueva pedir «listá los flujos de n8n» y ver la regla antes de la llamada.

La conexión con n8n puede dar acceso a todos los flujos de la empresa. Por eso:

1. **Solo lectura por defecto.** Listar, leer y buscar no pide nada. Crear, editar, activar, desactivar o ejecutar: solo si la persona lo pidió en ESTE chat para ESE flujo.
2. **Copia antes, lectura después.** Antes de cambiar algo, guardá el flujo completo en `<proyecto>/.claude/copias-n8n/<id>-<tema>-antes-<AAAAMMDD-HHMM>.json`, sin credenciales y fuera de git. Después, releelo, compará con lo esperado y, si se puede disparar a mano sin efectos, probalo.
3. **Plata, operación o mensajes a clientes: primero el sí.** En cobros, pagos, envíos, conciliaciones y todo lo que mande mails o mensajes, decí antes qué cambia (qué paso, qué valor viejo por cuál nuevo) y esperá la respuesta.
4. **Nunca** mostrar ni pegar credenciales que aparezcan dentro de un flujo (regla 2 del método).
5. **Nunca borrar un flujo.** Desactivar, solo con OK.
6. **Si algo sale mal,** la persona corta el acceso desde n8n, revocando ese acceso o la clave de API.
7. Vale para cualquier conector de n8n.
